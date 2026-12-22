"""Run one eight-call reviewer comparison. See plans/allocation/effort-replication.md."""

from copy import deepcopy
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import sys
import time

from benchmarks import queued_trial as trial

ROOT = Path("plans/allocation")
PROTOCOL = ROOT / "group-review.md"
WALK = ROOT / "queued-trial-results" / "walkthrough.html"
WALK_DIGEST = "03abe2e5331fa3b512a051f05e5d17045e5fb0f83b0b04cacaf7b68b2296cbc7"


def probes():
    assert trial.digest(WALK.read_bytes()) == WALK_DIGEST
    record = json.loads(WALK.read_text().split('id="observation">')[1].split("</script>")[0])
    [original] = [
        e["data"]["payload"]
        for e in record["events"]
        if e["kind"] == "send" and e["data"]["role"]["kind"] == "verify"
    ]
    assert original["model"] == trial.MODEL and original["max_tokens"] == 1024
    [message] = original["messages"]
    text = message["content"]
    [suffix] = [s[2:] for s in PROTOCOL.read_text().splitlines() if s.startswith("> ")]
    prefix, body = text.split("Files in requested order:\n")
    line, rest = body.split("\n", 1)
    original_files = json.loads(line)
    cases = {}
    for i in range(4):
        files = deepcopy(original_files)
        if i == 1:
            files[0]["content"] = files[0]["content"].replace("Baguette,7", "Baguette,8")
        if i in (2, 3):
            rows = files[1]["content"].splitlines()
            if i == 2:
                rows[2], rows[3] = rows[3], rows[2]
            else:
                rows.pop()
            files[1]["content"] = "\n".join(rows)
        prompt = (
            prefix
            + "Files in requested order:\n"
            + json.dumps(files, ensure_ascii=False)
            + "\n"
            + rest
        )
        assert (i == 0) == (prompt == text)
        for variant in "AB" if i % 2 == 0 else "BA":
            payload = deepcopy(original)
            payload["messages"][0]["content"] = prompt + ("\n\n" + suffix if variant == "B" else "")
            cases[f"{i}{variant}"] = payload
    assert cases["0A"] == original
    return cases


VOLUNTEERS = ROOT / "second-queued-results" / "walkthrough.html"
VOLUNTEER_DIGEST = "8ab1b3baa6f6f03b43729ac31753a7ccebf259bd52ab070594b6f35df0d01145"


def volunteer_probes():
    raw = VOLUNTEERS.read_bytes()
    assert trial.digest(raw) == VOLUNTEER_DIGEST
    record = json.loads(raw.decode().split('id="observation">')[1].split("</script>")[0])
    sends = [e["data"] for e in record["events"] if e["kind"] == "send"]
    assert len(sends) == 6 and sends[-1]["role"]["kind"] == "verify"
    original = sends[-1]["payload"]
    [message] = original["messages"]
    assert original == dict(
        model=trial.MODEL,
        messages=[message],
        max_tokens=1024,
        temperature=0.2,
        stream=False,
        reasoning_effort="none",
    )
    assert message["role"] == "user"
    marker = "Files in requested order:\n"
    prefix, body = message["content"].split(marker)
    line, rest = body.split("\n", 1)
    files = json.loads(line)
    assert [f["path"] for f in files] == ["volunteers.csv", "thanks.md"]
    assert json.dumps(files, ensure_ascii=False) == line
    cases = [original]
    for member, old, new in [
        (0, "Sam,80\n", ""),
        (1, "5 hours and 30 minutes", "5 hours and 35 minutes"),
        (1, "- **Theo** — 90 minutes\n", ""),
    ]:
        changed = deepcopy(files)
        content = changed[member]["content"]
        assert content.count(old) == 1
        changed[member]["content"] = content.replace(old, new)
        payload = deepcopy(original)
        payload["messages"][0]["content"] = (
            prefix + marker + json.dumps(changed, ensure_ascii=False) + "\n" + rest
        )
        cases.append(payload)
    return matched(cases)


def effort_probes():
    source = probes()
    return matched([source[str(i) + "A"] for i in range(4)])


