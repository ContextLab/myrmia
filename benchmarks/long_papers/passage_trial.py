"""Check each optional label list against the source and the same request before fitting."""

import json
import re
from collections import Counter
from contextvars import ContextVar
from unittest.mock import patch

from benchmarks.field_return.report import rows
from myrmia import documents, passage_links
from myrmia.controller import Controller
from myrmia.workers.openai_compat import _request_bytes

from . import observe, study
from .study import trial


PRE_DISPATCH = {
    "Remaining worker window: forecast_miss",
    "Tool loop stopped by run limits",
    "Stopped before transport",
}


def digest(payload):
    return trial.digest(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode())


def collect(packet, arm, folder, wire):
    """Only observe the fitting boundary. Never insert anything on the benchmark side."""
    assert arm in ("A", "L", "D")
    if arm == "D":
        return observe.direct(packet, wire)
    fits = []
    fit = passage_links.fit
    attempt = ContextVar("attempt")
    run_worker = Controller._run_worker

    def observe_worker(self, worker_row, req, attempt_id):
        group = []
        token = attempt.set((attempt_id, group))
        try:
            result = run_worker(self, worker_row, req, attempt_id)
            if group and not result.ok and result.error in PRE_DISPATCH:
                group[-1]["stop"] = result.error
            return result
        finally:
            attempt.reset(token)

    def watch(payload, candidate, window):
        before = digest(payload)
        result = fit(payload, candidate, window)
        updated, info = result
        assert digest(payload) == before
        key, group = attempt.get()
        item = dict(
            attempt=key,
            index=len(group),
            before=before,
            after=digest(updated),
            window=window,
            info=dict(info),
        )
        group.append(item)
        fits.append(item)
        return result

    root = {}
    with (
        patch.object(passage_links, "fit", watch),
        patch.object(Controller, "_run_worker", observe_worker),
    ):
        data = observe.ordinary(packet, wire, folder / "state", labels=arm == "L", root_info=root)
    data.update(fits=fits, root_evidence=root)
    audit(data, packet, arm)
    return data


def original(payload, info, root, source):
    """Independently check the associations before reconstructing the pre-fit payload."""
    if not info["included"]:
        return payload, 0
    assert 0 < info["bytes"] <= 512
    first, *rest = payload["messages"]
    assert first["role"] == "user"
    text = first["content"]
    start, end = info["span"]
    assert 0 < start < end <= len(text)
    extra = text[start:end]
    assert extra.startswith(passage_links.HEADER + "\n") and len(extra.encode()) == info["bytes"]
    assert text[:start].endswith(documents.evidence(root))
    lines = source.splitlines()
    entries = extra.removeprefix(passage_links.HEADER + "\n").splitlines()
    seen = set()
    for entry in entries:
        loc, tag = entry.split(" → ")
        name, num = loc.split(":")
        assert name == "paper.txt" and 1 <= int(num) <= len(lines) and loc not in seen
        seen.add(loc)
        raw = lines[int(num) - 1]
        parts = [
            s[len(loc) + 1 :] for s in root["source_notes"].splitlines() if s.startswith(loc + " ")
        ]
        assert raw.startswith(tag + " ") and parts and all(part in raw for part in parts)
        assert any(tag not in part for part in parts)
    clean = dict(first, content=text[:start] + text[end:])
    return dict(payload, messages=[clean, *rest]), len(entries)


def copies(payload, origins):
    """A draft, tool result or source can independently contain the label heading."""
    heading = passage_links.HEADER.strip()
    count = 0
    for m in payload["messages"]:
        for suffix in m["content"].split(heading)[1:]:
            block = heading
            for line in suffix.splitlines()[1:]:
                if not re.fullmatch(r"paper[.]txt:[1-9][0-9]* → \[[A-Za-z][A-Za-z0-9_-]*\]", line):
                    break
                block += "\n" + line
            assert any(block in text for text in origins)
            count += 1
    return count


def audit(data, packet, arm):
    """Account for every recorded send. Never count cancellations as model exposure."""
    if arm == "D":
        assert data["record"]["payload"] == observe.prior.direct_payload(
            study.short.request(packet)
        )
        return {}
    trace = data["trace"]
    opts = trace["request"]["options"]
    assert arm in ("A", "L") and opts.get("paragraph_labels", False) is (arm == "L")
    assert opts["protect_tree_recheck"] is False
    task_id = (trace["run"] or {}).get("root_task_id")
    task = next((t for t in trace["tasks"] if t["id"] == task_id), None)
    root = data["root_evidence"]
    assert bool(root) == bool(task)
    eligible = False
    if task:
        assert root["goal"] == task["goal"] and root["reply_name"] == task["reply_name"]
        eligible = bool(
            root["reply_name"] == "response.txt"
            and root["source_notes"]
            and not root["source_notes"].startswith(passage_links.record_excerpts.LABEL)
            and not documents.EXACT_COMMANDS.search(root["goal"])
        )
    candidates = {(c["attempt"], c["index"]): c for c in data["fits"]}
    assert len(candidates) == len(data["fits"])
    seen = Counter()
    events = trace["events"]
    canceled = {r["call"] for r in rows(events, "not_sent")}
    result = []
    echoes = []
    origins = [packet.prompt, packet.text]
    index = 0
    for event in events:
        if event["kind"] == "receive":
            origins.append(event["data"].get("content") or "")
        if event["kind"] != "send":
            continue
        index += 1
        send = event["data"]
        payload = send["payload"]
        role = send["role"]
        assert payload["model"] == trial.MODEL
        info = send.get("paragraph_labels")
        owner = bool(task_id and role.get("task") == task_id)
        assert bool(info) == (arm == "L" and owner and eligible)
        if not info:
            if n := copies(payload, origins):
                echoes.append(dict(send=index, headings=n))
            continue
        assert role["kind"] in ("integrate", "repair", "verify", "solve")
        signature = digest(payload)
        attempt = role["attempt"]
        key = attempt, seen[attempt]
        assert key in candidates
        fit = candidates.pop(key)
        seen[attempt] += 1
        assert "stop" not in fit and fit["after"] == signature and fit["info"] == info
        assert fit["window"] == root["context_window"] == 262144
        base, count = original(payload, info, root, packet.text)
        assert digest(base) == fit["before"]
        if n := copies(base, origins):
            echoes.append(dict(send=index, headings=n))
        candidate = documents.evidence(root), passage_links.block(root, {"paper.txt": packet.text})
        assert passage_links.fit(base, candidate, fit["window"]) == (payload, info)
        assert (
            _request_bytes(payload["messages"], payload) + 144 + payload["max_tokens"]
            <= fit["window"]
        )
        result.append(
            dict(
                send=index,
                role=role["kind"],
                sent=send["call"] not in canceled,
                entries=count,
                bytes=info.get("bytes", 0),
                reason=info.get("reason"),
            )
        )
    # A normal forecast or call-limit stop can occur between fitting and dispatch.
    # Require a terminal observation for precisely the next fit of that attempt.
    unsent = []
    for (attempt, index), fit in candidates.items():
        assert arm == "L" and eligible and index == seen[attempt]
        assert fit.get("stop") in PRE_DISPATCH
        [record] = [a for a in trace["attempts"] if a["id"] == attempt]
        assert record["task_id"] == task_id and record["finished_at"] is not None
        unsent.append(dict(role=record["kind"], reason=fit["stop"]))
    return dict(opportunities=result, prior_headings=echoes, unsent=unsent)
