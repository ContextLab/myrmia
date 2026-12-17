"""Freeze and run the paired v2 comparison. No dispatch during preparation or scoring."""

from benchmarks import study_gate
import argparse
import fcntl
import json
import os
from pathlib import Path
import random
import secrets
import shutil
from statistics import fmean
import subprocess
import sys
import zipfile

from myrmia import Client
from myrmia.delivery import canonical, digest
from myrmia.native import WEIGHTS, checksum
from . import complete_hotpot as pilot, hotpot_v2_runner as runner
from .hotpot_v2_scoring import ARMS, ABLATIONS, evaluate, gold, report, require, sidecar
from .hotpot_v2_audit import review
from .hotpot_v2_backend import preflight, verify_threads

DEFECT = "5ae61bfd5542992663a4f261"
DATA = "91d903fc2d904fa104bf1c4464692cdb3ef255f8b7766597ee09e2d05bba8875"
ROOT = Path(__file__).resolve().parents[1]


def write(path, data):
    study_gate.legacy_entry("hotpot_v2.write")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data if isinstance(data, bytes) else canonical(data))
    tmp.replace(path)


def select(rows, n, extra=()):
    ids = {r["id"] for r in rows}
    require(
        len(ids) == len(rows) and DEFECT in ids and set(extra) <= ids,
        "Invalid validation set or exclusions",
    )
    order = sorted(ids, key=lambda i: digest(("myrmia-v1/" + i).encode()))
    exclusions = set(order[:1040]) | {DEFECT} | set(extra)
    eligible = sorted(ids - exclusions, key=lambda i: digest(("myrmia-v2/" + i).encode()))
    require(128 <= n <= len(eligible), "Need >=128 disjoint questions")
    return eligible[:n], sorted(exclusions), order[1024:1040]


def schedule(ids, modes):
    base = list(modes)
    random.Random(1024).shuffle(base)
    orders = []
    for i in range(len(base)):
        order = base[i:] + base[:i]
        orders.extend([order, order[::-1]])
    cycles, tail = divmod(len(ids), len(orders))
    # For an incomplete block take one full rotation first. This keeps position
    # counts within one even at n=128, where eight final questions remain.
    arranged = orders * cycles + (orders[::2] + orders[1::2])[:tail]
    return [[qid, mode] for qid, order in zip(ids, arranged, strict=True) for mode in order]


def sources():
    paths = [
        *(
            p
            for p in ROOT.glob("myrmia/**/*")
            if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith(".")
        ),
        *ROOT.glob("benchmarks/hotpot_v2*.py"),
        *[
            ROOT / "benchmarks" / name
            for name in ("hotpot.py", "complete_hotpot.py", "score_complete_hotpot.py")
        ],
    ]
    return {str(p.relative_to(ROOT)): checksum(p) for p in sorted(paths)}


def archive(path, folder):
    study_gate.legacy_entry("hotpot_v2.archive")
    with zipfile.ZipFile(path) as z:
        base = "hotpot-reader/"
        manifest = json.loads(z.read(base + "manifest.json"))
        for name, sha in manifest["code"].items():
            prefix = "benchmarks/" if "hotpot" in name else "myrmia/"
            require(
                digest(z.read(base + "source/" + prefix + name)) == sha, "Wrong archived source"
            )
        for suffix in ("", "preserved/"):
            for name in ("predictions.jsonl", "scores.json", "manifest.json"):
                z.getinfo(base + suffix + name)
        require(
            manifest["dataset_sha256"] == DATA
            and manifest["weights"] == WEIGHTS
            and manifest["directions"] == pilot.DIRECTIONS
            and manifest["task"] == pilot.INSTRUCTION,
            "Pilot changed",
        )
    shutil.copyfile(path, folder / "pilot.zip")
    return manifest