def matched(cases):
    tasks = {}
    for case, original in enumerate(cases):
        for mode in "NM" if case % 2 == 0 else "MN":
            tasks[str(case) + mode] = dict(
                deepcopy(original),
                max_tokens=4096,
                reasoning_effort={"N": "none", "M": "medium"}[mode],
            )
    return tasks


def reasoning_summary(raw):
    msg = raw["choices"][0]["message"]
    usage = raw["usage"]
    present = [
        msg[k]
        for k in ("reasoning", "reasoning_content", "thinking", "reasoning_details")
        if k in msg
    ]
    nonempty = any(v.strip() if isinstance(v, str) else v for v in present)
    details = usage.get("completion_tokens_details") or {}
    reported = [
        v for v in (details.get("reasoning_tokens"), usage.get("reasoning_tokens")) if v is not None
    ]
    assert all(type(v) is int and 0 <= v < usage["completion_tokens"] for v in reported)
    assert len(set(reported)) <= 1
    return dict(
        separate_field=bool(present), nonempty=nonempty, reported=reported[0] if reported else None
    )


def public_result(raw, payload):
    """Do not export private reasoning or an ambiguous response for grading."""
    assert raw["model"] == trial.MODEL
    [choice] = raw["choices"]
    message = choice["message"]
    assert choice["finish_reason"] == "stop" and message["role"] == "assistant"
    assert (
        not message.get("tool_calls")
        and not message.get("function_call")
        and not message.get("refusal")
    )
    assert not any(
        obj.get(k) for obj in (raw, choice, message) for k in ("error", "truncated", "refusal")
    )
    value = message["content"]
    assert (
        isinstance(value, str)
        and value.strip()
        and not re.search(
            r"(?i)</?(?:think|thinking|reasoning|analysis)\b|<\|(?:channel|analysis|think)\|>",
            value,
        )
    )
    # Distinguish explicit API/feature errors from criticism of an answer.
    unsupported = r"(?:not (?:supported|allowed|available|support|implemented)|unsupported|doesn['’]t support)"
    feature = r"(?:reasoning|thinking)"
    option = r"(?:reasoning[ _-]effort|thinking[ _-](?:mode|budget))"
    invalid = rf"(?:invalid|unknown|unrecognized|{unsupported})"
    assert not re.search(
        rf"(?i){invalid}.{{0,80}}{option}|{option}.{{0,80}}{invalid}|"
        rf"(?:model|server|endpoint|api).{{0,40}}{unsupported}.{{0,30}}{feature}|"
        rf"^(?:error: )?{feature} (?:is )?{unsupported}[.!]?$|"
        rf"{feature} (?:is )?{unsupported} (?:by|for|on) (?:this |the )?(?:model|server|endpoint|api)",
        " ".join(value.split()),
    )
    counts = raw["usage"]
    assert all(
        type(counts[k]) is int for k in ("prompt_tokens", "completion_tokens", "total_tokens")
    )
    assert counts["prompt_tokens"] > 0 and 0 < counts["completion_tokens"] <= payload["max_tokens"]
    assert counts["total_tokens"] == counts["prompt_tokens"] + counts["completion_tokens"]
    cached = (counts.get("prompt_tokens_details") or {}).get("cached_tokens")
    assert cached is None or type(cached) is int and 0 <= cached <= counts["prompt_tokens"]
    reasoning_summary(raw)
    return value


def encoded(payload):
    return json.dumps(payload).encode()


def call(payload, out, name, seconds=60):
    def stop(*args):
        raise TimeoutError("Reviewer wall-clock limit reached")

    previous = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return request(payload, out, name, seconds)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def request(payload, out, name, seconds=60):
    connection = HTTPConnection("127.0.0.1", 11434, timeout=seconds)
    try:
        connection.request(
            "POST", "/v1/chat/completions", encoded(payload), {"Content-Type": "application/json"}
        )
        result = connection.getresponse()
        trial.save(out / (name + "-status.json"), dict(status=result.status))
        with (out / (name + ".raw")).open("xb") as raw:
            while chunk := result.read1(65536):
                raw.write(chunk)
        if result.length not in (None, 0):
            raise HTTPException("Incomplete HTTP response")
        if result.status in (502, 504):
            raise HTTPException("Uncertain local chat settlement")
        assert result.status == 200
        return json.loads((out / (name + ".raw")).read_bytes())
    finally:
        connection.close()


