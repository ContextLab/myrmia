"""Compare individual requirements on closed recordings. No inference or reference selection."""

from collections import Counter
import csv
import sys


METHODS = "UVWBO"
SHORT = "BO"
GROUPS = {"books": "b", "code": "c", "history": "h", "papers": "p", "all": "bchp"}


def rows(cases, marks, inspections):
    for tag, case in sorted(cases.items()):
        for j in range(len(case["parts"])):
            row = dict(case=tag, part=j + 1)
            for m in METHODS:
                attempt = case["methods"][m]
                row[m] = "".join(marks[tag][m][r][j][0] for r in "12")
                row[m + "_call"] = attempt["number"]
                row[m + "_limit"] = attempt["limit"]
                if m in SHORT:
                    row[m + "_missing"] = int(attempt["answer"] is None)
                    for field in ("request", "evidence"):
                        row[m + "_" + field] = "".join(
                            inspections[tag][m][r][j][field][0] for r in "12"
                        )
            row["pattern"] = pattern(row)
            yield row


def pattern(row):
    """Reserve explanations for repeated clear differences."""
    if any(row[m] != "PP" for m in "UVW"):
        return ""
    if any(row[m + "_missing"] for m in SHORT):
        return "missing reply"
    if any(row[m] == "PP" for m in SHORT):
        return "both retained" if row["B"] == row["O"] else "one retained"
    if any(set(row[m]) - set("XM") for m in SHORT):
        return "uncertain grades"
    directions = {row[m + "_request"] for m in SHORT}
    support = {row[m + "_evidence"] for m in SHORT}
    if directions == {"NN"} and support in ({"YY"}, {"NN"}):
        return "missing instruction"
    if directions == {"YY"}:
        if support == {"NN"}:
            return "missing evidence"
        if support == {"YY"}:
            return "both available"
    return "mixed or uncertain inputs"


def compare(items, control, method, capped):
    """UV requires both passes. UVW requires two of three. W stands alone."""
    required = min(2, len(control))
    totals = Counter()
    for row in items:
        if capped and any(int(row[m + "_limit"]) > 1024 for m in control + method):
            totals["excluded"] += 1
            continue
        reference = sum(row[m] == "PP" for m in control) >= required
        kept = row[method] == "PP"
        totals[
            "both" if reference and kept else "loss" if reference else "gain" if kept else "neither"
        ] += 1
    return tuple(totals[k] for k in ("both", "loss", "gain", "neither", "excluded"))


def write(rows, target):
    writer = csv.DictWriter(target, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def overview(items):
    for name, family in GROUPS.items():
        subset = [r for r in items if r["case"][0] in family]
        for control, methods in (("UV", "WBO"), ("W", "BO"), ("UVW", "BO")):
            for m in methods:
                for cap in (False, True):
                    both, loss, gain, neither, excluded = compare(subset, control, m, cap)
                    yield dict(
                        group=name,
                        control=control,
                        method=m,
                        capped=int(cap),
                        both=both,
                        loss=loss,
                        gain=gain,
                        neither=neither,
                        excluded=excluded,
                    )


if __name__ == "__main__":
    with open(sys.argv[1], newline="") as data:
        write(list(overview(list(csv.DictReader(data)))), sys.stdout)
