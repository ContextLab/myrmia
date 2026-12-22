"""Offline replay of the two Qwen4 classification conditions on public requests."""

from collections import Counter
import json
import sys
from pathlib import Path
from . import name_roles as roles, group_review as service, queued_trial as trial
from .spending.checked_access import digest
from .spending.guide_report import OPEN, CLOSE
from .spending.paper_transport import require

ROOT = Path(__file__).resolve().parents[1] / "plans/allocation/name-results"
STAMP = "5f3dd463739a0e8867e449a802d1b02974eb327574e72602b6c9aca2a4e8eb72"


def record():
    return json.loads((ROOT / "walkthrough.html").read_text().split(OPEN, 1)[1].split(CLOSE, 1)[0])


def verify(data, *, replay=False):
    rows = list(roles.examples())
    expected = [dict(r, mentions=list(roles.mentions(r["goal"], r["inputs"]))) for r in rows]
    require(data["rows"] == expected, "Source or spans changed")
    calls = dict(roles.schedule(rows))
    replies = data["replies"]
    order = data["meta"]["order"]
    require(data["calls"] == calls and order == list(calls) == list(replies), "Call mismatch")
    costs = {m: Counter() for m in ["A", "B", "smoke"]}
    previous = 0
    for name in order:
        r = replies[name]
        require(
            r["request"] == trial.digest(service.encoded(calls[name]))
            and service.encoded(data["calls"][name]) == service.encoded(calls[name])
            and r["model"] == trial.MODEL
            and r["finish"] == "stop"
            and 0 < r["elapsed"] <= 30
            and previous <= r["sent"] <= r["finished"],
            "Unmatched reply",
        )
        previous = r["finished"]
        service.check_signal(r["reasoning"], "none")
        usage = r["usage"]
        inp, out = usage["prompt_tokens"], usage["completion_tokens"]
        cached = usage["prompt_tokens_details"]["cached_tokens"]
        require(
            0 <= cached <= inp and 0 < out <= 192 and inp + out == usage["total_tokens"],
            "Invalid usage",
        )
        costs["smoke" if name.startswith("smoke-") else name[-1]].update(
            calls=1, inputs=inp, generated=out, cached=cached, seconds=r["elapsed"]
        )
    # The original "current" column belongs to the reader at the study
    # revision. Recompute every score from those recorded predictions, even
    # when this report is distributed without Git history.
    paths = {r["id"]: r["results"]["current"]["paths"] for r in data["grade"]["results"]}
    scores = roles.evaluate(rows, replies, historical_paths=paths)
    winner = roles._eligible(scores, replies)
    require(dict(results=scores, winner=winner) == data["grade"], "Changed score")
    require(digest(data) == STAMP, "Changed public record")
    if replay:
        from .directions import archived

        predictions = archived(data["meta"]["head"], rows[1:])
        for row, (names, _) in zip(rows[1:], predictions, strict=True):
            require(names == paths[row["id"]], "Historical prediction changed")
    return dict(
        winner=winner,
        costs=costs,
        correct={
            key: sum(x["results"][key]["exact"] for x in scores)
            for key in ("current", "literal", "A", "B")
        },
    )


if __name__ == "__main__":
    print(json.dumps(verify(record(), replay=sys.argv[1:] == ["--replay"]), indent=2))
