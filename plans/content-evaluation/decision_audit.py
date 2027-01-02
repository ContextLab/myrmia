"""Summarize delivered evidence after assessment. Never send this information to a worker."""

from collections import Counter
import csv
import json
from pathlib import Path
import sys

from decision_scores import CASES, CONTROLS, evidence, require
from claim_trace import unseen


def result_input(log):
    decision = next(e for e in log if e["action"] in ("collect", "delivery"))
    action = "compose" if decision["action"] == "delivery" and not decision["fallback"] else "work"
    return next(e["prompt"] for e in reversed(log) if e["action"] == action), decision["fallback"]


def occurrences(log):
    """All original bytes in the delivered writer message, including quote context."""
    _, fallback = result_input(log)
    if fallback:
        path = "collected" if fallback == "direct overflow" else "answer"
    elif any(e["action"] == "collect" for e in log):
        path = "collected"
    else:
        included = {e["path"] for e in log if e["action"] == "pack" and e["included"]}
        return [
            dict(
                q["ref"],
                start=q["ref"]["start"] - len(q["before"].encode()),
                end=q["ref"]["end"] + len(q["after"].encode()),
            )
            for e in log
            if e["action"] == "finding" and e["path"] in included
            for q in e["result"]["evidence"]
        ]
    return next(e["ranges"] for e in log if e["action"] == "ranges" and e["path"] == path)


def availability(a, b):
    """Agreement requires the same words and same quote or anchor in both inspections."""

    def spans(value):
        return {(r["id"], r["words"]) for r in value} if isinstance(value, list) else set()

    if spans(a) & spans(b):
        return "yes"
    if a == b == "absent":
        return "no"
    return "uncertain"


def audit(tag, method, packet, grades, reviews, verdict):
    logs = packet["events"]
    control = CONTROLS[method]
    own, base = logs[method], logs[control]
    inputs, fallback = result_input(own)
    previous, other_fallback = result_input(base)
    original = evidence(logs)[method]
    unseen_words = 0 if fallback else sum(bool(q["new"]) for q in original.values())
    retained = occurrences(own)
    lost = any(unseen(r, retained) for r in occurrences(base))
    ready = not (fallback or other_fallback) and all(
        packet["answers"][k] for k in "BA" + control + method
    )
    for i, (a, b) in enumerate(zip(*(r["parts"] for r in reviews), strict=True)):
        sub = {m: row["parts"].split()[i] for m, row in grades.items()}
        missed = all(sub[m] == "FF" for m in "BA" + control)
        yield dict(
            case=tag,
            part=i + 1,
            method=method,
            changed=int(inputs != previous),
            new_spans=unseen_words,
            replaced=int(lost),
            finished=int(ready),
            missed=int(missed),
            available=availability(a[method]["available"], b[method]["available"]),
            both_whole=int(all(sub[m] == "PP" for m in "UV")),
            draft=int(sub["B"] == "PP"),
            passed=int(sub[method] == "PP"),
            agreed=int(f"{tag}.{i + 1}" in verdict[method]["gains"]),
        )


def build(root):
    from report.decisions import recording

    data = recording(root)
    verdict = data.summary["decision"]
    require("withheld" not in verdict)
    with (root / "votes.csv").open() as f:
        grades = {(r["case"], r["method"]): r for r in csv.DictReader(f)}
    for t in CASES:
        packet = json.loads((root / "process" / (t + ".json")).read_bytes())
        for method in CONTROLS:
            yield from audit(
                t,
                method,
                packet,
                {k: r for (tag, k), r in grades.items() if tag == t},
                data.cases[t]["reviews"],
                verdict,
            )


def opportunities(items):
    result = {}
    for r in items:
        totals = result.setdefault((r["method"], r["case"][0]), Counter())
        counts = [
            True,
            int(r["changed"]),
            int(r["new_spans"]) > 0,
            int(r["finished"]) and int(r["missed"]),
            r["available"] == "yes",
            int(r["passed"]),
            int(r["agreed"]),
        ]
        for step, ok in zip(
            ("all", "changed", "new", "missed", "available", "passed", "agreed"),
            counts,
            strict=True,
        ):
            if not ok:
                break
            totals[step] += 1
    return result


if __name__ == "__main__":
    if sys.argv[1] == "build":
        sys.path.insert(0, str(Path(__file__).resolve().parent / "report"))
        rows = list(build(Path(sys.argv[2]).resolve()))
        out = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    else:
        with Path(sys.argv[1]).open() as f:
            for key, counts in opportunities(csv.DictReader(f)).items():
                print(*key, dict(counts))
