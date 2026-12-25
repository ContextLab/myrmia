"""Check original bytes, coverage, delivery and every saved turn. No model or key needed."""

from dataclasses import asdict
import json
from pathlib import Path
import sys

from examples.content.audit import require
from examples.content.record import MODEL, read_events
from examples.content.relationships import (
    cases,
    development,
    holdout,
    continuation,
    history,
    manual,
    middle,
    combined,
    small,
    SMALL,
)
from examples.content.source_review import locate, prompt_for, SCHEMA, WHOLE_TASK
from myrmia import ContentTree
from myrmia.documents import sections
from myrmia.content_access import Range
from myrmia.content_navigator import (
    INSTRUCTIONS,
    SCAN,
    VERDICT,
    _checked_directions,
    _strict_json,
    _matches,
    request_frame,
    reading_frame,
    comparison_header,
    priority_header,
    priority_schema,
    CONNECT,
    instruction_frame,
    framing,
    check_request,
)
from myrmia.content_review import assignments, review_message
from myrmia.content_work import Job, INLINE, ALONE


def check_call(event, direct, window=SMALL):
    reply = event["reply"]
    body = reply["request"]
    require(body["messages"] == [dict(role="user", content=event["prompt"])], "Changed message")
    require(body["model"] == event["model"] == reply["model"] == MODEL, "Different model")
    require(not body["think"] and not body["truncate"] and not body["stream"], "Wrong settings")
    size = event["window"]
    require(direct or size == window, "Wrong window")
    require(
        body["options"] == dict(num_ctx=size, num_predict=event["limit"], temperature=0, seed=7),
        "Changed options",
    )
    require(
        isinstance(reply.get("text"), str)
        and reply.get("finish") in ("stop", "length")
        and all(
            type(reply.get(k)) is int and reply[k] >= 0 for k in ("input_tokens", "output_tokens")
        )
        and reply["input_tokens"] + event["limit"] <= size
        and reply["output_tokens"] <= event["limit"],
        "Exceeded allowance",
    )


def check_helpers(events, allowance):
    """Verify each helper attempt chain and where its discarded drafts went."""
    failures = {
        "extract": "split_request",
        "gather": "skip_suggestions",
        "checklist": "skip_notes",
        "author": None,
    }
    limits = {"checklist": 900, "author": 64}
    origins = {"extract": "open", "author": "proposed"}
    previous = {}
    pending = None
    suggested = []
    for e in events:
        action = e["action"]
        if action != "anchor":
            require(not suggested, "Missing reader clue")
        if pending:
            require(action == pending and e["key"] == previous["key"], "Missing recovery step")
        if action in failures:
            reply = e["reply"]
            if action == "gather":
                require(reply["request"].get("format") == SCAN, "Wrong reading schema")
            if action == "checklist":
                require("format" not in reply["request"], "Unexpected checklist schema")
            if pending:
                require(
                    all(previous[k] == e[k] for k in ("path", "prompt", "window"))
                    and previous["reply"]["request"].get("format") == reply["request"].get("format")
                    and e["limit"] == previous["limit"] * 2,
                    "Changed helper retry",
                )
            else:
                require(
                    previous.get("action") == origins.get(action, "ranges")
                    and previous["key"] == e["key"]
                    and e["limit"] == limits.get(action, allowance)
                    and (action != "author" or e["path"] == "request")
                    and (action != "gather" or previous["path"] == e["path"])
                    and (
                        action != "checklist"
                        or (previous["path"], e["path"]) == ("answer", "prepare")
                    ),
                    "Wrong helper origin",
                )
            incomplete = reply["finish"] == "length" or not reply["text"].strip()
            require(bool(e.get("error")) == incomplete, "Wrong helper outcome")
            pending = None
            if incomplete:
                retry = reply["finish"] == "length" and e["limit"] * 2 <= min(
                    2400, e["window"] - reply["input_tokens"]
                )
                pending = action if retry else failures[action]
                require(pending is not None, "Unfinished authorship check")
            elif action == "gather":
                fields = ("quote", "relation", "strength")
                try:
                    rows = json.loads(reply["text"])
                except ValueError:
                    rows = []
                if isinstance(rows, list):
                    suggested = [
                        tuple(row[k] for k in fields)
                        for row in rows[:12]
                        if isinstance(row, dict)
                        and all(isinstance(row.get(k), str) for k in fields)
                    ]
        elif action in failures.values():
            if action == "skip_notes" and "reason" not in e:
                require(
                    not pending
                    and previous.get("action") in ("ranges", "checklist")
                    and (previous.get("path") in ("answer", "prepare"))
                    and previous["key"] == e["key"],
                    "Unexpected checklist omission",
                )
            else:
                require(
                    pending == action
                    and (action != "skip_notes" or e.get("reason") == "incomplete")
                    and (action != "skip_suggestions" or e["path"] == previous["path"]),
                    "Unexpected recovery decision",
                )
            pending = None
        elif action == "anchor":
            require(
                previous.get("action") in ("gather", "anchor")
                and not previous.get("error")
                and suggested
                and suggested.pop(0) == (e["quote"], e["relation"], e["strength"])
                and (previous["path"], previous["key"]) == (e["path"], e["key"]),
                "No completed reader for clue",
            )
        previous = e
    require(not pending and not suggested, "Unfinished helper retry")


