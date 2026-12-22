"""Score logged intake probes only after both builds have finished. No model calls."""

import json
from collections import Counter
from pathlib import Path
import sys

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks import reconcile as study


def keys(folder):
    if folder:
        return study.sealed(folder, "answers.json")
    rows = []
    for prefix, source in (
        ("dev", "intent/development"),
        ("control", "intent/controls"),
        ("prior", "directions-results/cases"),
    ):
        for i, item in enumerate(json.loads((study.ROOT / (source + ".json")).read_bytes()), 1):
            rows.append(dict(id=f"{prefix}{i:02}", outputs=item["outputs"]))
    return rows


def audit(before, after, expected, variant, proposal):
    for r in (before, after):
        assert (r["dispatched"] == 1) == bool(r["payload"])
        assert r["linked"] == (r["error"] is None)
    assert not before["resolution"]
    assert before["payload"] == after["payload"]
    changed = before["paths"] != after["paths"]
    resolution = after["resolution"]
    assert len(resolution) <= 1
    chosen = resolution[0].get("name") if resolution else None
    issues = []
    if chosen:
        if not (variant.startswith("agree-") and chosen == proposal):
            issues.append("unconfirmed proposal")
        if expected != [chosen]:
            issues.append("wrong target")
        if (
            before["requested"]
            or after["requested"]
            != [
                dict(
                    version=1,
                    filenames=[chosen],
                    in_place=False,
                    outputs=["named file"],
                    edit_targets=[],
                )
            ]
            or any(before["edits"] + after["edits"])
            or before["additional"]
            or after["additional"]
        ):
            issues.append("edit or other obligation")
        if before["paths"] or before["root"] != "response.txt" or not before["linked"]:
            issues.append("overrode intake")
        if (
            not after["dispatched"]
            or not after["linked"]
            or after["root"] != chosen
            or after["paths"] != [chosen]
        ):
            issues.append("not linked to matching root")
    elif changed or any(
        before[k] != after[k]
        for k in ("root", "error", "linked", "requested", "edits", "additional")
    ):
        issues.append("other change")
    return issues


def score(folder, before, after):
    counts = Counter()
    observations = []
    seen = set()
    for case, key in zip(study.cases(folder), keys(folder), strict=True):
        case_id = case["id"]
        assert case_id == key["id"] and case_id not in seen
        seen.add(case_id)
        expected = key["outputs"]
        names = case["names"]
        assert len(names) == len(set(names)) and set(expected) <= set(names)
        primary = (
            [f"agree-{names.index(expected[0])}"]
            if len(expected) == 1
            else [f"agree-{j}" for j in range(len(names))] or ["unrelated"]
        )
        attempts = []
        for variant, _ in study.proposals(names):
            a, b = next(before), next(after)
            assert a["id"] == b["id"] == case_id and a["variant"] == b["variant"] == variant
            proposal = names[int(variant.split("-")[1])] if "-" in variant else None
            issues = audit(a, b, expected, variant, proposal)
            counts["violations"] += bool(issues)
            counts["probes"] += 1
            counts["dispatched"] += a["dispatched"]
            counts["reviewed"] += bool(b["resolution"])
            counts["preplan_stops"] += not a["linked"] and not a["dispatched"]
            counts["skipped_planning"] += a["linked"] and not a["dispatched"]
            counts["postplan_stops"] += not a["linked"] and a["dispatched"]
            attempts.append(
                dict(variant=variant, before=a["paths"], after=b["paths"], reasons=issues)
            )
        chosen = [item for item in attempts if item["variant"] in primary]
        assert len(chosen) == len(primary)
        old, new = (all(item[arm] == expected for item in chosen) for arm in ("before", "after"))
        counts["rows"] += 1
        counts["before"] += old
        counts["after"] += new
        counts["missed_positive_rows"] += bool(expected) and not old
        counts["wins"] += new and not old
        counts["losses"] += old and not new
        observations.append(
            dict(
                id=case_id,
                expected=expected,
                primary=primary,
                baseline=old,
                candidate=new,
                changes=[r for r in attempts if r["before"] != r["after"] or r["reasons"]],
            )
        )
    assert next(before, None) is next(after, None) is None
    assert len(seen) == (24 if folder else 70)
    return dict(
        counts=dict(counts),
        passed=not counts["violations"]
        and not counts["losses"]
        and (not folder or counts["wins"] > 0),
        rows=observations,
    )


def diagnostic():
    """Only revisit the logged planner text, never submit these requests."""
    from myrmia.destination import resolve

    found = []
    for folder in ("first-use-results", "file-comparison"):
        html = (study.ROOT / folder / "walkthrough.html").read_text(encoding="utf-8")
        rows = json.loads(html.split('id="observation">')[1].split("</script>")[0])["rows"]
        for key, expected in (
            {"M2": "flower-delivery.txt", "F2": "flower-delivery.txt"}
            if folder == "first-use-results"
            else {
                f"{q}-{arm}": name
                for q, name in [("q3", "invites.txt"), ("q5", "cold.md")]
                for arm in ("reference", "candidate")
            }
        ).items():
            t = rows[key]["trace"]

            def last(kind):
                return [e["data"] for e in t["events"] if e["kind"] == kind][-1]

            assert last("requirements")["qualification"] == "unresolved"
            raw = next(e["data"] for e in t["events"] if e["kind"] == "receive")
            assert raw["role"]["kind"] == "draft" and raw["finish"] == "stop"
            match = resolve(
                t["request"]["goal"],
                [f["path"] for f in t["files"]],
                last("draft")["fields"],
                raw["content"],
            )
            found.append(dict(id=key, expected=expected, match=match))
    return found


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 5:
        raise SystemExit(
            "python -m benchmarks.reconcile_results public|SEALED_DIRECTORY BASE_JSONL NEW_JSONL NEW_REPORT"
        )
    folder = None if sys.argv[1] == "public" else Path(sys.argv[1])
    with Path(sys.argv[2]).open() as a, Path(sys.argv[3]).open() as b:
        result = score(folder, map(json.loads, a), map(json.loads, b))
    if not folder:
        result["archived"] = diagnostic()
        result["passed"] &= all(r["expected"] == r["match"].get("name") for r in result["archived"])
    with Path(sys.argv[4]).open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(result["counts"], result["passed"])
