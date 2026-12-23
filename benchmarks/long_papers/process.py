"""Measure observed document handoffs separately from the content of the answer."""

import json
import re
from collections import Counter, defaultdict

from benchmarks.field_return import flow
from benchmarks.field_return.report import rows


def coverage(docs, run, roots, size):
    """Traverse the actual merge order. Overlap is expected, gaps are not."""
    if len(roots) != 1:
        return False
    pending = list(roots)
    seen = set()
    end = 0
    while pending:
        key = pending.pop()
        if key in seen or key not in docs:
            return False
        seen.add(key)
        item = json.loads(docs[key]["document"])
        if item["level"]:
            pending.extend(run + ":" + child for child in reversed(item["children"]))
        else:
            if item["start"] > end or item["end"] <= end:
                return False
            end = item["end"]
    return seen == set(docs) and end == size


def measure(data, text):
    trace = data["trace"]
    events, drafts = trace["events"], data["drafts"]
    indices = [i for i, e in enumerate(events) if e["kind"] == "send"]
    steps = [{"span": [a, b]} for a, b in zip(indices, indices[1:] + [len(events)])]
    links = flow.link(
        {"trace": trace, "drafts": drafts, "steps": steps}, {"inputs": {"paper.txt": text}}
    )
    docs = {t["id"]: t for t in trace["tasks"] if t["document"]}
    root = (trace["run"] or {}).get("root_task_id")
    saved = flow.children(trace, drafts)
    edges, sections, merges = set(), set(), set()
    roles, operations, failures, rounds = Counter(), Counter(), Counter(), Counter()
    costs = defaultdict(Counter)
    changes = defaultdict(Counter)
    attempts = set()
    bare = revised = direct = 0
    wrote = False
    seen_root = set()
    for step, link in zip(steps, links, strict=True):
        if not link["sent"]:
            continue
        group = events[slice(*step["span"])]
        [send] = rows(group, "send")
        [reply] = rows(group, "receive")
        assert send["call"] == reply["call"]
        role = send["role"]
        task = role.get("task")
        kind = link["node"] or role["kind"]
        roles[kind] += 1
        [service] = rows(group, "service")
        assert service["call"] == send["call"]
        costs[kind].update(
            input=reply["usage"]["prompt_tokens"],
            generated=reply["usage"]["completion_tokens"],
            service_s=service["elapsed_s"],
        )
        if attempt := role.get("attempt"):
            attempts.add((task, attempt, kind))
        if rows(group, "note"):
            changes[kind]["notes"] += len(rows(group, "note"))
        if re.match(r"^LOOKUP\s+\{", (reply["content"] or "").strip()):
            changes[kind]["lookup_requests"] += 1
        if role["kind"] == "repair":
            changes[kind]["repair_calls"] += 1
        for action in rows(group, "workspace"):
            operations[kind] += 1
            failures[kind] += int("error" in action["result"])
        if task in docs:
            bare += int(bool(reply.get("summary_command")))
            if role["attempt"] not in rounds:
                revised += int(
                    any(
                        "Your normal reply is the short summary" in m["content"]
                        for m in send["payload"]["messages"]
                    )
                )
            rounds[role["attempt"]] += 1
            if task not in saved or saved[task]["call"] != send["call"]:
                continue
            if part := link["passage"]:
                if part["message"]:
                    sections.add(task)
            elif link["children"] and all(c["message"] for c in link["children"]):
                merges.add(task)
                edges.update(c["task"] for c in link["children"])
        elif task == root and task and role["kind"] in ("solve", "integrate") and not wrote:
            wrote = True
            direct = len(link["ranked"])
            seen_root = {c["task"] for c in link["children"] if c["message"]}
    complete = bool(
        sections
        and merges
        and wrote
        and coverage(docs, trace["run_id"], seen_root, len(text.encode()))
        and set(docs) == sections | merges
        and set(docs) == edges | seen_root
    )
    for task, attempt, kind in attempts:
        for e in trace["run_events"]:
            if e["type"] not in ("check", "attempt_failed", "document_lookup"):
                continue
            detail = json.loads(e["detail"])
            if detail.get("attempt") != attempt:
                continue
            if e["type"] == "document_lookup":
                changes[kind]["lookup_hits"] += 1
            elif e["type"] == "attempt_failed" and "lookup" in str(detail.get("error", "")).lower():
                changes[kind]["lookup_failures"] += 1
            elif e["type"] == "check" and not detail["passed"]:
                changes[kind]["failed_checks"] += 1
    balance = trace["balance"]
    assert sum(roles.values()) == balance["dispatched"]
    return {
        "roles": dict(roles),
        "usage_by_role": dict(costs),
        "activity": dict(changes),
        "document_retries": len(rounds) - len({task for task, _, _ in attempts if task in docs}),
        "commands": dict(operations),
        "command_errors": dict(failures),
        "nodes": len(docs),
        "saved": len(set(saved) & set(docs)),
        "linked_sections": len(sections),
        "linked_merges": len(merges),
        "writer_inputs": len(seen_root),
        "writer_excerpts": direct,
        "writer": wrote,
        "reviews": roles["verify"],
        "bare": bare,
        "revised_attempts": revised,
        "followups": sum(v - 1 for v in rounds.values()),
        "complete": complete,
        "clean": complete and not bare,
        "left": balance["uncommitted"],
        "held": balance["held"],
        "windows": sorted({w["window"] for w in rows(events, "window")}),
        "service_s": sum(s["elapsed_s"] for s in rows(events, "service")),
        "status": trace["status"],
        "run": (trace["run"] or {}).get("status"),
    }
