"""Run alternating, paired training questions without changing the worker's inputs."""

import json
import os
import platform
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
import time

from myrmia import Client, ollama_review
from myrmia.workers import openai_compat as compat
from myrmia.admission import NotSent, bounded
from unittest.mock import patch
from copy import deepcopy
from . import group_review as local, queued_trial as trial, short_papers as study, intent

SMOKE = (
    "How many blue seats are available?\n\n"
    + study.qasper.CONTRACT
    + "\n\nSeats\n\n[E1] There are five blue seats available.\n\n[E2] There are ten red seats."
)
POLICY = Path("plans/allocation/short-papers.md")


def direct_payload(text):
    return dict(
        model=trial.MODEL,
        temperature=0.2,
        max_tokens=4096,
        reasoning_effort="none",
        messages=[dict(role="user", content=text)],
    )


def screen(value):
    if isinstance(value, str):
        plain = re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m[1], 16)), value)
        if ollama_review.MARKER.search(plain.replace(r"\/", "/")):
            raise ValueError("inline reasoning")
    elif isinstance(value, dict):
        for key, child in value.items():
            screen(key)
            screen(child)
    elif isinstance(value, (list, tuple)):
        for item in value:
            screen(item)


class Wire:
    """Observe the synchronous adapter boundary. Never store a raw server response."""

    def __init__(self):
        self.calls = []
        self.failed = False
        self.phase = "preflight"
        self.flags = []
        self.post = compat._post_json

    def __call__(self, url, payload, *args, **kwargs):
        if self.failed:
            raise ValueError("Earlier observation failed")
        try:
            assert url == trial.ENDPOINT + "/chat/completions"
            assert payload["model"] == trial.MODEL and payload["reasoning_effort"] == "none"
            screen(payload)
            row = dict(payload=deepcopy(payload))
            self.calls.append(row)
            self.phase = "dispatch uncertain"
            try:
                raw = self.post(url, payload, *args, **kwargs)
            except NotSent:
                self.calls.remove(row)
                self.phase = "not sent"
                raise
            self.phase = "response"
            assert raw["model"] == trial.MODEL
            [choice] = raw["choices"]
            msg = choice["message"]
            assert msg.get("role") == "assistant"
            content = msg.get("content")
            if content is not None and not isinstance(content, str):
                raise ValueError("Invalid public response type")
            screen(msg)
            local.check_signal(local.reasoning_summary(raw), "none")
            self.flags.append(
                [
                    k
                    for k in ("refusal", "error", "truncated", "function_call")
                    if any(o.get(k) for o in (raw, choice, msg))
                ]
            )
            usage = raw["usage"]
            assert all(
                type(usage[k]) is int
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            )
            assert usage["prompt_tokens"] > 0
            cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
            assert cached is None or (type(cached) is int and 0 <= cached <= usage["prompt_tokens"])
            assert usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]
            assert usage["prompt_tokens"] + payload["max_tokens"] <= 262144
            assert 0 <= usage["completion_tokens"] <= payload["max_tokens"]
            row.update(
                content=content,
                tools=deepcopy(msg.get("tool_calls")),
                finish=choice["finish_reason"],
                usage=deepcopy(usage),
            )
            return raw
        except NotSent:
            raise
        except BaseException:
            self.failed = True
            raise

    def check(self, trace):
        assert not self.failed

        def values(kind):
            return [e["data"] for e in trace["events"] if e["kind"] == kind]

        cancelled = {e["call"] for e in values("not_sent")}
        sent = {e["call"]: e["payload"] for e in values("send") if e["call"] not in cancelled}
        records = []
        for e in values("receive"):
            assert not e["separate_reasoning"]
            records.append(
                dict(
                    payload=sent.pop(e["call"]),
                    **{key: e[key] for key in ("content", "tools", "finish", "usage")},
                )
            )
        assert not sent

        def canonical(rows):
            return sorted(json.dumps(x, sort_keys=True) for x in rows)

        assert canonical(records) == canonical(self.calls)
        flags = {}
        for row, markers in zip(self.calls, self.flags, strict=True):
            if not markers:
                continue
            matches = [
                e["call"]
                for e, record in zip(values("receive"), records, strict=True)
                if row == record
            ]
            if len(matches) != 1:
                raise ValueError("Ambiguous flagged receipt")
            flags[matches[0]] = markers
        return flags


