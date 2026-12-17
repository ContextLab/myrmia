"""Grade exported development records again without contacting a model."""

from benchmarks import study_gate
import argparse
from collections import Counter
import json
from pathlib import Path

from myrmia.delivery import canonical, digest
from myrmia.native import require

from .hard_reader import inputs, score


def summarize(folder, names):
    study_gate.legacy_entry("hard_report.summarize")
    fixtures = {name: (files, case) for name, files, _, case in inputs(names)}
    require(names and len(names) == len(set(names)), "Expected distinct case names")
    items = []
    for name in names:
        files, case = fixtures[name]
        result = json.loads((folder / name / "result.json").read_bytes())
        trace = json.loads((folder / name / "trace.json").read_bytes())
        require(
            result["fixture"] == digest(canonical(case)) and result["name"] == name,
            "The development case changed",
        )
        require(result["calls"] == len(trace), "Incomplete call record")
        graded = score(case, files, result)
        finished = result["status"] in ("complete", "unresolved")
        replay = result["replay"]
        replayed = bool(
            replay
            and replay["id"] == result["id"]
            and replay["calls"] == len(trace)
            and replay["status"] == result["status"]
        )
        delivered = result["ends"] == [len(t.encode()) for _, t in files]
        passed = finished and replayed and delivered and result["levels"] >= 3 and graded["passed"]
        items.append(
            dict(
                case=name,
                id=result["id"],
                fixture=result["fixture"],
                build=result["build"],
                passed=passed,
                status=result["status"],
                answer=result["answer"],
                diagnostic=result["diagnostic"],
                error=result["error"],
                calls=len(trace),
                seconds=result["seconds"],
                levels=result["levels"],
                all_bytes_credited=delivered,
                replayed=replayed,
                roles=Counter(t["role"] for t in trace),
                scores=graded.get("scores"),
                sources=graded["sources"],
                decisions=[
                    [t["seq"], t["role"], t["output"], json.loads(t["units"])]
                    for t in trace
                    if t["role"]
                    in {
                        "plan",
                        "answer",
                        "support",
                        "inference",
                        "pair",
                        "compare",
                        "material",
                        "coverage",
                    }
                ],
            )
        )
    require(len({r["build"] for r in items}) == 1, "Mixed builds")
    return dict(
        passed=sum(r["passed"] for r in items),
        count=len(items),
        calls=sum(r["calls"] for r in items),
        results=items,
    )


if __name__ == "__main__":
    study_gate.legacy_entry("hard_report.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("cases", nargs="+")
    args = parser.parse_args()
    print(json.dumps(summarize(args.folder, args.cases), indent=2, ensure_ascii=False))