def estimate(n, modes, cap=128, profile=None):
    seconds = {"reader": 109.053, "matched": 109.053, "prefix": 8.182, "full": 12.235}
    for mode in ("evidence", *ABLATIONS):
        seconds[mode] = 109.053 * cap / (327 / 16)
    if profile:
        require(
            all(
                any(
                    x["mode"] == mode
                    and x["calls"] - x["unknown_usage"] > x["probes"] == 1
                    and (mode != "evidence" or "search" in x["retrieval"])
                    for x in profile
                )
                for mode in ARMS + ABLATIONS
            ),
            "Incomplete profile",
        )
        for mode in modes:
            seconds[mode] = fmean(x["seconds"] for x in profile if x["mode"] == mode)
        cap = max(64, 16 * ((max(x["calls"] for x in profile) * 5 + 63) // 64))
    return dict(
        common_cap=cap,
        max_calls=n * sum(2 if mode in runner.DIRECT else cap for mode in modes),
        per_item_seconds={mode: seconds[mode] for mode in modes},
        hours=n * sum(seconds[m] for m in modes) / 3600,
        local_api_usd=0,
        basis="development profile"
        if profile
        else "historic controls, evidence at provisional cap",
    )


def verified_profile(folder, engine):
    """Derive the launch ceiling from authenticated calls, including incomplete arms."""
    study_gate.legacy_entry("hotpot_v2.verified_profile")
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        study = validate(folder)
        require(
            study["kind"] == "development"
            and study["code"] == sources()
            and study["backend"] == engine
            and study["modes"] == list(ARMS + ABLATIONS),
            "Wrong development build or runtime",
        )
        records = predictions(folder, study)
        inputs = {x["id"]: x for x in json.loads((folder / "inputs.json").read_bytes())}
        with Client(folder / "state", max_workers=1) as client:
            for record in records:
                mode = record["mode"]
                budget = 2 if mode in runner.DIRECT else study["estimate"]["common_cap"]
                require(
                    runner.verify_prediction(
                        client.complete_reader,
                        folder,
                        inputs[record["qid"]],
                        record,
                        budget,
                        study["cpu_threads"],
                    )
                    and record["probes"] == 1,
                    "Missing instrumented development preflight",
                )
        return records


def prepare(dataset, folder, kind, count, extra=(), profile=None, archive_path=None):
    study_gate.legacy_entry("hotpot_v2.prepare")
    require(checksum(dataset) == DATA, "Use the original validation split")
    rows = {r["id"]: r for r in map(json.loads, dataset.read_text().splitlines())}
    ids, excluded, development = select(
        list(rows.values()), count if kind == "panel" else 128, extra
    )
    modes = ARMS
    if kind != "panel":
        require(1 <= count <= 16, "Development uses only pilot cases")
        ids = development[:count]
        modes = ARMS[:-1] if kind == "controls" else ARMS + ABLATIONS
    audit = (
        sorted(ids, key=lambda i: digest(("myrmia-blind-v2/1024/" + i).encode()))[:64]
        if kind == "panel"
        else []
    )
    engine = preflight()
    forecast = verified_profile(profile, engine) if profile else None
    budget = estimate(count, modes, profile=forecast)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    old = archive(archive_path or dataset.parent / "complete-hotpot/evidence.zip", folder)
    require(old["ids"] == development, "Pilot IDs changed")
    code = sources()
    for name, sha in code.items():
        target = folder / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        require(checksum(target) == sha, "Source changed during snapshot")
    inputs = [
        dict(id=i, question=rows[i]["question"], docs=list(pilot.documents(rows[i]["context"])))
        for i in ids
    ]
    write(folder / "inputs.json", inputs)
    write(
        folder / "sidecar.json",
        {i: dict(row=rows[i], mapping=sidecar(rows[i]["context"])) for i in ids},
    )
    write(folder / "blind.key", secrets.token_bytes(32))
    files = {p.name: checksum(p) for p in folder.iterdir() if p.is_file()}
    manifest = dict(
        version=2,
        kind=kind,
        ids=ids,
        excluded=excluded,
        dataset=DATA,
        code=code,
        audit=audit,
        files=files,
        modes=list(modes),
        schedule=schedule(ids, modes),
        model=pilot.MODEL,
        backend=engine,
        cpu_threads=engine["cpu_threads"],
        greedy=True,
        slots=1,
        context=1024,
        full=8192,
        instructions=[pilot.INSTRUCTION, runner.MATCHED, runner.EVIDENCE],
        directions=pilot.DIRECTIONS,
        bootstrap=dict(samples=20000, seed=1024),
        exploratory=True,
        estimate=budget,
        profile=forecast,
        launchable=kind != "panel" or bool(forecast),
    )
    write(folder / "manifest.json", manifest)
    runner.initialize(folder / "trial.db", manifest)
    return dict(
        n=count,
        excluded=len(excluded),
        audit=len(audit),
        scheduled=len(manifest["schedule"]),
        launchable=manifest["launchable"],
        cpu_threads=manifest["cpu_threads"],
        **budget,
    )


def validate(folder):
    study_gate.legacy_entry("hotpot_v2.validate")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    require(
        verify_threads(manifest) == manifest["backend"]["cpu_threads"], "Inconsistent CPU setting"
    )
    for name, sha in manifest["files"].items():
        require(checksum(folder / name) == sha, "Changed study file " + name)
    for name, sha in manifest["code"].items():
        require(checksum(folder / "source" / name) == sha, "Changed source snapshot")
    path = folder / "trial.db"
    require(path.is_file(), "Missing study journal. Do not redispatch.")
    with runner.connect(path) as db:
        frozen = digest(canonical(manifest))
        require([x[0] for x in db.execute("SELECT hash FROM study")] == [frozen], "Changed study")
        entries = list(
            db.execute(
                "SELECT qid,mode,authorization,budget,context,prediction IS NOT NULL AS done "
                "FROM arms ORDER BY rowid"
            )
        )
        require(
            [[x["qid"], x["mode"]] for x in entries] == manifest["schedule"][: len(entries)]
            and all(x["authorization"] == frozen for x in entries)
            and all(
                x["budget"]
                == (2 if x["mode"] in runner.DIRECT else manifest["estimate"]["common_cap"])
                and x["context"] == (8192 if x["mode"] == "full" else 1024)
                for x in entries
            )
            and all(x["done"] for x in entries[:-1]),
            "Invalid order or authorization",
        )
    return manifest


def predictions(folder, manifest):
    study_gate.legacy_entry("hotpot_v2.predictions")
    with runner.connect(folder / "trial.db") as db:
        records = {}
        for r in db.execute("SELECT * FROM arms WHERE prediction IS NOT NULL"):
            value = json.loads(r["prediction"])
            require(
                (r["qid"], r["mode"], r["rid"]) == (value["qid"], value["mode"], value["id"]),
                "Mixed arm results",
            )
            records[r["qid"], r["mode"]] = value
    require(set(records) == set(map(tuple, manifest["schedule"])), "Incomplete panel")
    return [records[tuple(k)] for k in manifest["schedule"]]


def run(folder, manifest):
    study_gate.legacy_entry("hotpot_v2.run")
    require(
        manifest["launchable"], "Freeze a new panel after profiling all arms on development data"
    )
    require(preflight() == manifest["backend"], "Native runtime changed")
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for i, (qid, mode) in enumerate(manifest["schedule"]):
            with runner.connect(folder / "trial.db") as db:
                if db.execute(
                    "SELECT 1 FROM arms WHERE qid=? AND mode=? AND prediction IS NOT NULL",
                    (qid, mode),
                ).fetchone():
                    continue
            print(i + 1, len(manifest["schedule"]), mode, flush=True)
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "benchmarks.hotpot_v2",
                    "_arm",
                    str(folder.resolve()),
                    str(i),
                ],
                check=True,
                cwd=folder / "source",
                pass_fds=(lock.fileno(),),
                env=dict(os.environ, MYRMIA_CPU_THREADS=str(verify_threads(manifest))),
            )
    write(
        folder / "predictions.jsonl",
        b"".join(canonical(x) + b"\n" for x in predictions(folder, manifest)),
    )


