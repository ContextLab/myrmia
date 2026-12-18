"""Exercise the text compiler and independent explanation with no model calls."""

from pathlib import Path
import json
import tempfile

from myrmia import Client
from myrmia.admission import Pool
from myrmia.task_decision import open_decision
from myrmia.task_graph import require
from myrmia.task_work import Limits

from .task_cases import dispatch_cases, dispatch_oracle, permute


def run():
    with tempfile.TemporaryDirectory() as directory, Client(directory) as client:
        client._controller.local_pool = Pool(Path(directory) / "offline.lock")
        for domain in (0, 1):
            for variant, case in enumerate(dispatch_cases(domain)):
                expected, reason = dispatch_oracle(case)
                for shuffled in (False, True):
                    parts = case.parts
                    if shuffled:
                        parts = tuple(permute(parts, "E3", domain * 8 + variant))
                    for slots in (1, 2):
                        task = client.stage_decision(
                            parts,
                            project="offline",
                            limits=Limits(context=8192, reply=2048, slots=slots),
                        )
                        answer = task.solve()
                        recovered = open_decision(
                            client.task_graph(task.graph.id, project="offline")
                        )
                        require(answer == recovered.result(), "Inconsistent result")
                        require(
                            answer.destinations == ((expected[0],) if expected[0] else ())
                            and answer.eligible is expected[1]
                            and answer.status == reason.split()[0],
                            "Independent oracle disagrees",
                        )
                        if reason.startswith("failed"):
                            require(
                                len(answer.failed) == 1
                                and case.parts[int(reason[-1]) - 1].startswith(
                                    f"Test {answer.failed[0]} "
                                ),
                                "Wrong explanation",
                            )
                        report = task.queue.inspect()
                        require(report.counts["class"] == 1, "The classification must be shared")
                        print(
                            json.dumps(
                                dict(
                                    domain=domain,
                                    variant=variant,
                                    shuffled=shuffled,
                                    slots=slots,
                                    jobs=report.calls,
                                    status=answer.status,
                                    destinations=answer.destinations,
                                    eligible=answer.eligible,
                                    failed=answer.failed,
                                    correct=True,
                                )
                            ),
                            flush=True,
                        )


if __name__ == "__main__":
    run()
