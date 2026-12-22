"""Run the eight recorded-message diagnostics in plans/allocation/group-review.md."""

from copy import deepcopy
from http.client import HTTPConnection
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


def encoded(payload):
    return json.dumps(payload).encode()


def call(payload, out, name, seconds=60):
    def stop(*args):
        raise TimeoutError("Reviewer wall-clock limit reached")

    previous = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return request(payload, out, name)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def request(payload, out, name):
    connection = HTTPConnection("127.0.0.1", 11434, timeout=60)
    try:
        connection.request(
            "POST", "/v1/chat/completions", encoded(payload), {"Content-Type": "application/json"}
        )
        result = connection.getresponse()
        trial.save(out / (name + "-status.json"), dict(status=result.status))
        with (out / (name + ".raw")).open("xb") as raw:
            while chunk := result.read1(65536):
                raw.write(chunk)
        assert result.length in (None, 0), "Incomplete HTTP response"
        assert result.status == 200
        return json.loads((out / (name + ".raw")).read_bytes())
    finally:
        connection.close()


def verify_service():
    info = trial.service()
    assert info["version"] == {"version": "0.40.25"} and info["installed"]["digest"] == trial.DIGEST
    return info


def main(out):
    os.umask(0o077)
    assert not trial.command("git", "status", "--porcelain")
    out.mkdir(mode=0o700)
    tasks = probes()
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
            plan=trial.digest(PROTOCOL.read_bytes()),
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
            raw = call(payload, out, name)
        except Exception as exc:
            trial.save(
                out / "error.json",
                dict(cell=name, error=repr(exc), seconds=time.monotonic() - start),
            )
            raise
        elapsed = time.monotonic() - start
        trial.save(out / (name + ".json"), dict(response=raw, seconds=elapsed))
        assert elapsed <= 60 and raw["model"] == trial.MODEL
        [choice] = raw["choices"]
        assert choice["finish_reason"] == "stop" and choice["message"]["role"] == "assistant"
        assert not choice["message"].get("tool_calls")
        replies[name] = choice["message"].get("content")
        assert isinstance(replies[name], str)
        counts = raw["usage"]
        assert counts["prompt_tokens"] > 0 and 0 < counts["completion_tokens"] <= 1024
        assert counts["total_tokens"] == counts["prompt_tokens"] + counts["completion_tokens"]
        print(name, round(elapsed, 3), counts["total_tokens"], flush=True)
    end = verify_service()
    trial.save(out / "after.json", end)
    trial.loaded(end)
    trial.save(
        out / "blind.json", {i: dict(case=int(k[0]), reply=replies[k]) for i, k in mapping.items()}
    )


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        sys.exit("Use python -m benchmarks.group_review NEW_PRIVATE_DIRECTORY without -O")
    main(Path(sys.argv[1]))
