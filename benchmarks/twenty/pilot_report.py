"""Build from a pilot capture directory with --build, or audit the published records."""

import argparse
from pathlib import Path
from collections import Counter

from audit import check_run, sha
from observe import digest, read
from report import ROOT, capture, compact

HERE = Path(__file__).resolve().parent
OUT = ROOT.parent / "verification-pilot"
FREEZE = "fbbd0c5597452edbbf77f704ad07f075821dec43f3c9f73abd2f705c7bcf609b"


def page(data):
    template = (HERE / "pilot.html").read_text(encoding="utf-8")
    return template.replace("__RECORDS__", compact(data).replace("<", r"\u003c"))


def build():
    assert digest("freeze.json") == FREEZE
    freeze = read("freeze.json")
    assert all(digest(k) == v for k, v in freeze["hashes"].items())
    cases = read("cases.json")
    grades = read("adjudicated.json")
    counts = read("counts.json")
    for c in cases:
        key = f"{c['id']:02}"
        path = Path("1-candidate") / key
        row = capture(path, "candidate", freeze, counts)
        row.update(grades[key])
        for call, note in zip(row["calls"], row.pop("notes"), strict=True):
            call["note"] = note
        c["run"] = row
    data = dict(freeze=freeze, cases=cases)
    (OUT / "observations.json").write_text(compact(data) + "\n", encoding="utf-8")
    (OUT / "index.html").write_text(page(data), encoding="utf-8")


def audit():
    import json

    data = read(OUT / "observations.json")
    freeze = read(OUT / "freeze.json")
    assert digest(OUT / "freeze.json") == FREEZE and data["freeze"] == freeze
    assert (OUT / "index.html").read_text(encoding="utf-8") == page(data)
    hashes = freeze["hashes"]
    for f in ("pilot.py", "launch.py", "observe.py"):
        assert digest(HERE / f) == hashes[f]
    assert digest(OUT / "protocol.txt") == hashes["protocol.md"]
    assert digest(OUT / "cases.json") == hashes["cases.json"]
    assert sha(freeze["builds"]["candidate"] + "\n") == hashes["candidate/revision"]
    inputs = read(OUT / "cases.json")
    requests = [{k: r[k] for k in ("id", "prompt", "files")} for r in inputs]
    assert sha(json.dumps(requests, ensure_ascii=False, indent=2)) == hashes["requests.json"]
    (block,) = freeze["order"]
    assert [c["id"] for c in inputs] == block["ids"] == [1, 2, 3, 4]
    previous = freeze["utc"]
    totals = Counter()
    for c, original in zip(data["cases"], inputs, strict=True):
        assert all(c[k] == v for k, v in original.items())
        row = c["run"]
        setup = row["setup"]
        assert setup["group"] == block["group"] and setup["started"] >= previous
        previous = setup["started"] + row["first"]["seconds"]
        check_run(c, "candidate", row, freeze)
        calls = row["calls"]
        for call in calls:
            totals.update(
                sends=1,
                messages=len(call["payload"]["messages"]),
                generated=call["usage"]["completion_tokens"],
                inputs=call["usage"]["prompt_tokens"],
                public_estimate=call["visible_estimate"],
            )
        totals.update([row["grade"]])
        totals.update(row["checks"])
        totals.update(seconds=row["first"]["seconds"])
        print(c["id"], row["grade"], round(row["first"]["seconds"], 2), [x["role"] for x in calls])
    print(totals)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true")
    if parser.parse_args().build:
        build()
    audit()
