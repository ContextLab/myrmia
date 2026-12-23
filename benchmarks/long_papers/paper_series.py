"""Single-use QASPER training series. Collection and replay never score answers."""

from dataclasses import replace
import json
import os
import sys

from myrmia import communication, resources
from . import capacity_trial as cap, study
from .capacity_trial import hashes, read, require, service, trial

ROOT = study.ROOT / ".benchmarks/paper-series"
SERIES = ROOT / "series"
PUBLIC = study.ROOT / "plans/allocation/paper-series"
PRODUCT = "589af73190119746d0373f9d5962fb746c79a193"
ORDERS = ("AWDSP", "PSDWA", "SPADW", "WDAPS", "DWPSA", "ASPWD")
PAPERS = ("1902.07285", "1808.05902", "1711.10124", "1909.00338", "1807.09671", "1705.03151")


def assignments():
    papers = study.tasks(replace(study.PASSAGE_TRIAL, offset=31, orders=ORDERS))
    require(tuple(r["paper"] for r, _ in papers) == PAPERS, "Wrong training papers")
    return [
        (
            dict(
                row,
                settings={k: cap.settings(k) for k in order},
                model=trial.MODEL,
                digest=trial.DIGEST,
                product=PRODUCT,
                protocol=9,
                plan=trial.digest((PUBLIC / "plan.md").read_bytes()),
            ),
            packet,
        )
        for (row, packet), order in zip(papers, ORDERS, strict=True)
    ]


def seals(folder):
    # Seal even the partial capture, never promoting it to a closed observation.
    return {
        str(p.relative_to(folder)): trial.digest(p.read_bytes())
        for p in sorted(folder.glob("*/*.json")) + sorted(folder.glob("*/*/*.json"))
    }


def check_protocol(path, key):
    data = read(path / key / "capture.json")
    wire = read(path / key / "wire.json")
    calls = [e["usage"] for e in wire if e["kind"] == "chat"]
    for name, kind, field in (
        ("cached", "prompt_tokens", "cached_tokens"),
        ("reasoning", "completion_tokens", "reasoning_tokens"),
    ):
        counts = [(c.get(kind + "_details") or {}).get(field) for c in calls]
        for count, usage in zip(counts, calls, strict=True):
            require(
                count is None or type(count) is int and 0 <= count <= usage[kind],
                "Invalid token detail",
            )
        expected = None if None in counts else sum(counts)
        require(
            type(data[name]) is type(expected) and data[name] == expected, "Token detail mismatch"
        )
    if key != "D":
        if data["trace"]["run"] is None:
            cap.smoke.check_planning_stop(data)
        else:
            require(data["error"] in (None, "PromptError"), "Unexpected caller error")
        opts = data["trace"]["request"]["options"]
        require(
            opts.get("communication_version") == (9 if key in "PW" else None),
            "Pool version changed",
        )


def execute(folder, commit, items):
    folder.mkdir(mode=0o700)
    trial.save(folder / "freeze.json", dict(commit=commit, assignments=[r for r, _ in items]))
    index, phase = 0, "setup"
    try:
        for index, (row, packet) in enumerate(items):
            phase = "setup"
            print("Paper", index + 1, row["paper"], row["order"], flush=True)
            path = folder / str(index)
            path.mkdir(mode=0o700)
            manifest = dict(row, commit=commit)
            trial.save(path / "input.json", manifest)
            phase = "collect"
            try:
                cap.collect_arms(path, manifest, packet, verify_arm=check_protocol)
            except BaseException as exc:
                if not (path / "complete.json").exists():
                    cap.stopped(path, exc, row["order"])
                raise
        index, phase = len(items), "finalize"
        cap.publish(folder / "complete.json", dict(root=hashes(folder), files=seals(folder)))
    except BaseException as exc:
        # A signal may arrive just after linking a complete marker.
        if (folder / "complete.json").exists():
            raise
        if phase == "collect" and (folder / str(index) / "complete.json").exists():
            index += 1
            phase = "finalize" if index == len(items) else "setup"
        cap.publish(
            folder / "stop.json",
            dict(
                root=hashes(folder),
                files=seals(folder),
                index=index,
                phase=phase,
                error=type(exc).__name__,
            ),
        )
        raise


def run():
    require(not trial.command("git", "status", "--porcelain"), "Use a clean checkout")
    require(
        trial.command("git", "rev-parse", "HEAD:myrmia") == PRODUCT
        and communication.VERSION == 9
        and resources.SECTION_HEADROOM == 0.5,
        "Product changed",
    )
    items = assignments()
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not SERIES.exists(), "Attempt exists")
    service.headroom(service.resources(ROOT), loading=True)
    execute(SERIES, trial.command("git", "rev-parse", "HEAD"), items)


def replay(folder=SERIES):
    return replay_assignments(folder, assignments())


def replay_assignments(folder, items):
    partial = (folder / "stop.json").exists()
    end = "stop.json" if partial else "complete.json"
    doc = read(folder / end)
    count = len(items)
    if partial:
        index, phase, error = (doc.pop(k) for k in ("index", "phase", "error"))
        require(
            type(index) is int
            and (
                (0 <= index < count and phase in ("setup", "collect"))
                or (index == count and phase == "finalize")
            )
            and isinstance(error, str)
            and error,
            "Bad stop",
        )
        count = index + (phase == "collect")
    root = hashes(folder)
    root.pop(end)
    require(
        set(root) == {"freeze.json"} and doc == dict(root=root, files=seals(folder)),
        "Changed series",
    )
    freeze = read(folder / "freeze.json")
    require(freeze["assignments"] == [r for r, _ in items], "Changed assignments")
    names = {p.name for p in folder.iterdir() if p.is_dir()}
    if partial and phase == "setup" and str(index) in names:
        require(
            {p.name for p in (folder / str(index)).iterdir()} <= {"input.json"},
            "Unexpected setup work",
        )
        names.remove(str(index))
    require(names == set(map(str, range(count))), "Wrong series prefix")
    verified = []
    for index, assignment in enumerate(items[:count]):
        path = folder / str(index)
        order = assignment[0]["order"]
        failed = partial and phase == "collect" and index == count - 1
        require((path / "failure.json").exists() == failed, "Unexpected stop")
        if failed:
            require(read(path / "failure.json")["error"] == error, "Wrong stop reason")
        saved, packet, results = cap.replay(path, assignment=assignment)
        require(saved["commit"] == freeze["commit"], "Wrong build")
        for key in results:
            check_protocol(path, key)
        opened = [k for k in order if (path / k).exists()]
        attempted = [k for k in order if (path / k / "dispatch.json").exists()]
        require(
            opened == list(order[: len(opened)])
            and attempted == opened[: len(attempted)]
            and list(results) == attempted[: len(results)]
            and {p.name for p in path.iterdir() if p.is_dir()} <= {"client-home", *opened},
            "Unexpected assignment",
        )
        verified.append((saved, packet, results))
    return verified


if __name__ == "__main__":
    os.umask(0o077)
    require(__debug__, "Enable assertions")
    if sys.argv[1:] == ["run"]:
        run()
    elif sys.argv[1:] == ["replay"]:
        print(
            json.dumps(
                [{k: v[0] for k, v in results.items()} for _, _, results in replay()], indent=2
            )
        )
    else:
        raise SystemExit("Choose run or replay")
