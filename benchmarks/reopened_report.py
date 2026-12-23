"""Rebuild the unassisted single-file comparison without an inference service."""

from . import assignment_report, reopened_trial as study, route_report as shared
from .reopened_trial import OUT, ROOT, rows, trial, decode

HEAD = "76ddb724e29dfa2279ed578eb47bc2892ed7efd8"
STAMP = "5501bad49c468b1ea5bcbc614e146d218d83506447cc62b98546c5a63ca28a53"
PAGE = ROOT / "walkthrough.html"
render = assignment_report.render


def record():
    return decode(PAGE.read_text().split(assignment_report.START, 1)[1].split("</script>", 1)[0])


def drafts(data):
    """Attribute all sends by task and attempt, even when no public reply was retained."""
    result = {}
    for key, row in data["records"].items():
        t = row["trace"]
        root = (t["run"] or {}).get("root_task_id")
        calls = rows(t, "send")
        versions = {}
        for ref, link in data["scores"][key]["links"].items():
            slot = link["version"]

            def turns(attempt):
                return [
                    s["call"]
                    for s in calls
                    if s["role"].get("task") == link["task"] and s["role"].get("attempt") == attempt
                ]

            votes = []
            if link["task"] == root:
                label = key[:-1] + "-" + trial.digest(row["drafts"][ref].encode())
                votes = data["draft_votes"][label]
            checks = [
                decode(e["detail"])
                for e in t["run_events"]
                if e["type"] == "check" and e["task_id"] == link["task"]
            ]
            versions[ref] = dict(
                writers=turns(slot),
                reviews=turns(slot + "-review"),
                votes=votes,
                receipts=link["receipts"],
                checks=[c for c in checks if c.get("attempt") == slot],
            )
        result[key] = versions
    return result


def assemble():
    cases = study.questions(ROOT)
    for key in study.schedule(cases):
        study.check_recovery(OUT / key)
    data = shared.assemble_pairs(
        cases,
        study.BASE,
        OUT,
        study.compare,
        extra=("drafts",),
        score=study.score,
        prepare=study.packet,
    )
    data["draft_votes"] = study.draft_votes(cases, data["records"])
    data["versions"] = drafts(data)
    return data


def verify_steps(row, versions):
    """Check the timing of each effect displayed on an individual model turn."""
    trace = row["trace"]
    sends = [e for e in trace["events"] if e["kind"] == "send"]
    replies = {e["data"]["call"]: e for e in trace["events"] if e["kind"] == "receive"}
    expected = {}
    publication = trace["result_manifest"]["publication"]
    for ref, info in versions.items():
        attempt = ref.split("/")[1]
        expected["artifact_version", attempt] = info["writers"][-1]
        expected["check", attempt] = info["reviews"][-1]
        if publication and publication["current"] and publication["version"] == attempt:
            expected["artifact_published", attempt] = info["reviews"][-1]
    for e in trace["run_events"]:
        if e["type"] not in {"check", "artifact_version", "artifact_published"}:
            continue
        attempt = decode(e["detail"])["attempt"]
        call = expected.pop((e["type"], attempt))
        reply = replies[call]
        assert e["task_id"] == reply["data"]["role"]["task"]
        i = next(i for i, s in enumerate(sends) if s["data"]["call"] == call)
        end = sends[i + 1]["ts"] if i + 1 < len(sends) else trace["run"]["updated_at"]
        assert sends[i]["ts"] < reply["ts"] < e["ts"] < end
    assert not expected


def verify(data):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    count = shared.verify_pairs(data, STAMP, HEAD, ROOT, study, study)
    assert data["freeze"]["levels"] == study.LEVELS and data["freeze"]["study"] == "reopened"
    assert set(data["draft_votes"]) == set(study.draft_items(data["cases"], data["records"]))
    for votes in data["draft_votes"].values():
        assert len(votes) == 2 and all(
            type(v["content"]) is bool and v["reason"].strip() for v in votes
        )
    assert data["versions"] == drafts(data)
    for key, row in data["records"].items():
        verify_steps(row, data["versions"][key])
    return count


if __name__ == "__main__":
    data = record()
    print(verify(data), "calls")
    assert render(data) == PAGE.read_text()
    for arm, setting in study.LEVELS.items():
        keys = [key for key in data["scores"] if key.endswith(arm)]
        results = [data["scores"][key] for key in keys]
        records = [data["records"][key] for key in keys]
        print(
            setting,
            len(keys),
            "reopened",
            sum(r["published"] for r in results),
            "with publication",
            sum(r["passed"] for r in results),
            "full successes",
            sum(len(r["medium"]) for r in results),
            "medium calls",
        )
        print(
            {
                field: shared.total(records, field)
                for field in (
                    "input_tokens",
                    "cached_input",
                    "generated_tokens",
                    "reasoning_tokens",
                    "recorded_service_s",
                    "priced_subtotal_usd",
                )
            }
        )
    print(data["comparison"])
