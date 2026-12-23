"""Rebuild the measured single-file comparisons from public records, offline."""

from pathlib import Path
import json
from . import single_effort as study, step_view, recheck_report
from .single_effort import ROOT, SEEDS, runner, service, require, trial

STAMP = "270c209fc5d844107384460e772eaa16e26b5f65141497b669420cb82e7ca3f9"


def verify():
    blob = (ROOT / "observations.json").read_bytes()
    require(__debug__ and trial.digest(blob) == STAMP, "Changed observations")
    data = json.loads(blob)
    cases = runner.load(ROOT / "cases.json")
    fixtures, calls = study.schedule(cases)
    check_exchanges(data, fixtures, calls)
    require(study.score(cases, data["replies"], data["votes"]) == data["score"], "Score mismatch")
    require(data["measures"] == measures(data), "Timing or paired counts changed")
    return data, cases, fixtures, calls


def check_exchanges(data, fixtures, calls):
    replies = data["replies"]
    require(
        list(calls) == list(replies) == data["order"]
        and data["wire"] == {k: trial.digest(service.encoded(v)) for k, v in calls.items()}
        and data["fixture_hashes"]
        == {k: trial.digest(service.encoded(v)) for k, v in fixtures.items()}
        and data["digest"] == trial.DIGEST
        and data["version"] == "0.40.25"
        and data["window"] == 262144
        and sum(r["elapsed"] for r in replies.values()) <= data["elapsed"] <= study.BATCH,
        "Registration mismatch",
    )
    for k, reply in replies.items():
        require(
            set(reply) == {"model", "reply", "finish", "reasoning", "usage", "elapsed"}
            and 0 < reply["elapsed"] <= 30,
            "Invalid public result",
        )
        # The public record retains a signal, never a hidden completion.
        signal = reply["reasoning"]
        service.check_signal(signal, calls[k]["reasoning_effort"])
        count = signal["reported"]
        total = reply["usage"]["completion_tokens"]
        require(
            set(signal) == {"separate_field", "nonempty", "reported"}
            and (
                count is None
                or type(count) is int
                and 0 <= count <= total
                and (count != total or (reply["finish"] == "length" and not reply["reply"].strip()))
            ),
            "Invalid reasoning accounting",
        )
        raw = dict(
            model=reply["model"],
            usage=reply["usage"],
            choices=[
                dict(
                    finish_reason=reply["finish"],
                    message=dict(role="assistant", content=reply["reply"]),
                )
            ],
        )
        public = runner.check(service.encoded(raw), calls[k], verifier=True)
        require(
            all(public[f] == reply[f] for f in ("model", "reply", "finish", "usage")),
            "Public exchange",
        )


def paired_resources(cases, replies):
    """Compute actual costs and paired changes without inferring a reasoning token split."""
    resources = {}
    for arm in "ABCD":
        group = [r for k, r in replies.items() if k.endswith("-" + arm)]
        tokens = [r["usage"] for r in group]
        cache = [u.get("prompt_tokens_details", {}).get("cached_tokens") for u in tokens]
        resources[arm] = dict(
            seconds=sum(r["elapsed"] for r in group),
            longest=max(r["elapsed"] for r in group),
            inputs=sum(u["prompt_tokens"] for u in tokens),
            cached=sum(cache) if None not in cache else None,
            generated=sum(u["completion_tokens"] for u in tokens),
            above_1024=sum(u["completion_tokens"] > 1024 for u in tokens),
            reasoning_observed=sum(r["reasoning"]["nonempty"] for r in group),
            reasoning_reported=sum(r["reasoning"]["reported"] is not None for r in group),
            length_stops=sum(r["finish"] == "length" for r in group),
        )
    paired = {}
    for pair in ("AB", "CD", "AC", "BD"):
        changes = {}
        for quality in ("good", "bad"):
            flips = {"attempted": [], "approved": []}
            for i, case in enumerate(cases, 1):
                a, b = (replies[f"{i:02}-{quality}-{arm}"] for arm in pair)
                flips["attempted"].append(int(study.attempted(b)) - int(study.attempted(a)))
                flags = [study.decision(case, quality, r) == "approve" for r in (a, b)]
                flips["approved"].append(int(flags[1]) - int(flags[0]))
            changes[quality] = {
                k: dict(added=v.count(1), lost=v.count(-1)) for k, v in flips.items()
            }
        paired[pair] = changes
    return resources, paired


