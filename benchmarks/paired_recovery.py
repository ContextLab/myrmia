"""Replay the paired delivery observations offline, without any model or private state."""

from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation/paired-return"
MODEL = "qwen4:35b-a3b-dflash2-nvfp4"
DIGEST = "43527c09f44fa6a1a93595f6f666bdd36de03411cb3eee8848dfc8c6f6087b56"
PASSES = ("MO", "FO", "MC", "FC")
IDS = tuple(p + str(n) for p in PASSES for n in range(1, 7))


# Canonical snapshots link each operator record to its two audited ballots.
# The independent browser downloads use the board's JavaScript serialization.
OBSERVATIONS = {
    "MO1": "0b5f74c56d8b3b6d07ca1fa8ee54598f5b755fa82fa70f3eb59a5222d1ec49b6",
    "MO2": "8f0a2b706fb6670a411ed2eb7373408468d3f563b3ae30a241189a2bd9fcd3e7",
    "MO3": "4a8c8b3483c7c77b78c7eae4bf4ade44dcdb9a76e06a2ca62f8eb845422ad45d",
    "MO4": "d914b2932f100040e965fb36329fb21bfb2ea27ff8ec17869e3087836f9f8467",
    "MO5": "e08bdb62799d901f5fb285edeec98d5f33d0f5bda504011055fee3002fd7be9c",
    "MO6": "90a71dedcd829d2f89fa9e4e8731bb7c557cfcb559891146c967286b4de10e14",
    "FO1": "6f8194b5ff29474cbab1811ba5c9645330a5a28d77d3e0364c05b73fdbcc7bdd",
    "FO2": "4a5658bfc30a6527aeaa79101410be7533a124342686a29717be174277cc00be",
    "FO3": "92aa51ddcf5083bb88e8bba708c23d0db968094bf8de9332213bc9d2c6bae2d3",
    "FO4": "dab45ea8502038631af7d8deca876a9e20130c9bd9f3d8c322127da431f63390",
    "FO5": "5932d2cf590306e2443fbf111160a05d3e6dcdcd0825baa91a05bef5615479cf",
    "FO6": "5ed0b689f3ce64c53087501d38818c779cf2f4a13709289ca7b7877fe5a62326",
    "MC1": "ea4a1be9e00299f96ad9bc8a8f2272873d640e3174202bde12563b4e1c3bc4da",
    "MC2": "f3d092df6414472b04745fa74c7e66aedaefac2fd8309c07678d4c37f9c33d43",
    "MC3": "7696d7d7468cddd57b080044143a2669c1ed22deb46b3689fdf1f525080651d5",
    "MC4": "6f659ae7d72c9a11cff5428f9d0b75b04cfc4610baa5a738f1b161d41315545e",
    "MC5": "02ba03711eb99ab687c8f8097f381ef3921ed2deb40705e8c5d5161bf402b233",
    "MC6": "5f2028d0569003277b0b734fb766cf2f7dce6274b9992f2c3f10dd09b51dd268",
    "FC1": "50de95f5efbf3d350020bbd199f85d2769f70a47a6095f3f0bc619739ff87214",
    "FC2": "7e36a08d68792498ed9414c4a44d2736c286382742151d34306d54c05d7afc6e",
    "FC3": "acfbcb8b952fef788efba0f15e5fff83b4ba3fff5b653b9dcfca54e524a7b514",
    "FC4": "8a87093cde52f0711774589e01dc28db366fd5420c13e9315ceb0bbedacbdf33",
    "FC5": "551d202fbf846617e5d872481124a8cc79eee15ff776db292609b402fcdb3153",
    "FC6": "34f3e08c4b49ceb88823a10a8c7383bfb331d53d0c9391117162148b8df81854",
}


def record():
    html = (ROOT / "walkthrough.html").read_text()
    return json.loads(
        html.split('<script type="application/json" id="observation">')[1].split("</script>")[0]
    )


def rows(trace, kind):
    return [e["data"] for e in trace["events"] if e["kind"] == kind]


def verify_recovery(row, case):
    trace = row["trace"]
    assert trace["request"]["goal"] == case["prompt"]
    inputs = row["inputs"]
    files = row["files"]
    assert len(inputs) == len(case["files"])
    assert {f["path"]: f["body"] for f in inputs} == case["files"]
    for f in inputs + files:
        assert sha256(f["body"].encode()).hexdigest() == f["sha256"]
    assert {e["path"]: e["sha256"] for e in trace["files"]} == {
        e["path"]: e["sha256"] for e in inputs
    }
    pub = trace["result_manifest"]["publication"]
    references = [f["reference"] for f in files]
    assert references == (pub["files"] if pub and pub["current"] else [])
    assert len(set(references)) == len(files)
    for f in files:
        assert f["reference"] == f"artifacts/{pub['version']}/{f['path']}"
    recovery = row["recovery"]
    assert recovery["cli_matches"]
    assert [v["width"] for v in recovery["visits"]] == [1280, 390]
    for visit in recovery["visits"]:
        assert visit["trace_matches"] and visit["reopened_sources"] == [f["sha256"] for f in inputs]
        for stored, copy in zip(files, visit["files"], strict=True):
            assert stored["path"] == copy["path"]
            assert stored["sha256"] == copy["reopened"] == copy["download"]
            assert copy["filename"] == Path(stored["path"]).name


