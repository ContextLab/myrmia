"""Build the introductory reader from pinned, public, already-scored runs."""

import hashlib
import json
from pathlib import Path

from . import assignment_report, handoff_report, line_report, route_report

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "docs/_static/walkthrough.html"
SOURCES = {
    line_report: "1d957779d10b9335ccc76ad721f274d76784ed6e59fe3fe0c34c4bb38e6a8a74",
    route_report: "b9cd96f5cd8678832e100ea72e5ded019cbc926793dca765cf66de159f111241",
    assignment_report: "4b47041260ceb98d0e51687d6665bc7298230e41ec17da979d1311145af7f293",
    handoff_report: "97b7a0b3385431155a1e325270542d44119cd698ddfa25a6a0ebb2558fc6507e",
}
WRITERS = {
    "r1": "Weaving pattern",
    "r2": "Baggage display",
    "r3": "Bookmark costs",
    "r4": "Garden compost",
    "r5": "Hiking study",
    "r6": "Catalog export",
    "r7": "Postcard address",
    "r8": "Photo credit",
    "r9": "Train fares",
    "r10": "Acoustic panels",
    "r11": "Mural schedule",
    "r12": "Recording booth",
    "h1": "Lanterns · time supplied",
    "h2": "Lanterns · missing time",
    "h3": "Gallery · ask first",
    "h4": "Gallery · authorized",
    "h5": "Museum · outcome supplied",
    "h6": "Museum · missing outcome",
    "h7": "Radio · ask first",
    "h8": "Radio · authorized",
}
CASES = {
    "r2A": (line_report, "Baggage display", "Original review instructions"),
    "r2B": (line_report, "Baggage display · second run", "Experimental review with JSON lines"),
    "theater": (assignment_report, "Theater · file tools", "Experimental child assignment check"),
    "e3A": (route_report, "Garden tour · two children", "Ordinary assignment"),
    "r7B": (line_report, "Postcard · shared notes", "Experimental review with JSON lines"),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def one(events, kind):
    [item] = [e for e in events if e["kind"] == kind]
    return item["data"]


def verify_effects(key, data, step, drafts):
    """Require matching evidence for each change in these serial runs."""
    send, reply, events, run = (step[k] for k in ("send", "reply", "events", "run"))
    role = send["role"]
    task = role.get("task")
    attempt = role.get("attempt", "").removesuffix("-review")
    call = send["call"]
    timeline = data.get("timeline", {}).get(key, {}).get(call)
    messages = send["payload"]["messages"]
    prompt = "\n".join(m["content"] or "" for m in messages if m["role"] != "assistant")
    if timeline:
        for ref in timeline["drafts"]:
            name = Path(ref).name
            body = data["records"][key]["drafts"][ref]
            require(drafts[task][name] == body and body in prompt, "missing review text")
    if role["kind"] in ("verify", "repair"):
        step["drafts"] = drafts[task].copy()
        if timeline:
            require({Path(f).name for f in timeline["drafts"]} == drafts[task].keys(), "version")
        for body in drafts[task].values():
            require(body in prompt or json.dumps(body) in prompt, "draft missing from review")
    if role["kind"] == "draft":
        assignment = one(events, "assignment")["fields"]
        n = len(assignment["subtasks"])
        allocations = [e["data"] for e in events if e["kind"] == "allocation"]
        require(allocations and all(a["selected"] == n for a in allocations), "allocation")
        require(sum(e["type"] == "task_created" for e in run) == n + 1, "assignment")
    if reply["tools"]:
        receipts = [e["data"] for e in events if e["kind"] == "tool_result"]
        require(len(receipts) == len(reply["tools"]), "missing receipt")
        for tool, receipt in zip(reply["tools"], receipts):
            args = json.loads(tool["function"]["arguments"])
            w = receipt["write"]
            require(
                receipt["call"] == call
                and tool["id"] == receipt["tool_call_id"]
                and args["path"] == w["path"]
                and digest(args["content"].encode()) == w["sha256"],
                "write mismatch",
            )
            drafts.setdefault(task, {})[w["path"]] = args["content"]
    for e in events:
        d = e["data"]
        if e["kind"] == "workspace":
            require(d["role"] == role and d["command"] == reply["content"], "workspace mismatch")
            if d["result"].get("shared"):
                note = one(events, "note")
                require(
                    note["author"] == role
                    and note["note"]
                    == json.loads(reply["content"].removeprefix("MYRMIA "))["note"],
                    "note",
                )
    for e in run:
        kind = e["type"]
        if kind not in ("artifact_version", "check", "artifact_published"):
            continue
        record = json.loads(e["detail"])
        require(e["task_id"] == task and record["attempt"] == attempt, "task or attempt")
        if kind == "artifact_version":
            require(role["kind"] in ("solve", "repair"), "unexpected writer")
            if key != "theater":
                [ref] = record["files"]
                drafts[task] = {Path(ref).name: reply["content"]}
                if timeline:
                    require(
                        timeline["writes"] == [ref]
                        and data["records"][key]["drafts"][ref] == reply["content"],
                        "staging",
                    )
        else:
            require(role["kind"] == "verify", "unexpected reviewer")
            if timeline:
                field = "checks" if kind == "check" else "published"
                require(timeline[field] == timeline["drafts"] and timeline[field], field)
        if kind != "check":
            require(set(drafts[task]) == {Path(f).name for f in record["files"]}, "file names")
            if kind == "artifact_published":
                row = data["records"][key]
                if task == row["trace"]["run"]["root_task_id"]:
                    require(drafts[task] == row["files"], "delivered text")
                    step["publication"] = "root"
                else:
                    require(key == "e3A" and task.endswith(":part-2"), "unexpected child")
                    step["publication"] = "staff"


def writer_details(key, data, step):
    trace = data["records"][key]["trace"]
    send = step["send"]
    role = send["role"]
    if role["kind"] == "solve":
        event = handoff_report.study.exposure(trace, send)
        require(bool(event) == key.endswith("B"), "writer setting")
        if event:
            require(event["role"] == role, "writer identity")
            step["setting"] = (
                "Original instructions used because the request followed a different route."
                if event["fallback"]
                else "Experimental instructions at the end of the prompt."
            )
        else:
            step["setting"] = "Original writer instructions."
    for e in step["events"]:
        if e["kind"] == "question":
            question = e["data"]
            require(
                question["call"] == send["call"]
                and question["task"] == role["task"]
                and question["id"] == role["attempt"],
                "question attribution",
            )
            step["question"] = question
    for event in step["run"]:
        if event["type"] == "release":
            require(
                event["task_id"] == role["task"]
                and json.loads(event["detail"])["attempt"] == role["attempt"] + "-review",
                "released review",
            )


def example(key, data, *, writer=False):
    if writer:
        module = handoff_report
        label = key + " · " + WRITERS[key[:-1]]
        setting = "A · Original writer" if key.endswith("A") else "B · Experimental writer study"
    else:
        module, label, setting = CASES[key]
    row = data["records"][key]
    trace = row["trace"]
    events = trace["events"]
    indices = [i for i, e in enumerate(events) if e["kind"] == "send"]
    ids = [events[i]["data"]["call"] for i in indices]
    require(len(set(ids)) == len(ids), "ambiguous call")
    require(
        not trace["prior"]
        and len(trace["requests"]) == 1
        and trace["requests"][0]["request"] == trace["request"]
        and trace["request"]["origin"] == "ask"
        and trace["request"]["options"]["plan"] is True
        and trace["segments"] == [{"kind": "initial", "event": None, "calls": ids}],
        "expected a single unattended submission",
    )
    attachments = next(
        (c.get("files", {}) for c in data.get("cases", []) if c["id"] == key[:-1]), {}
    )
    require(
        {f["path"]: f["sha256"] for f in trace["files"]}
        == {p: digest(v.encode()) for p, v in attachments.items()},
        "attachment mismatch",
    )
    steps, drafts = [], {}
    for start, end in zip(indices, indices[1:] + [len(events)]):
        group = events[start:end]
        send = one(group, "send")
        reply = one(group, "receive")
        received = next(e["ts"] for e in group if e["kind"] == "receive")
        until = events[end]["ts"] if end < len(events) else float("inf")
        service = one(group, "service")
        require(
            send["call"] == reply["call"] == service["call"]
            and send["role"] == reply["role"]
            and group[0]["ts"] < received < until,
            "invalid call sequence",
        )
        require(
            reply["model"] == send["payload"]["model"] == "qwen4:35b-a3b-dflash2-nvfp4",
            "unexpected model",
        )
        for name, body in attachments.items():
            require(
                any(
                    m["role"] != "assistant"
                    and name in (m["content"] or "")
                    and json.dumps(body, ensure_ascii=False) in m["content"]
                    for m in send["payload"]["messages"]
                ),
                "source absent",
            )
        run = [e for e in trace["run_events"] if received <= e["ts"] < until]
        step = {
            "send": send,
            "reply": reply,
            "service": service["elapsed_s"],
            "events": group,
            "run": run,
        }
        prior = [tool for m in send["payload"]["messages"] for tool in m.get("tool_calls", [])]
        if steps and (prior or steps[-1]["reply"]["tools"]):
            require(prior == steps[-1]["reply"]["tools"], "prior writes")
            step["prior_writes"] = [json.loads(t["function"]["arguments"]) for t in prior]
        verify_effects(key, data, step, drafts)
        if writer:
            writer_details(key, data, step)
        steps.append(step)
    terminal = next(
        json.loads(e["detail"]) for e in reversed(trace["run_events"]) if e["type"] == "run_status"
    )
    require(terminal["status"] == row["first"]["status"], "terminal status mismatch")
    require(
        bool(terminal.get("error")) == (terminal["status"] == "failed"), "terminal error mismatch"
    )
    questions = [s["question"] for s in steps if "question" in s]
    require(questions == trace["pending"], "pending question mismatch")
    require(
        sum(s.get("publication") == "root" for s in steps) == int(bool(row["files"])),
        "missing root publication or download",
    )
    return {
        "case": key,
        "questions": questions,
        "assessment": data["scores"][key],
        "label": label,
        "setting": setting,
        "source": module.PAGE.parent.name,
        "prompt": trace["request"]["goal"],
        "attachments": attachments,
        "intake": events[: indices[0]],
        "steps": steps,
        "files": row["files"],
        "status": terminal["status"],
        "error": terminal.get("error"),
    }


def build():
    studies = {}
    for module, expected in SOURCES.items():
        require(digest(module.PAGE.read_bytes()) == expected, "review changed archive before reuse")
        studies[module] = module.record()
    guide = {k: example(k, studies[m]) for k, (m, _, _) in CASES.items()}
    data = studies[handoff_report]
    require(set(data["records"]) == {k + a for k in WRITERS for a in "AB"}, "writer coverage")
    for key in WRITERS:
        for arm in "AB":
            guide["writer-" + key + arm] = example(key + arm, data, writer=True)
    return guide


def present(page):
    """Add the turn inspector only to readers that opt in."""
    before, after = page.rsplit("</body>", 1)
    return before + (HERE / "turns.html").read_text() + "</body>" + after


def focus_on_open(page):
    """Select the first section on a plain file open, preserving all explicit links."""
    before, selector, after = page.rpartition('    const part = location.hash.split("/")[2];')
    require(selector and "function presentStep()" in after, "Section selector changed")
    return (
        before + '    const part = location.hash ? location.hash.split("/")[2] : "start";' + after
    )


def render():
    raw = json.dumps(build(), ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    page = (
        (HERE / "guided.html").read_text().replace("@@TURNS@@", (HERE / "turns.html").read_text())
    )
    return focus_on_open(page.replace("@@RECORDS@@", raw))


if __name__ == "__main__":
    PAGE.write_text(render())
