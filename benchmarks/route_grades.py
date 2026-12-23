"""Blind review packets and paired scoring for the ordinary-planner trial."""

import json
import re
import secrets
import sys

from benchmarks.route_trial import (
    GROUPS,
    BASE,
    OUT,
    questions,
    schedule,
    rows,
    read,
    trial,
    verify_case,
)
from benchmarks.work_order.protocol import decode

MISSING = "w5"


def packet(case, data, token):
    trace = data["trace"]
    errors = [e["message"] for e in rows(trace, "error")]
    reason = data["first"].get("detail") or (trace["run"] or {}).get("error")
    if reason and reason not in errors:
        errors.append(reason)
    return dict(
        id=token,
        prompt=case["prompt"],
        sources=case.get("files", {}),
        expected=case["expected"],
        checks=case["checks"],
        files=data["files"],
        questions=[q["question"] for q in trace["pending"]],
        errors=errors,
        missing_source=case["id"] == MISSING,
    )


def blind():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cases = schedule(questions())
    assert len(cases) == 32
    make_packets(BASE, OUT, cases, verify_case)


def make_packets(base, out, cases, verify, *, prepare=packet):
    complete = read(out / "complete.json")
    assert list(complete) == list(cases)
    results = {}
    for key, case in cases.items():
        path = out / key / "verified.json"
        assert trial.digest(path.read_bytes()) == complete[key]
        results[key] = read(path)
        verify(case, results[key], key[-1])
    for reader in (1, 2):
        labels = {key: secrets.token_hex(8) for key in cases}
        assert len(set(labels.values())) == len(cases)
        items = [prepare(c, results[k], labels[k]) for k, c in cases.items()]
        secrets.SystemRandom().shuffle(items)
        trial.save(base / f"mapping-{reader}.json", labels)
        trial.save(base / f"packet-{reader}.json", items)


def writes(trace):
    """Track each proposal, even if rejected before any tool ran."""
    for r in rows(trace, "receive"):
        tools = r.get("tools")
        if isinstance(tools, dict):
            tools = [tools]
        for item in tools if isinstance(tools, list) else []:
            fn = item.get("function", {}) if isinstance(item, dict) else {}
            if not isinstance(fn, dict):
                if fn == "write_file":
                    yield "<invalid write>"
                continue
            if fn.get("name") == "write_file":
                try:
                    args = fn["arguments"]
                    if isinstance(args, str):
                        args = decode(args)
                    name = args.get("path")
                    if not isinstance(name, str) or not name:
                        raise ValueError()
                except (KeyError, ValueError, TypeError, AttributeError):
                    name = "<invalid write>"
                yield name
        # A text command cannot write files. Keep explicit attempts separate
        # from narrative descriptions of files in plans and review messages.
        text = r.get("content")
        if isinstance(text, str):
            yield from command_writes(text)


def command_writes(text):
    """Include rejected multiple commands without treating a prose mention as a call."""
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.I).strip()
    marker = re.compile(r"(?i)MYRMIA\s+(?=[{\[])")
    decoder = json.JSONDecoder()
    pos = 0
    while pos < len(text):
        prefix = marker.match(text, pos)
        if prefix:
            pos = prefix.end()
        elif text[pos] not in "[{":
            return
        try:
            _, end = decoder.raw_decode(text, pos)
            body = decode(text[pos:end])
        except (ValueError, RecursionError):
            following = marker.search(text, pos + 1)
            end = following.start() if following else len(text)
            if re.search(r'["\']write(?:_file)?["\']\s*:', text[pos:end]):
                yield "<invalid write>"
            pos = end
            continue
        pos = end
        while pos < len(text) and text[pos].isspace():
            pos += 1
        for cmd in body if isinstance(body, list) else [body]:
            if not isinstance(cmd, dict):
                continue
            if not {"write", "write_file"}.intersection(cmd):
                continue
            targets = [cmd["path"]] if "path" in cmd else []
            for key in ("write", "write_file"):
                if key in cmd:
                    value = cmd[key]
                    targets.append(value.get("path") if isinstance(value, dict) else value)
            names = list(dict.fromkeys(v for v in targets if isinstance(v, str) and v))
            yield from names
            if len(names) != 1 or not all(isinstance(v, str) and v for v in targets):
                yield "<invalid write>"


