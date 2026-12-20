"""Audit public matched call records offline. No inference or access to original state."""

import hashlib
import json
import re
from html import unescape
from pathlib import Path


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def check_rechecks(row, label):
    """Link each recorded recheck to the drafts actually visible at that send."""
    contracts = {
        e["detail"]["review"]: e["detail"]
        for e in row["review_events"]
        if e["kind"] == "review_contract"
    }
    checks = {
        e["detail"]["attempt"]: e["detail"] for e in row["review_events"] if e["kind"] == "check"
    }
    writers = {
        c["attempt"]: c["public_reply"].replace("\r\n", "\n").replace("\r", "\n")
        for c in row["calls"]
        if c["role"] in ("solve", "repair", "integrate") and c.get("public_reply")
    }
    published = [
        e["detail"]["attempt"] for e in row["review_events"] if e["kind"] == "artifact_published"
    ]
    assert len(published) == int(row["outcome"] == "returned")
    for winner in published:
        assert writers[winner] == row["returned"] and checks[winner]["passed"] is True
    failed = []
    reviewed = []
    for call in row["calls"]:
        messages = "\n".join(m["content"] for m in call["messages"])
        assert row["prompt"] in messages
        for source in row["arguments"].get("files", {}).values():
            assert json.dumps(source, ensure_ascii=False) in messages
            if call["role"] != "draft":
                assert source in messages
        if call["role"] != "verify":
            assert not call["prior_drafts"]
            continue
        assert "Tentative planner suggestions only" not in messages
        contract = contracts[call["attempt"]]
        attempt = call["attempt"].removesuffix("-review")
        reviewed.append(attempt)
        check = checks[attempt]
        assert writers[attempt] in messages
        assert contract["failures"] == failed
        for earlier in failed:
            assert checks[earlier]["evidence"] in messages
        if check["passed"] is not None:
            assert check["evidence"] == call["public_reply"].strip()
        assert {True: "PASS", False: "FAIL", None: "NO VERDICT"}[check["passed"]] == check[
            "verdict"
        ]
        if check["passed"] is False:
            failed.append(attempt)
        if label == "reference":
            assert not call["prior_drafts"] and "Earlier drafts by review number" not in messages
            continue
        assert digest(writers[attempt]) == contract["answer_sha256"]
        drafts = call["prior_drafts"] or []
        assert [item["attempt"] for item in drafts] == contract["failures"]
        for number, item in enumerate(drafts, 1):
            earlier = item["attempt"]
            assert item["number"] == number and checks[earlier]["passed"] is False
            present = (
                json.dumps(dict(review=number, draft=writers[earlier]), ensure_ascii=False)
                in messages
            )
            assert present == (item["status"] == "included")
    assert reviewed == list(checks)
    assert [a + "-review" for a in reviewed] == list(contracts)