def material(tree, event):
    result = []
    for values in event["ranges"]:
        r = Range(**values)
        src = tree.source(event["key"], r.ordinal - 1)
        require((src.key, src.kind, src.name[:96]) == (r.key, r.kind, r.name), "Wrong occurrence")
        require(0 <= r.start < r.end <= src.size, "Invalid interval")
        result.append((r, tree.read(r.key, r.start, r.end).decode()))
    return result


def render(group):
    return "".join(r.label() + s for r, s in group)


def check_whole(events, selected, prompt, output, draft):
    """Check both successful and failed whole-answer verification."""
    saved = [e for e in events if e["action"] == "citations"]
    kept = [e for e in events if e["action"] == "keep_draft"]
    checks = [e for e in events if e["action"] == "review_all"]
    missing = [e for e in events if e["action"] == "unverified"]
    require(len(saved) + len(kept) == 1, "Missing source decision")
    for e in checks:
        require(e["prompt"] == prompt + WHOLE_TASK, "Changed verification input")
        if "reply" in e:
            require(e["reply"]["request"]["format"] == SCHEMA, "Changed verification schema")
    if not checks or checks[-1].get("error") or checks[-1]["reply"]["finish"] != "stop":
        require(kept and not missing and output == draft, "Lost draft")
        return
    group = [(r, t) for r, t in selected if r.kind in ("file", "prompt", "tool")]
    try:
        text, locations = locate(checks[-1]["reply"]["text"], group)
    except ValueError:
        require(kept and len(missing) == 1 and output == draft, "Unverified answer published")
    else:
        require(
            saved
            and not missing
            and locations == saved[0]["locations"]
            and text == saved[0]["text"] == output,
            "Changed verification result",
        )


