"""Summarize the closed comparison and diagnose missing paths without inference."""

from . import file_wording as study, intent, name_roles


def diagnose(cases):
    """Exploratory only. Which requested names were present in earlier readers?"""
    desired = visible = available = extra = literal_correct = offered = 0
    for case in cases:
        want = set(case["outputs"])
        literal = intent.literal(case["goal"], case["inputs"])
        possible = {n for m in name_roles.choices(case).values() for n in m["options"]}
        desired += len(want)
        visible += len(want.intersection(literal))
        available += len(want.intersection(possible))
        offered += len(possible - want)
        literal_correct += literal == case["outputs"]
        extra += len(set(literal) - want)
    return dict(
        requested=desired,
        literal_hits=visible,
        literal_extras=extra,
        literal_exact=literal_correct,
        selectable=available,
        distractors=offered,
    )


if __name__ == "__main__":
    report = study.read(study.ROOT / "comparison.json")
    study.verify(report)
    print("Qualified", report["passed"])
    for name, group in report["groups"].items():
        print(name, group["methods"])
        print("Exploratory", diagnose(group["cases"]))
        for case, row in zip(group["cases"], group["rows"], strict=True):
            if row["current"] != row["candidate"] or row["missing"] or row["extras"]:
                print(
                    case["id"],
                    "expected",
                    row["expected"],
                    "before",
                    row["current"],
                    "after",
                    row["candidate"],
                    "missing",
                    row["missing"],
                    "extra",
                    row["extras"],
                )