def eligible(trace, flags, answer):
    """Keep the product return intact but never score a flagged completion."""
    if not flags or answer is None:
        return answer
    matches = [
        e["data"]["call"]
        for e in trace["events"]
        if e["kind"] == "receive" and (e["data"].get("content") or "").strip() == answer.strip()
    ]
    if len(matches) != 1:
        raise ValueError("Unresolved response flags")
    return None if matches[0] in flags else answer


def direct(text, wire=None):
    wire = wire or Wire()
    payload = direct_payload(text)
    started = time.monotonic()
    raw = bounded(lambda: wire(trial.ENDPOINT + "/chat/completions", payload, timeout=180), 180)
    elapsed = time.monotonic() - started
    assert raw["model"] == trial.MODEL
    [choice] = raw["choices"]
    msg = choice["message"]
    assert msg["role"] == "assistant" and not msg.get("tool_calls")
    content = msg.get("content")
    screen(content)
    local.check_signal(local.reasoning_summary(raw), "none")
    usage = raw["usage"]
    assert usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]
    assert usage["prompt_tokens"] + 4096 <= 262144
    assert 0 <= usage["completion_tokens"] <= 4096
    ok = choice["finish_reason"] == "stop" and not wire.flags[0] and elapsed <= 180
    return dict(
        answer=content if ok else None,
        reply=content,
        flags=wire.flags,
        finish=choice["finish_reason"],
        payload=payload,
        seconds=elapsed,
        calls=1,
        input=usage["prompt_tokens"],
        generated=usage["completion_tokens"],
        cached=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
        reasoning=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
        usd=0,
    )


def read(client):
    [row] = client.submissions()
    trace = client.trace(row["id"])
    usage = client.usage(row["id"])
    delivered = []
    if row["run_id"]:
        delivered = [p.read_text(encoding="utf8") for p in client.run(row["run_id"]).artifacts()]
    return trace, usage, delivered


def ordinary(text, wire=None):
    wire = wire or Wire()
    with TemporaryDirectory() as state:
        with Client(state) as client:
            assert not client.submissions() and trial.MODEL in client.discover(
                endpoint=trial.ENDPOINT
            )
            worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT)
            started = time.monotonic()
            answer, error = None, None
            try:
                with patch.object(compat, "_post_json", wire):
                    answer = client.ask(text, worker=worker, sole_model=True)
            except Exception as exc:
                error = type(exc).__name__
            elapsed = time.monotonic() - started
            first = read(client)
        with Client(state) as reopened:
            trace, usage, delivered = read(reopened)
        flags = wire.check(trace)
        screen((trace, usage, delivered, answer))
        assert first == (trace, usage, delivered)
        assert not trace["files"] and trace["request"]["goal"] == text
        if not error:
            assert delivered == [answer] and trace["run"]["status"] == "completed"
        calls = usage["calls"]
        if calls:
            trial.accounting(trace, usage, worker, text, ordinary=True)
        else:
            assert error and not any(
                e["kind"] in ("send", "receive", "transport_error") for e in trace["events"]
            )
        for e in trace["events"]:
            if e["kind"] == "send":
                assert e["data"]["payload"]["reasoning_effort"] == "none"
        return dict(
            trace=trace,
            usage=usage,
            delivered=delivered,
            returned=answer,
            answer=eligible(trace, flags, answer),
            error=error,
            flags=flags,
            seconds=elapsed,
            calls=len(calls),
            input=usage["input_tokens"],
            generated=usage["generated_tokens"],
            reasoning=total(calls, "reasoning_tokens"),
            cached=total(calls, "cached_input"),
            usd=usage["estimated_usd"],
        )


def total(calls, key):
    if all(c.get(key) is not None for c in calls):
        return sum(c[key] for c in calls)
    return None