def audit(path):
    default_planning = path.parent.name == "recheck-results"
    data = json.loads(path.read_text(encoding="utf-8"))
    evidence = data["preflight"]
    rows = data["records"]
    reference, candidate = rows[:4], rows[4:]
    assert len(reference) == len(candidate) == 4
    assert evidence["build"] != evidence["reference"]
    assert (
        digest("".join(r["prompt"] + "\n" for r in reference)) == evidence["sha256"]["timing.txt"]
    )
    assert (
        digest("".join(r["rubric"] + "\n" for r in reference) + data["scoring"] + "\n")
        == evidence["sha256"]["dev/criteria.txt"]
    )
    seen = set()
    for i, (before, after) in enumerate(zip(reference, candidate), 1):
        page = (path.parent / f"clock{i:02}.html").read_text(encoding="utf-8")
        assert [
            unescape(text) for text in re.findall(r"<blockquote>(.*?)</blockquote>", page, re.S)
        ] == [before["prompt"]]
        downloads = re.findall(r"<template>(.*?)</template>", page, re.S)
        assert [json.loads(unescape(text)) for text in downloads] == [before, after]
        for key in ("prompt", "rubric", "id", "files", "worker_metadata"):
            assert before[key] == after[key], (i, key)
        for label, row in (("reference", before), ("candidate", after)):
            assert row["build"] == evidence["reference" if label == "reference" else "build"]
            assert row["arm"] == label + "-strict"
            frozen = data["frozen"][row["arm"]]
            assert frozen["order"][i - 1] == row["id"]
            assert frozen["observers"]["timing.py"] == evidence["sha256"]["dev/timing.py"]
            assert row["outcome"] == row["first_stop"]["status"]
            args = row["arguments"]
            assert row["prompt"] == args["prompt"]
            assert digest(row["prompt"]) == row["request_sha256"] == row["original_sha256"]
            assert args["sole_model"] and row["sole_model"]
            diagnostic = not default_planning and i <= 2
            assert args.get("plan", True) == (not diagnostic)
            assert args.get("deadline", "10m") == (120 if diagnostic else "10m")
            assert args.get("max_calls", 16) == (2 if diagnostic else 16)
            assert set(args.get("files", {})) == {file["path"] for file in row["files"]}
            assert len(row["files"]) == int(i == 4)
            for file in row["files"]:
                assert (
                    digest(args["files"][file["path"]])
                    == file["sha256"]
                    == evidence["sha256"][file["path"]]
                )
            (limits,) = row["limits"]
            assert limits["calls"] == (2 if diagnostic else 16)
            assert limits["deadline"] - row["submission_created"] == (120 if diagnostic else 600)
            calls = row["calls"]
            assert len(calls) == row["event_counts"].get("send", 0) <= args.get("max_calls", 16)
            assert sum("public_reply" in c for c in calls) == row["event_counts"].get("receive", 0)
            for call in calls:
                messages = "\n".join(m["content"] for m in call["messages"])
                assert row["rubric"] not in messages and data["scoring"] not in messages
                if path.parent.name == "independent-results":
                    assert row["prompt"] in messages
                    if i == 4:
                        source = args["files"]["export.txt"]
                        # The planner sees a JSON preview. Later calls also get inline text.
                        assert json.dumps(source, ensure_ascii=False) in messages
                        if call["role"] != "draft":
                            assert source in messages
                    if label == "candidate" and call["role"] == "verify":
                        assert "Tentative planner suggestions only" not in messages
                        for event in row["decisions"]:
                            if event["kind"] == "owner_suggestion":
                                hint = {k: event[k] for k in ("instructions", "check")}
                                assert (
                                    json.dumps(hint, ensure_ascii=False, separators=(",", ":"))
                                    not in messages
                                )

                assert call["call_id"] not in seen and call["messages"]
                seen.add(call["call_id"])
                assert call["model"] == "Qwen4-35B-A3B-Q4_K_M.gguf"
                payload = dict(
                    model=call["model"], messages=call["messages"], **call["payload_options"]
                )
                assert (
                    digest(json.dumps(payload, indent=2, ensure_ascii=False))
                    == call["payload_sha256"]
                )
                assert (
                    call["combined_request"]
                    == payload["max_tokens"]
                    == call["generation"]["combined_limit"]
                )
                if "public_reply" in call:
                    assert call["identity"] == "match" and call["reported"] == call["model"]
                    assert call["estimated_usd"] == 0
                    usage = call["usage"]
                    assert (
                        usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]
                    )
                    assert (
                        call["visible_estimate"] + call["remainder_estimate"]
                        == usage["completion_tokens"]
                    )
            if default_planning:
                check_rechecks(row, label)
            if row["outcome"] == "returned":
                assert row["reopened"] and row["returned"] == row["first_stop"]["text"]
                assert digest(row["returned"]) in {x["sha256"] for x in row["candidates"]}
            print(i, label, row["outcome"], " ".join(call["role"] for call in calls))
    print(len(rows), "starts,", len(seen), "sends checked")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    root = Path(__file__).resolve().parents[1] / "plans/allocation"
    for folder in ("answer-results", "independent-results", "recheck-results"):
        print(folder)
        audit(root / folder / "observations.json")