def verify_calls(row):
    t = row["trace"]
    options = t["request"]["options"]
    assert options["sole_model"] and options["plan"] and not options["allow_cloud"]
    assert options["format"] == "auto" and (options["max_calls"], options["deadline"]) == (
        16,
        "10m",
    )
    assert set(row["metadata"]) == {"before", "after"}
    for info in row["metadata"].values():
        assert info["version"] == "0.40.25" and info["installed"] == DIGEST
        if info["active"]:
            assert info["active"] == [dict(name=MODEL, digest=DIGEST, context_length=262144)]
    ledger = t["balance"]
    assert not ledger["discrepancies"] and not ledger["held"] and not ledger["without_reply"]
    assert not rows(t, "not_sent") and not rows(t, "transport_error")
    sends = rows(t, "send")
    assert len(sends) == ledger["dispatched"] == ledger["recorded"] <= 16
    usage = row["usage"]
    assert not usage["estimated_usd"] and not usage["unpriced_calls"]
    if not rows(t, "limits"):
        assert t["status"] == "stopped" and not t["run_id"] and not sends and not row["files"]
        [error] = rows(t, "error")
        if row["code"][-1] == "3":
            assert error["type"] == "FileNotFoundError" and "agenda.txt" in error["message"]
        else:
            assert row["code"][1:] == "C4" and error["type"] == "ValueError"
        assert not rows(t, "limits") and ledger["ceiling"] is None
    else:
        [worker] = rows(t, "selected")
        assert worker["model"] == MODEL and worker["endpoint"] == "http://127.0.0.1:11434/v1"
        assert worker["adapter"] == "openai" and worker["reasoning"] == "auto"
        assert (
            worker["sole_model"] and not worker["allow_cloud"] and not worker["est_cost_per_call"]
        )
        assert rows(t, "limits") == [dict(calls=16, deadline=t["created"] + 600)]
        assert ledger["ceiling"] == 16 and ledger["uncommitted"] == 16 - len(sends)
        if t["run"]:
            assert t["run"]["deadline"] <= t["created"] + 600.001
    for e in t["events"]:
        if e["kind"] in ("send", "response"):
            assert t["created"] <= e["ts"] <= t["created"] + 600
    call_ids = [s["call"] for s in sends]
    assert len(set(call_ids)) == len(sends)

    def by_call(items):
        assert sorted(a["call"] for a in items) == sorted(call_ids)
        return {a["call"]: a for a in items}

    receipts = by_call(rows(t, "receive"))
    service = by_call(rows(t, "service"))
    charges = by_call(usage["calls"])
    for s in sends:
        receipt = receipts[s["call"]]
        charge = charges[s["call"]]
        assert receipt["model"] == s["payload"]["model"] == charge["model"] == MODEL
        assert receipt["identity"] == "match"
        assert receipt["usage"]["prompt_tokens"] == charge["input_tokens"]
        assert receipt["usage"]["completion_tokens"] == charge["generated_tokens"]
        assert receipt["usage"]["prompt_tokens_details"]["cached_tokens"] == charge["cached_input"]
        assert service[s["call"]]["elapsed_s"] == charge["service_s"]
    assert sum(c["service_s"] for c in charges.values()) == (usage["recorded_service_s"] or 0)
    for key in ("input_tokens", "generated_tokens"):
        assert sum(c[key] for c in charges.values()) == usage[key]
    return len(sends)