def verify_service():
    info = trial.service()
    assert info["version"] == {"version": "0.40.25"} and info["installed"]["digest"] == trial.DIGEST
    return info


def check_signal(summary, effort):
    assert effort in ("medium", "none")
    expected = effort == "medium"
    assert summary["separate_field"] == summary["nonempty"] == expected
    count = summary["reported"]
    assert count is None or (count > 0) == expected


def main(out, *, effort=False, volunteers=False):
    if not __debug__:
        raise RuntimeError("Run this observer without -O")
    os.umask(0o077)
    assert not trial.command("git", "status", "--porcelain")
    out.mkdir(mode=0o700)
    assert not (effort and volunteers)
    if volunteers:
        tasks, protocol = volunteer_probes(), ROOT / "effort-replication.md"
    elif effort:
        tasks, protocol = effort_probes(), ROOT / "reviewer-effort.md"
    else:
        tasks, protocol = probes(), PROTOCOL
    seconds = 120 if effort or volunteers else 60
    labels = list(tasks)
    secrets.SystemRandom().shuffle(labels)
    mapping = {str(i + 1): k for i, k in enumerate(labels)}
    trial.save(
        out / "freeze.json",
        dict(
            head=trial.command("git", "rev-parse", "HEAD"),
            utc=time.time(),
            order=list(tasks),
            script=trial.digest(Path(__file__).read_bytes()),
            plan=trial.digest(protocol.read_bytes()),
            protocol=protocol.name,
            seconds=seconds,
            hashes={k: trial.digest(encoded(v)) for k, v in tasks.items()},
            mapping=mapping,
        ),
    )
    trial.save(out / "payloads.json", tasks)
    info = verify_service()
    info.update(
        free=shutil.disk_usage(out).free,
        memory=int(re.search(r"(\d+)%", trial.command("memory_pressure", "-Q"))[1]),
    )
    trial.save(out / "before.json", info)
    assert info["free"] >= 20 * 2**30 and info["memory"] >= 15
    if not info["active"]:
        trial.save(
            out / "load.json", trial.local("generate", dict(model=trial.MODEL, stream=False))
        )
    ready = verify_service()
    trial.save(out / "ready.json", ready)
    trial.loaded(ready)
    replies = {}
    for name, payload in tasks.items():
        start = time.monotonic()
        try:
            raw = call(payload, out, name, seconds)
        except Exception as exc:
            trial.save(
                out / "error.json",
                dict(cell=name, error=repr(exc), seconds=time.monotonic() - start),
            )
            raise
        elapsed = time.monotonic() - start
        trial.save(out / (name + ".json"), dict(response=raw, seconds=elapsed))
        assert elapsed <= seconds
        replies[name] = public_result(raw, payload)
        summary = reasoning_summary(raw)
        trial.save(out / (name + "-reasoning.json"), summary)
        if volunteers:
            check_signal(summary, payload["reasoning_effort"])
        counts = raw["usage"]
        print(name, round(elapsed, 3), counts["total_tokens"], flush=True)
    end = verify_service()
    trial.save(out / "after.json", end)
    trial.loaded(end)
    trial.save(
        out / "blind.json", {i: dict(case=int(k[0]), reply=replies[k]) for i, k in mapping.items()}
    )


def cli(args):
    if (
        not __debug__
        or len(args) not in (1, 2)
        or not args[0]
        or args[0].startswith("-")
        or args[1:] not in ([], ["--effort"], ["--volunteers"])
    ):
        sys.exit(
            "Use python -m benchmarks.group_review NEW_PRIVATE_DIRECTORY [--effort|--volunteers] without -O"
        )
    main(Path(args[0]), effort=args[1:] == ["--effort"], volunteers=args[1:] == ["--volunteers"])


if __name__ == "__main__":
    cli(sys.argv[1:])
