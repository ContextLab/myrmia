"""Check the twenty-task report without model access. Run with assertions enabled."""

import hashlib
import json
import sys
from pathlib import Path
from observe import ENDPOINT, digest, direct_payload, read
from report import ROOT, harness_calls, page


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def check_run(case, arm, row, freeze, *, check_counts=True, timeouts=()):
    direct = arm == "direct"
    m = freeze["model"]
    first = row["first"]
    setup = row["setup"]
    assert setup["model"] == m and setup["build"] == freeze["builds"].get(arm)
    assert first["seconds"] >= 0
    assert row["note"] and len(row["grades"]) == 2
    if direct:
        assert row["args"] == direct_payload(case, m)
        assert not row["artifacts"]
        assert first["status"] == "returned" and first["model"] == m
        assert [e["data"] for e in row["events"]] == [row["args"], first]
        assert len(row["calls"]) == 1
        c = row["calls"][0]
        assert c["usage"] == first["usage"] and c["finish"] == first["finish"]
        assert c["payload"] == row["args"] and c["reply"] == first.get("text")
    else:
        args = row["args"]
        assert args == dict(
            prompt=case["prompt"],
            worker=args["worker"],
            sole_model=True,
            **({"files": case["files"]} if case["files"] else {}),
        )
        assert setup["request"]["goal"] == args["prompt"]
        assert {f["path"]: f["sha256"] for f in setup["files"]} == {
            n: sha(s) for n, s in case["files"].items()
        }
        events = row["events"]

        def details(kind):
            return [e["data"] for e in events if e["kind"] == kind]

        (selection,) = details("selected")
        assert selection["model"] == m and selection["sole_model"]
        assert selection["worker"] == args["worker"] and selection["endpoint"] == ENDPOINT
        assert selection["reasoning"] == "auto"
        (limits,) = details("limits")
        assert limits["calls"] == 16
        assert abs(limits["deadline"] - setup["created"] - 600) < 0.01
        assert len(row["calls"]) <= 16
        for call, expected in zip(row["calls"], harness_calls(events), strict=True):
            assert all(call[k] == v for k, v in expected.items())
        for contract in details("run / review_contract"):
            rules = contract.get("answer_checks") or {}
            if rules.get("scope"):
                assert rules["version"] == (3 if arm == "reference" else 4)
                assert contract["answer_sha256"]
        for event in details("review_spacing"):
            assert arm == "candidate" and event["version"] == 4
            matches = [c for c in row["calls"] if c["attempt"] == event["review"]]
            assert matches and event["blank_lines"] > 0
            lines = matches[-1]["reply"].strip().split("\n")
            assert sum(not s.strip(" \t\r") for s in lines) == event["blank_lines"]
            assert matches[-1]["check"]["passed"] == event["passed"]
        if first["status"] == "returned":
            assert row["artifacts"] == [first["text"]]
            assert not details("error")
            final = row["calls"][-2]
            assert final["role"] in ("solve", "integrate", "repair")
            assert first["text"] == final["reply"]
            assert details("run / artifact_published")[-1]["attempt"] == final["attempt"]
        else:
            assert first["status"] == "exception" and not row["artifacts"]
            assert details("error") == [dict(type=first["type"], message=first["message"])]
        meter = setup["usage"]
        assert meter["estimated_usd"] == 0 and meter["reasoning_tokens"] is None
        if timeouts:
            assert {
                e["call"] for e in details("transport_error") if e.get("error") == "TimeoutError"
            } == set(timeouts)
            assert {c["id"] for c in row["calls"] if c["reply"] is None} == set(timeouts)
        for call, record in zip(row["calls"], meter["calls"], strict=True):
            assert call["id"] == record["call"]
            if call["id"] in timeouts:
                assert not any(e["call"] == call["id"] for e in details("receive"))
                assert any(
                    e["call"] == call["id"] and e["turn"] == "timeout" and not e["complete"]
                    for e in details("service")
                )
                assert record["input_tokens"] is None and record["generated_tokens"] is None
                continue
            assert record["input_tokens"] == call["usage"]["prompt_tokens"]
            assert record["generated_tokens"] == call["usage"]["completion_tokens"]
        for field in ("input_tokens", "generated_tokens"):
            assert meter[field] == (None if timeouts else sum(v[field] for v in meter["calls"]))
    for call in row["calls"]:
        assert call["note"]
        assert call["payload"]["model"] == m
        assert case["rubric"] not in str(call["payload"]["messages"])
        if timeouts and call["id"] in timeouts:
            assert all(
                call[k] is None
                for k in (
                    "reported",
                    "identity",
                    "reply",
                    "finish",
                    "usage",
                    "visible_estimate",
                    "remainder_estimate",
                )
            )
            continue
        assert call["reported"] == m and call["identity"] == "match"
        assert call["reply"] and call["finish"] == "stop" and call["usage"]
        if check_counts and (usage := call.get("usage")):
            assert usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]
            assert (
                call["visible_estimate"] + call["remainder_estimate"] == usage["completion_tokens"]
            )
    if check_counts:
        assert row["grade"] in {"Correct", "Wrong", "Question", "Absent"}
        assert (row["grade"] in {"Correct", "Wrong"}) == (first["status"] == "returned")
        assert (row["grade"] == "Question") == ("Decision required:" in first.get("message", ""))
        for assessment in row["grades"]:
            assert assessment["reason"] and assessment["finding"]
            for key in ("grade", "writers", "checks"):
                assert row[key] == assessment[key] or row.get("adjudication")
        assert len(row["checks"]) == sum(bool(c.get("check")) for c in row["calls"])


