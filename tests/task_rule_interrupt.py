"""Exercise loss and recovery on every wave of the public long-chain control."""

from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks import task_cases as cases
from myrmia import Client, task_rules as rules
from myrmia.admission import Pool
from myrmia.task_work import Limits
from tests.test_task_rules import fixture, observation
from tests.task_rule_audit import check, inspect_frames


class Lost(Exception):
    pass


def trial(client, slots):
    case, docs, steps, outputs = fixture(0, 0)
    q = rules.stage(
        client,
        docs,
        steps,
        outputs,
        project="crash",
        block_size=320,
        fanout=2,
        limits=Limits(slots=slots, context=4800, reply=640, calls=512, retries=512),
    )
    run = q.graph.id
    judge = q.method
    stops = Counter()
    delivered = []
    expected = "reserve"

    def interrupt(action):
        nonlocal expected
        if action == expected:
            stops[action] += 1
            expected = {"reserve": "abandon", "abandon": "finish", "finish": "reserve"}[action]
            raise Lost()

    def worker(frame):
        delivered.append(frame)
        return rules.propose(frame)

    while True:
        try:
            result = q.run(worker, after_commit=interrupt)
            break
        except Lost:
            q.graph.close()
            q = client.task_graph(run, project="crash").work(judge)
    check(result == rules.reopen(q.graph).inspect())
    check(inspect_frames(q, case, docs, result, delivered, slots=slots, retries=512) > 0)
    check(result.status == "complete" and observation(result) == cases.dispatch_oracle(case))
    check(result.calls == result.abandoned + len(delivered))
    check(result.events == 4 * stops["reserve"] and len(set(stops.values())) == 1)
    check(
        Counter(f["job"]["name"] for f in delivered)
        == Counter(result.tasks.keys()) + Counter(match5=1, match6=1)
    )
    check(result.abandoned == len(delivered) if slots == 1 else result.abandoned > 0)
    print(
        json.dumps(
            dict(
                slots=slots,
                stops=stops,
                calls=result.calls,
                abandoned=result.abandoned,
                invoked=len(delivered),
                traffic=result.traffic,
            )
        ),
        flush=True,
    )
    q.graph.close()


if __name__ == "__main__":
    with TemporaryDirectory() as folder, Client(folder) as c:
        c._controller.local_pool = Pool(Path(folder) / "local.lock")
        for width in (2, 1):
            trial(c, width)
