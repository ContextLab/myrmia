"""Publish the grades and edit checks from the sealed local study without source text."""

import csv
from pathlib import Path
import sys

from edit_view import load
from study import read


def write(root, output):
    data = load(root)
    scores = read(root / "scores.json")
    rows = []
    for tag, case in sorted(data.cases.items()):
        details = scores["process"][tag]
        earlier = scores["history"][tag]
        row = dict(
            case=tag,
            **scores["votes"][tag],
            earlier_ordinary=" ".join(earlier["ordinary"].values()),
            earlier_other_ordinary=" ".join(
                vote for k, v in earlier.items() if k != "ordinary" for vote in v.values()
            ),
            sufficient_group=int(tag in scores["sufficient"]),
            same_defect=details["same"],
            shared_repair=int(tag in scores["shared"]),
        )
        for i in "12":
            r = details["passes"][i]
            share, review = r["fraction"] or {}, r["review"] or {}
            row["calls_" + i] = " ".join(str(n) for n in case["calls"][i])
            row["decision_" + i] = r["decision"]
            row["changed_chars_" + i] = share.get("replaced")
            row["draft_chars_" + i] = share.get("draft")
            for name in ("support", "loss", "error", "repair"):
                row[name + "_" + i] = review.get(name)
            row["qualified_repair_" + i] = int(tag in scores["repairs"][i])
        rows.append(row)
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    write(Path(sys.argv[1]), sys.stdout)