def ready():
    info = local.verify_service()
    trial.loaded(info)
    assert shutil.disk_usage(".").free >= 20 * 2**30
    assert int(re.search(r"(\d+)%", trial.command("memory_pressure", "-Q"))[1]) >= 15
    return info


def sample(folder, arm, text):
    start = time.monotonic()
    folder.mkdir(parents=True)
    trial.save(folder / "attempt.json", dict(arm=arm, request=study.hashed(text), utc=time.time()))
    wire = Wire()
    try:
        ready()
        result = ordinary(text, wire) if arm == study.CLIENT else direct(text, wire)
        screen(result)
        wire.phase = "postflight"
        pending = folder / "pending.json"
        trial.save(pending, result)
        ready()
        pending.rename(folder / "capture.json")
    except Exception as exc:
        trial.save(
            folder / "stop.json",
            dict(
                error=type(exc).__name__,
                phase=wire.phase,
                dispatch_attempts=len(wire.calls),
                known=[
                    dict(
                        input=row["usage"]["prompt_tokens"],
                        generated=row["usage"]["completion_tokens"],
                    )
                    for row in wire.calls
                    if "usage" in row
                ],
                seconds=time.monotonic() - start,
            ),
        )
        raise
    print(folder.name, arm, result["calls"], round(result["seconds"], 2), flush=True)
    return result


def source_hashes():
    sources = [
        Path(__file__),
        Path(study.__file__),
        Path(study.qasper.__file__),
        Path(trial.__file__),
        Path(local.__file__),
        Path(__file__).with_name("short_grade.py"),
        Path(study.qasper.__file__).with_name("verify_papers.py"),
        POLICY,
        study.MANIFEST,
    ]
    return {p.name: trial.digest(p.read_bytes()) for p in sources}


def main(root, folder, phase):
    import myrmia

    if not __debug__ or phase not in ("smoke", "measure"):
        raise ValueError("Expected smoke or measure with checks enabled")
    os.umask(0o077)
    assert Path(myrmia.__file__).resolve() == Path("myrmia/__init__.py").resolve()
    head = trial.command("git", "rev-parse", "HEAD")
    intent.clean(head)
    assert head == trial.command("git", "rev-parse", "@{upstream}")
    selected = study.assignment(json.loads(study.verified(root / study.qasper.TRAIN)))
    freeze = dict(
        head=head,
        hashes=source_hashes(),
        data={
            name: trial.digest(study.verified(root / name))
            for name in [study.qasper.TRAIN, "evaluator.py"]
        },
        runtime=sys.version,
        platform=platform.platform(),
        model=trial.MODEL,
        endpoint=trial.ENDPOINT,
        digest=trial.DIGEST,
        context=262144,
        worker="auto",
        direct=direct_payload(""),
        assigned=[r for r, p in selected],
    )
    if phase == "smoke":
        folder.mkdir(mode=0o700)
        trial.save(folder / "freeze.json", freeze)
        info = local.verify_service()
        trial.save(folder / "before.json", info)
        if not info["active"]:
            trial.save(folder / "load-attempt.json", dict(utc=time.time()))
            trial.local("generate", dict(model=trial.MODEL, stream=False))
        trial.save(folder / "ready.json", ready())
        for arm in [study.DIRECT, study.CLIENT]:
            result = sample(folder / "smoke" / arm, arm, SMOKE)
            assert result["calls"] and result["answer"] is not None
        intent.clean(head)
        trial.save(
            folder / "smoke.json", dict(utc=time.time(), captures=trial.files(folder / "smoke"))
        )
        return
    assert freeze == json.loads((folder / "freeze.json").read_bytes())
    assert (
        trial.files(folder / "smoke")
        == json.loads((folder / "smoke.json").read_bytes())["captures"]
    )
    measured = folder / "measured"
    measured.mkdir()
    trial.save(measured / "start.json", dict(utc=time.time()))
    for i, (row, packet) in enumerate(selected):
        for arm in row["order"]:
            intent.clean(head)
            sample(measured / f"{i:02}-{arm}", arm, study.request(packet))
    intent.clean(head)
    trial.save(folder / "finished.json", dict(utc=time.time(), captures=trial.files(measured)))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
