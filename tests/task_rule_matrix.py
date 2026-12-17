"""Offline E3 correctness checks with real tokenization and no inference.

Run explicitly with the pinned tokenizer. No scored study inputs are involved.
"""

from contextlib import closing
from hashlib import sha256
import json
import secrets
from tempfile import TemporaryDirectory
import time
from threading import Barrier

from myrmia import Client, task_rules as rules
from myrmia.native_worker import Worker
from myrmia.task_graph import _json
from benchmarks import task_cases as cases
from tests.task_rule_audit import check, inspect_frames
from tests.test_task_rules import fixture, compile_case, observation


def measure(encoder, frames):
    maximum = 0
    for f in frames:
        answer = rules.propose(f)
        reply = len(encoder.encode(_json(answer.value)))
        prompt = encoder.prepare(_json(f), reply)
        maximum = max(maximum, len(prompt) + reply + 8)
        raw = 0
        for item in [f, *(i["value"] for i in f["inputs"])]:
            if type(item) is dict and "text" in item:
                raw += len(encoder.encode(item["text"]))
        check(raw <= int(0.6 * 1024))
    return maximum


def run():
    with (
        TemporaryDirectory() as folder,
        Client(folder) as client,
        closing(
            Worker(1024, 1, secrets.token_bytes(32), pool=client._controller.local_pool)
        ) as encoder,
    ):
        for domain in (0, 1):
            for variant in range(8):
                case, *_ = fixture(domain, variant)
                sizes = []

                def count(s):
                    sizes.append(len(encoder.encode(s)))
                    return sizes[-1]

                check(cases.verify_chains(case, count, 1024))
                target = cases.dispatch_oracle(case)
                for shuffled in (False, True):
                    for slots in (1, 2):
                        _, docs, steps, outputs = fixture(domain, variant, shuffled)
                        t = time.monotonic()
                        q = compile_case(client, docs, steps, outputs, slots=slots)
                        frames = []
                        gate = Barrier(slots, timeout=10)
                        originals = [
                            sha256(b"".join(q.graph.stream(src))).hexdigest()
                            for src in q.graph.sources()
                        ]

                        def invoke(frame):
                            if frame["attempt"] <= slots:
                                gate.wait()
                            frames.append(frame)
                            return rules.propose(frame)

                        s = q.run(invoke)
                        check(
                            s.status == "complete" and observation(s) == target and s.calls <= 256
                        )
                        mutations = inspect_frames(
                            q, case, docs, s, frames, slots=slots, shuffled=shuffled
                        )
                        peak = measure(encoder, frames)
                        check(rules.reopen(q.graph).inspect() == s)
                        print(
                            json.dumps(
                                dict(
                                    domain=domain,
                                    variant=variant,
                                    shuffled=shuffled,
                                    slots=slots,
                                    expected=target,
                                    observed=observation(s),
                                    calls=s.calls,
                                    mutations=mutations,
                                    traffic=s.traffic,
                                    tokens=sizes[-1],
                                    peak=peak,
                                    worker_session=encoder.identity,
                                    source_digest=sha256(_json(originals).encode()).hexdigest(),
                                    dispatch_digest=sha256(
                                        _json(sorted(frames, key=lambda f: f["attempt"])).encode()
                                    ).hexdigest(),
                                    seconds=round(time.monotonic() - t, 3),
                                )
                            ),
                            flush=True,
                        )
                        q.graph.close()


if __name__ == "__main__":
    run()
