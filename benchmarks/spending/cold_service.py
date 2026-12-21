"""Offline replay and synthetic queue comparisons. No model calls."""

import argparse
from collections import Counter
from pathlib import Path
import hashlib
import json

from myrmia import document_time, phases, resources


def read(path):
    return json.loads(path.read_bytes())


def summarize(root):
    """Extract timing fields only from the interrupted local experiment."""
    freeze = read(root / "freeze.json")
    for name, expected in freeze["inputs"].items():
        source = root / ("protocol.md" if name == "cold-service.md" else name)
        assert hashlib.sha256(source.read_bytes()).hexdigest() == expected
    result = dict(revision=freeze["revision"], identity=freeze["identity"], probes={})
    for name, status in read(root / "end.json")["probes"].items():
        record = result["probes"][name] = dict(status=status)
        if status != "confirmed":
            assert not (root / f"{name}-out.json").exists()
            assert (root / f"{name}-start.json").exists() == (status == "interrupted send")
            continue
        trial = read(root / f"{name}-out.json")
        polls = [
            json.loads(line) for line in (root / f"{name}-slots.jsonl").read_text().splitlines()
        ]
        assert [p[2] for p in polls[-2:]] == ["idle", "idle"]
        record.update(
            content_bytes=trial["size"],
            limit_s=trial["limit"],
            elapsed_s=trial["elapsed"],
            outcome=trial["status"],
            polls=dict(Counter(p[2] for p in polls)),
            last_busy_s=max((p[1] for p in polls if p[2] == "busy"), default=None),
            idle_pair_s=[p[1] for p in polls[-2:]],
        )
        if reply := trial.get("reply"):
            assert reply["model"] == read(root / f"{name}.json")["model"]
            record.update(
                finish=reply["choices"][0]["finish_reason"],
                phases=phases.measure(reply, trial["elapsed"]),
            )
    return result


def finish(seconds, wait, release, weights, floors, lower, costs):
    """Hold fixture prices fixed. Recompute windows after each actual cost."""
    if release >= wait:
        return "queue"
    left = seconds - release
    for i, cost in enumerate(costs):
        try:
            first = resources.service_windows(
                left,
                floors[i:],
                protected=1,
                weights=weights[i:] if weights else None,
                lower=lower[i:],
            )[0]
        except ValueError:
            return "reserve"
        if cost > first:
            return "service"
        left -= cost
    return "finished" if left >= 1 else "save"


def comparison(idle):
    # Five service calls including the final writer and reviewer. Weights are
    # artificial and fixed per task, without learning from the scripted answers.
    fixtures = [
        ("small", [3000, 14000, 14000, 6000, 6000], [0] * 5, [0] * 5, [7, 25, 25, 10, 10]),
        ("large", [17000, 4000, 4000, 6000, 6000], [0] * 5, [0] * 5, [24, 6, 6, 8, 8]),
        ("mixed", None, [10, 0, 0, 0, 0], [0] * 5, [10, 30, 30, 30, 30]),
        ("measured", None, [10] * 5, [0] * 5, [10] * 5),
        ("censored", None, [0, 0, 0, 50, 50], [60, 0, 0, 0, 0], [61, 1, 1, 50, 50]),
        ("slow", [3000, 14000, 14000, 6000, 6000], [0] * 5, [0] * 5, [40, 25, 25, 10, 10]),
    ]
    rows = []
    for name, weights, floors, lower, costs in fixtures:
        for seconds in (200, 300):
            old = resources.service_windows(
                seconds, floors, protected=1, weights=weights, lower=lower
            )[0]
            plan = document_time.recovery_window(seconds, 1, floors, lower, old)

            def outcome(delay, wait):
                return finish(seconds, wait, delay, weights, floors, lower, costs)

            new = plan["recovery_s"]
            counts = Counter()
            for delay in range(151):
                counts[outcome(delay, old) + " to " + outcome(delay, new)] += 1
            rows.append(
                dict(
                    fixture=name,
                    seconds=seconds,
                    previous_s=old,
                    recovery_s=new,
                    at_observed_idle=[outcome(idle, old), outcome(idle, new)],
                    transitions=dict(counts),
                )
            )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[2] / "plans/allocation/cold-results/observations.json"
    data = summarize(args.captures) if args.captures else read(source)
    data["comparisons"] = comparison(data["probes"]["Cedar"]["idle_pair_s"][0])
    print(json.dumps(data, indent=2))
