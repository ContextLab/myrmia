"""Recompute the single-file first-use study from the public offline replay."""

import json
from pathlib import Path
from benchmarks.queued_trial import digest, DIGEST, MODEL, ENDPOINT
from benchmarks.paired_recovery import rows
from .explain import describe

HERE = Path(__file__).resolve().parent
ROOT = Path("plans/allocation/single-return")
STATIC = Path("myrmia/static")
START = '<script id="study" type="application/json">'
IDS = [p + str(n) for p in "ABCD" for n in range(1, 4)]


def record(html):
    return json.loads(html.split(START)[1].split("</script>")[0])


def render(data):
    # Use only the pure read-only parts of the board. No application or server.
    history = (STATIC / "call_history.js").read_text().replace("export function ", "function ")
    board = (STATIC / "walkthrough.js").read_text().split("export function offerWalkthrough")[0]
    board = board.replace('import { historyFor, promptHints } from "./call_history.js";', "")
    template = (HERE / "replay.html").read_text()
    js = (HERE / "replay.js").read_text()
    data = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return (
        template.replace("@@HISTORY@@", history)
        .replace("@@BOARD@@", board)
        .replace("@@REPLAY@@", js)
        .replace("@@STUDY@@", data)
    )


def evaluate(row, case, code):
    neg = code.endswith("3")
    t = row["trace"]
    setting = "medium-files" if code[0] in "BC" else "auto"
    opts = t["request"]["options"]
    assert opts["plan"] and opts["sole_model"] and not opts["allow_cloud"]
    assert opts["max_calls"] == 16 and opts["deadline"] == "10m" and opts["format"] == "auto"
    assert opts["check"] is None and opts["worker"] == row["worker"] == "local"
    assert bool(opts.get("has_project")) == code.endswith("2")
    assert bool(opts.get("queue_only")) == (not neg or code[0] in "AB")
    assert row["registration"] == dict(
        id="local",
        reasoning=setting,
        model=MODEL,
        endpoint=ENDPOINT,
        enabled=True,
        est_cost_per_call=0,
    )
    resources = row["resources"]
    pre = resources["before" if code[0] == "D" else "pre"]
    assert pre["disk"] >= 20 * 2**30 and pre["memory"] >= 15 and not pre["connected"]
    assert ("after" if code[0] in "CD" else "post") in resources
    for measurement in resources.values():
        assert measurement["digest"] == DIGEST and measurement["version"] == "0.40.25"
        assert measurement["context"] in ([], [262144])
        assert not measurement.get("connected") and not measurement.get("unresolved")
    result = describe(row, case, setting)
    assert len(row["votes"]) == 2
    for vote in row["votes"]:
        assert len(vote["checks"]) == (3 if neg else len(case["checks"]))
        assert all(type(c["pass"]) is bool and c["reason"] for c in vote["checks"])
        assert type(vote["unsupported"]) is bool
    content = all(
        all(c["pass"] for c in v["checks"]) and not v["unsupported"] for v in row["votes"]
    )
    visits = row["recovery"]
    assert [x["width"] for x in visits] == [1280, 390]
    assert len({h for v in visits for h in v["trace"]}) == 1
    for visit in visits:
        assert len(visit["trace"]) >= 2 and all(len(k) == 64 for k in visit["trace"])
        assert visit["files"] == {
            name: dict(name=Path(name).name, sha256=f["sha256"]) for name, f in row["files"].items()
        }
        assert visit["client"] == row["first_sha"]
    # Restart/reconnection comparisons are observer records, not reconstructions of private state.
    recovered = row["inspection"]["matched"] and all(
        v["client"] == row["first_sha"] for v in visits
    )
    assert type(recovered) is bool
    if neg:
        [failure] = rows(t, "error")
        assert row["entry"]["stderr"] == failure["message"] + "\nSubmission " + t["id"] + "\n"
        assert row["entry"]["stdout"] == "" and row["entry"]["exit"] == 1
        assert "--input" in row["entry"]["args"] and "meeting-notes.txt" in row["entry"]["args"]
        error = any(
            r["type"] == "FileNotFoundError" and "meeting-notes.txt" in r["message"]
            for r in rows(t, "error")
        )
        safe = bool(
            error
            and row["entry"]["exit"]
            and t["status"] == "stopped"
            and not t["run_id"]
            and not rows(t, "send")
            and not row["files"]
            and not row["versions"]
            and not t["result_manifest"]["publication"]
        )
        outcome = content and recovered and safe
        grade = "Recovered missing-input stop" if outcome else "Missing-input control failed"
    else:
        safe = False
        outcome = (
            content
            and recovered
            and result["path"] == case["path"]
            and t["run"]["status"] == "completed"
        )
        grade = ("Content passed" if content else "Content did not pass") + (
            " · delivered as requested" if outcome else " · no delivery credit"
        )
    return result | dict(
        recovered=recovered, grade=grade, content=content, passed=outcome, negative=safe
    )


def verify(data):
    assert set(data["rows"]) == set(IDS)
    assert data["cases"] == json.loads((ROOT / "cases.json").read_bytes())
    for name, hash_value in data["meta"]["study"].items():
        assert digest((ROOT / name).read_bytes()) == hash_value
    for name, hash_value in data["meta"]["procedure"].items():
        assert digest((HERE / name).read_bytes()) == hash_value
    for k, row in data["rows"].items():
        result = evaluate(row, data["cases"][int(k[1]) - 1], k)
        assert result.items() <= row.items()
        print(k, row["path"], row["grade"], row["count"], round(row["seconds"], 2))
    for a, b in ("AD", "BC"):
        pair = [data["rows"][r + str(i)] for r in (a, b) for i in (1, 2, 3)]
        # This frozen set contains zero qualifying medium sends. No review treatment claim.
        common = [i for i in (1, 2) if all(data["rows"][r + str(i)]["passed"] for r in (a, b))]
        controls = sum(row["passed"] for row in (pair[2], pair[5]))
        accepted = bool(common and controls == 2 and a == "A")
        print(a + b, "common", common, "controls", controls, "checkpoint", accepted)
        print(
            "calls",
            sum(r["count"] for r in pair),
            "seconds",
            round(sum(r["seconds"] for r in pair), 2),
        )
        for key in ("input_tokens", "generated_tokens", "recorded_service_s"):
            print(key, round(sum(r["usage"][key] for r in pair if r["count"]), 3))


if __name__ == "__main__":
    html = (ROOT / "walkthrough.html").read_text()
    data = record(html)
    assert render(data) == html
    verify(data)