def arm(folder, manifest, index):
    study_gate.legacy_entry("hotpot_v2.arm")
    require(manifest["launchable"] and sources() == manifest["code"], "Run from approved snapshot")
    cpu_threads = verify_threads(manifest)
    with runner.connect(folder / "trial.db") as db:
        completed = db.execute("SELECT count(*) FROM arms WHERE prediction IS NOT NULL").fetchone()[
            0
        ]
        require(index == completed < len(manifest["schedule"]), "Unexpected dispatch order")
    qid, mode = manifest["schedule"][index]
    item = next(i for i in json.loads((folder / "inputs.json").read_bytes()) if i["id"] == qid)
    budget = 2 if mode in runner.DIRECT else manifest["estimate"]["common_cap"]
    # Fail before journaling a new arm when another controller owns the local
    # inference pool. The same controller shares this lease with its worker.
    with (
        Client(folder / "state", max_workers=1) as client,
        client.complete_reader.controller.local_pool.reserve(),
    ):
        result = runner.execute(
            client, folder, item, mode, budget, digest(canonical(manifest)), cpu_threads
        )
    print(result["status"], result["calls"], result["seconds"], result.get("error", ""), flush=True)


def score(folder, manifest):
    study_gate.legacy_entry("hotpot_v2.score")
    cpu_threads = verify_threads(manifest)
    index = json.loads((folder / "sidecar.json").read_bytes())
    values = {
        i: dict(
            id=i,
            question=s["row"]["question"],
            answer=s["row"]["answer"],
            gold=sorted(gold(s["row"])),
            arms={},
        )
        for i, s in index.items()
    }
    inputs = {x["id"]: x for x in json.loads((folder / "inputs.json").read_bytes())}
    with (
        runner.connect(folder / "trial.db") as db,
        Client(folder / "state", max_workers=1) as client,
    ):
        for record in predictions(folder, manifest):
            i, mode = record["qid"], record["mode"]
            s = index[i]
            budget = 2 if mode in runner.DIRECT else manifest["estimate"]["common_cap"]
            runner.verify_prediction(
                client.complete_reader, folder, inputs[i], record, budget, cpu_threads
            )
            item = evaluate(s["row"], record, s["mapping"])
            raw = canonical(item).decode()
            db.execute("INSERT OR IGNORE INTO scores VALUES(?,?,?)", (i, mode, raw))
            require(
                db.execute("SELECT score FROM scores WHERE qid=? AND mode=?", (i, mode)).fetchone()[
                    0
                ]
                == raw,
                "Score changed after materialization",
            )
            values[i]["arms"][mode] = item
    rows = [values[i] for i in manifest["ids"]]
    write(folder / "items.json", rows)
    write(
        folder / "gold.json",
        [dict(_id=r["id"], answer=r["answer"], supporting_facts=r["gold"]) for r in rows],
    )
    for mode in manifest["modes"]:
        write(
            folder / (mode + "-predictions.json"),
            dict(
                answer={r["id"]: r["arms"][mode]["answer"] for r in rows},
                sp={r["id"]: r["arms"][mode]["sources"] for r in rows},
            ),
        )

    summary = report(rows, manifest["modes"])
    summary["cpu_threads"] = cpu_threads
    if manifest["audit"]:
        audit = review(
            rows,
            manifest["audit"],
            (folder / "blind.key").read_bytes().hex(),
            folder / "reviews",
        )
        summary.update(audit=audit, support_gate=audit["support_gate"])
    summary["qa_gate"] = bool(
        manifest["kind"] == "panel" and summary["support_gate"] and summary["qa_metric_gate"]
    )
    write(folder / "scores.json", summary)
    return dict(records=len(rows) * len(manifest["modes"]), directory=str(folder))


