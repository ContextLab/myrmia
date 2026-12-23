"""Single-use Family Photo Day study and offline assessment of caller replies."""

import json
import os
import sys

from myrmia.file_sets import unique

from . import study
from .capacity_trial import require
from .work_request import WorkRequest

ROOT = study.ROOT / ".benchmarks/photo-day"
CASE = WorkRequest(
    "photo-day",
    "577fd660149dd880f5a252c94762f96544fb103c",
    "Family Photo Day",
    "Family Photo Day exercise",
    "Original desk request",
)


def grade(item):
    require(
        isinstance(item, dict)
        and set(item) == {"items", "citations", "usability", "unsupported", "why"},
        "Wrong fields",
    )
    marks = item["items"]
    require(
        isinstance(marks, list)
        and len(marks) == 10
        and all(type(n) in (int, float) and n in (0, 0.5, 1) for n in marks)
        and type(item["citations"]) is int
        and item["citations"] in range(3)
        and type(item["usability"]) is int
        and item["usability"] in range(2),
        "Wrong marks",
    )
    issues = item["unsupported"]
    require(
        isinstance(item["why"], str)
        and item["why"].strip()
        and isinstance(issues, list)
        and all(isinstance(x, str) and x.strip() for x in issues),
        "Missing assessment",
    )
    points = sum(marks) + item["citations"] + item["usability"]
    return dict(points=points, accepted=points == 13 and not issues)


def scores(summary, folder):
    replies = {arm["reply"] for arm in summary["arms"].values() if arm.get("reply") is not None}
    files = sorted(folder.glob("review-*.json"))
    require(
        [x.name for x in files] == (["review-a.json", "review-b.json"] if replies else []),
        "Need exactly two independent reviews for eligible replies",
    )
    grades = {key: [] for key in sorted(replies)}
    for file in files:
        review = json.loads(file.read_bytes(), object_pairs_hook=unique)
        require(
            isinstance(review, dict)
            and set(review) == {"packet", "decisions"}
            and review["packet"] == summary["review"]
            and isinstance(review["decisions"], dict)
            and set(review["decisions"]) == replies,
            "Wrong review packet",
        )
        for key, ratings in grades.items():
            ratings.append(grade(review["decisions"][key]))
    outcomes = {}
    for key, arm in summary["arms"].items():
        if arm["state"] != "closed":
            outcomes[key] = "excluded"
        elif arm["reply"] is None:
            outcomes[key] = "ineligible"
        else:
            outcomes[key] = (
                "accepted" if all(r["accepted"] for r in grades[arm["reply"]]) else "failed"
            )
    return dict(summary=summary, grades=grades, outcomes=outcomes)


if __name__ == "__main__":
    os.umask(0o077)
    require(__debug__, "Enable verification")
    if sys.argv[1:] == ["run"]:
        CASE.run(ROOT)
    elif sys.argv[1:] in (["report"], ["score"]):
        result = CASE.report(ROOT / "series")
        if sys.argv[1:] == ["score"]:
            result = scores(result, CASE.public)
        print(json.dumps(result, indent=2))
    else:
        raise SystemExit("Choose run, report or score")
