"""Reprice the four archived first windows and unit schedules without serving a model."""

from pathlib import Path
import json
import math

from audit import graph, read
from pressure import unit_oracle
from myrmia import resources


def replay(path):
    trace = read(path / "trace.json")

    def events(kind):
        return [e["data"] for e in trace["events"] if e["kind"] == kind]

    [window] = events("allowance")
    [send] = events("send")
    [service] = events("service")
    [decision] = events("direct")
    assert decision["minimum"] == window["mandatory"] == 15
    assert service["turn"] == "timeout" and send["call"] == service["call"]
    assert all(
        e["selected"] == 0 and not e["profile"] and not e["censored_bounds"]
        for e in events("allocation")
    )
    assert not any(window["floors"]) and window["slot_limit"] == 1
    tasks = trace["tasks"]
    sizes = {
        task["id"]: resources.document_service(json.loads(task["document"]))[1]
        for task in tasks
        if task["document"]
    }
    first = send["role"]["task"]
    weights = [resources.SERVICE_MARGIN * (2048 + sizes.pop(first))]
    weights.extend(2048 + n for n in sizes.values())
    weights.extend((6144, 6144))
    assert weights[0] == window["weights"][0] and sorted(weights) == sorted(window["weights"])
    seconds = window["remaining_s"]
    budget = resources.service_windows(
        seconds, [0] * len(weights), weights=weights, protected=resources.save_allowance(seconds)
    )[0]
    assert math.isclose(budget, window["seconds"])
    steps = graph(tasks)
    schedules = []
    for slots in (1, 2):
        best = unit_oracle(steps, slots)
        plan = resources.schedule(steps, slots, best)
        schedules.append(dict(slots=slots, optimum=best, finish=plan.finish, status=plan.status))
    return dict(
        name=path.name,
        required=len(steps) - 1,
        sends=1,
        decision=decision["reason"],
        recorded_s=window["seconds"],
        recomputed_s=budget,
        transport_limit_s=send["timeout_s"],
        interrupted_after_s=service["elapsed_s"],
        assumed_unit_cost=schedules,
    )


if __name__ == "__main__":
    root = Path(".benchmarks/spending")
    cases = ["baseline/09-16-base", "baseline/10-16-base", "paired/09-16-A", "paired/09-16-B"]
    print(json.dumps([replay(root / path) for path in cases], indent=2))