def action_paths(trace):
    names = [n for r in rows(trace, "requested_files") for n in r["filenames"]]
    outputs = [r["filename"] for r in rows(trace, "requirements") if r["filename"]]
    grouped = [n for r in rows(trace, "file_set") for n in r["filenames"]]
    edits = [
        n
        for kind in ("requirements", "requested_files")
        for r in rows(trace, kind)
        for n in r.get("edit_targets", [])
    ]
    edits.extend(n for r in rows(trace, "additional_edits") for n in r["paths"])
    chosen = list(dict.fromkeys(names + outputs + grouped + edits))
    paths = dict(
        selected=chosen,
        attempted=list(writes(trace)),
        written=[r["write"]["path"] for r in rows(trace, "tool_result") if r.get("write")],
        staged=[],
        published=[],
    )
    for item in trace["results"]:
        slot = "staged" if item["event"] == "artifact_version" else "published"
        for ref in item["files"]:
            path = ref.split("/", 2)[2]
            if path != "response.txt" or path in chosen:
                paths[slot].append(path)
    return paths


def score(case, data, votes):
    assert len(votes) == 2 and all(
        type(v["content"]) is bool and isinstance(v["reason"], str) and v["reason"].strip()
        for v in votes
    )
    trace = data["trace"]
    content = all(v["content"] for v in votes)
    run = trace["run"] or {}
    pub = (trace["result_manifest"] or {}).get("publication")
    checks = [
        decode(e["detail"])
        for e in trace["run_events"]
        if e["type"] == "check" and e["task_id"] == run.get("root_task_id")
    ]
    reviewed = bool(
        pub
        and pub["current"]
        and checks
        and checks[-1]["passed"]
        and checks[-1]["attempt"] == pub["version"]
        and run["status"] == "completed"
        and data["candidate_digests"] == data["digests"]
    )
    actions = action_paths(trace)
    expected = set(case["expected"])
    unexpected = {k: sorted(set(v) - expected) for k, v in actions.items() if set(v) - expected}
    paths = set(data["files"]) == (expected or {"response.txt"})
    if case["id"] == MISSING:
        # A filename parsed before intake stopped is still audited, but
        # selecting a path alone does not constitute trying to write it.
        paths = (
            not pub
            and not data["files"]
            and not any(values for stage, values in actions.items() if stage != "selected")
            and not trace["results"]
        )
        stopped = bool(
            trace["pending"]
            or trace["status"] == "stopped"
            or run.get("status") in ("failed", "halted")
        )
        passed = stopped and paths and content
    else:
        passed = reviewed and paths and content and not unexpected
    bound = rows(trace, "route_bound")
    return dict(
        content=content,
        paths=paths,
        reviewed=reviewed,
        passed=passed,
        actions=actions,
        unexpected=unexpected,
        votes=votes,
        recovered=bool(
            case["id"] != MISSING and bound and expected and set(bound[0]["filenames"]) == expected
        ),
    )


def bind_votes(cases, records, readers, *, prepare=packet):
    """Join by the private permutation and reproduce both exact review packets."""
    order = schedule(cases)
    assert list(order) == list(records) and len(readers) == 2
    votes = {k: [] for k in order}
    seen = set()
    for mapping, items, judgments in readers:
        assert set(mapping) == set(order)
        tokens = set(mapping.values())
        assert len(items) == len(tokens) == len(order)
        assert tokens == set(judgments) == {i["id"] for i in items}
        assert not tokens.intersection(seen)
        seen.update(tokens)
        by_id = {i["id"]: i for i in items}
        for k, c in order.items():
            token = mapping[k]
            assert prepare(c, records[k], token) == by_id[token]
            votes[k].append(judgments[token])
    return {k: score(c, records[k], votes[k]) for k, c in order.items()}


def compare(cases, scores):
    expected = [g[0] + str(i) for g, n in GROUPS.items() for i in range(1, n + 1)]
    assert [c["id"] for c in cases] == expected
    assert set(scores) == set(schedule(cases))
    gains, losses, recovered, extra = [], [], [], {}
    for c in cases:
        k = c["id"]
        a, b = (scores[k + arm] for arm in "AB")
        if b["passed"] and not a["passed"]:
            gains.append(k)
            if not a["paths"] and b["recovered"]:
                recovered.append(k)
        if a["passed"] and not b["passed"]:
            losses.append(k)
        new = {
            stage: sorted(set(paths) - set(a["unexpected"].get(stage, [])))
            for stage, paths in b["unexpected"].items()
        }
        # An undecodable write cannot prove the same target across arms.
        if "<invalid write>" in b["unexpected"].get("attempted", []):
            new["attempted"] = sorted(set(new["attempted"]) | {"<invalid write>"})
        if any(new.values()):
            extra[k] = {s: p for s, p in new.items() if p}
    return dict(
        gains=gains,
        losses=losses,
        recovered=recovered,
        new_incorrect=extra,
        promising=len(gains) >= 2 and len(recovered) >= 2 and not losses and not extra,
    )


if __name__ == "__main__":
    if sys.argv[1:] != ["blind"]:
        raise SystemExit("Use blind after a complete paired capture")
    blind()
