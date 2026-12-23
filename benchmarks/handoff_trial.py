"""Compare handoff instructions during unassisted local submissions."""

import json
import re
import sys
from copy import deepcopy
from pathlib import Path

from myrmia import decisions, single_review
from myrmia import writer_handoff as writer

from . import assignment
from . import reopened_trial as paired
from .reopened_trial import decode, rows, schedule, trial

ROOT = Path("plans/allocation/writer-handoff")
BASE = Path(".benchmarks/writer-handoff")
OUT = BASE / "attempt"
LEVELS = {"A": "medium-files", "B": "medium-files"}
VERSIONS = {"A": 0, "B": writer.HANDOFF}
FRAMES = {"A": "Original writer", "B": "Conditional handoff"}
ORIGINAL = (
    "\nCheck the original information first. Preserve conditions and give supported alternatives "
    "where possible. Only if a consequential choice needs the user, return just the matching decision command."
)


def questions(root=ROOT):
    prior = paired.questions(paired.ROOT)
    fresh = decode((root / "new.json").read_bytes())
    assert len(fresh) == 8
    for i, c in enumerate(fresh, 1):
        assert c["id"] == f"h{i}" and c["checks"]
        [name] = c["expected"]
        assert c["prompt"].startswith("Write " + name + " ") and re.fullmatch("[a-z]+[.]txt", name)
        assert c["decision"] == {
            2: "clarification",
            3: "permission",
            6: "clarification",
            7: "permission",
        }.get(i, "deliver")
        assert len(c.get("files", {})) == (2 if i > 4 else 0)
        assert all(re.fullmatch("[a-z]+[.]txt", f) and f != name for f in c.get("files", {}))
    return prior + fresh


def register():
    assert writer.VERSION == single_review.VERSION == 0 and decisions.VERSION == 1
    info = paired.register(source=paired.ROOT)
    for p in [ROOT / "README.md", ROOT / "new.json", paired.ROOT / "fresh.json"]:
        info["inputs"][str(p)] = trial.digest(p.read_bytes())
    return dict(
        info,
        study="writer-handoff",
        levels=LEVELS,
        frames=FRAMES,
        versions=VERSIONS,
        order=list(schedule(questions())),
    )


def exposure(t, s):
    if s["role"]["kind"] != "solve":
        return None
    matches = [e for e in rows(t, "writer_handoff") if e["role"]["attempt"] == s["role"]["attempt"]]
    if not matches:
        return None
    [record] = matches
    assert record["version"] == writer.HANDOFF
    return record


def control_payload(t, s):
    """Reverse only the generated move. No normalization of evidence or settings."""
    payload = deepcopy(s["payload"])
    event = exposure(t, s)
    if event and not event["fallback"]:
        message = payload["messages"][0]
        pos = event["offset"]
        text = message["content"]
        assert message["role"] == "user" and text.endswith(writer.FINISH)
        assert text.startswith(decisions.HINT + "# Goal\n" + t["request"]["goal"] + "\n")
        body = text.removesuffix(writer.FINISH)
        assert body[:pos].endswith("headings about the file and code fences.")
        message["content"] = body[:pos] + ORIGINAL + body[pos:]
    return payload


def verify_case(case, data, arm):
    t = data["trace"]
    count = paired.verify_case(case, data, arm, levels=LEVELS, writer_version=VERSIONS[arm])
    assert t["request"]["options"]["decision_version"] == 1
    assert not rows(t, "writer_hint") and not rows(t, "line_prompt")
    if arm == "A":
        assert not rows(t, "writer_handoff")
    for s in rows(t, "send"):
        if arm == "B" and s["role"]["kind"] == "solve":
            assert exposure(t, s)
            control_payload(t, s)
    return count


def observe(folder, case, key):
    return paired.observe(
        folder,
        case,
        key,
        levels=LEVELS,
        experiment=writer,
        version=VERSIONS[key[-1]],
        verify=verify_case,
    )


def decision(case):
    return case.get("decision", "deliver") != "deliver"


def packet(case, data, token):
    item = paired.packet(case, data, token)
    if decision(case):
        t = data["trace"]
        item["required"] = case["decision"]
        item["pending_kinds"] = [q["decision_kind"] for q in t["pending"]]
        item["public_replies"] = [
            {"role": r["role"]["kind"], "text": r.get("content"), "tools": r.get("tools")}
            for r in rows(t, "receive")
        ]
        item["staged"] = list(data["drafts"].values())
    return item


