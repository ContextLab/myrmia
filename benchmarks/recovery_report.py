"""Check the saved first-use comparison offline. Does not issue requests or open state."""

from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "plans/allocation/first-use-results"


# Independent of the browser traces. Pin the observed commands, terminal streams,
# timings and reopening comparisons after checking them against the private captures.
OPERATOR_RECORDS = {
    "M1": "ed7cd3fb3a8c1056b8993dc958203261be0985b0ddc63f787712152356bcda70",
    "M2": "1a954ceb1b91dfe20e3aff355a477e8b92821c2f078057bc7e3810df27f53920",
    "M3": "7933e181ad2b49d6b65971cf13b9c96d32ad8e4b8be33e0dfa4fa1f7dbaaaac4",
    "F1": "bdac3537082a5fd8e193b16a3d9bec8125d2ccfebd02aea4ad42fc34d46ae905",
    "F2": "600224fa9dbdac95b521fa54d567e37f46074bd24ef1180fa2383f868266e3b2",
    "F3": "921e93a5ae598662d7fc1ecc6c1dd8c8c269d85d2c5faa0bc092e0a2797f37ac",
}


def digest(data):
    return sha256(data).hexdigest()


def verify(code, row, case, model):
    trace = row["trace"]
    events = trace["events"]

    def records(kind):
        return [event["data"] for event in events if event["kind"] == kind]

    request = trace["request"]
    assert request["goal"] == case["prompt"]
    options = request["options"]
    assert options["sole_model"] and options["plan"] and not options["allow_cloud"]
    assert options["format"] == "auto" and options["queue_only"]
    assert (options["max_calls"], options["deadline"]) == (16, "10m")
    assert {f["path"]: f["body"] for f in row["inputs"]} == case["files"]
    for f in row["inputs"] + row["files"]:
        assert digest(f["body"].encode()) == f["sha256"]
    sends = records("send")
    ledger = trace["balance"]
    usage = row["usage"]
    recovery = row["recovery"]
    observations = [row["entry"], row["initial"], recovery]
    assert digest(json.dumps(observations, sort_keys=True).encode()) == OPERATOR_RECORDS[code]
    assert len(set(recovery["matching_parsed_traces"])) == 5
    first, *followups = row["initial"]
    argv = row["entry"][0]
    if code.endswith("2"):
        assert "submit_prompt" in row["entry"][1] and not followups
        lines = first["stdout"].splitlines()
        assert lines[0] == trace["run_id"] and lines[-1] == trace["run"]["status"]
        assert first["exit"] == 0
    else:
        assert argv[3:6] == ["ask", request["goal"], "--queue"]
        if code.endswith("3"):
            assert first["exit"] == 1 and not followups
            assert argv[-2:] == ["--input", "minutes.txt"]
            assert records("error")[0]["message"] in first["stderr"]
            assert trace["id"] in first["stderr"]
        else:
            (wait,) = followups
            assert first["exit"] == 0 and first["stdout"].strip() == trace["run_id"]
            assert row["entry"][1][-2:] == ["wait", trace["run_id"]]
            assert wait["exit"] == 1 and wait["stdout"].strip() == trace["run"]["status"]
            assert trace["run"]["error"] in wait["stderr"]
            assert trace["pending"][0]["question"] in wait["stderr"]
    desktop, phone = recovery["downloaded_traces_sha256"]

    # JSON.stringify emitted whole numbers such as 0.0 as integers in these downloads.
    # This reproduces the six files here, not a general JavaScript serializer.
    def browser_number(text):
        value = float(text)
        return int(value) if value.is_integer() else value

    normalized = json.loads(json.dumps(trace), parse_float=browser_number)
    assert desktop == phone == digest(json.dumps(normalized, ensure_ascii=False, indent=2).encode())
    assert recovery["originals"] == [
        dict(path=f["path"], matching_sha256=f["sha256"]) for f in row["inputs"]
    ]
    assert len(row["notes"]) == 3 + len(sends)
    assert len(sends) == ledger["dispatched"] == ledger["recorded"]
    assert not ledger["discrepancies"] and not ledger["held"] and not ledger["without_reply"]
    assert not usage["estimated_usd"] and not usage["unpriced_calls"]
    for s, r, u in zip(sends, records("receive"), usage["calls"], strict=True):
        assert s["call"] == r["call"] == u["call"]
        assert s["payload"]["model"] == r["model"] == u["model"] == model
        assert r["identity"] == "match"
        assert r["usage"]["prompt_tokens"] == u["input_tokens"]
        assert r["usage"]["completion_tokens"] == u["generated_tokens"]
        messages = "\n".join(m["content"] for m in s["payload"]["messages"])
        assert case["prompt"] in messages
        assert all(json.dumps(text) in messages for text in case["files"].values())
    for sample, call in zip(records("service"), usage["calls"], strict=True):
        assert sample["call"] == call["call"] and sample["elapsed_s"] == call["service_s"]
    for field in ("input_tokens", "generated_tokens"):
        assert sum(u[field] for u in usage["calls"]) == usage[field]
    manifest = trace["result_manifest"]
    current = manifest["publication"]
    assert bool(current) == bool(row["files"]) == (code == "M2")
    if code.endswith("3"):
        assert trace["status"] == "stopped" and trace["run_id"] is None
        assert not sends and not records("limits") and ledger["ceiling"] is None
        assert records("error")[0]["type"] == "FileNotFoundError"
        assert "minutes.txt" in records("error")[0]["message"]
        assert not trace["run_events"] and not manifest["candidates"] and not row["grades"]
    else:
        assert records("limits") == [dict(calls=16, deadline=trace["created"] + 600)]
        assert abs(trace["run"]["deadline"] - trace["created"] - 600) < 0.001
        assert ledger["ceiling"] == 16 and ledger["uncommitted"] == 16 - len(sends)
        assert len(sends) == (3 if current else 2)
        assert case["destination"] in records("receive")[0]["content"]
        assert len(row["grades"]) == 2
        for grade in row["grades"]:
            assert grade["content"] == bool(current) and not grade["path"] and not grade["full"]
        if current:
            (file,) = row["files"]
            (copy,) = recovery["current_files"]
            assert current["files"] == [file["path"]] == [copy["reference"]]
            assert current["current"] and current["task"] == trace["run"]["root_task_id"]
            assert file["body"] == records("receive")[1]["content"]
            assert file["path"].split("/", 2)[2] == "response.txt" != case["destination"]
            assert copy["browser_names"] == ["response.txt"] * 2
            assert copy["sha256_in_read_order"] == [file["sha256"]] * 5
        else:
            assert trace["pending"] and trace["run"]["status"] == "failed"
            assert not manifest["candidates"]
    elapsed = row["initial"][-1]["end"] - row["initial"][0]["start"]
    service = usage["recorded_service_s"]
    assert service == (sum(s["elapsed_s"] for s in records("service")) if sends else None)
    assert 0 <= (service or 0) <= elapsed
    assert row["initial"][0]["start"] <= trace["created"] <= row["initial"][-1]["end"]
    print(
        code,
        len(sends),
        usage["input_tokens"],
        usage["generated_tokens"],
        round(elapsed, 3),
        round(service, 3) if service is not None else None,
        ledger["uncommitted"],
    )


def main():
    if not __debug__:
        raise SystemExit("Use Python without -O to run the checks.")
    html = (ROOT / "walkthrough.html").read_text(encoding="utf8")
    data = json.loads(html.split('id="observation">', 1)[1].split("</script>", 1)[0])
    raw = (ROOT.parent / "recovery-cases.json").read_bytes()
    assert data["freeze"]["cases"] == digest(raw)
    assert data["freeze"]["packet"] == digest((ROOT / "operator.txt").read_bytes())
    cases = json.loads(raw) + [
        dict(prompt="Summarize the decisions in minutes.txt for me.", files={})
    ]
    assert set(data["rows"]) == {op + n for op in "MF" for n in "123"}
    assert data["model"] == "qwen4:35b-a3b-dflash2-nvfp4"
    print("Case Calls Input Generated Elapsed_s Service_s Calls_left")
    for code, row in data["rows"].items():
        verify(code, row, cases[int(code[-1]) - 1], data["model"])


if __name__ == "__main__":
    main()
