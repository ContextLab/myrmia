"""Recheck the paired submissions offline and link each result to its evidence."""

from collections import Counter
from myrmia.review_retry import quotes
from . import assignment_report, reopened_report, line_trial as study, route_report as shared
from .line_trial import OUT, ROOT, rows, paired, decode

HEAD = "8400cb2e802cf3cec25dd8ad2393ca4edf3baf48"
STAMP = "ae627c40dc8a6ba586df29dd2a850e35f52fdcfe2ea10a8d3eb6ef175d01852a"
PAGE = ROOT / "walkthrough.html"
render = assignment_report.render


def record():
    return decode(PAGE.read_text().split(assignment_report.START, 1)[1].split("</script>", 1)[0])


def one_line(values):
    return len(values) == 1 and "\n" not in values[0]


def decisions(data):
    """Count versions, even when the model took multiple calls or repeated itself."""
    counts = {a: Counter() for a in "AB"}
    valid = {}
    for key, row in data["records"].items():
        arm = key[-1]
        trace = row["trace"]
        score = data["scores"][key]
        root = (trace["run"] or {}).get("root_task_id")
        pub = (trace["result_manifest"] or {}).get("publication") or {}
        replies = {r["call"]: r for r in rows(trace, "receive")}
        c = counts[arm]
        valid[key] = set()
        for ref, item in data["versions"][key].items():
            link = score["links"][ref]
            if link["task"] != root:
                continue
            assert len(item["votes"]) == 2
            good = all(v["content"] for v in item["votes"])
            c["versions"] += 1
            c["good"] += good
            checks = item["checks"]
            assert len(checks) <= 1
            verdict = checks[0]["verdict"] if checks else "missing"
            medium = [v for v in item["reviews"] if v in score["medium"]]
            c["medium_checks"] += bool(medium)
            c["checked_good"] += bool(good and checks)
            c["no_verdict_good"] += good and verdict == "NO VERDICT"
            c["fail_good"] += good and verdict == "FAIL"
            c["missing_good"] += good and not checks
            if verdict == "PASS" and medium:
                values = quotes(replies[medium[-1]]["content"])
                assert values and all(v in row["drafts"][ref] for v in values)
                c["passes"] += 1
                c["one_line"] += one_line(values)
            if not (good and medium and checks and checks[0]["attempt"] == link["version"]):
                continue
            published = bool(pub.get("current") and pub["version"] == link["version"])
            if (arm == "A" and verdict == "NO VERDICT" and not published) or (
                arm == "B" and verdict == "PASS" and published and score["passed"]
            ):
                valid[key].add((ref.split("/", 2)[2], row["drafts"][ref]))
    summary = data["comparison"]
    matched = []
    for case in data["cases"]:
        k = case["id"]
        a, b = (k + v for v in "AB")
        if (
            k in summary["gains"]
            and data["scores"][a]["initial"] == data["scores"][b]["initial"] == case["expected"]
            and any([name] == case["expected"] for name, body in valid[a] & valid[b])
        ):
            matched.append(k)
    promising = bool(
        matched
        and len(summary["gains"]) >= 2
        and not summary["losses"]
        and not summary["unexpected"]
        and not summary["incorrect"]
        and len(summary["reached"]) == 2
        and counts["A"]["no_verdict_good"] > counts["B"]["no_verdict_good"]
    )
    return dict(
        counts={a: dict(c) for a, c in counts.items()}, matched=matched, promising=promising
    )


def timeline(data):
    """Show a result on a step only when both attempt identity and time agree."""
    result = {}
    for key, row in data["records"].items():
        trace = row["trace"]
        sends = [e for e in trace["events"] if e["kind"] == "send"]
        ends = {
            e["data"]["call"]: e for e in trace["events"] if e["kind"] in ("receive", "malformed")
        }
        events = {}
        for event in trace["run_events"]:
            kind = event["type"]
            if kind in ("artifact_version", "check", "artifact_published"):
                link = (event["task_id"], decode(event["detail"])["attempt"], kind)
                assert link not in events
                events[link] = event["ts"]
        turns = result[key] = {}
        for i, e in enumerate(sends):
            s = e["data"]
            call = s["call"]
            turn = turns[call] = dict(writes=[], checks=[], published=[], drafts=[])
            if not data["versions"][key]:
                continue
            role = s["role"]
            messages = s["payload"]["messages"]
            text = messages[0]["content"]
            until = sends[i + 1]["ts"] if i + 1 < len(sends) else trace["run"]["updated_at"]
            latest = {}
            for ref, info in data["versions"][key].items():
                link = data["scores"][key]["links"][ref]
                task, version = link["task"], link["version"]
                if task != role.get("task"):
                    continue

                def recorded(kind):
                    stamp = events.get((task, version, kind))
                    return (
                        stamp is not None
                        and call in ends
                        and e["ts"] < ends[call]["ts"] < stamp < until
                    )

                if call in info["writers"] and recorded("artifact_version"):
                    turn["writes"].append(ref)
                if call in info["reviews"] and recorded("check"):
                    turn["checks"].append(ref)
                    if recorded("artifact_published"):
                        turn["published"].append(ref)
                if events[task, version, "artifact_version"] >= e["ts"]:
                    continue
                name = ref.split("/", 2)[2]
                body = row["drafts"][ref]
                if role["kind"] == "verify" and call in info["reviews"]:
                    if call in data["scores"][key]["medium"]:
                        # verify_case already verified the exact framed contents at the bound position.
                        turn["drafts"].append(ref)
                    elif (
                        f"CURRENT ANSWER:\n{body}\nEND ANSWER" in text
                        or f"## {name}\n{body}" in text
                    ):
                        turn["drafts"].append(ref)
                elif role["kind"] == "repair":
                    stamp = events[task, version, "artifact_version"]
                    if name not in latest or latest[name][0] < stamp:
                        latest[name] = (stamp, ref)
            for name, (_, ref) in latest.items():
                body = row["drafts"][ref]
                if f"\n## {name}\n{body}" in text:
                    turn["drafts"].append(ref)
    return result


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
        prepare=paired.packet,
    )
    data["draft_votes"] = paired.draft_votes(cases, data["records"], base=study.BASE)
    data["versions"] = reopened_report.drafts(data)
    data["decision"] = decisions(data)
    data["timeline"] = timeline(data)
    return data


def verify(data):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    count = shared.verify_pairs(data, STAMP, HEAD, ROOT, study, study)
    freeze = data["freeze"]
    assert freeze["study"] == "line-review" and freeze["levels"] == study.LEVELS
    assert freeze["frames"] == study.FRAMES and freeze["versions"] == study.VERSIONS
    assert set(data["draft_votes"]) == set(paired.draft_items(data["cases"], data["records"]))
    for votes in data["draft_votes"].values():
        assert len(votes) == 2 and all(
            type(v["content"]) is bool and v["reason"].strip() for v in votes
        )
    assert data["versions"] == reopened_report.drafts(data)
    assert data["decision"] == decisions(data)
    assert data["timeline"] == timeline(data)
    return count


if __name__ == "__main__":
    data = record()
    print(verify(data), "calls")
    assert render(data) == PAGE.read_text()
    shared.summarize(data, ("",))
    print(data["decision"])