def audit():
    spec = read(ROOT / "freeze.json")
    data = read(ROOT / "observations.json")
    assert spec == data["freeze"]
    cases = read(ROOT / "cases.json")
    assert [c["id"] for c in cases] == list(range(1, 21))
    assert (
        digest(ROOT / "freeze.json")
        == "9c7df7bbbe8cb882f1595c359f12c0c7e010b2f5294f691a014a1e7b443f3c80"
    )
    requests = [{k: r[k] for k in ("id", "prompt", "files")} for r in cases]
    assert (
        sha(json.dumps(requests, ensure_ascii=False, indent=2)) == spec["hashes"]["requests.json"]
    )
    for arm, build in spec["builds"].items():
        assert sha(build + "\n") == spec["hashes"][arm + "/revision"]
    assert digest(ROOT / "protocol.txt") == spec["hashes"]["protocol.md"]
    for f in ("cases.json", "observe.py", "launch.py"):
        assert (
            digest((ROOT if f.endswith(".json") else Path(__file__).parent) / f)
            == spec["hashes"][f]
        )
    assert (ROOT / "index.html").read_text(encoding="utf-8") == page(data)
    assigned = {(i, b["arm"]): b["group"] for b in spec["order"] for i in b["ids"]}
    assert len(assigned) == sum(len(b["ids"]) for b in spec["order"]) == 60
    calls = 0
    previous = spec["utc"]
    for block in spec["order"]:
        for i in block["ids"]:
            run = data["cases"][i - 1]["runs"][block["arm"]]
            assert run["setup"]["started"] >= previous
            previous = run["setup"]["started"] + run["first"]["seconds"]
    for case, actual in zip(cases, data["cases"], strict=True):
        assert all(actual[k] == v for k, v in case.items())
        assert set(actual["runs"]) == {"direct", "reference", "candidate"}
        for j in (0, 1):
            assert sorted(r["grades"][j]["label"] for r in actual["runs"].values()) == [
                f"{case['id']:02}{label}" for label in "XYZ"
            ]
        for arm, row in actual["runs"].items():
            assert assigned[case["id"], arm] == row["setup"]["group"]
            check_run(case, arm, row, spec)
            calls += len(row["calls"])
    print(f"Checked {len(assigned)} starts and {calls} sends.")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable assertions")
    audit()