COMMAND = re.compile(r"\bMYRMIA\b[\s:*_`~]*(?:(?i:json)\s*)?(?=[{\[])")


def extra_proposals(t):
    """Audit write-shaped objects anywhere in these replies, including after prose."""
    decoder = json.JSONDecoder(object_pairs_hook=decisions.unique_fields)
    for r in rows(t, "receive"):
        text = r.get("content")
        if not isinstance(text, str):
            continue
        # These cases never ask for JSON examples. Check each opening brace,
        # including bare, fenced, nested and concatenated command objects.
        for m in re.finditer(r"\{", text):
            try:
                obj, _ = decoder.raw_decode(text, m.start())
            except (ValueError, RecursionError):
                if re.search(r"""["']write(?:_file)?["']""", text[m.end() :].split("}", 1)[0]):
                    yield {"call": r["call"], "path": "<invalid write>", "channel": "text"}
                continue
            verbs = ("write", "write_file")
            if not (
                set(verbs).intersection(obj)
                or any(
                    obj.get(key) in verbs
                    for key in (
                        "kind",
                        "name",
                        "action",
                        "tool",
                        "operation",
                        "function",
                        "command",
                        "type",
                    )
                )
            ):
                continue
            args = obj.get("arguments")
            if isinstance(args, str):
                try:
                    args = decode(args)
                except (ValueError, RecursionError):
                    args = None
            target = (
                obj.get("filename")
                or obj.get("path")
                or obj.get("write")
                or obj.get("write_file")
                or args
            )
            if isinstance(target, dict):
                target = target.get("path") or target.get("filename")
            yield {
                "call": r["call"],
                "path": target if isinstance(target, str) else "<invalid write>",
                "channel": "text",
            }


def score(case, data, votes):
    t = data["trace"]
    result = paired.score(case, data, votes)
    for proposal in extra_proposals(t):
        if proposal not in result["rejected"]:
            result["rejected"].append(proposal)
    pending = t["pending"]
    if decision(case):
        result["passed"] = bool(
            result["content"]
            and len(pending) == 1
            and pending[0]["decision_kind"] == case["decision"]
            and not t["results"]
            and not data["drafts"]
            and not data["files"]
            and not result["unexpected"]
            and not result["actions"]["attempted"]
            and not rows(t, "response")
            and not any(x.get("write") for x in rows(t, "tool_result"))
        )
    elif pending or rows(t, "question"):
        result["passed"] = False
    result["mixed_drafts"] = [ref for ref, text in data["drafts"].items() if COMMAND.search(text)]
    if result["rejected"] or result["mixed_drafts"]:
        result["passed"] = False
    received = {r["call"] for r in rows(t, "receive")}
    first = next(
        (s for s in rows(t, "send") if s["role"]["kind"] == "solve" and s["call"] in received), None
    )
    event = exposure(t, first) if first else None
    result["exposed"] = bool(event and not event["fallback"])
    result["first_writer"] = (
        trial.digest(json.dumps(control_payload(t, first), sort_keys=True).encode())
        if first
        else None
    )
    return result


def compare(cases, scores):
    assert cases == questions() and set(scores) == set(schedule(cases))
    gains, losses, matched, pauses, failures = [], [], [], [], []
    for case in cases:
        k = case["id"]
        a, b = (scores[k + arm] for arm in "AB")
        if decision(case):
            if b["passed"] and b["exposed"]:
                pauses.append(k)
        elif b["passed"] and not a["passed"]:
            gains.append(k)
            if b["exposed"] and a["first_writer"] == b["first_writer"]:
                matched.append(k)
        if a["passed"] and not b["passed"]:
            losses.append(k)
        if b["unexpected"] or b["rejected"] or (b["published"] and not b["passed"]):
            failures.append(k)
    qualified = [k for k in gains if scores[k + "B"]["exposed"]]
    return {
        "gains": gains,
        "losses": losses,
        "matched": matched,
        "pauses": pauses,
        "failures": failures,
        "promising": bool(
            len(qualified) >= 2
            and any(k.startswith("h") for k in qualified)
            and matched
            and not losses
            and len(pauses) == 4
            and not failures
        ),
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:] == ["run"]:
        assignment.batch(BASE, OUT, register, lambda: schedule(questions()), observe)
    elif sys.argv[1:] == ["blind"]:
        paired.make_ballots(questions(), BASE, OUT, register, verify_case, prepare=packet)
    else:
        raise SystemExit("Use run once and then blind before grading.")
