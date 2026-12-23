"""Run one untouched Client request or one direct generation in an isolated process."""

import json
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import myrmia
from benchmarks import queued_trial as trial
from benchmarks import short_observe as prior
from benchmarks import short_papers as short
from benchmarks.single_return import gate
from myrmia import Client, PromptError
from myrmia.workers import openai_compat as compat

from . import study


class Wire(prior.Wire):
    """Mark conflicting terminal metadata without changing the provider response."""

    def __call__(self, *args, **kwargs):
        raw = super().__call__(*args, **kwargs)
        self.reported_model = raw["model"]
        choice = raw["choices"][0]
        message = choice["message"]
        finish = choice["finish_reason"]
        if (
            any(
                name in obj
                for obj in (raw, choice)
                for name in ("reasoning", "reasoning_content", "thinking", "reasoning_details")
            )
            or finish not in ("stop", "length", "tool_calls", "content_filter", "function_call")
            or (finish == "tool_calls" and not message.get("tool_calls"))
            or (finish == "function_call" and not message.get("function_call"))
            or (
                finish == "stop"
                and not (message.get("content") or "").strip()
                and not message.get("tool_calls")
                and not self.flags[-1]
            )
        ):
            self.failed = True
            raise ValueError("Ambiguous response envelope")
        for part in (raw, choice, choice["message"]):
            if (
                part.get("done", True) is not True
                or part.get("role", "assistant") != "assistant"
                or part.get("truncated", False) is not False
                or part.get("tool_calls") not in (None, [])
                or any(
                    part.get(k) is not None
                    for k in (
                        "error",
                        "refusal",
                        "function_call",
                        "tool_call",
                        "tool_call_id",
                        "delta",
                    )
                )
                or any(
                    part.get(k) not in (None, "stop")
                    for k in (
                        "finish_reason",
                        "native_finish",
                        "native_finish_reason",
                        "done_reason",
                        "stop_reason",
                    )
                )
            ):
                self.flags[-1].append("incomplete")
                break
        return raw


def read(client, packet):
    trace, usage, delivered = prior.read(client)
    key = trace["id"]
    assert client.original(key, "paper.txt") == packet.text.encode()
    drafts = {}
    if trace["run_id"]:
        run = client.run(trace["run_id"])
        if trace["request"]["options"].get("document_format"):
            delivered = [p.read_bytes().decode() for p in run.artifacts()]
        for event in trace["run_events"]:
            if event["type"] == "artifact_version":
                for path in json.loads(event["detail"])["files"]:
                    drafts[path] = run.file(path).read_bytes().decode()
            elif event["type"] == "artifact_published":
                paths = json.loads(event["detail"])["files"]
                assert run.artifacts(event["task_id"]) == [run.file(path) for path in paths]
                for path in paths:
                    version = path.replace("artifacts/", "versions/", 1)
                    assert run.file(path).read_bytes() == drafts[version].encode()
    return trace, usage, delivered, drafts


def check(trace, usage, worker, packet, *, protect=False, labels=False):
    request = trace["request"]
    assert request["origin"] == "ask" and request["goal"] == packet.prompt
    options = request["options"]
    assert options["worker"] == worker and options["sole_model"] and options["plan"]
    assert options["format"] == "auto" and options["check"] is None
    assert options["max_calls"] == 16 and options["deadline"] == "10m"
    assert options.get("protect_tree_recheck", False) is protect
    assert options.get("paragraph_labels", False) is labels
    assert not any(
        options.get(key)
        for key in (
            "queue_only",
            "has_project",
            "documents",
            "shared_pool",
            "allow_cloud",
            "preserve_recheck",
            "project_tokenizer",
        )
    )
    [source] = trace["files"]
    assert source["path"] == "paper.txt" and source["sha256"] == short.hashed(packet.text)
    return gate.terminal(trace, usage, worker, "auto")


def accepted(trace, flags, answer):
    """Attribute flags only to the attempt that published the returned file."""
    [event] = [
        e
        for e in trace["run_events"]
        if e["type"] == "artifact_published" and e["task_id"] == trace["run"]["root_task_id"]
    ]
    attempt = json.loads(event["detail"])["attempt"]
    receipts = [
        e["data"]
        for e in trace["events"]
        if e["kind"] == "receive" and e["data"]["role"].get("attempt") == attempt
    ]
    last = receipts[-1]
    if last["call"] in flags or last["tools"] or last["finish"] != "stop":
        return None
    return answer