def main():
    study_gate.legacy_entry("hotpot_v2.main")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("dataset", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--kind", choices=("panel", "development", "controls"), default="panel")
    p.add_argument("--count", type=int)
    p.add_argument("--profile", type=Path)
    p.add_argument("--exclude", type=Path, help="Additional previously inspected IDs, one per line")
    p.add_argument("--archive", type=Path)
    for name in ("run", "score", "check", "_arm"):
        p = commands.add_parser(name)
        p.add_argument("folder", type=Path)
        if name == "_arm":
            p.add_argument("index", type=int)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.command == "prepare":
        result = prepare(
            args.dataset,
            folder,
            args.kind,
            args.count if args.count is not None else (128 if args.kind == "panel" else 1),
            args.exclude.read_text().splitlines() if args.exclude else [],
            args.profile,
            args.archive,
        )
    else:
        manifest = validate(folder)
        if args.command == "_arm":
            return arm(folder, manifest, args.index)
        if args.command == "run":
            return run(folder, manifest)
        if args.command == "score":
            if manifest["kind"] == "panel" and ROOT != folder / "source":
                subprocess.run(
                    [sys.executable, "-m", "benchmarks.hotpot_v2", "score", str(folder)],
                    cwd=folder / "source",
                    check=True,
                )
                return
            with (folder / "lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                result = score(folder, manifest)
        else:
            result = dict(manifest["estimate"], cpu_threads=manifest["cpu_threads"])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    study_gate.legacy_entry("hotpot_v2.main")
    main()
