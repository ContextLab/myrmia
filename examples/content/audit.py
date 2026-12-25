"""Recheck the mechanics of recorded trials without using a model or an answer key."""

import json
from collections import Counter

from examples.content.serve import read_run
from examples.content.trials import SMALL, requests
from examples.content.window import fresh
from examples.content.links import cases
from myrmia import ContentTree
from myrmia.content_access import Range
from myrmia.content_manager import jobs


def require(ok, message):
    if not ok:
        raise ValueError(message)


def audit(folder, name, case):
    events = read_run(folder, name)
    calls = [e for e in events if "reply" in e]
    complete = [e for e in calls if not e.get("error")]
    direct = name.startswith("single-")
    bounded = name.startswith(("window-", "linked-", "focused-"))
    original = [tuple(s) for s in case["sources"]] + [("prompt", "User", case["request"])]
    with ContentTree(folder / (name + ".db")) as tree:
        sources = list(tree.sources(tree.root))
        for i, (kind, label, text) in enumerate(original):
            src = sources[i]
            require((src.kind, src.name) == (kind, label), "Wrong source or order")
            require(tree.read(src.key) == text.encode(), "Unexpected source bytes")
        for i, event in enumerate([e for e in events if e["action"] == "append"]):
            require(
                event["root"] == tree.snapshot(i + 1) and sources[i].key == event["key"],
                "Snapshot changed",
            )
        for call in calls:
            reply = call["reply"]
            body = reply["request"]
            require(body["messages"] == [dict(role="user", content=call["prompt"])], "Wrong input")
            require(
                body["model"] == reply["model"] and not body["think"] and not body["truncate"],
                "Model settings",
            )
            require(
                body["options"]
                == dict(num_ctx=call["window"], num_predict=call["limit"], temperature=0, seed=7),
                "Generation settings",
            )
            require(reply["input_tokens"] + call["limit"] <= call["window"], "Input exceeds window")
            require(reply["output_tokens"] <= call["limit"], "Output exceeds allowance")
            if not direct:
                require(call["window"] == SMALL, "Wrong managed window")
        covered = Counter()
        for i, e in enumerate(events):
            if e["action"] != "ranges":
                continue
            target = events[i + (2 if bounded else 1)]
            for edge in e.get("links", []):
                r = Range(**edge["ref"])
                require(
                    any(
                        q["ordinal"] == r.ordinal
                        and q["key"] == r.key
                        and q["start"] <= r.start
                        and q["end"] >= r.end
                        for q in e["ranges"]
                    ),
                    "Unretained link",
                )
                require(
                    tree.read(r.key, r.start, r.end).decode() in target["prompt"],
                    "Linked text omitted",
                )
            require(target["action"] in ("gather", "perform", "inspect", "work"), "Unused ranges")
            for r in e["ranges"]:
                ref = Range(**r)
                src = tree.source(e["key"], ref.ordinal - 1)
                require(
                    (src.key, src.kind, src.name[:96]) == (ref.key, ref.kind, ref.name),
                    "Unknown source",
                )
                text = tree.read(ref.key, ref.start, ref.end).decode()
                require(ref.label() + text in target["prompt"], "Missing excerpt")
                if target["action"] == "gather":
                    require(ref.start <= covered[ref.ordinal], "Gap in reading")
                    covered[ref.ordinal] = max(covered[ref.ordinal], ref.end)
        finished = events[-1]["action"] == "append" and events[-1]["kind"] == "response"
        if finished:
            require(
                events[-2]["action"] == "result"
                and events[-2]["text"] == complete[-1]["reply"]["text"].strip(),
                "Final reply altered",
            )
            require(
                tree.read(sources[-1].key) == events[-2]["text"].encode(),
                "History does not contain reply",
            )
            require(len(sources) == len(original) + 1, "Unexpected history")
        else:
            require(events[-1]["action"] == "failure", "Recording ended unexpectedly")
        if finished and direct:
            require(len(complete) == 1 and complete[0]["action"] == "work", "Indirect baseline")
            require(
                all(text in complete[0]["prompt"] for _, _, text in original),
                "Direct call omitted input",
            )
        if finished and bounded:
            (estimate,) = [e for e in events if e["action"] == "measure"]
            message = complete[-1]
            require(message["action"] == "work", "Expected a direct reply")
            require(
                estimate["tokens"] + estimate["template"] + estimate["reserve"] <= SMALL,
                "Unreserved answer",
            )
            require(
                estimate["tokens"]
                <= message["reply"]["input_tokens"]
                <= estimate["tokens"] + estimate["template"],
                "Unexpected chat overhead",
            )
            if not any(e["action"] == "ranges" for e in events):
                require(
                    all(text in message["prompt"] for _, _, text in original),
                    "Omitted direct material",
                )
            if len(case["request"].encode()) < SMALL // 2:
                require(case["request"] in message["prompt"], "Missing user instruction")
        if finished and not direct and not bounded:
            (plan,) = [c for c in complete if c["action"] == "delegate"]
            parts = jobs(plan["reply"]["text"], case["request"])
            if len(case["request"].encode()) < SMALL // 2:
                require(case["request"] in plan["prompt"], "Goal absent from plan")
            else:
                require(
                    any(c["action"] == "extract" for c in complete),
                    "Long prompt missing extraction",
                )
            flow = [c for c in complete if c["action"] in ("perform", "inspect")]
            require(len(flow) == 2 * len(parts), "Wrong job count")
            for i, (part, _) in enumerate(parts):
                worker, check = flow[2 * i : 2 * i + 2]
                require(
                    worker["action"] == "perform" and check["action"] == "inspect",
                    "Missing draft or check",
                )
                require(worker["reply"]["text"].strip() in check["prompt"], "Wrong draft")
                for c in [worker, check]:
                    require(c["path"] == f"job {i + 1}", "Mixed assignments")
                    for field in (part.assignment, part.deliverable, part.check):
                        require(field in c["prompt"], "Job field lost")
                    if len(case["request"].encode()) < SMALL // 2:
                        require(case["request"] in c["prompt"], "Missing user request")
                    if not covered:
                        require(
                            all(text in c["prompt"] for _, _, text in original),
                            "Missing inline input",
                        )
                if len(parts) > 1:
                    require(
                        any(
                            check["reply"]["text"].strip() in c["prompt"]
                            for c in complete
                            if c["action"] in ("assemble", "shorten")
                        ),
                        "Missing contribution",
                    )
            if covered:
                expected = sources[
                    : len(original) if len(case["request"].encode()) > SMALL else len(original) - 1
                ]
                require(
                    covered == {i: src.size for i, src in enumerate(expected, 1)},
                    "Incomplete reading",
                )
            require(
                complete[-1]["action"] == ("inspect" if len(parts) == 1 else "assemble"),
                "Unexpected final call",
            )
        return dict(
            finished=finished,
            model=sorted({e["reply"]["model"] for e in calls}),
            input_bytes=sum(len(v.encode()) for _, _, v in original),
            read_bytes=sum(covered.values()),
            excerpt_bytes=sum(e.get("retained", 0) for e in events),
            calls=len(calls),
            jobs=sum(c["action"] == "perform" for c in complete),
            max_input=max((c["reply"]["input_tokens"] for c in calls), default=0),
            tokens=sum(c["reply"]["input_tokens"] + c["reply"]["output_tokens"] for c in calls),
            seconds=round(events[-1]["recorded"] - events[0]["recorded"], 1),
        )


def evaluate(folder):
    result = {
        mode + "-" + case["id"]: audit(folder, mode + "-" + case["id"], case)
        for case in requests()
        for mode in ("single", "team", "window")
    }
    for case in fresh():
        for mode in (
            ("single", "window", "linked", "focused")
            if case["id"] == "dispatch"
            else ("single", "window")
        ):
            name = mode + "-" + case["id"]
            result[name] = audit(folder, name, case)
    for case in cases():
        for mode in ("single", "window", "linked", "focused"):
            name = mode + "-" + case["id"]
            result[name] = audit(folder, name, case)
    return result


if __name__ == "__main__":
    from pathlib import Path
    import sys

    print(json.dumps(evaluate(Path(sys.argv[1])), indent=2))