def verify_choice(row, case, handoff):
    t = row["trace"]
    confirm = row["code"][1] == "C"
    assert bool(t["request"]["options"].get("confirm_delivery")) == confirm
    assert (t["created"] > handoff) == confirm
    pause = row["pause"]
    ids = [s["call"] for s in rows(t, "send")]
    segments = t["segments"]
    if not pause:
        assert not rows(t, "response") and not row["issued"]
        assert len(segments) == 1 and segments[0]["calls"] == ids
        if confirm:
            assert not ids and not rows(t, "requested_files") and not row["files"]
        return
    assert confirm and pause["id"] == t["id"] and pause["request"] == t["request"]
    assert pause["status"] == "awaiting_delivery" and not pause["run"] and not pause["results"]
    assert not rows(pause, "send") and not rows(pause, "requested_files")
    assert pause["events"] == t["events"][: len(pause["events"])]
    assert rows(pause, "limits") == rows(t, "limits")
    [question] = pause["pending"]
    assert question["decision_kind"] == "delivery" and question["origin"] == "harness"
    assert question["scope"]["goal"] == case["prompt"]
    assert sorted(question["scope"]["inputs"]) == sorted(case["files"])
    assert [s["kind"] for s in segments] == ["initial", "delivery"]
    assert not segments[0]["calls"] and segments[1]["calls"] == ids
    [response] = rows(t, "response")
    boundary = t["events"][len(pause["events"])]
    assert boundary["kind"] == "response" and boundary["data"] == response
    issue = row["issued"]
    assert issue["submission"] == t["id"] and issue["question"] == question["id"] == response["id"]
    assert pause["events"][-1]["ts"] <= issue["time"] <= boundary["ts"] <= t["created"] + 600
    if isinstance(case["choice"], dict):
        assert response["denied"] and response["answer"] == case["choice"]["deny"]
        assert not ids and not t["run"] and not t["results"] and not rows(t, "requested_files")
        assert t["status"] == "stopped" and not t["pending"]
    else:
        assert not response["denied"] and json.loads(response["answer"]) == case["choice"]
        [target] = rows(t, "requested_files")
        assert target["confirmed"] and target["filenames"] == case["choice"]
        assert target["answer_only"] == (not case["choice"])
        assert any(e["id"] == question["id"] for e in rows(t, "applied"))


def score(row, case):
    """A complete pass requires independent agreement on content and delivery."""
    case_id = row["code"][-1]
    assisted = row["code"][1] == "C"
    paths = [f["path"] for f in row["files"]]
    expected = case["choice"]
    if case_id in "36":
        exact = not paths
    elif case_id == "5":
        exact = paths == ["response.txt"]
    else:
        exact = paths == expected
    a, b = row["grades"]
    agree = all(a[k] == b[k] for k in ("content", "paths", "full"))
    full = agree and all(a[k] for k in ("content", "paths", "full")) and exact
    if case_id == "5":
        full = full and row["display"] == "interface returned answer"
    if assisted and case_id in "1245":
        full = full and bool(row["pause"]) and bool(row["issued"])
    return dict(content=a["content"] and b["content"], paths=exact, full=full, agree=agree)


def verify(data):
    cases = json.loads((ROOT / "cases.json").read_text())
    assert data["cases"] == cases and len(cases) == 6
    assert set(data["rows"]) == set(IDS)
    assert data["packets"] == {
        k: (ROOT / name).read_text() for k, name in (("O", "ordinary.txt"), ("C", "confirm.txt"))
    }
    freeze = data["freeze"]
    handoff = freeze["handoff"]
    for name in ("maintainer-ordinary", "independent-ordinary"):
        entry = handoff["archives"][name]
        assert entry == freeze["archives"][name] and entry["time"] <= handoff["time"]
    assert all(sha256((ROOT / p).read_bytes()).hexdigest() == h for p, h in freeze["study"].items())
    results = {}
    seen = set()
    for code in IDS:
        row = data["rows"][code]
        assert row["code"] == code
        assert sha256(json.dumps(row, sort_keys=True).encode()).hexdigest() == OBSERVATIONS[code]
        case = cases[int(code[-1]) - 1]
        t = row["trace"]
        assert t["id"] not in seen
        seen.add(t["id"])
        assert row["first"] and row["entry"] in row["first"] and row["start"] <= row["end"]
        verify_recovery(row, case)
        calls = verify_calls(row)
        verify_choice(row, case, handoff["time"])
        assert len(row["notes"]) == 3 + calls + 2 * bool(row["pause"])
        for g in row["grades"]:
            assert g["id"] not in seen and g["reason"]
            seen.add(g["id"])
        results[code] = score(row, case)
    return results


def summarize(data):
    verdicts = verify(data)
    for prefix in PASSES:
        group = [data["rows"][prefix + n] for n in "123456"]

        def passed(indices):
            return sum(verdicts[prefix + n]["full"] for n in indices)

        scores = [passed(ns) for ns in ("12", "124", "1245", "36")]
        usage = [r["usage"] for r in group]
        calls = [c for u in usage for c in u["calls"]]
        answered = [r for r in group if r["issued"] and r["code"][-1] in "1245"]
        yield dict(
            route=prefix,
            original=scores[0],
            named=scores[1],
            positive=scores[2],
            controls=scores[3],
            replies=len(answered),
            converted=sum(verdicts[r["code"]]["full"] for r in answered),
            calls=len(calls),
            inputs=sum(u["input_tokens"] for u in usage),
            cached=sum(c["cached_input"] for c in calls)
            if all(c["cached_input"] is not None for c in calls)
            else None,
            generated=sum(u["generated_tokens"] for u in usage),
            service_seconds=round(sum(u["recorded_service_s"] or 0 for u in usage), 3),
            observed_seconds=round(sum(r["end"] - r["start"] for r in group), 3),
            local_usd=sum(u["estimated_usd"] for u in usage),
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Verification requires Python assertions enabled.")
    for result in summarize(record()):
        print(json.dumps(result))
