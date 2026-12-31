"""Rebuild the small public results table from a closed recording. Print only counts and grades."""

import csv
from pathlib import Path
import sys

from deeper import load, METHODS
from study import read


def write(root, output):
    data = load(root)
    scores = read(root / "scores.json")
    rows = []
    for item in sorted(data.summary["cases"], key=lambda c: c["id"]):
        tag = item["id"]
        case = data.cases[tag]
        row = dict(case=tag, **{m: item["grades"][m] for m in METHODS})
        for m in "WOS":
            row["calls_" + m] = len(case["calls"][m])
            row["writer_" + m] = case["calls"][m][-1]
        views = case["coverage"]
        counts = views["S"]["counts"]
        for key in (
            "parent_groups",
            "child_groups",
            "splits",
            "parent_observations",
            "child_observations",
            "terminal_full",
            "max_depth",
        ):
            row[key] = counts.get(key, 0)
        first = [data.calls[n] for n in case["calls"]["O"] if "repeat" in data.calls[n]]
        row["identical_requests"] = len(first)
        row["different_texts"] = sum(e["text"] != e["repeat"]["text"] for e in first)
        if "locations" in views["S"]:
            o = views["O"]["locations"]["writer"]
            s = views["S"]["locations"]
            row["locations"] = len(o)
            for k, v in [
                ("ordinary", o),
                ("parent", s["parent"]),
                ("all", s["all"]),
                ("writer", s["writer"]),
            ]:
                for label in ["full", "partial", "missing"]:
                    row[k + "_" + label] = list(v.values()).count(label)
            row["gained"] = sum(v != "full" and s["writer"][k] == "full" for k, v in o.items())
            row["lost"] = sum(v == "full" and s["writer"][k] != "full" for k, v in o.items())
            row["extra_in_writer"] = sum(
                s["parent"][k] != "full" and s["all"][k] == s["writer"][k] == "full" for k in o
            )
        row["over_1024"] = " ".join(m for m in METHODS if tag + "-" + m in scores["over"])
        rows.append(row)
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    write(Path(sys.argv[1]), sys.stdout)
