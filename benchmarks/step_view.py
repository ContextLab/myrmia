"""Read-only presentation of verified first stops. No model calls."""

import base64
import json
from pathlib import Path

from .spending.paper_transport import require


def render(cases, *, experiment=None):
    body = json.dumps(cases, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    template = Path(__file__).with_suffix(".html").read_text()
    require(template.count("@@GUIDE@@") == 1, "Missing template")
    if experiment is not None:
        prefix, _, tail = template.partition("// BEGIN RECORDED RUN")
        _, sep, suffix = tail.partition("// END RECORDED RUN")
        require(sep, "Guide template")
        template = prefix.replace("Recorded walkthrough", "Review experiment") + experiment + suffix
    return template.replace("@@GUIDE@@", body)


def intervals(events):
    """Use both streams, keeping preparation for the following turn in time order."""
    starts = [i for i, e in enumerate(events) if e["raw"].get("kind") == "send"]
    edges = [0, *starts, len(events)]
    return [
        [
            dict(index=i, kind=r.get("kind") or r["type"], stream=events[i]["stream"])
            for i in range(a, b)
            for r in [events[i]["raw"]]
        ]
        for a, b in zip(edges, edges[1:])
    ]


def matches(messages, prior):
    """Text occurrence, never a causal attribution."""
    hits = []
    for i, call in enumerate(prior, 1):
        reply = call["receipt"]["content"]
        forms = {reply, *(json.dumps(reply, ensure_ascii=a)[1:-1] for a in (True, False))}
        if reply and any(text in m["content"] for m in messages for text in forms):
            hits.append(i)
    return hits


def operations(messages):
    """Recognize the recorded instruction blocks, including final-turn overrides."""
    end = messages[-1]["content"]
    if end.endswith("Finish now without another request."):
        return "Earlier tool instructions remain in the prompt. The last message says to finish without another request."
    if end.endswith("No spare calls. Answer now or report missing evidence."):
        return "No spare calls. Answer now or report missing evidence."
    if 'Reply only MYRMIA {"list":0}' in end:
        return "List files, read a page, read or write shared notes."
    first = "\n".join(m["content"] for m in messages[:2])
    if 'MYRMIA {"notes":0}' in first and 'MYRMIA {"outline":0}' not in first:
        return "Read or write shared notes" + (
            ", ask for clarification, consent or a change."
            if first.startswith("If a user decision")
            else "."
        )
    require('MYRMIA {"outline":0}' in first and 'MYRMIA {"notes":0}' in first, "Tool instructions")
    question = first.startswith("If a user decision is needed")
    return "List, read, find, outline, read or write shared notes" + (
        ", ask for clarification, consent or a change." if question else "."
    )


def changes(cell, call, span):
    """Describe observed writes for observed single-root runs, rejecting new shapes."""
    role = call["sent"]["role"]
    records = {}
    for event in span:
        raw = cell["events"][event["index"]]["raw"]
        if event["stream"] == "run":
            records.setdefault(raw["type"], []).append(json.loads(raw["detail"]))
        else:
            records.setdefault(raw["kind"], []).append(raw["data"])
    require(call["receipt"] is not None, "Fixed pair requires complete receipts")
    require(records["receive"] == [call["receipt"]], "Unmatched reply interval")
    require(
        records.get("workspace", []) == ([call["tool"]] if call["tool"] else []), "Workspace link"
    )
    if call["tool"]:
        result = call["tool"]["result"]
        require(
            "read" in json.loads(call["tool"]["command"].removeprefix("MYRMIA ")),
            "Only reads observed",
        )
        start = result["start"]
        stop = start + len(result["text"].encode())
        return dict(
            title=f"Read notebook from byte {start:,}",
            record="Workspace reply recorded. No draft saved.",
            action=f"Read {result['path']} · source bytes {start:,}–{stop - 1:,}.",
            tool=result,
        )
    if "ordinary" in cell:
        if role["kind"] == "draft":
            [plan] = records["draft"]
            [assignment] = records["assignment"]
            [discarded] = records["discarded_suggestion"]
            require(plan["fields"]["title"] == assignment["fields"]["title"], "Plan title")
            return dict(
                title="Plan the work",
                record="Saved the proposal and assigned one root task.",
                action="Kept the title. The assigned instructions were empty. Recorded reason for discarding a suggestion · "
                + discarded["reason"]
                + ".",
                proposal=json.loads(call["receipt"]["content"]),
                normalized=plan["fields"],
                assignment=assignment["fields"],
            )
        if "question" in records:
            [question] = records["question"]
            return dict(
                title="Ask for " + question["decision_kind"],
                record="Recorded a pending decision and blocker. No reminder saved.",
                paths=list(cell["outputs"]),
                action="Stopped for a user decision. No review ran and no answer was submitted.",
            )
        if role["kind"] == "solve":
            [version] = records["artifact_version"]
            return dict(
                title="Write the shopping note",
                record="Saved shopping.txt as an unpublished draft.",
                paths=version["files"],
                action="Myrmia sent the draft for verification.",
            )
    if role["kind"] == "draft":
        require(
            records["draft"] == [{"fields": None}] and "task_created" in records, "Plan changed"
        )
        return dict(
            title="Plan the work",
            record="No plan fields extracted. Myrmia created a run and one root task.",
            action="No list operation ran. The reply lacked the MYRMIA prefix. Myrmia assigned the original question.",
        )
    if role["kind"] in ("solve", "repair"):
        [version] = records["artifact_version"]
        require(version["attempt"] == role["attempt"], "Version link")
        return dict(
            title="Revise the answer" if role["kind"] == "repair" else "Draft the answer",
            record="Saved a private draft of response.txt. Nothing published at this step.",
            paths=version["files"],
            action="Myrmia scheduled a check of this version.",
        )
    [check] = records["check"]
    require(check["attempt"] + "-review" == role["attempt"], "Check link")
    paths = [check["check"]]
    verdict = check["verdict"]
    if verdict == "PASS":
        [publication] = records["artifact_published"]
        paths.extend(publication["files"])
        action = "Published response.txt and completed the run."
    elif verdict == "FAIL":
        require(any(s["status"] == "repair" for s in records["task_status"]), "Repair")
        action = "Withheld the draft and requested a revision."
    else:
        [blocked] = records["blocked"]
        paths.extend(p for p in cell["outputs"] if p.startswith("blockers/"))
        action = "Blocked publication. " + blocked["reason"]
    return dict(
        title="Check the revision"
        if "blocked" in records and "ordinary" not in cell
        else "Check the draft",
        record=f"Myrmia recorded {verdict}."
        + (" Saved a blocker." if "blocked" in records else ""),
        paths=paths,
        action=action,
    )


def guide(key, cell):
    trace, calls = cell["trace"], cell["calls"]
    require(
        len(calls) == trace["balance"]["dispatched"] and not trace["balance"]["without_reply"],
        "Incomplete fixed pair",
    )
    if calls:
        [root] = trace["tasks"]
        require(root["parent_id"] is None, "Single root only")
    setup, *spans = intervals(cell["events"])
    steps = []
    paths = list(cell["outputs"])
    for i, (call, span) in enumerate(zip(calls, spans, strict=True)):
        send = call["sent"]
        role = send["role"]
        msgs = send["payload"]["messages"]
        require(role.get("task", root["id"]) == root["id"], "Unexpected task")
        balance = send["balance"]
        require(
            i + 1 + balance.get("held", 0) + balance["uncommitted"] == trace["balance"]["ceiling"],
            "Unreconciled overall dispatch",
        )
        drafts = []
        for number, step in enumerate(steps, 1):
            for path, path_index in step["paths"]:
                if path.startswith("versions/"):
                    header = "## " + Path(path).name + "\n"
                    raw = base64.b64decode(cell["outputs"][path]["data"]).decode()
                    for message in msgs:
                        content = message["content"]
                        if header + raw in content:
                            label = (
                                "Submitted draft" if role["kind"] == "verify" else "Workspace draft"
                            )
                        elif "CURRENT ANSWER:\n" + raw in content:
                            label = "Current answer"
                        elif any(
                            json.loads(line).get("draft") == raw
                            for line in content.splitlines()
                            if line.startswith('{"review":')
                        ):
                            label = "Earlier draft in review history"
                        else:
                            continue
                        drafts.append([path, path_index, label, number])
        effect = changes(cell, call, span)
        effect["paths"] = [[path, paths.index(path)] for path in effect.get("paths", [])]
        continuing = i and role == calls[i - 1]["sent"]["role"]
        if i + 1 < len(calls):
            start = next(
                j
                for j, e in enumerate(span)
                if e["kind"]
                in {"review_contract", "context", "allowance", "answer_checks", "reserve"}
            )
            for event in span[start:]:
                event["preparing"] = True
        steps.append(
            dict(
                role=role,
                node="Before run creation"
                if "task" not in role
                else ("Root task · same attempt" if continuing else "Root task"),
                model=call["receipt"]["model"],
                identity=call["receipt"]["identity"],
                messages=msgs,
                drafts=drafts,
                tools=operations(msgs),
                can_request=balance["uncommitted"] > 0,
                matches=matches(msgs, calls[:i]),
                ranges=call["ranges"],
                listed=call["listed"],
                reply=call["receipt"]["content"],
                events=span,
                service=call["count"]["service_s"],
                balance=send["balance"],
                storage="No shared note written. Input files unchanged.",
                **effect,
            )
        )
    for i, step in enumerate(steps):
        if "tool" in step:
            tool = step["tool"]
            require(
                any(
                    k == tool["id"] and a == tool["start"] and b - a == len(tool["text"].encode())
                    for k, a, b, *_ in steps[i + 1]["ranges"]
                ),
                "Next prompt missing page",
            )
            a = tool["start"]
            b = a + len(tool["text"].encode())
            step["overlap"] = max(
                [0]
                + [
                    min(b, end) - max(a, start)
                    for key_id, start, end, _, msg in step["ranges"]
                    if key_id == tool["id"] and msg == 1
                ]
            )
            steps[i + 1]["incoming"] = f"Incoming page · notebook source bytes {a:,}–{b - 1:,}."
            step["action"] += " This page appears in the next prompt."
    if "ordinary" in cell:
        meta = cell["ordinary"]
        return dict(
            title=meta["title"],
            prompt=cell["entry"]["prompt"],
            files=trace["files"],
            route=(
                "Planner selected. The shortcut was disabled. " + "No child tasks."
                if calls
                else "Stopped at intake. The supplied path menu.txt was missing. No budget was allocated."
            ),
            steps=steps,
            setup=setup,
            outcome=cell["outcome"],
            balance=trace["balance"],
            commands=meta["commands"],
            originals={
                f["path"]: base64.b64decode(cell["inputs"][f["id"]]["data"]).decode()
                for f in trace["files"]
            },
            error=trace["run"]["error"] if calls else trace["events"][-1]["data"]["message"],
        )
    [route] = [e for e in trace["events"] if e["kind"] in ("direct", "discovery")]
    return dict(
        title={"tram": "Four tram rides", "figure": "Reproduce Figure 8"}[key],
        prompt=cell["entry"]["prompt"],
        files=trace["files"],
        route=("Direct assignment" if route["kind"] == "direct" else "Planning first")
        + " · "
        + route["data"]["reason"],
        steps=steps,
        setup=setup,
        outcome=cell["outcome"],
        balance=trace["balance"],
    )
