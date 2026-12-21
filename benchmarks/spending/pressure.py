"""Offline schedules. Durations below are assumptions, never model observations."""

from itertools import accumulate, combinations
from functools import cache
from pathlib import Path
import json

from myrmia import resources
from audit import read, replay, graph


def unit_oracle(steps, slots):
    """Enumerate unit-time DAG schedules including immediate same-lane reviews."""
    names = {s.name: i for i, s in enumerate(steps)}
    masks = [sum(1 << names[key] for key in s.after) for s in steps]
    full = (1 << len(steps)) - 1
    next_required = {}
    for i, s in enumerate(steps):
        assert s.seconds == 1
        if s.continuation:
            assert len(s.after) == 1
            next_required[names[s.after[0]]] = i

    @cache
    def best(done, required):
        if done == full:
            return 0
        available = [
            i
            for i, m in enumerate(masks)
            if m & done == m and not done & (1 << i) and i not in required
        ]
        # Include partial occupancy, but never a completely idle time step.
        width = min(len(available), slots - len(required))
        assert width or required

        def advance(choice):
            group = required + choice
            complete = done | sum(1 << i for i in group)
            must = tuple(sorted(next_required[i] for i in group if i in next_required))
            return best(complete, must)

        return 1 + min(
            advance(c)
            for n in range(0 if required else 1, width + 1)
            for c in combinations(available, n)
        )

    return best(0, ())


def records(root):
    from audit import audit

    history = Path(__file__).resolve().parents[2] / "plans/allocation/observations.json"
    tram = next(
        r for r in read(history)["records"] if "tram" in r["id"] and r["arm"] == "candidate-strict"
    )
    events = [dict(kind=e["kind"], data=e, id=e["id"]) for e in tram["estimates"]]
    profile = dict(solve=75, verify=50, save=10)
    result = dict(
        historical=dict(
            id=tram["id"],
            arm=tram["arm"],
            roles=[r["role"] for r in tram["calls"]],
            simulation=replay(dict(events=events, tasks=[])),
        ),
        assumed_tram_seconds=profile,
        tram=[
            dict(
                slots=s,
                parts=n,
                **vars(resources.schedule(resources.workload(profile=profile, parts=n), s, 464)),
            )
            for s in (1, 2)
            for n in (0, 3)
        ],
        windows=[
            list(accumulate(resources.allocate(130, b, protected=10)))
            for b in ([0, 0, 0], [30, 30, 0])
        ],
        trees=[],
    )
    for row in audit(root):
        if row["case"] < 9:
            continue
        path = root / ("baseline" if row["arm"] == "base" else "paired") / row["name"]
        t = read(path / "trace.json")
        if not t["tasks"]:
            continue
        steps = graph(t["tasks"])
        for slots in [1, 2]:
            best = unit_oracle(steps, slots)
            plan = resources.schedule(steps, slots, best)
            result["trees"].append(
                dict(
                    name=row["name"],
                    slots=slots,
                    minimum=len(steps) - 1,
                    optimal=best,
                    scheduled=plan.finish,
                    status=plan.status,
                    gap=plan.finish - best,
                )
            )
    return result


if __name__ == "__main__":
    print(json.dumps(records(Path.cwd()), indent=2))
