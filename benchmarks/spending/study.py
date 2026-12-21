"""Run one local case per fresh process. Never overwrite or repair a first outcome."""

import os
import sys
import time
import random
import resource
from pathlib import Path
from machines import ROOT, read, dump, digest, service, BIG, SMALL, SERVER, ENDPOINT


def freeze():
    cases = read("text.json") + read("project.json")
    assert [x["id"] for x in cases] == list(range(1, 13))
    dump(
        Path("requests.json"),
        [dict(id=x["id"], prompt=x["prompt"], files=x["files"]) for x in cases],
    )
    rng = random.Random(771223)
    order = []
    for budget, ids in [(4, list(range(1, 9))), (16, list(range(1, 9))), (16, list(range(9, 13)))]:
        arms = ["AB", "BA"] * (len(ids) // 2)
        rng.shuffle(arms)
        for i, ab in zip(ids, arms):
            order.extend([[i, budget, a] for a in ab])
    order = order[:2] + order[16:18] + order[32:34] + order[2:16] + order[18:32] + order[34:]
    files = "hardware.json text.json project.json requests.json study.py machines.py next-phase.md rules.md direct.txt qasper.tgz evaluator.py".split()
    files += list(map(str, sorted(Path("base").rglob("*.py"))))
    dump(
        Path("freeze.json"),
        dict(
            baseline="d10cf16",
            seed=771223,
            utc=time.time(),
            order=order,
            hashes={p: digest(p) for p in files},
        ),
    )


def attempt(p, case, limit, arm):
    from myrmia import Client

    args = dict(prompt=case["prompt"], sole_model=True)
    if case["files"]:
        args.update(files=case["files"])
    if arm != "base":
        args.update(max_calls=limit)
    if arm == "B":
        args.update(preserve_recheck=True)
    with Client(p / "state") as c:
        assert c.discover(endpoint=ENDPOINT) == [str(BIG)]
        args.update(worker=c.add_worker(str(BIG), endpoint=ENDPOINT))
        dump(p / "ask.json", args)
        t = time.monotonic()
        try:
            result = dict(status="returned", text=c.ask(**args))
        except Exception as e:
            result = dict(status="exception", type=type(e).__name__, message=str(e))
        result["seconds"] = time.monotonic() - t
        dump(p / "first.json", result)
        subs = c.submissions()
        dump(p / "submissions.json", subs)
        assert len(subs) == 1
        sub = subs[0]
        trace = c.trace(sub["id"])
        dump(p / "trace.json", trace)
        dump(p / "usage.json", c.usage(sub["id"]))
        for name, body in case["files"].items():
            assert c.original(sub["id"], name) == body.encode()
        if sub["run_id"]:
            run = c.run(sub["run_id"])
            for i, f in enumerate(run.artifacts()):
                (p / f"opened-{i}").write_bytes(f.read_bytes())
            dump(p / "events.json", run.events())
        sent = [e for e in trace["events"] if e["kind"] == "send"]
        print(p, result["status"], round(result["seconds"], 2), len(sent), flush=True)
        assert len(sent) <= limit


def run(mode):
    os.environ["MYRMIA_OPENJEV"] = "off"
    spec = read("freeze.json")
    assert all(digest(f) == v for f, v in spec["hashes"].items())
    machine = read("hardware.json")
    for file, key in [(SERVER, "server"), (BIG, "big"), (SMALL, "small")]:
        assert (file.name, file.stat().st_size, file.stat().st_mtime_ns) == tuple(
            machine[key][k] for k in ["name", "size", "mtime"]
        )
    folder = Path(mode)
    folder.mkdir()
    sys.path.insert(0, str(ROOT / ("base" if mode == "baseline" else "candidate")))
    import myrmia

    assert Path(myrmia.__file__).resolve().is_relative_to(Path(sys.path[0]))
    dump(
        folder / "source.json",
        {str(f): digest(f) for f in sorted(Path(myrmia.__file__).parent.rglob("*.py"))},
    )
    for i, limit, arm in (
        [(i, 16, "base") for i in range(1, 13)] if mode == "baseline" else spec["order"]
    ):
        case = read("requests.json")[i - 1]
        p = folder / f"{i:02}-{limit}-{arm}"
        p.mkdir()
        dump(p / "start.json", dict(utc=time.time(), freeze=digest("freeze.json")))
        try:
            with service(p, BIG):
                attempt(p, case, limit, arm)
        except Exception as exc:
            dump(p / "blocked.json", dict(type=type(exc).__name__, message=str(exc)))
            raise
        finally:
            dump(
                p / "end.json",
                dict(
                    utc=time.time(),
                    child_peak=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                ),
            )


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        freeze()
    elif sys.argv[1] in ("baseline", "paired"):
        run(sys.argv[1])
