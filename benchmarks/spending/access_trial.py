"""Single-use opening check and independent generation arms. No answer key input."""

from contextlib import contextmanager
import hashlib
from pathlib import Path
import subprocess
import sys
import time

from myrmia import project
from . import independent_access as study, probe_transport as probe
from .autonomous_access import clock, drain
from .checked_access import load
from .paper_transport import require, reconcile
from .scripted_access import Source, ENDPOINT

ROOT = Path(__file__).resolve().parents[2]
ORDER = ("direct", "client")


def inputs(folder):
    paths = folder / "inputs"
    require(
        {p.name for p in paths.iterdir()} == {"question.txt", "log.txt"}, "Unexpected assignment"
    )
    hashes = load(ROOT / "plans/allocation/independent-inputs.json")
    raw = {n: (paths / n).read_bytes() for n in ("question.txt", "log.txt")}
    require({n: hashlib.sha256(b).hexdigest() for n, b in raw.items()} == hashes, "Source changed")
    return Source(*(b.decode("utf-8") for b in raw.values()))


def files(folder):
    return {
        str(p.relative_to(folder)): probe.sha(p) for p in sorted(folder.rglob("*")) if p.is_file()
    }


def revision():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()

    require(not git("status", "--porcelain") and project.GUIDE_VERSION == 1, "Use clean candidate")
    result = probe.manifest()
    del result["messages"]
    tracked = git(
        "ls-files",
        "myrmia",
        "benchmarks/spending",
        "plans/allocation/independent*",
        "plans/allocation/compact-access.md",
        "plans/allocation/autonomous-access.md",
        "tests/test_independent_access.py",
    ).splitlines()
    result["scripts"].update({n: probe.sha(ROOT / n) for n in tracked})
    for pkg in ("myrmia", "benchmarks/spending"):
        require(
            all(str(p.relative_to(ROOT)) in tracked for p in (ROOT / pkg).rglob("*.py")),
            "Untracked module",
        )
    return result


def freeze(folder, live):
    base = revision()
    source = inputs(folder)
    base.update(
        endpoint=ENDPOINT,
        raw_inputs={
            "question.txt": hashlib.sha256(source.question.encode()).hexdigest(),
            "log.txt": hashlib.sha256(source.log.encode()).hexdigest(),
        },
        question=study.digest(source.question),
        source=study.digest(source.log),
        guide=study.digest(study.GUIDE),
        order=list(ORDER if live else reversed(ORDER)),
        context=4096,
        seconds=600,
        calls=16,
        budget=65536,
        max_tokens=512,
        temperature=0,
        stream=False,
        caller_margin=257,
        guard_margin=129,
        generation=live,
    )
    if live:
        gate = folder / "opening"
        require(
            load(gate / "freeze.json") == dict(base, generation=False, order=list(reversed(ORDER))),
            "Opening revision changed",
        )
        require((gate / "attempt").exists() and not (gate / "stop.json").exists(), "Opening failed")
        starts = load(gate / "results.json")
        seal = starts.pop("records")
        require(
            starts["forwarded"] == 0
            and seal == {k: v for k, v in files(gate).items() if k != "results.json"},
            "Unverified opening",
        )
        for arm in ORDER:
            require(
                starts[arm] == load(gate / arm / "signature.json")
                and starts[arm]["preview"] == study.digest(starts["preview"]),
                "Unverified start",
            )
        base.update(starts=starts, opening_files=files(gate))
    return base


@contextmanager
def timed(path):
    start = time.monotonic()
    probe.save(path / "begin.json", dict(when=time.time()))
    try:
        with clock() as deadline:
            yield deadline
    finally:
        probe.save(path / "end.json", dict(when=time.time(), elapsed=time.monotonic() - start))


def arm(folder, client, deadline, source, starts, *, handoff=False):
    name = "client" if client else "direct"
    with probe.service(folder, deadline, transport=study.service.Endpoint, handoff=handoff) as (
        rpc,
        log,
    ):
        obs = study.prepare(folder, client, rpc, log, deadline, source, starts[name])
        case = study.run_case(obs, starts["preview"])
    drain()
    reconcile(log.read_text(errors="replace"), obs.guard.receipts)
    return dict(
        result=case["result"],
        receipts=obs.guard.receipts,
        reserved=65536 - obs.guard.remaining,
        metadata=obs.calls,
    )


def trial(folder, live):
    path = folder / ("trial" if live else "opening")
    with (path / "attempt").open("x"):
        try:
            assigned = load(path / "freeze.json")
            if live:
                results = {}
                for name in ORDER:
                    require(freeze(folder, True) == assigned, "Changed trial")
                    drain()
                    dest = path / name
                    dest.mkdir()
                    with timed(dest) as deadline:
                        results[name] = arm(
                            dest,
                            name == "client",
                            deadline,
                            inputs(folder),
                            assigned["starts"],
                            handoff="direct" in results,
                        )
                    probe.save(dest / "complete.json", results[name])
            else:
                require(freeze(folder, False) == assigned, "Changed gate")
                drain()
                with timed(path) as deadline:
                    results = study.gate(path, inputs(folder), deadline)
                results["records"] = files(path)
            probe.save(path / "results.json", results)
        except BaseException as exc:
            probe.save(path / "stop.json", dict(error=type(exc).__name__, reason=str(exc)))
            raise


def main(action, folder):
    folder = Path(folder)
    require(action in ("freeze-opening", "opening", "freeze-trial", "trial"), "Unknown action")
    live = action.endswith("trial")
    if action.startswith("freeze-"):
        frozen = freeze(folder, live)
        target = folder / ("trial" if live else "opening")
        target.mkdir(mode=0o700)
        probe.save(target / "freeze.json", frozen)
    else:
        trial(folder, live)


if __name__ == "__main__":
    main(*sys.argv[1:])
