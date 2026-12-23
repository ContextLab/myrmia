"""Reconcile reviewed outcomes and timing for the completed QASPER follow-up."""

import json
from collections import Counter

from benchmarks.field_return.report import rows
from benchmarks.short_papers import paired
from myrmia import project

from .followup import PUBLIC, ROOT, observations
from .reader import checked


def load(path):
    return json.loads(path.read_bytes())


def verify_votes(records, judgments, root=ROOT):
    eligible = {key for key, item in records.items() if not item["score"]["full"]["missing"]}
    assert eligible == set(judgments)
    ratings = checked(root / "ratings.json", load(PUBLIC / "proof.json")["ratings.json"])
    assert len(ratings) == 2
    for reviewer in range(2):
        keys = load(root / "grades" / f"key-{reviewer}.json")
        batch = load(root / f"reader-{reviewer}" / "blind.json")
        assert len(set(keys)) == len(keys) and set(keys) == eligible
        for key, packet, rating in zip(keys, batch, ratings[reviewer], strict=True):
            item = records[key]
            assert packet == {
                "prompt": item["source"]["prompt"],
                "paper": item["source"]["inputs"]["paper.txt"],
                "answer": item["data"]["answer"],
            }
            vote = judgments[key]
            assert rating == [vote["supported"][reviewer], vote["missing_visual"][reviewer]]
            for field in ("supported", "missing_visual"):
                assert len(vote[field]) == 2 and all(type(x) is bool for x in vote[field])
            if any(len(set(vote[field])) > 1 for field in ("supported", "missing_visual")):
                assert packet == load(root / "adjudication.json")
                assert all(
                    type(vote["third"][field]) is bool for field in ("supported", "missing_visual")
                )


def analyze(records, judgments):
    # The independent auditor verified every child and found no additional
    # unflagged command. Keep the audited count distinct from automatic flags.
    clean = {"0-A", "1-A", "2-A", "5-A"} | {f"{n}-B" for n in range(6)}
    table = {}
    totals = {arm: Counter() for arm in "ABD"}
    for key, item in records.items():
        arm, d, metric = item["arm"], item["data"], item["score"]
        summary = totals[arm]
        summary.update(
            calls=d["calls"],
            input=d["input"],
            generated=d["generated"],
            cached=d["cached"],
            elapsed=d["seconds"],
            eligible=int(metric["eligible"]),
            returned=int(metric["returned"]),
            malformed=int(metric["malformed"]),
            supported=int(key in judgments and all(judgments[key]["supported"])),
        )
        if arm == "D":
            continue
        trace = d["trace"]
        assert (
            d["error"] == "PromptError"
            and not d["delivered"]
            and not trace["result_manifest"]["publication"]
        )
        stats = metric["process"]
        assert stats["complete"] and not stats["held"]
        assert stats["clean"] == (key in clean)
        summary.update(
            clean=int(key in clean),
            saved=stats["saved"],
            sections=stats["linked_sections"],
            writer_excerpts=stats["writer_excerpts"],
            revised=stats["revised_attempts"],
            spare=stats["left"],
            service=stats["service_s"],
        )
        events = trace["events"]
        replies = rows(events, "receive")
        sends = rows(events, "send")
        root = trace["run"]["root_task_id"]
        checks = [
            json.loads(e["detail"])["verdict"]
            for e in trace["run_events"]
            if e["type"] == "check" and e["task_id"] == root
        ]
        extra = []
        tasks = {}
        corrections = []
        for n, (step, send, reply) in enumerate(zip(d["steps"], sends, replies, strict=True), 1):
            if reply.get("summary_command"):
                corrections.append(n)
                assert d["steps"][n]["repeats"] == n and sends[n]["role"] == send["role"]
            if step.get("lookup"):
                summary.update(lookup_misses=1)
            allowance = step["allowance"]
            if allowance.get("section_extra_s"):
                floor = allowance["floors"][0]
                service = step["service"]["elapsed_s"]
                task = tasks.setdefault(send["role"]["task"], len(tasks) + 1)
                complete = step["service"]["turn"] != "incomplete"
                extra.append(
                    {
                        "call": n,
                        "reader_within_case": task,
                        "complete_timing_sample": complete,
                        "floor": floor,
                        "nominal": allowance["seconds"],
                        "at_send": send["timeout_s"],
                        "elapsed": service,
                        "extra": allowance["section_extra_s"],
                    }
                )
                summary.update(
                    extensions=1,
                    complete_extensions=int(complete),
                    lent=allowance["section_extra_s"],
                    over_floor=int(service > floor),
                )
        summary.update(extended_tasks=len(tasks))
        for work in rows(events, "workspace"):
            result = work["result"]
            if "text" in result:
                summary.update(pages=1)
            elif result.get("found") is False:
                summary.update(find_misses=1)
            else:
                assert "error" in result
                summary.update(rejected_commands=1)
        assert not rows(events, "note")
        if checks:
            [verdict] = checks
            assert (
                sends[-1]["role"]["kind"] == "verify"
                and d["steps"][-1]["review_of"] == len(sends) - 1
            )
            text = replies[-1]["content"]
            if verdict == "FAIL":
                reason = "rejected"
            elif text == replies[-2]["content"]:
                reason = "echo"
            elif text.startswith("```"):
                reason = "answer before verdict"
            else:
                assert set(json.loads(text)) in ({"note"}, {"list"})
                reason = "command object"
            summary.update(reviewed=1)
        else:
            assert rows(events, "reply_command")
            verdict, reason = "not reviewed", "mixed writer reply"
        cue = project.SHORT in d["steps"][-1]["guides"] if checks else False
        summary.update(
            {reason: 1, "review_with_short_guide": int(cue), "corrections": len(corrections)}
        )
        table[key] = {
            "audited_clean": key in clean,
            "planner_calls": stats["roles"]["draft"],
            "command_corrections": corrections,
            "extended": extra,
            "review": verdict,
            "last_reply": reason,
            "review_with_short_guide": cue,
            "left": stats["left"],
        }
    delta = paired([int(f"{i}-B" in clean) - int(f"{i}-A" in clean) for i in range(6)])
    return {"items": table, "totals": totals, "audited_clean_B_minus_A": delta}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable verification")
    records = observations()
    judgments = load(PUBLIC / "judgments.json")
    verify_votes(records, judgments)
    print(json.dumps(analyze(records, judgments), indent=2))