def measures(data):
    resources, paired = paired_resources(runner.load(ROOT / "cases.json"), data["replies"])
    totals = data["score"]["totals"]
    ref = data["score"]["reference"]
    extra = {}
    for arm in "BD":
        gain = totals[arm].get("good_approve", 0) - totals[ref].get("good_approve", 0)
        extra[arm] = dict(
            additional=gain,
            per_additional={
                k: (resources[arm][k] - resources[ref][k]) / gain if gain > 0 else None
                for k in ("seconds", "generated")
            },
        )
    return dict(resources=resources, changes=paired, reference=ref, medium=extra)


def guide():
    return build_guide(*verify())


def build_guide(data, cases, fixtures, calls):
    votes = {k: [] for k in calls}
    for seed, ballots in zip(SEEDS, data["votes"], strict=True):
        mapping, _ = study.ballot(cases, data["replies"], seed)
        for label, key in mapping.items():
            votes[key].append(ballots[label])
    guides = {}
    for order, key in enumerate(calls, 1):
        number, quality, arm = key.split("-")
        case = cases[int(number) - 1]
        setup = fixtures[key[:-2]][int(arm in "CD")]
        steps = [
            dict(
                recheck_report.exchange(s["payload"], case["files"]),
                role=s["role"],
                reply=s["receipt"]["choices"][0]["message"]["content"],
            )
            for s in setup["steps"]
        ]
        reply = data["replies"][key]
        payload = calls[key]
        require(steps[-1]["payload"]["messages"] == payload["messages"], "Changed prompt")
        steps.append(
            dict(
                recheck_report.exchange(payload, case["files"]),
                role="verify",
                **reply,
                hash=data["wire"][key],
                wire=service.encoded(payload).decode(),
            )
        )
        status = study.decision(case, quality, reply)
        reason = None
        if status == "unresolved":
            _, reason = study.Controller._rubric_verdict({}, case[quality], reply["reply"])
            require(bool(reason), "Unexplained verdict")
        grade = {
            "approve": "Correct approval" if quality == "good" else "Wrong approval",
            "reject": "False rejection"
            if quality == "good"
            else (
                "Useful rejection"
                if votes[key] and all(x["useful"] for x in votes[key])
                else "Rejected without agreed fix"
            ),
        }.get(status, "Unresolved")
        guides[key] = dict(
            title=f"{order:02} · {case['path']} · {arm}",
            prompt=case["prompt"],
            files=case["files"],
            error=setup["error"],
            steps=steps,
            votes=votes[key],
            attempted=study.attempted(reply),
            status=status,
            reason=reason,
            grade=grade,
            reference=case["error"] if quality == "bad" else "Correct reference draft.",
            mate=number + ("-good-" if quality == "bad" else "-bad-") + arm,
            following=data["order"][order] if order < len(calls) else None,
        )
    return guides


def render(cases, *, labels=None):
    script = Path(__file__).with_suffix(".js").read_text()
    before, body = script.split("/* BODY REVIEW */")
    extra, after = body.split("/* END BODY REVIEW */")
    script = before + (extra if labels else "") + after
    script = script.replace("/*CONDITION*/", '"Live condition · " + ' if labels else "")
    if labels is None:
        labels = {
            "ALTERNATIVE": "File boundaries",
            "LIMITS": "Both effort settings had 4,096 combined tokens. The usual single-file limit is 1,024.",
            "LIVE_LIMIT": "a 4,096-token ceiling and the selected effort",
        }
    for name, text in labels.items():
        marker = "@@" + name + "@@"
        require(marker in script, "Missing walkthrough field")
        script = script.replace(marker, text)
    require("@@" not in script, "Incomplete walkthrough")
    return step_view.render(cases, experiment=script)


if __name__ == "__main__":
    require((ROOT / "walkthrough.html").read_text() == render(guide()), "Changed report")
    print("Replayed 96 local checks with 48 scripted fixtures.")
