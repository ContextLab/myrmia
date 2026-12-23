"""Offline replay of the matched file reviewer diagnostic."""

import json

from . import body_review as study, single_effort as base, single_effort_report as shared
from .body_review import ROOT, require, runner

COMMIT = "d8e2670a86f2be48821f8285df64d72a04548e18"
FREEZE = "45323db4ccc426e1b4644f305efa6972548e9e93de39c6bc7580fa97ab725f7c"
STAMP = "4d7cabe69b17f8624df468dcf987cf9044b88f6f3f310abf3b5e9fa399680e51"


def copied_heading(case, quality, reply):
    """Diagnostic only. Include closed multiline quotes even on malformed approvals."""
    label = "## " + case["path"]
    if not base.attempted(reply) or label in case[quality].splitlines():
        return False
    rest = reply["reply"].strip()[4:].lstrip()
    decoder = json.JSONDecoder(strict=False)
    while rest:
        if rest.startswith("“"):
            value, end, rest = rest[1:].partition("”")
            if not end:
                return False
        elif rest.startswith('"'):
            try:
                value, pos = decoder.raw_decode(rest)
            except ValueError:
                return False
            rest = rest[pos:]
        else:
            return False
        if label in value.splitlines():
            return True
        rest = rest.lstrip()
    return False


def measures(cases, replies, votes):
    resources, changes = shared.paired_resources(cases, replies)
    useful = {key: [] for key in replies}
    for seed, ballot in zip(base.SEEDS, votes, strict=True):
        mapping, _ = base.ballot(cases, replies, seed)
        for label, key in mapping.items():
            vote = ballot[label]
            require(set(vote) == {"useful", "reason"}, "Unexpected grading fields")
            useful[key].append(vote["useful"])
    for pair in ("AC", "BD"):
        changes[pair]["bad"]["useful"] = dict(added=0, lost=0)
    headings = []
    transitions = {}
    for key, reply in replies.items():
        number, quality, arm = key.split("-")
        case = cases[int(number) - 1]
        if arm in "AB" and copied_heading(case, quality, reply):
            headings.append(key)
        if arm not in "AB":
            continue
        mate = key[:-1] + ("C" if arm == "A" else "D")

        def flags(k):
            result = base.decision(case, quality, replies[k])
            return dict(
                verdict=result,
                attempted=base.attempted(replies[k]),
                useful=quality == "bad" and useful[k] == [True, True],
            )

        a, b = flags(key), flags(mate)
        if a["useful"] != b["useful"]:
            changes[arm + mate[-1]]["bad"]["useful"]["added" if b["useful"] else "lost"] += 1
        if a != b:
            transitions[key] = {key: a, mate: b}
    for arm, row in resources.items():
        counts = [r["reasoning"]["reported"] for k, r in replies.items() if k[-1] == arm]
        row["reasoning_tokens"] = sum(counts) if None not in counts else None
    return dict(resources=resources, changes=changes, transitions=transitions, headings=headings)


def verify():
    blob = (ROOT / "observations.json").read_bytes()
    require(__debug__ and base.trial.digest(blob) == STAMP, "Changed observations")
    data = json.loads(blob)
    require(
        set(data)
        == set(
            "commit freeze elapsed python version digest window order wire replies fixture_hashes votes score measures".split()
        )
        and data["commit"] == COMMIT
        and data["freeze"] == FREEZE,
        "Wrong registration",
    )
    cases = runner.load(ROOT / "cases.json")
    fixtures, calls = study.schedule(cases)
    shared.check_exchanges(data, fixtures, calls)
    args = cases, data["replies"], data["votes"]
    require(study.score(*args) == data["score"], "Changed grades")
    require(measures(*args) == data["measures"], "Changed timing or transitions")
    return data, cases, fixtures, calls


def guide():
    records = shared.build_guide(*verify())
    for key, row in records.items():
        if row["status"] in ("length", "empty"):
            row["reason"] = {
                "length": "Reached the generation limit.",
                "empty": "No public reply.",
            }[row["status"]]
        if key[-1] in "CD":
            text = row["steps"][-1]["payload"]["messages"][0]["content"]
            encoded = text.split(study.LABEL)[1].split("\n", 1)[0]
            require(json.loads(encoded)["body"] == row["steps"][1]["reply"], "Changed file body")
    return records


def render(records):
    return shared.render(
        records,
        labels={
            "ALTERNATIVE": "JSON + revised instructions",
            "LIMITS": "The simulated check always requested none with 1,024 tokens. The live checks requested none with 1,024 tokens or medium with 4,096 combined tokens. Compare A with C or B with D.",
            "LIVE_LIMIT": "the selected live settings shown on the next screen",
        },
    )


if __name__ == "__main__":
    require((ROOT / "walkthrough.html").read_text() == render(guide()), "Changed report")
    print("Verified 96 measured file reviews and their scripted setups.")