def check_recovery(tree, events, prior, allowance):
    """A large file does not imply a large user message. Verify any actual recovery."""
    actions = {
        "request",
        "open",
        "extract",
        "proposed",
        "author",
        "skip_author",
        "task",
        "split_request",
    }
    rows = [e for e in events if e["action"] in actions]
    if not rows:
        return
    src = tree.source(tree.root, prior)
    require(
        rows[0]["action"] == "request"
        and rows[0].get("root") == tree.snapshot(prior + 1)
        and rows[-1]["action"] == "task"
        and all(e.get("key") == src.key for e in rows),
        "Missing or misplaced prompt recovery",
    )
    end = 0
    pending = None
    children = []
    child = False
    proposals = []
    limit = allowance
    for e in rows[1:-1]:
        action = e["action"]
        if action == "open":
            require(
                not proposals
                and pending is None
                and 0 <= e["start"] <= end
                and e["start"] < e["end"] <= src.size,
                "Gap or invalid prompt section",
            )
            start, pending = e["start"], e["end"]
            child = bool(children)
            if child:
                require(children.pop(0) == (start, pending), "Wrong reread interval")
            limit = allowance
        elif action == "split_request":
            require(
                pending is not None
                and not child
                and (e["start"], e["end"]) == (start, pending)
                and pending - start >= 128,
                "Wrong failed interval",
            )
            text = tree.read(src.key, start, pending).decode()
            children = [
                (start + a, start + b)
                for a, b, _ in sections(text, (pending - start) // 2, overlap=650)
            ]
            pending = None
        elif action == "extract":
            require(
                pending is not None and e["path"] == "request" and e["limit"] == limit <= 2400,
                "Unexpected extraction",
            )
            if e.get("error"):
                limit *= 2
            else:
                require(e["reply"]["finish"] == "stop", "Unfinished extraction")
                if child:
                    text = tree.read(src.key, start, pending).decode()
                    for item in _checked_directions(e["reply"]["text"], text):
                        if item["category"] == "request":
                            raw = item["quote"].strip().encode()
                            lo = start + text.encode().index(raw)
                            proposals.append((lo, lo + len(raw)))
                end = max(end, pending)
                pending = None
        else:
            if child:
                require(action != "skip_author", "Skipped author after reread")
                if action == "proposed":
                    require(
                        proposals and proposals.pop(0) == (e["start"], e["end"]),
                        "Changed reread proposal",
                    )
                if action == "author" and not e.get("error"):
                    require(
                        _strict_json(e["reply"]["text"])
                        in ({"author": "source"}, {"author": "unclear"}, {"author": "sender"}),
                        "Invalid author after reread",
                    )
            require(
                pending is None and action in {"proposed", "author", "skip_author"},
                "Unexpected prompt recovery step",
            )
    require(
        pending is None and not proposals and not children and end == src.size,
        "Incomplete prompt coverage",
    )


def check_turn(tree, events, request, prior, mode, window=SMALL):
    allowance = window // 8 if window < 6144 else 1200
    whole = mode == "backed"
    if whole or mode == "retained":
        mode = "relate"
    verifying = mode == "verify"
    groups = {}
    parts = mode in ("parts", "verify")
    if parts:
        mode = "relate"
    items = {}
    direct = mode == "single"
    if mode == "relate":
        check_helpers(events, allowance)
        check_recovery(tree, events, prior, allowance)
    linked = any(e["action"] == "linked_rows" for e in events)
    skipped = any(e["action"] == "skip_notes" for e in events)
    checks = [e for e in events if e["action"] == "checklist"]
    count = prior
    goal = request
    covered = {}
    anchors = set()
    clues = {}
    section = None
    group = None
    selected = None
    calls = []
    measure = None
    output = None
    proposal = None
    comparison = None
    confirmed = []
    section_start = 0
    proposed = set()
    for i, e in enumerate(events):
        action = e["action"]
        if "reply" in e:
            check_call(e, direct, window)
            calls.append(e)
        if mode == "relate" and action in ("open", "extract", "gather", "connect", "prioritize"):
            job = Job(goal)
            assignment = "\n".join((job.goal, job.assignment, job.deliverable, job.check))
            if action == "open":
                require(e["key"] == tree.source(tree.root, prior).key, "Wrong message opened")
                section = tree.read(e["key"], e["start"], e["end"]).decode()
                section_start = e["start"]
                proposed.clear()
            elif action == "extract":
                prefix, suffix = request_frame()
                if e["reply"]["request"].get("format") == INSTRUCTIONS:
                    src = tree.source(tree.root, prior)
                    prefix, suffix = instruction_frame(*framing(tree, src))
                    if not e.get("error"):
                        try:
                            suggestions = json.loads(e["reply"]["text"])
                        except ValueError:
                            suggestions = []
                        for row in suggestions if isinstance(suggestions, list) else []:
                            if isinstance(row, dict) and row.get("category") == "request":
                                q = row.get("quote")
                                if isinstance(q, str):
                                    proposed.add(q.strip())
                require(
                    section is not None and e["prompt"] == prefix + section + suffix,
                    "Changed extract prompt",
                )
            elif action == "gather":
                prefix, suffix = reading_frame(assignment)
                require(
                    group and e["prompt"] == prefix + render(group) + suffix,
                    "Changed reading prompt",
                )
            else:
                compact = action == "prioritize"
                header = (priority_header if compact else comparison_header)(assignment)
                require(e["prompt"].startswith(header), "Changed comparison request")
                remaining = e["prompt"][len(header) :]
                batch = (e["path"], e["key"], remaining)
                if compact:
                    require(batch == comparison, "Changed ranking fallback")
                else:
                    comparison = batch
                offered = []
                refs = list(clues)
                require(remaining, "Empty comparison")
                while remaining:
                    label, sep, body = remaining.partition("\n")
                    require(
                        sep and label.startswith("Clue ") and label[5:].strip().isdigit(),
                        "Unexpected comparison text",
                    )
                    j = int(label[5:])
                    require(0 < j <= len(refs), "Missing clue")
                    offered.append(j)
                    r = refs[j - 1]
                    words = tree.read(r.key, r.start, r.end).decode()
                    line = f"Clue {j} {r.label()}{clues[r]} | {words}\n"
                    require(remaining.startswith(line), "Changed comparison clue")
                    remaining = remaining[len(line) :]
                require(
                    e["reply"]["request"].get("format")
                    == (priority_schema(offered) if compact else CONNECT),
                    "Changed ranking fallback" if compact else "Changed comparison schema",
                )
        if action in ("proposed", "skip_author"):
            src = tree.source(tree.root, prior)
            quote = tree.read(src.key, e["start"], e["end"]).decode()
            at = section.find(quote) if section else -1
            require(
                e["key"] == src.key
                and quote in proposed
                and quote
                and at >= 0
                and section.find(quote, at + 1) < 0
                and e["start"] == section_start + len(section[:at].encode()),
                "Unmatched proposed instruction",
            )
            if action == "proposed":
                proposal = check_request(tree, src, e["start"], e["end"])
                interval = [e["start"], e["end"]]
                require(events[i + 1]["action"] == "author", "Missing authorship check")
        if action == "author":
            require(
                e["prompt"] == proposal and e["reply"]["request"].get("format") == VERDICT,
                "Changed authorship check",
            )
            if not e.get("error"):
                try:
                    if json.loads(e["reply"]["text"]) == {"author": "sender"}:
                        confirmed.append(interval)
                except ValueError:
                    pass
                proposal = None
        if action == "task":
            goal = e["text"]
            if mode in ("relate", "revised"):
                refs = [Range(**v) for v in e["slices"]]
                require(e.get("confirmed", []) == confirmed, "Changed sender verdicts")
                require(
                    sum(not any(r.start <= a < b <= r.end for r in refs) for a, b in confirmed)
                    <= e["omitted"],
                    "Missing confirmed directions",
                )
                src = tree.source(tree.root, prior)
                require(
                    refs
                    and all(
                        r.key == src.key
                        and r.ordinal == prior + 1
                        and r.kind == src.kind
                        and r.name == src.name[:96]
                        and 0 <= r.start < r.end <= src.size
                        for r in refs
                    ),
                    "Wrong request slice",
                )
                original = "\n[…]\n".join(request.encode()[r.start : r.end].decode() for r in refs)
                require(
                    goal
                    == "Original excerpts from the current message. Directions may be incomplete. Distinguish quoted material from the user's instructions.\n"
                    + original,
                    "Rewritten instructions",
                )
            count = prior + 1
        if action == "ranges":
            require(e["key"] == tree.snapshot(count), "Wrong snapshot selected")
            values = material(tree, e)
            if e["path"].startswith("part "):
                require(parts and e["path"] not in items, "Unexpected item selection")
                items[e["path"]] = render(values)
                groups[e["path"]] = values
                for origin in e["origins"]:
                    ref = Range(**origin["ref"])
                    require(
                        any(
                            r.ordinal == ref.ordinal
                            and r.key == ref.key
                            and r.start <= ref.start < ref.end <= r.end
                            for r, _ in values
                        ),
                        "Lost review evidence",
                    )
                continue
            if e["path"] == "answer":
                require(selected is None, "Multiple final selections")
                reminded = e.get("reminded", False)
                selected = values
                require(
                    e["retained"] == sum(r.end - r.start for r, _ in values), "Wrong retained total"
                )
                for link in e.get("links", []):
                    r = Range(**link["ref"])
                    require(
                        any(
                            a.ordinal == r.ordinal
                            and a.key == r.key
                            and a.start <= r.start < r.end <= a.end
                            for a, _ in values
                        ),
                        "Lost excerpt",
                    )
                    if link["parent"] is not None and not linked:
                        require(Range(**link["parent"]) in anchors, "Unobserved search origin")
            else:
                group = values
                require(
                    events[i + 1]["action"] == "gather"
                    and render(group) in events[i + 1]["prompt"],
                    "Missing reader input",
                )
                for r, _ in group:
                    require(r.start <= covered.get(r.ordinal, 0), "Gap in reading")
                    covered[r.ordinal] = max(r.end, covered.get(r.ordinal, 0))
        if action == "anchor":
            matches = list(_matches(group, e["quote"]))
            if e.get("unique"):
                matches = list(dict.fromkeys(matches))
            if len(matches) > 4:
                matches = []
            require([asdict(r) for r in matches] == e["matches"], "Bad clue coordinates")
            anchors.update(matches)
            if mode == "relate":
                for r in matches:
                    if r not in clues or e["strength"] == "direct":
                        clues[r] = (e["strength"], e["relation"][:360])
        if action == "measure":
            measure = e
        if action == "result":
            require(output is None, "Multiple returned answers")
            output = e["text"]
    answers = [e for e in events if e["action"] == "work"]
    require(answers and all("reply" in e for e in answers), "Missing answer reply")
    final = answers[-1]
    require(final["reply"]["finish"] == "stop", "Incomplete answer")
    draft = final["reply"]["text"].strip()
    joins = [e for e in events if e["action"] == "join_items"]
    if whole and selected is not None:
        require(not joins, "Whole task was split")
    elif parts and joins:
        parts_to_check = assignments(goal, draft)
        require(
            len(joins) == 1 and 0 < len(parts_to_check) == len(items) == joins[0]["items"],
            "Missing item",
        )
        responses = []
        for j, part in enumerate(parts_to_check, 1):
            path = f"part {j}"
            reviews = [e for e in calls if e["path"] == path and e["action"] == "review_item"]
            message = (prompt_for if verifying else review_message)(j, part, items[path])
            require(reviews and all(e["prompt"] == message for e in reviews), "Changed item prompt")
            require(reviews[-1]["reply"]["finish"] == "stop", "Incomplete review")
            text = reviews[-1]["reply"]["text"].strip()
            if verifying:
                require(reviews[-1]["reply"]["request"]["format"] == SCHEMA, "Changed schema")
                text, locations = locate(
                    text,
                    [(r, body) for r, body in groups[path] if r.kind in ("file", "prompt", "tool")],
                )
                saved = [r for r in events if r["action"] == "citations" and r["path"] == path]
                require(
                    len(saved) == 1
                    and saved[0]["text"] == text
                    and locations == saved[0]["locations"],
                    "Bad citations",
                )
            responses.append(f"{j}. " + text)
        require(output == "\n\n".join(responses), "Recombined answer altered")
    else:
        require(output == draft, "Reply changed")
        if parts and selected is not None:
            require(any(e["action"] == "keep_draft" for e in events), "No review decision")
    if not direct:
        require(
            measure
            and measure["tokens"] <= final["reply"]["input_tokens"] <= measure["tokens"] + 256
            and measure["tokens"] + 256 + 2 * allowance <= window,
            "Bad final estimate",
        )
    no_text = [e for e in events if e["action"] == "no_text"]
    if no_text:
        prior_sources = [tree.source(tree.root, i) for i in range(prior)]
        binary = sum(s.kind == "binary" for s in prior_sources)
        empty = sum(s.kind != "binary" and not s.size for s in prior_sources)
        require(
            len(no_text) == 1
            and count == prior == binary + empty
            and prior
            and selected is None
            and no_text[0]["key"] == tree.snapshot(prior)
            and (no_text[0]["empty"], no_text[0]["binary"]) == (empty, binary),
            "Incorrect unavailable sources",
        )
        prompt = Job(request).prompt(
            f"The request alone. Empty text entries ({empty}). "
            f"Unavailable binary inputs ({binary}). Names are omitted."
        )
    elif selected is None:
        prompt = Job(goal).prompt(INLINE if count else ALONE)
        for i in range(count):
            src = tree.source(tree.root, i)
            prompt += f"\n\n[{i + 1}] {src.kind} {json.dumps(src.name, ensure_ascii=False)}\n"
            prompt += (
                "(binary, contents unavailable)"
                if src.kind == "binary"
                else tree.read(src.key).decode()
            )
    else:
        require(not direct, "Unexpected direct selection")
        prompt = Job(goal).prompt(
            "The request and ordered excerpts from original inputs. Some text was omitted. "
            "Bracketed labels identify each entry and its original byte offsets."
        ) + render(selected)
        if mode in ("relate", "revised") and reminded:
            prompt += (
                "\n\nEnd of excerpts. Complete the request below. Check each link against the "
                "original wording. For changes, compare the conditions before and after. "
                "Distinguish what is stated from inference. Avoid unsupported extras. "
                "Give only what the user asked for, concisely.\n" + goal
            )
        if whole:
            check_whole(events, selected, prompt, output, draft)
        if mode == "relate":
            require(checks or skipped, "No checklist decision")
            for check in checks:
                require(
                    check["prompt"]
                    == prompt
                    + (
                        "\n\nPreparation only. Supply a compact factual checklist for the writer, "
                        "one line for each requirement. Record who did what, to whom, where and when. "
                        "Compare the actual conditions before and after each change. Separate sources, "
                        "sequence and exceptions. Check details against the original wording, especially "
                        "differences that would change the answer. Honor later corrections. Limit to "
                        "350 words. Do not draft the response."
                    ),
                    "Wrong checklist inputs",
                )
            if not skipped:
                prompt += (
                    "\n\nReading checklist from another reader, which may contain errors. "
                    "Use only details the originals support.\n"
                    + checks[-1]["reply"]["text"].strip()
                    + "\n\nNow give the user exactly the requested work. Verify every specific "
                    "statement against the sources. Follow the user's latest instructions and "
                    "format. Give the shortest complete response. Only include requested details. "
                    "Do not add citations, interpretations, or background unless asked. When asked for "
                    "support use exact short words from each relevant original. Omit the checklist."
                )
        if linked:
            require(
                any(
                    edge["parent"] and edge["parent"]["ordinal"] != edge["ref"]["ordinal"]
                    for e in events
                    for edge in e.get("links", [])
                ),
                "No cross-source link",
            )
        elif mode in ("relate", "initial", "revised"):
            expected = {
                i + 1: tree.source(tree.root, i).size
                for i in range(count)
                if tree.source(tree.root, i).size and tree.source(tree.root, i).kind != "binary"
            }
            require(covered == expected, "Incomplete coverage")
    require(all(c["prompt"] == prompt for c in answers), "Changed final prompt")
    require(
        not final.get("error")
        and all(c["limit"] == allowance * 2**i <= 2400 for i, c in enumerate(answers))
        and all(c["reply"]["finish"] == "length" and c.get("error") for c in answers[:-1]),
        "Unexpected answer retry",
    )
    if direct:
        require(len(calls) == len(answers), "Unexpected full-context call")
    return dict(
        calls=len(calls),
        linked=linked,
        skipped=skipped,
        skipped_suggestions=sum(e["action"] == "skip_suggestions" for e in events),
        split_requests=sum(e["action"] == "split_request" for e in events),
        read_bytes=sum(covered.values()),
        matched=len(anchors),
        max_input=max(e["reply"]["input_tokens"] for e in calls),
        final_input=final["reply"]["input_tokens"],
        tokens=sum(e["reply"]["input_tokens"] + e["reply"]["output_tokens"] for e in calls),
    )


def audit(folder, name, case):
    events = read_events(folder / (name + ".jsonl"))
    mode = name.split("-")[0]
    mode = {"earlier": "relate", "baseline": "single"}.get(mode, mode)
    inputs = [tuple(s) for s in case["sources"]]
    tasks = [case["request"], *case.get("more", [])]
    if extra := continuation(case):
        tasks.append(extra)
    cuts = [0] + [i for i, e in enumerate(events) if e["action"] == "resume"] + [len(events)]
    info = []
    with ContentTree(folder / (name + ".db")) as tree:
        for turn, (start, end) in enumerate(zip(cuts, cuts[1:])):
            block = events[start:end]
            if turn:
                require(block[0]["root"] == tree.snapshot(len(inputs)), "Restart lost history")
            if block[-1]["action"] == "failure":
                return dict(finished=False, error=block[-1]["text"], turns=info)
            require(
                block[-1]["action"] == "append" and block[-1]["kind"] == "response",
                "No saved response",
            )
            if case.get("more"):
                if mode == "single":
                    require(
                        all(
                            e["window"] == 131072 and e["action"] == "work"
                            for e in block
                            if "reply" in e
                        ),
                        "Invalid full comparison",
                    )
                elif turn == len(tasks) - 1:
                    require(
                        any(e["action"] == "ranges" and e["path"] == "answer" for e in block),
                        "Final history fits",
                    )
            if case.get("window"):
                expected = case["window"]
                if mode == "single":
                    expected = 131072 if case.get("more") else SMALL
                require(
                    all(e["window"] == expected for e in block if "reply" in e),
                    "Unexpected requested context",
                )
                if case.get("stream"):
                    streamed = [e["kind"] for e in block if e.get("streamed")]
                    require(
                        streamed == (["prompt"] if mode == "relate" and not turn else []),
                        "Wrong streaming turn",
                    )
            info.append(
                check_turn(tree, block, tasks[turn], len(inputs), mode, case.get("window", SMALL))
            )
            inputs.append(("prompt", "User", tasks[turn]))
            inputs.append(
                ("response", MODEL, next(e["text"] for e in block if e["action"] == "result"))
            )
        require(len(info) == len(tasks), "Missing follow-up")
        saved = [e for e in events if e["action"] == "append"]
        require(len(saved) == len(inputs) == tree.node(tree.root).count, "Wrong history length")
        for i, (kind, label, text) in enumerate(inputs):
            src = tree.source(tree.root, i)
            require(
                (src.kind, src.name, tree.read(src.key))
                == (kind, label, text.encode() if isinstance(text, str) else text),
                "Wrong saved input",
            )
            require(
                saved[i]["root"] == tree.snapshot(i + 1) and saved[i]["key"] == src.key,
                "Snapshot changed",
            )
    return dict(finished=True, turns=info)


def diagnostic(folder, name):
    events = read_events(folder / (name + ".jsonl"))
    require(events[0]["action"] == "diagnostic", "Expected saved selection")
    with ContentTree(folder / (name + ".db")) as tree:
        require(tree.root == events[0]["key"], "Wrong diagnostic snapshot")
    calls = [e for e in events if "reply" in e]
    for e in calls:
        check_call(e, False)
    require(events[-1]["text"] == calls[-1]["reply"]["text"].strip(), "Changed answer")
    return dict(
        finished=True,
        turns=[
            dict(
                calls=len(calls),
                tokens=sum(e["reply"]["input_tokens"] + e["reply"]["output_tokens"] for e in calls),
                max_input=max(e["reply"]["input_tokens"] for e in calls),
            )
        ],
    ), calls


def evaluate(folder):
    mixed = {}
    for task in ("combined", "combined2", "middle"):
        if not any(folder.glob(f"*-{task}.jsonl")):
            continue
        case = middle() if task == "middle" else combined(task)
        for mode in ("single", "relate", "earlier", "baseline"):
            name = f"{mode}-{task}"
            if mode in ("single", "relate") or (folder / (name + ".jsonl")).exists():
                mixed[name] = audit(folder, name, case)
    if mixed:
        return mixed
    compact = {}
    if any(folder.glob("*-small.jsonl")):
        compact = {m + "-small": audit(folder, m + "-small", small()) for m in ("single", "relate")}
    if any(folder.glob("*-history.jsonl")):
        modes = ["backed", "relate", "single"]
        if (folder / "retained-history.jsonl").exists():
            if not any((folder / (m + "-history.jsonl")).exists() for m in modes):
                modes = []
            modes.append("retained")
        return compact | {
            mode + "-history": audit(folder, mode + "-history", history()) for mode in modes
        }
    if compact:
        return compact
    if any(folder.glob("verify-*.jsonl")):
        return {
            mode + "-" + c["id"]: audit(folder, mode + "-" + c["id"], c)
            for c in manual()
            for mode in ("verify", "relate", "single")
        }
    if any(folder.glob("parts-*.jsonl")):
        from examples.content.relationships import later

        by_id = {c["id"]: c for c in [*development(), *later()]}
        runs = {"parts-questions", "parts-fresh"}
        runs.update(mode + "-" + c["id"] for c in later() for mode in ("parts", "single", "window"))
        runs.update(p.stem for p in folder.glob("*.jsonl"))
        return {name: audit(folder, name, by_id[name.split("-", 1)[1]]) for name in sorted(runs)}
    names = {c["id"]: c for c in cases()}
    needed = {"relate-" + n for n in names}
    if (
        any(folder.glob("initial-*.jsonl"))
        or any(folder.glob("revised-*.jsonl"))
        or any(folder.glob("plain-*.jsonl"))
    ):
        needed.update(
            mode + "-" + id
            for id in [c["id"] for c in development()] + ["follow"]
            for mode in ("plain", "check")
        )
        needed.update(
            mode + "-" + c["id"]
            for c in development()
            for mode in ("single", "window", "initial", "revised")
        )
        needed.update(mode + "-" + c["id"] for c in holdout() for mode in ("single", "window"))
    needed.update(p.stem for p in folder.glob("*.jsonl"))
    report = {}
    for name in sorted(needed):
        mode, case = name.split("-", 1)
        if mode == "plain":
            report[name], plain = diagnostic(folder, name)
            paired = "check-" + case
            report[paired], checked = diagnostic(folder, paired)
            require(
                plain[-1]["action"] == "work"
                and checked[0]["action"] == "checklist"
                and checked[-1]["action"] == "work",
                "Unpaired calls",
            )
            require(
                all(c["prompt"].startswith(plain[-1]["prompt"]) for c in checked),
                "Changed original selection",
            )
            original = plain[-1]["prompt"]
            for call in checked[:-1]:
                require(
                    call["prompt"]
                    == original
                    + (
                        "\n\nPreparation only. Supply a compact factual checklist for the writer, "
                        "one line for each requirement. Record who did what, to whom, where and when. "
                        "Compare the actual conditions before and after each change. Separate sources, "
                        "sequence and exceptions. Check details against the original wording, especially "
                        "differences that would change the answer. Honor later corrections. Limit to "
                        "350 words. Do not draft the response."
                    ),
                    "Unexpected diagnostic checklist",
                )
            require(
                checked[-1]["prompt"]
                == original
                + (
                    "\n\nReading checklist from another reader, which may contain errors. "
                    "Use only details the originals support.\n"
                    + checked[-2]["reply"]["text"].strip()
                    + "\n\nNow give the user exactly the requested work. Verify every specific "
                    "statement against the sources. Follow the user's latest instructions and "
                    "format, and keep the response brief. Omit the checklist."
                ),
                "Unexpected diagnostic answer prompt",
            )
        elif mode != "check":
            report[name] = audit(folder, name, names[case])
    require(set(report) == needed, "Diagnostic missing")
    return report


if __name__ == "__main__":
    report = evaluate(Path(sys.argv[1]))
    print(json.dumps(report, indent=2))
    if not all(row["finished"] for row in report.values()):
        raise SystemExit("Unfinished recordings")
