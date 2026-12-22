"""Verify the public first-call walkthrough without network access or a private state directory."""

from collections import Counter
import json
from pathlib import Path

from . import verifier_grade as grade, verifier_trial as study
from .name_trial import check, service, trial, require

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation/verifier"
STAMP = "7a2bd1652ca15ad4e31300edf54c39231bf7b36cf040cda76e4321fe3509b8d5"
FREEZE = "c68ed51a9223a005a88bce221de0a90741db6ba34a9a81b1ef3f11faa0324bab"


def record():
    source = (ROOT / "walkthrough.html").read_text()
    return json.loads(
        source.split('<script type="application/json" id="study">')[1].split("</script>")[0]
    )


def verify(data):
    require(__debug__, "Enable assertions")
    frozen = data["freeze"]
    require(
        trial.digest(json.dumps(frozen, ensure_ascii=False, indent=2).encode()) == FREEZE,
        "Registration changed",
    )
    cases = frozen["cases"]
    calls = frozen["calls"]
    order = frozen["order"]
    require(
        cases == json.loads(study.CASES.read_text())
        and list(calls) == order == list(data["records"])
        and len(order) == 84,
        "Case or order mismatch",
    )
    require(0 < data["elapsed"] <= 1800, "Study limit")
    costs = {arm: Counter() for arm in "ABC"}
    replies = {}
    previous = 0
    for key in order:
        r = data["records"][key]
        raw = r["raw"].encode()
        request = r["request"].encode()
        require(
            request == service.encoded(calls[key])
            and trial.digest(raw) == r["response_hash"]
            and trial.digest(request) == r["request_hash"],
            "Exchange changed",
        )
        require(0 < r["elapsed"] <= 30 and previous <= r["sent"] <= r["finished"], "Timing")
        previous = r["finished"]
        receipt = check(raw, calls[key], verifier=True)
        usage = receipt["usage"]
        costs[key[-1]].update(
            calls=1,
            inputs=usage["prompt_tokens"],
            cached=usage["prompt_tokens_details"]["cached_tokens"],
            generated=usage["completion_tokens"],
            seconds=r["elapsed"],
        )
        replies[key] = receipt
    result = grade.grade(cases, replies, data["votes"])
    require(result == data["grade"], "Grade mismatch")
    require(trial.digest(service.encoded(data)) == STAMP, "Public record changed")
    return dict(costs=costs, counts=result["counts"], advance=result["advance"])


if __name__ == "__main__":
    print(json.dumps(verify(record()), indent=2))