def ordinary(packet, wire, state, *, protect=False, labels=False, root_info=None):
    with Client(state) as client:
        assert not client.submissions()
        worker = client.add_worker(trial.MODEL, endpoint=trial.ENDPOINT)
        answer = error = None
        start = time.monotonic()
        try:
            with getattr(wire, "monitor", nullcontext)(), patch.object(compat, "_post_json", wire):
                answer = client.ask(
                    packet.prompt,
                    files={"paper.txt": packet.text},
                    worker=worker,
                    sole_model=True,
                    **({"protect_tree_recheck": True} if protect else {}),
                    **({"paragraph_labels": True} if labels else {}),
                )
        except (PromptError, ValueError) as exc:
            error = type(exc).__name__
        seconds = time.monotonic() - start
        first = read(client, packet)
    with Client(state) as client:
        assert read(client, packet) == first
        if root_info is not None and first[0]["run"]:
            task = client._store.get_task(first[0]["run"]["root_task_id"])
            root_info.update(
                {k: task[k] for k in ("goal", "reply_name", "source_notes", "context_window")}
            )
    trace, usage, delivered, drafts = first
    flags = wire.check(trace)
    calls = check(trace, usage, worker, packet, protect=protect, labels=labels)
    eligible = None
    if not error:
        assert delivered == [answer] and trace["run"]["status"] == "completed"
        eligible = accepted(trace, flags, answer)
    return {
        "trace": trace,
        "usage": usage,
        "delivered": delivered,
        "drafts": drafts,
        "returned": answer,
        "answer": eligible,
        "error": error,
        "flags": flags,
        "seconds": seconds,
        "calls": calls,
        "input": usage["input_tokens"],
        "generated": usage["generated_tokens"],
        "cached": prior.total(usage["calls"], "cached_input"),
        "reasoning": prior.total(usage["calls"], "reasoning_tokens"),
        "usd": usage["estimated_usd"],
    }


def direct(packet, wire):
    payload = prior.direct_payload(short.request(packet))
    start = time.monotonic()
    prior.bounded(lambda: wire(trial.ENDPOINT + "/chat/completions", payload, timeout=180), 180)
    seconds = time.monotonic() - start
    [record] = wire.calls
    assert record["payload"] == payload
    eligible = record["finish"] == "stop" and not wire.flags[0] and not record["tools"]
    usage = record["usage"]
    return {
        "record": record,
        "reported_model": wire.reported_model,
        "flags": wire.flags,
        "seconds": seconds,
        "calls": 1,
        "usd": 0,
        "answer": record["content"] if eligible and seconds <= 180 else None,
        "input": usage["prompt_tokens"],
        "generated": usage["completion_tokens"],
        "cached": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
        "reasoning": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
    }


def collect(packet, arm, folder, *, wire=None, plan=study.ORIGINAL):
    wire = wire or Wire()
    try:
        if plan == study.PASSAGE_TRIAL:
            from . import passage_trial

            data = passage_trial.collect(packet, arm, folder, wire)
        elif arm == "D":
            data = direct(packet, wire)
        else:
            data = ordinary(packet, wire, folder / "state", protect=arm == "P")
        assert len(wire.calls) == data["calls"] and not wire.failed
        if plan in (study.FORMAT_TRIAL, study.PASSAGE_TRIAL) and arm != "D":
            from .format_trial import verify

            verify(data, packet.prompt)
        prior.screen(data)
        trial.save(folder / "capture.json", data)
    except BaseException as exc:
        trial.save(
            folder / "failure.json",
            {
                "phase": wire.phase,
                "error": type(exc).__name__,
                **(getattr(wire, "first_fault", None) or {}),
                "started": len(wire.calls),
                "known": getattr(wire, "counts", [r["usage"] for r in wire.calls if "usage" in r]),
            },
        )
        raise


def claim(series, folder, index, arm):
    """Check the assignment in the child before any request, then claim it once."""
    assert folder == series / f"{index}-{arm}"
    assert not any((series / f"{name}.json").exists() for name in ("finished", "stop"))
    assert not any((folder / f"{name}.json").exists() for name in ("capture", "failure", "closed"))
    assert (folder / "before.json").is_file()
    frozen = json.loads((series / "freeze.json").read_bytes())
    assert 0 <= index < len(frozen["assigned"])
    item = frozen["assigned"][index]
    assert arm in ("A", "B", "D", "P", "L") and arm in item["order"]
    body = json.loads((folder / "input.json").read_bytes())
    assert set(body) == {"prompt", "text"}
    packet = study.qasper.Packet(body["prompt"], body["text"], {}, set())
    assert short.hashed(packet.prompt) == item["prompt"]
    assert short.hashed(packet.text) == item["rendered"]
    assert short.hashed(short.request(packet)) == item["direct"]
    trial.save(folder / "worker-start.json", {"utc": time.time()})
    return packet


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    import os

    arm = os.environ["PAPER_ARM"]
    folder = Path.cwd()
    plan = study.protocol(sys.argv[2:])
    series = plan.series
    package = series / "packages" / ("B" if arm == "B" else "A")
    assert Path(myrmia.__file__).resolve() == package / "myrmia/__init__.py"
    packet = claim(series, folder, int(sys.argv[1]), arm)
    if plan.allocation:
        from .live import Accounting

        assert not compat.DOCUMENT_REMINDER
        collect(packet, arm, folder, wire=Accounting(), plan=plan)
    else:
        collect(packet, arm, folder)
