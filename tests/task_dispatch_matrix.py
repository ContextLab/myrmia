"""E4 synthetic worker trials using actual tokenizer costs. No inference."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import mkdtemp
from types import SimpleNamespace
from dataclasses import asdict
from benchmarks.task_observer import Watch
import json
import secrets
import os
from myrmia.native import BUILD, LIBRARIES, WEIGHTS
from myrmia.delivery import canonical, Llama
import subprocess
import sys
import time

from myrmia import Client
from myrmia.native_worker import Worker
from tests.test_task_dispatch import matrix, QUESTIONS, OPERATORS


def protocol():
    hardware = dict(
        machine=os.uname().machine,
        os=os.uname().sysname,
        release=os.uname().release,
        cpus=os.cpu_count(),
    )
    if sys.platform == "darwin":
        for k in ("hw.memsize", "machdep.cpu.brand_string"):
            hardware[k] = subprocess.check_output(["sysctl", "-n", k], text=True).strip()
    return dict(
        hardware=hardware,
        engine=dict(
            build=BUILD,
            libraries=LIBRARIES,
            gguf=WEIGHTS,
            template=Llama.template,
            wrapper=sha256(canonical([Llama.before, Llama.after])).hexdigest(),
        ),
        fixture=sha256(canonical(QUESTIONS)).hexdigest(),
        settings=dict(
            inference=False,
            contexts=[512, 1024, 4096],
            slots=1,
            threads=int(os.environ.get("MYRMIA_CPU_THREADS", "8")),
            reserve=48,
            headroom=8,
            evidence_fraction=0.6,
            schedules=["ordinary", "linked"],
            order="fixed",
            profile="synthetic",
        ),
        limits=dict(memory=8 << 30, disk=4 << 30, seconds=600),
    )


def run():
    def hash_file(path):
        return sha256(Path(path).read_bytes()).hexdigest()

    files = (
        "tests/task_dispatch_matrix.py",
        "tests/task_dispatch_audit.py",
        "benchmarks/task_observer.py",
        "tests/test_task_dispatch.py",
        "tests/test_task_ability.py",
        "myrmia/task_dispatch.py",
        "myrmia/task_ability.py",
        "myrmia/task_work.py",
        "myrmia/task_graph.py",
        "myrmia/native_worker.py",
        "myrmia/native.py",
        "myrmia/delivery.py",
        "benchmarks/task_matrix.py",
        "plans/task-graph/EXPERIMENTS.md",
    )
    evidence = dict(
        head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        command="python -B -m tests.task_dispatch_matrix",
        python=sys.version,
        hashes={f: hash_file(f) for f in files},
        protocol=protocol(),
        runs=[],
    )
    cache = Path(".benchmarks")
    cache.mkdir(exist_ok=True)
    root = Path(mkdtemp(prefix="e4-", dir=cache))
    print("Private evidence", root, file=sys.stderr)
    (root / "inputs.json").write_text(json.dumps(evidence))
    limits = SimpleNamespace(**evidence["protocol"]["limits"])
    if evidence["protocol"]["settings"]["threads"] != 4:
        raise ValueError("Set MYRMIA_CPU_THREADS=4")
    with Watch(root, limits) as meter:
        collect(root, meter, evidence)
    samples = meter.samples
    (root / "resources.json").write_text(json.dumps([asdict(s) for s in samples]))
    evidence["resources"] = dict(
        samples=len(samples),
        memory=max(s.memory for s in samples),
        disk=max(s.disk for s in samples),
        free=min(s.free for s in samples),
        elapsed_ms=samples[-1].ms,
        interval_ns=max(
            max(b.rss_ns - a.rss_ns, b.disk_ns - a.disk_ns) for a, b in zip(samples, samples[1:])
        ),
    )
    if evidence["hashes"] != {f: hash_file(f) for f in files}:
        raise ValueError("Changed build")
    rows = evidence.pop("runs")
    if len(rows) != 72 or any(len(r["outcomes"]) != 8 for r in rows):
        raise ValueError("Incomplete matrix")
    print(json.dumps(evidence))
    for row in rows:
        print(json.dumps(row))


def collect(root, meter, evidence):
    for size in (512, 1024, 4096):
        with (
            Client(root / str(size)) as c,
            closing(
                Worker(size, 1, secrets.token_bytes(32), pool=c._controller.local_pool)
            ) as encoder,
        ):
            expected = sha256(
                canonical([WEIGHTS, LIBRARIES, size, 1, 4, encoder.epoch, Llama.template])
            ).hexdigest()
            if encoder.identity != expected:
                raise ValueError("Unexpected tokenizer")
            for schedule in ("ordinary", "linked"):
                for op in OPERATORS:
                    if meter.failure:
                        raise meter.failure
                    t = time.monotonic()
                    outcomes = []
                    text = QUESTIONS[op][:4]
                    tokens = [len(encoder.prepare(s, 48)) for s in text]
                    if max(tokens) + 48 + 8 > size or any(
                        len(encoder.encode(s)) * 5 > size * 3 for s in text
                    ):
                        raise ValueError("Price outside window")
                    for q, w, r in matrix(c, [op], [size], [schedule], encoder):
                        info = q.graph.get(r.tasks["root"]).info["args"]
                        if tokens != [info["demand"]["prompt"], *info["control_tokens"]]:
                            raise ValueError("Price mismatch")
                        with q.graph._snapshot():
                            costs = [
                                json.loads(x["meta"])["state"]
                                for x in q.graph._db.execute(
                                    """SELECT r.meta FROM graph.entries r JOIN graph.entries task
                                ON task.seq=r.source WHERE r.kind='result' AND json_extract(task.meta,'$.op') IN ('probe','target')
                                ORDER BY r.seq"""
                                )
                            ]
                        if len(costs) != len(w.observed) or any(
                            x["tokens"] and x["tokens"] > 48 for x in costs
                        ):
                            raise ValueError("Incorrect response cost")
                        outcomes.append(
                            [
                                w.mode,
                                len(w.observed),
                                r.calls,
                                r.traffic,
                                r.answers["root"]["origin"],
                                q.graph.audit()["head"],
                                q.graph.id,
                                [[x["status"], x["tokens"]] for x in costs],
                            ]
                        )
                        q.graph.close()
                    evidence["runs"].append(
                        dict(
                            operator=op,
                            context=size,
                            schedule=schedule,
                            tokens=tokens,
                            session=encoder.identity,
                            epoch=encoder.epoch,
                            seconds=round(time.monotonic() - t, 3),
                            outcomes=outcomes,
                        )
                    )
                    print(size, schedule, op, file=sys.stderr, flush=True)


if __name__ == "__main__":
    run()
