"""Read-only filename decisions, isolated from model calls and the answer key."""

from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from . import directions, reconcile, reconcile_results

BASE = "2d0f36b3cbda10cf46c56023614be3e6340b9f3b"
ROOT = reconcile.ROOT / "file-wording"
QUESTIONS = "7a009b9be087c7009cfc26510d709e22e1696c78db445d18588db02c439741b2"
KEY = "7aba30c55c2b046d156c5102d161d6e20bd9e8eb80a410f74f68fc6388def228"

POSITIVE = (
    "Write a short recommendation for the event coordinator",
    "Write an executive summary",
    "Create a vendor comparison",
    "Write a concise briefing for our team",
    "Save a public notice",
    "Generate a project proposal",
    "Write a one-page analysis",
    "Prepare a budget proposal",
    "Draft a status update",
    "Compose an email",
    "Write a safety bulletin",
    "Produce a weekly schedule",
)
SOURCES = (
    "Write about the recommendation",
    "Write a summary of costs",
    "Write a comparison using prices",
    "Write a report on the status",
    "Write about the event",
    "Write down every reference",
    "Write the values listed",
    "Write a recommendation for people listed",
    "Write instructions on the forms",
    "Write a report for each entry",
    "Write the names",
    "Write the totals",
    "Write a date shown",
    "Write the event described",
)


def examples():
    return [
        dict(
            id=f"example-{n}",
            goal=phrase + (" in out.md." if n < 12 else " in orders.csv."),
            inputs=["orders.csv", "stats.txt"],
            outputs=["out.md"] if n < 12 else [],
        )
        for n, phrase in enumerate(POSITIVE + SOURCES)
    ]


def read(file, expected=None):
    raw = file.read_bytes()
    if expected and sha256(raw).hexdigest() != expected:
        raise ValueError(f"Unexpected bytes in {file.name}")
    return json.loads(raw)


def prior():
    result = {"examples": examples()}
    for name, folder in [("public", None), ("previous", reconcile.OUT)]:
        rows = []
        for item, key in zip(reconcile.cases(folder), reconcile_results.keys(folder), strict=True):
            assert item["id"] == key["id"]
            rows.append(
                dict(
                    id=item["id"],
                    goal=item["goal"],
                    inputs=list(item["files"]),
                    outputs=key["outputs"],
                )
            )
        result[name] = rows
    old = reconcile.ROOT / "name-independent"
    result["independent"] = []
    for prefix in ("a", "b"):
        for item, key in zip(
            read(old / "inputs" / (prefix + ".json")), read(old / prefix / "key.json"), strict=True
        ):
            assert item["id"] == key["id"]
            result["independent"].append(item | dict(outputs=key["outputs"]))
    assert list(map(len, result.values())) == [26, 70, 24, 40]
    return result


def fresh(folder):
    questions = read(folder / "questions.json", QUESTIONS)
    keys = read(folder / "key.json", KEY)
    readers = [read(folder / f"reader{n}.json") for n in (1, 2)]
    assert len(questions) == len(keys) == 26 and {str(q["id"]) for q in questions} == set(keys)
    assert all(set(v) == set(keys) for v in readers)
    assert sum(not names for names in keys.values()) == 13
    assert all(isinstance(names, list) for names in keys.values())
    return [
        q | dict(outputs=keys[str(q["id"])], votes=[v[str(q["id"])] for v in readers])
        for q in questions
    ]


def passed(groups):
    if not all(g["preserved"] for g in groups.values()):
        return False
    if groups["examples"]["methods"]["candidate"]["exact"] != 26:
        return False
    changes = {
        case["id"]
        for case, row in zip(groups["public"]["cases"], groups["public"]["rows"], strict=True)
        if row["scores"]["current"] != "exact" and row["scores"]["candidate"] == "exact"
    }
    if not {"control06", "control08"} <= changes:
        return False
    new = groups["fresh"]
    if any(vote != q["outputs"] for q in new["cases"] for vote in q["votes"]):
        return False
    gains = sum(
        bool(r["expected"]) and r["current"] != r["expected"] and r["candidate"] == r["expected"]
        for r in new["rows"]
    )
    return gains >= 4


def check_freeze(folder, *, archived=False):
    freeze = read(folder / "freeze.json")
    head = freeze["candidate"]
    assert re.fullmatch("[0-9a-f]{40}", head) and head != BASE
    if archived:
        source = subprocess.check_output(["git", "show", f"{head}:benchmarks/file_wording.py"])
        assert freeze["scorer"] == sha256(source).hexdigest()
    else:
        assert freeze["scorer"] == sha256(Path(__file__).read_bytes()).hexdigest()
    return head


def compare(folder):
    command = directions.trial.command
    head = command("git", "rev-parse", "HEAD")
    directions.intent.clean(head)
    assert head == check_freeze(folder) == check_freeze(folder, archived=True)
    cases = prior() | dict(fresh=fresh(folder))
    flat = [r for group in cases.values() for r in group]
    # archived() sends only (goal, inputs) to the parser in a clean directory.
    before, after = (directions.archived(rev, flat) for rev in (BASE, head))
    groups = {}
    i = 0
    for name, group in cases.items():
        end = i + len(group)
        groups[name] = dict(cases=group, **directions.summarize(group, before[i:end], after[i:end]))
        i = end
    return dict(baseline=BASE, candidate=head, groups=groups, passed=passed(groups))


def verify(result, folder=ROOT, *, replay=False):
    """Verify stored observations. Optional Git replay compares the actual readers."""
    candidate = check_freeze(folder, archived=replay)
    assert result["candidate"] == candidate
    assert result["baseline"] == BASE
    groups = result["groups"]
    cases = prior() | dict(fresh=fresh(folder))
    assert set(groups) == set(cases)
    for name, group in groups.items():
        assert group["cases"] == cases[name]
        before, after = (
            [(r[key], r["nanoseconds"][key]) for r in group["rows"]]
            for key in ("current", "candidate")
        )
        assert group == dict(cases=cases[name], **directions.summarize(cases[name], before, after))
    assert passed(groups) == result["passed"]
    if replay:
        flat = [case for group in cases.values() for case in group]
        for key, rev in (("current", BASE), ("candidate", candidate)):
            predictions = directions.archived(rev, flat)
            assert [names for names, _ in predictions] == [
                r[key] for name in cases for r in groups[name]["rows"]
            ]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for the study")
    if len(sys.argv) == 3 and sys.argv[1] == "--freeze":
        folder = Path(sys.argv[2])
        head = directions.trial.command("git", "rev-parse", "HEAD")
        directions.intent.clean(head)
        with (folder / "freeze.json").open("x") as file:
            json.dump(
                dict(candidate=head, scorer=sha256(Path(__file__).read_bytes()).hexdigest()),
                file,
                indent=2,
            )
            file.write("\n")
        sys.exit()
    if len(sys.argv) == 2 and sys.argv[1] != "--replay":
        folder = Path(sys.argv[1])
        with (folder / "comparison.json").open("x") as file:
            result = compare(folder)
            json.dump(result, file, indent=2, ensure_ascii=False)
            file.write("\n")
    else:
        folder = ROOT
        result = read(folder / "comparison.json")
    verify(result, folder, replay=sys.argv[1:] == ["--replay"])
    for name, g in result["groups"].items():
        print(name, g["paired"]["wins"], g["paired"]["losses"], g["methods"])
    print("passed", result["passed"])
    if not result["passed"] and folder != ROOT:
        sys.exit(1)
