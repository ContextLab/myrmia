"""Rebuild the handoff study offline from its recorded runs and independent grades."""

from collections import Counter

from myrmia import writer_handoff as writer

from . import assignment_report, line_report, reopened_report
from . import handoff_trial as study
from . import route_report as shared
from .handoff_trial import OUT, ROOT, decode, paired, rows

HEAD = "b8dfca397bbda38a2bb0304eb6d486caee68812d"
STAMP = "9b67f27264548dd2a0126001cd964fec1eaa68c0f3afd27eb619404b2efe402f"
PAGE = ROOT / "walkthrough.html"
render = assignment_report.render


def record():
    return decode(PAGE.read_text().split(assignment_report.START, 1)[1].split("</script>", 1)[0])


def audit(data):
    """Separate writer behavior, command handling, review and delivery."""
    counts = {arm: Counter() for arm in "AB"}
    for key, case in study.schedule(data["cases"]).items():
        row = data["records"][key]
        t = row["trace"]
        score = data["scores"][key]
        c = counts[key[-1]]
        if study.decision(case):
            c["required"] += 1
            c["correct_pause"] += score["passed"]
            c["staged_before_decision"] += bool(row["drafts"])
        else:
            c["requested"] += 1
            c["delivered"] += score["passed"]
            c["fresh_delivered" if key.startswith("h") else "prior_delivered"] += score["passed"]
            c["unnecessary_pause"] += bool(t["pending"])
            c["named_draft"] += any(
                ref.split("/", 2)[2] in case["expected"] for ref in row["drafts"]
            )
        c["published"] += score["published"]
        c["rejected"] += len(score["rejected"])
        c["mixed_drafts"] += len(score["mixed_drafts"])
        c["exposed"] += score["exposed"]
        c["reviewed"] += bool(score["medium"])
        c["notes"] += len(rows(t, "note"))
        c["questions"] += len(rows(t, "question"))
        c["errors"] += sum(bool(w["result"].get("error")) for w in rows(t, "workspace"))
        c["stopped"] += sum(
            e["type"] == "attempt_failed" and "failed project operations" in e["detail"]
            for e in t["run_events"]
        )
        for s in rows(t, "send"):
            handoff = study.exposure(t, s)
            messages = s["payload"]["messages"]
            recent = messages[-1]["content"] or ""
            if writer.CORRECTION in recent:
                assert handoff and not handoff["fallback"]
                c["corrections"] += 1
            if handoff and not handoff["fallback"]:
                assert messages[0]["content"].endswith(writer.FINISH)
            else:
                assert writer.FINISH not in messages[0]["content"]
        for info in data["versions"][key].values():
            if not info["votes"]:
                continue
            valid = all(v["content"] for v in info["votes"])
            verdicts = [check["verdict"] for check in info["checks"]]
            c["draft_count"] += 1
            c["valid_drafts"] += valid
            c["valid_held"] += valid and "NO VERDICT" in verdicts
            c["disputed"] += len({v["content"] for v in info["votes"]}) > 1
    return {k: dict(v) for k, v in counts.items()}


def assemble():
    cases = study.questions()
    for key in study.schedule(cases):
        paired.check_recovery(OUT / key)
    data = shared.assemble_pairs(
        cases,
        study.BASE,
        OUT,
        study.compare,
        extra=("drafts",),
        score=study.score,
        prepare=study.packet,
    )
    data["draft_votes"] = paired.draft_votes(cases, data["records"], base=study.BASE)
    data["versions"] = reopened_report.drafts(data)
    data["timeline"] = line_report.timeline(data)
    data["audit"] = audit(data)
    return data


def verify(data):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    count = shared.verify_pairs(data, STAMP, HEAD, ROOT, study, study)
    frozen = data["freeze"]
    assert frozen["study"] == "writer-handoff" and frozen["levels"] == study.LEVELS
    assert frozen["frames"] == study.FRAMES and frozen["versions"] == study.VERSIONS
    assert set(data["draft_votes"]) == set(paired.draft_items(data["cases"], data["records"]))
    for votes in data["draft_votes"].values():
        assert len(votes) == 2 and all(
            type(v["content"]) is bool and v["reason"].strip() for v in votes
        )
    assert data["versions"] == reopened_report.drafts(data)
    assert data["timeline"] == line_report.timeline(data)
    assert data["audit"] == audit(data)
    return count


if __name__ == "__main__":
    data = record()
    print(verify(data), "calls")
    assert render(data) == PAGE.read_text()
    print(data["audit"])
    print(data["comparison"])
