"""Score the two paired development comparisons from the same locked grades."""

import csv
import json
from pathlib import Path
import sys

from claim_scores import CASES, FIELDS, require, report as paired
from claim_trace import passages, unseen

METHODS = "UVBATDCR"
CONTROLS = {"D": "T", "C": "R"}


def report(rows, counts):
    """Use the earlier six-answer calculation twice, restoring actual method names."""
    rows = list(rows)
    require(len(rows) == len(CASES) * len(METHODS))
    by = {(r["case"], r["method"]): r for r in rows}
    require(set(by) == {(t, m) for t in CASES for m in METHODS})
    for (tag, m), r in by.items():
        require(set(r) == set(FIELDS) and r["fallback"] in ("0", "1"))
        if r["fallback"] == "1":
            require(m in "TDCR")
            other = by[tag, "T" if m == "D" else "B"]
            require(all(r[k] == other[k] for k in ("parts", "overall", "bytes", "extra")))
    result = {}
    for method, control in CONTROLS.items():
        # The earlier scorer assumes both fallbacks go to B. Their exact targets
        # were checked above. Fallback status only affects evidence attribution.
        names = {method: "G", control: "R"}
        selected = [
            dict(r, method=names.get(m, m), fallback="0")
            for (t, m), r in by.items()
            if m in "UVBA" or m in names
        ]
        score = paired(selected, counts)
        if "primary" in score:
            rename = str.maketrans({"G": method, "R": control})

            def change(d):
                return {k.translate(rename): v for k, v in d.items()}

            for rule in ("primary", "stress"):
                summary = score[rule]
                summary["rates"] = change(summary["rates"])
                for detail in summary["cases"].values():
                    for field in ("passes", "failed_both"):
                        detail[field] = {k: v.translate(rename) for k, v in detail[field].items()}
                    detail["difference"] = change(detail["difference"])
            score["intervals"] = change(score["intervals"])
            for field in ("missing", "split_extra"):
                score[field] = [k.translate(rename) for k in score[field]]
        result[method] = score
    return result


def evidence(logs):
    """Expose possible evidence to process reviewers without referring to grades."""

    def ranges(m, path):
        return [
            r for e in logs[m] if e["action"] == "ranges" and e["path"] == path for r in e["ranges"]
        ]

    ordinary = ranges("C", "answer")
    job = [r for e in logs["C"] if e["action"] == "task" for r in e["slices"]]
    result = {}
    for m in "CR":
        found = passages(logs[m])
        # Restricted checks must never see new text, even adjacent to a quote.
        if m == "R":
            require(all(not q["including_context"] for q in found.values()))
        result[m] = found
    (entry,) = [e for e in logs["D"] if e["action"] == "collect"]
    shown = ranges("D", "collected")
    previous = ordinary + job + ranges("T", "collected")
    result["D"] = {}
    if not entry["fallback"]:
        for i, r in enumerate(entry["direct"], 1):
            require(not unseen(r, shown))
            result["D"][str(i)] = dict(ref=r, new=unseen(r, previous))
    return result


def eligible(scores, tag, answers, events, method, loss=False):
    control = CONTROLS[method]
    short = "BA" + control
    if "primary" not in scores[method] or not all(answers[m] for m in short + method):
        return []
    for m in (method, control):
        (decision,) = [e for e in events[m] if e["action"] in ("collect", "delivery")]
        if decision["fallback"]:
            return []
    row = scores[method]["primary"]["cases"][tag]
    better, worse = (short, method) if loss else (method, short)
    return [
        int(k[4:])
        for k, failed in row["failed_both"].items()
        if set(better) <= set(row["passes"][k]) and set(worse) <= set(failed)
    ]


def conclusion(scores, audits, reviews):
    """Require agreement on both an exact source span and the same decisive words."""
    require(set(reviews) == {t + "-" + i for t in CASES for i in "12"})
    require(set(scores) == set(CONTROLS))
    invalid = sorted({t for score in scores.values() for t in score.get("invalid", [])})
    if invalid:
        return dict(withheld=invalid, advance=None)
    result = {}
    for m, score in scores.items():
        gains, losses = {}, {}
        for t in CASES:
            first, second = [reviews[t + "-" + i]["parts"] for i in "12"]
            require(len(first) == len(second))
            for field, target in (("new", gains), ("harm", losses)):
                for i in audits[t][m][field]:

                    def proposed(row):
                        return {(v["id"], v["words"]) for v in row[i - 1][m][field]}

                    same = sorted(proposed(first) & proposed(second))
                    for key, words in same:
                        require(words.strip() and audits[t]["quotes"][m][key]["new"])
                    if same:
                        target[f"{t}.{i}"] = same
        families = sorted({k[0] for k in gains})
        result[m] = dict(
            gains=gains,
            losses=losses,
            families=families,
            advance=bool(score.get("primary", {}).get("numerical")) and len(families) >= 2,
        )
    result["advance"] = next((m for m in CONTROLS if result[m]["advance"]), None)
    return result


if __name__ == "__main__":
    with Path(sys.argv[1]).open() as f:
        print(
            json.dumps(
                report(csv.DictReader(f), json.loads(Path(sys.argv[2]).read_bytes())), indent=2
            )
        )
