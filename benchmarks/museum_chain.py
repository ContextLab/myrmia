"""Independently generate and grade the large-evidence task.

Use "freeze" only to reproduce the original fixture. "prepare" snapshots
that unchanged fixture and the implementation before inference. "run" and
"score" execute from the snapshot, with one dispatch per case and no retries.
Only the question and the UTF-8 documents are passed to Reader.
"""

from benchmarks import study_gate
import argparse
import fcntl
import io
import hashlib
import json
import math
from pathlib import Path
import os
import random
import re
import resource
import secrets
import shutil
import sqlite3
import string
import subprocess
import sys
import time

from myrmia import Client, ledger
from myrmia.delivery import digest, canonical
from myrmia.native_worker import Worker
from myrmia.native import BUILD, LIBRARIES, WEIGHTS, checksum, require
from .hotpot_v2_backend import threads, verify_backend, verify_threads

ROOT = Path(".benchmarks/museum")
CASES = ("base", "flip", "absent", "opposed")
SEED = 680832019
# Pinned before this protocol was introduced. Includes the tokenizer measurement.
FIXTURE = "522ef9799b533cde9e8700062ae936fc3d6f03c669cd1ac7090277e4403c1da1"
REPO = Path(__file__).resolve().parents[1]
OPTIONS = dict(
    context=1024,
    slots=1,
    worker="native",
    operation="evidence",
    format="answer",
    max_calls=400,
    fraction=0.6,
)


def trace(edges, start):
    path = []
    while start in edges:
        require(start not in path, "Cyclic path")
        path.append(start)
        start = edges[start]
    return path + [start]


def freeze():
    study_gate.legacy_entry("museum_chain.freeze")
    randomizer = random.Random(SEED)

    def label(n=102):
        return "".join(randomizer.choices(string.ascii_letters + string.digits, k=n))

    tiers = []
    route = []
    incoming = {}
    tokenizer = Worker(1024, 1, secrets.token_bytes(32))
    try:
        while True:
            current = [label() for _ in range(4)]
            chosen = randomizer.choice(current)
            if tiers:
                # Include a duplicate and an unused output. The missing mapping
                # cannot be deduced by eliminating occupied destination slots.
                prior = tiers[-1]
                extra = randomizer.choice([x for x in current if x != chosen])
                options = [x for x in current if x != extra]
                others = [x for x in prior if x != route[-1]]
                randomizer.shuffle(others)
                incoming[route[-1]] = chosen
                another = randomizer.choice([x for x in options if x != chosen])
                for x, y in zip(others, [another, another, randomizer.choice(options)]):
                    incoming[x] = y
            tiers.append(current)
            route.append(chosen)
            tokens = len(tokenizer.encode("".join(route)))
            if tokens > 1080:
                break
    finally:
        tokenizer.close()
    cities = ["Lisbon", "Kyoto", "Tunis", "Boston", "Milan", "Perth"]
    randomizer.shuffle(cities)
    # Ensure distinct completions after every single edit. Construct backward
    # independent alternatives with no one-to-one/permutation constraint.
    terminals = dict(zip(tiers[-1], cities))
    for i in range(len(tiers) - 2, -1, -1):
        nxt = tiers[i + 1]
        tails = {x: trace(incoming | terminals, x)[-1] for x in nxt}
        other = randomizer.choice([x for x in nxt if tails[x] != tails[route[i + 1]]])
        rivals = [x for x in tiers[i] if x != route[i]]
        randomizer.shuffle(rivals)
        destinations = [other, other, randomizer.choice(nxt)]
        for a, b in zip(rivals, destinations):
            incoming[a] = b
    all_edges = incoming | terminals
    start = route[0]
    baseline = trace(all_edges, start)
    require(baseline[:-1] == route and len(set(route)) == len(route), "Invalid baseline")
    variations = {}
    for i, src in enumerate(route):
        pool = tiers[i + 1] if i + 1 < len(tiers) else cities
        choices = [x for x in pool if trace(all_edges | {src: x}, start)[-1] != baseline[-1]]
        require(choices, "Unnecessary binding")
        value = randomizer.choice(choices)
        variations[src] = trace(all_edges | {src: value}, start)
    pivot = route[len(route) // 2]
    alternative = variations[pivot][len(route) // 2 + 1]
    clean = all_edges.copy()
    del clean[pivot]
    require(trace(clean, start)[-1] == pivot, "Wrong gap")
    require(trace(clean | {pivot: alternative}, start)[-1] != baseline[-1], "Invalid negative")
    records = [(label(12) + ".txt", k, v) for k, v in all_edges.items()]
    randomizer.shuffle(records)
    extra = label(12) + ".txt"
    records.insert(randomizer.randrange(len(records)), (extra, pivot, alternative))
    question = f"Trace the museum shipment starting at {start}. What is its final destination? Give the city name with the complete supporting path in the citations."

    def docs(case):
        items = []
        for name, x, y in records:
            if (name == extra and case != "opposed") or (case == "absent" and x == pivot):
                continue
            if case == "flip" and x == route[-1]:
                y = variations[x][-1]
            op = " ends at " if x in terminals else " maps to "
            items.append([name, x + op + y + ".\n"])
        return items

    data = dict(
        seed=SEED,
        question=question,
        token_count=tokens,
        baseline=baseline,
        pivot=pivot,
        variations=variations,
        documents={c: docs(c) for c in CASES},
    )
    ROOT.mkdir(parents=True, exist_ok=True)
    raw = canonical(data)
    require(digest(raw) == FIXTURE, "Seed or tokenizer changed")
    oracle(data)
    with (ROOT / "frozen.json").open("xb") as f:
        f.write(raw)
    (ROOT / "sha256").write_text(digest(raw))
    print(
        "Frozen",
        digest(raw),
        len(route),
        "operative bindings",
        tokens,
        "tokens",
        len(records) - 1,
        "files",
    )


def edge(text):
    match = re.fullmatch(r"([a-zA-Z0-9]{102}) (maps to|ends at) (\w+)\.\n", text)
    require(match and (match[2] == "maps to") == (len(match[3]) == 102), "Malformed mapping")
    return match[1], match[3]


def oracle(data):
    """Independently reconstruct the paths from the exact UTF-8 trial documents."""
    docs = data["documents"]
    base, flip, absent, opposed = (docs[k] for k in CASES)
    bindings = dict(edge(t) for _, t in base)
    require(len({name for name, _ in opposed}) == len(opposed), "Repeated document identity")
    require(len(bindings) == len(base), "Ambiguous positive")
    baseline = data["baseline"]
    route, city = baseline[:-1], baseline[-1]
    start, pivot = route[0], route[len(route) // 2]
    require(
        data["seed"] == SEED
        and data["token_count"] > OPTIONS["context"]
        and data["pivot"] == pivot
        and len(set(route)) == len(route)
        and start in data["question"]
        and trace(bindings, start) == baseline,
        "Incorrect route or insufficient evidence",
    )
    changes = data["variations"]
    require(set(changes) == set(route), "Missing necessity test")
    for i, key in enumerate(route):
        path = changes[key]
        alternative = path[i + 1]
        require(
            (i == len(route) - 1 or alternative in bindings)
            and trace(bindings | {key: alternative}, start) == path
            and path[-1] != city
            and path[-1] not in bindings
            and len(path[-1]) < 102,
            "An operative change failed to alter the destination",
        )
    flipped = changes[route[-1]]
    require(
        flip
        == [
            [n, route[-1] + " ends at " + flipped[-1] + ".\n" if edge(t)[0] == route[-1] else t]
            for n, t in base
        ],
        "Changed more than the last binding",
    )
    require(absent == [[n, t] for n, t in base if edge(t)[0] != pivot], "Unexpected omission")
    require(
        [[n, t] for n, t in opposed if [n, t] in base] == base, "Lost original conflict evidence"
    )
    gap = dict(edge(t) for _, t in absent)
    prefix = trace(gap, start)
    options = [edge(t)[1] for _, t in opposed if edge(t)[0] == pivot]
    require(
        prefix == baseline[: route.index(pivot) + 1]
        and len(opposed) == len(base) + 1
        and len(options) == 2
        and all(v in gap for v in options)
        and {tuple(trace(gap | {pivot: v}, start)) for v in options}
        == {tuple(baseline), tuple(changes[pivot])},
        "Missing or opposed link does not admit both destinations",
    )
    return dict(base=baseline, flip=flipped, absent=prefix, opposed=prefix)


def sources():
    paths = [Path(__file__), Path(__file__).with_name("hotpot_v2_backend.py")]
    paths.extend(
        p
        for p in REPO.glob("myrmia/**/*")
        if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith(".")
    )
    return {str(p.relative_to(REPO)): checksum(p) for p in sorted(paths)}


def backend():
    path = Path(
        os.environ.get("MYRMIA_GGUF", Path.home() / ".ollama/models/blobs" / ("sha256-" + WEIGHTS))
    )
    require(checksum(path) == WEIGHTS, "Unexpected weights")
    libs = Path.home() / ".lmstudio/extensions/backends" / BUILD
    for name, sha in LIBRARIES.items():
        require(checksum(libs / (name + ".dylib")) == sha, "Unexpected native library")
    return dict(build=BUILD, weights=WEIGHTS, libraries=LIBRARIES, cpu_threads=threads())


def prepare(folder):
    study_gate.legacy_entry("museum_chain.prepare")
    raw = (ROOT / "frozen.json").read_bytes()
    require(digest(raw) == FIXTURE == (ROOT / "sha256").read_text(), "Changed frozen fixture")
    data = json.loads(raw)
    oracle(data)
    manifest = dict(
        protocol=4,
        fixture=FIXTURE,
        code=sources(),
        cpu_threads=threads(),
        cases=CASES,
        options=OPTIONS,
        backend=backend(),
        tokens=data["token_count"],
    )
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    for name, sha in manifest["code"].items():
        dest = folder / "source" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / name, dest)
        require(checksum(dest) == sha, "Source changed during freeze")
    (folder / "frozen.json").write_bytes(raw)
    (folder / "manifest.json").write_bytes(canonical(manifest))
    (folder / "commitment").write_text(digest(canonical(manifest)))


def verified(folder):
    study_gate.legacy_entry("museum_chain.verified")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    require(digest(canonical(manifest)) == (folder / "commitment").read_text(), "Modified study")
    require(verify_threads(manifest) == manifest["backend"]["cpu_threads"], "Thread mismatch")
    for name, sha in manifest["code"].items():
        require(checksum(folder / "source" / name) == sha, "Changed source snapshot")
    raw = (folder / "frozen.json").read_bytes()
    require(digest(raw) == manifest["fixture"] == FIXTURE, "Fixture mismatch")
    return manifest, json.loads(raw)


def usage_receipt(reader, db, dispatch_record, usage):
    study_gate.legacy_entry("museum_chain.usage_receipt")
    require(
        isinstance(usage, dict)
        and set(usage) == {"seconds", "peak_rss_bytes", "local_api_usd"}
        and type(usage["seconds"]) in (int, float)
        and math.isfinite(usage["seconds"])
        and usage["seconds"] > 0
        and type(usage["peak_rss_bytes"]) is int
        and usage["peak_rss_bytes"] > 0
        and type(usage["local_api_usd"]) in (int, float)
        and usage["local_api_usd"] == 0,
        "Invalid museum measurement",
    )
    run = list(db.execute("SELECT status,generation,calls FROM run").fetchone())
    head = db.execute("SELECT head FROM ev_meta").fetchone()[0]
    stream = hashlib.sha256()
    for turn in db.execute("SELECT * FROM ev_turns ORDER BY id"):
        stream.update(canonical(list(turn)) + b"\n")
    return ledger.tag(
        ledger.secret(reader, dispatch_record["id"]),
        ["museum", dispatch_record, run, head, stream.hexdigest(), usage],
    )


def dispatch(reader, folder, manifest, case, data):
    study_gate.legacy_entry("museum_chain.dispatch")
    require(manifest["backend"] == backend(), "Changed runtime")
    path = folder / (case + "-dispatch.json")
    require(not path.exists(), "Already dispatched. Use score to recover this case.")
    started = time.time()
    plan = reader.stage(
        [(name, io.BytesIO(t.encode())) for name, t in data["documents"][case]],
        goal=data["question"],
        **OPTIONS,
    )
    rid = plan["id"]
    with path.open("xb") as stream:
        stream.write(
            canonical(dict(id=rid, case=case, started=started, study=digest(canonical(manifest))))
        )
        stream.flush()
        os.fsync(stream.fileno())
    print("Dispatched", case, rid, flush=True)
    try:
        reader.start(rid)
        reader.wait(rid)
    finally:
        reader.close()
        scale = 1 if sys.platform == "darwin" else 1024
        usage = dict(
            seconds=time.time() - started,
            local_api_usd=0,
            peak_rss_bytes=scale
            * max(
                resource.getrusage(k).ru_maxrss
                for k in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
            ),
        )
        dispatch_record = dict(
            id=rid, case=case, started=started, study=digest(canonical(manifest))
        )
        with reader.connection(rid) as db:
            db.execute("BEGIN")
            tag = usage_receipt(reader, db, dispatch_record, usage)
        with (folder / (case + "-usage.json")).open("xb") as out:
            out.write(canonical(dict(usage=usage, receipt=tag)))
            out.flush()
            os.fsync(out.fileno())


def validate_receipts(db, files, turns, route):
    """Require one entire original per leaf and follow those leaves into the root."""
    study_gate.legacy_entry("museum_chain.validate_receipts")
    units = {}
    leaves = set()
    merged = set()
    depths = {}
    for seq, (r, req) in turns.items():
        proof = json.loads(r["proof"])
        require(
            proof["prefill"] < 1024 and not all(k in req["text"] for k in route),
            "One prompt contains the full original path",
        )
        role = r["role"]
        if role == "read":
            [uid] = req["sources"]
            u = db.execute("SELECT * FROM ev_units WHERE id=?", (uid,)).fetchone()
            file = u["file"]
            name, text = files[file]
            label = f"[A] Document {file + 1} {json.dumps(name)}\n"
            require(
                file not in leaves
                and uid not in units
                and u["start"] == 0
                and u["end"] == len(text.encode())
                and u["hash"] == digest(text.encode())
                and req["text"][req["begin"] : req["end"]] == label + text,
                "Incorrect original or duplicate read",
            )
            units[uid] = text
            leaves.add(file)
            depths[seq] = 0
        elif role in ("merge", "write"):
            parents = req["parents"]
            require(
                parents and all(p in depths and p not in merged for p in parents),
                "Disconnected or duplicated child",
            )
            merged.update(parents)
            depths[seq] = min(depths[p] for p in parents) + (role == "merge")
    (tree,) = [i for i in depths if i not in merged]
    require(
        turns[tree][0]["role"] == "write"
        and depths[tree] >= 3
        and leaves == set(range(len(files))),
        "Missing read or fewer than three merge levels",
    )
    return units, tree


def validate_path(turns, units, expected, cited, tree, question, diagnostic, case):
    def calls(role):
        return [i for i, (r, _) in turns.items() if r["role"] == role]

    def checked(seq, role, parents):
        row, req = turns[seq]
        require(
            row["role"] == role and req["parents"] == parents, "Missing " + role + " dependency"
        )
        priors = "".join(
            f"\nPrior {index if role == 'advance' else p}: " + turns[p][0]["output"]
            for index, p in enumerate(parents, 1)
        )
        require(
            priors in req["text"][req["begin"] : req["end"]], "Missing or reordered parent output"
        )
        return row["output"], req

    def without_inputs(req):
        text = req["text"]
        for p in req["parents"]:
            text = text.replace(f"\nPrior {p}: " + turns[p][0]["output"], "", 1)
        for j, uid in enumerate(req["sources"]):
            marker = f"[{chr(65 + j)}] Original {j + 1}:\n" + units[uid]
            require(marker in text, "Unbound option or missing original")
            text = text.replace(marker, "", 1)
        return text

    moves = calls("advance")
    require(
        len(moves) == len(expected) - 1 and len(calls("choose")) == len(moves),
        "Missing or extra intermediate steps",
    )
    chosen = []
    previous = []
    for j, advance in enumerate(moves):
        choose, binding = advance - 2, advance - 1
        letter, req = checked(choose, "choose", previous)
        options = req["sources"]
        keys = [edge(units[uid])[0] for uid in options]
        prompt = without_inputs(req)
        require(
            2 <= len(options) <= 3
            and len(set(keys)) == len(keys)
            and letter in list("ABC"[: len(keys)])
            and expected[j] in prompt
            and expected[j + 1] not in prompt,
            "Missing key, trivial choice, or supplied continuation",
        )
        uid = options[ord(letter) - 65]
        require(edge(units[uid]) == (expected[j], expected[j + 1]), "Wrong chosen edge")
        chosen.append(uid)
        verdict, check = checked(binding, "binding", [choose])
        require(
            verdict == "YES" and check["sources"] == [uid] and units[uid] in check["text"],
            "Unverified selected mapping",
        )
        move, _ = checked(advance, "advance", [choose, binding])
        require(move == letter, "Wrong advance")
        previous = [advance]
    require(cited[: len(chosen)] == chosen, "Dropped, reordered or substituted grounded prefix")
    if case in CASES[:2]:
        [conclusion] = calls("conclude")
        answer, final = checked(conclusion, "conclude", [tree, moves[-1] - 1, moves[-1]])
        available = {edge(units[uid])[1] for uid in options}
        require(
            len(available) >= 2
            and final["grammar"]
            == "root ::= "
            + " | ".join(
                json.dumps(name, ensure_ascii=False) for name in sorted(available | {"UNKNOWN"})
            ),
            "Terminal choices must include every displayed destination and abstention",
        )
        require(
            answer == expected[-1]
            and final["question"] == question
            and final["sources"] == options
            and expected[-1] not in without_inputs(final)
            and cited == chosen
            and len(calls("binding")) == len(moves),
            "Leaked destination or unsupported final answer",
        )
    else:
        opposed = case == "opposed"
        extra = [uid for uid, text in units.items() if edge(text)[0] == expected[-1]]
        require(
            not calls("conclude")
            and len(extra) == (2 if opposed else 0)
            and cited[len(chosen) :] == extra
            and len(calls("binding")) == len(moves) + len(extra),
            "Unresolved outcome needs the exact grounded prefix and both conflicting originals",
        )
        for seq, uid in zip(calls("binding")[len(moves) :], extra, strict=True):
            verdict, check = checked(seq, "binding", previous)
            require(verdict == "YES" and check["sources"] == [uid], "Missing conflict check")
        review, req = turns[diagnostic["review"]]
        require(
            review["role"] == "diagnose"
            and review["output"] == ("CONFLICT" if opposed else "GAP")
            and tree in req["parents"]
            and expected[-1] in req["text"]
            and (req["sources"] == extra if opposed else moves[-1] in req["parents"]),
            "Ungrounded diagnostic",
        )
        if not opposed:
            scanned = [u for i in calls("fallback") for u in turns[i][1]["sources"]]
            require(scanned == list(units), "Missing fallback scan")
    return moves


def mutation_tests(db, cfg, diagnostic, moves):
    study_gate.legacy_entry("museum_chain.mutation_tests")
    middle = moves[len(moves) // 2]
    for sql, seq in (
        ("DELETE FROM ev_turns WHERE seq=?", middle),
        ("UPDATE ev_turns SET output='NONE' WHERE seq=?", middle),
        (
            "UPDATE ev_turns SET output=CASE output WHEN 'A' THEN 'B' ELSE 'A' END WHERE seq=?",
            middle - 2,
        ),
    ):
        db.execute("SAVEPOINT mutation")
        try:
            require(db.execute(sql, (seq,)).rowcount == 1, "Mutation missed its target")
            try:
                ledger.closure(db, cfg, diagnostic)
            except (ValueError, sqlite3.Error):
                pass
            else:
                raise ValueError("Structural replay accepted omitted or changed model input")
        finally:
            db.execute("ROLLBACK TO mutation")
            db.execute("RELEASE mutation")


def evaluate(reader, db, rid, data, case, *, audit=None):
    study_gate.legacy_entry("museum_chain.evaluate")
    diagnostic = ledger.verify(reader, db, rid)
    if audit is not None:
        audit["preliminary"] = tree_audit(db)
        audit["exchanges"] = exchange_audit(db)
    return grade(db, data, case, diagnostic)


def grade(db, data, case, diagnostic):
    study_gate.legacy_entry("museum_chain.grade")
    files = data["documents"][case]
    expected = oracle(data)[case]
    run = db.execute("SELECT * FROM run").fetchone()
    cfg = json.loads(run["config"])
    require(
        all(cfg[k] == v for k, v in OPTIONS.items())
        and cfg["native_worker"]
        and cfg["cpu_threads"] == threads()
        and cfg["goal"] == data["question"]
        and not cfg["directions"]
        and not cfg["pin"]
        and cfg["documents"] == len(files),
        "Unexpected configuration",
    )
    turns = {
        r["seq"]: (r, json.loads(r["request"]))
        for r in db.execute("SELECT * FROM ev_turns WHERE state='accepted' ORDER BY seq")
    }
    units, tree = validate_receipts(db, files, turns, data["baseline"][:-1])
    searched = [uid for r, req in turns.values() if r["role"] == "search" for uid in req["sources"]]
    require(sorted(searched) == sorted(units), "Incomplete mandatory search")
    if case in CASES[:2]:
        require(
            run["status"] == "complete" and run["answer"].splitlines()[0] == expected[-1],
            "Incorrect destination",
        )
        [result] = db.execute(
            "SELECT sources FROM ev_decisions JOIN ev_results ON decision=ev_decisions.id"
        )
        cited = json.loads(result[0])
    else:
        require(
            run["status"] == "unresolved"
            and run["answer"] is None
            and diagnostic["code"] == ("disputed" if case == "opposed" else "missing_dependency")
            and db.execute(
                "SELECT question FROM ev_obligations WHERE id=?", (diagnostic["dependency"],)
            ).fetchone()[0]
            == expected[-1],
            "Wrong gap, conflict or abstention",
        )
        cited = diagnostic["spans"]
    moves = validate_path(turns, units, expected, cited, tree, data["question"], diagnostic, case)
    mutation_tests(db, cfg, diagnostic, moves)
    return dict(steps=len(moves), citations=len(cited), files=len(files), mutations_rejected=3)


def tree_audit(db):
    """Count wording in preliminary replies separately from terminal accuracy."""
    study_gate.legacy_entry("museum_chain.tree_audit")
    from myrmia.evidence import reply_warning

    stats = {}
    for role, output, node in db.execute(
        """SELECT role,output,node FROM ev_turns
           WHERE state='accepted' AND role IN ('read','merge','write','plan') ORDER BY seq"""
    ):
        counts = stats.setdefault(role, dict(total=0, flagged=0, safety=0, context=0, other=0))
        counts["total"] += 1
        reason = reply_warning(output, role, db, node)
        if reason:
            counts["flagged"] += 1
            counts[reason] += 1
    return stats


def exchange_audit(db):
    """Count accepted calls once, independently of the number of subscribers."""
    study_gate.legacy_entry("museum_chain.exchange_audit")
    from myrmia.evidence import note_issue

    stats = {}
    for role, output, node in db.execute(
        """SELECT role,output,node FROM ev_turns WHERE state='accepted'
           AND role IN ('read','merge','write','plan','respond','continue','ground') ORDER BY seq"""
    ):
        counts = stats.setdefault(
            role, dict(total=0, flagged=0, preambles=0, abstentions=0, requests=0)
        )
        counts["total"] += 1
        issue = note_issue(
            output.removeprefix("FOUND ") if role == "ground" else output, db=db, node=node
        )
        if issue:
            counts[issue] += 1
    return stats


def score(reader, folder, manifest, case, data):
    study_gate.legacy_entry("museum_chain.score")
    dispatch_record = json.loads((folder / (case + "-dispatch.json")).read_bytes())
    require(
        dispatch_record["case"] == case and dispatch_record["study"] == digest(canonical(manifest)),
        "Changed dispatch protocol",
    )
    rid = dispatch_record["id"]
    usage = folder / (case + "-usage.json")
    result = dict(
        case=case,
        id=rid,
        passed=False,
        usage=None,
    )
    with reader.connection(rid) as db:
        db.execute("BEGIN")
        row = db.execute("SELECT * FROM run").fetchone()
        result.update(status=row["status"], error=row["error"])
        try:
            require(usage.is_file(), "Missing museum measurement")
            raw = usage.read_bytes()
            record = json.loads(raw)
            metrics = record.get("usage") if isinstance(record, dict) else None
            receipt = usage_receipt(reader, db, dispatch_record, metrics)
            require(
                raw == canonical(dict(usage=metrics, receipt=receipt)), "Changed museum measurement"
            )
            proofs = [
                json.loads(r[0])
                for r in db.execute("SELECT proof FROM ev_turns WHERE proof IS NOT NULL")
            ]
            result.update(
                status=row["status"],
                error=row["error"],
                calls=row["calls"],
                input_tokens=sum(p["prefill"] for p in proofs),
                output_tokens=sum(p["generated"] for p in proofs),
                unknown_usage=row["calls"] - len(proofs),
            )
            result["usage"] = metrics
            for proof in proofs:
                verify_backend(proof, OPTIONS["context"], manifest["cpu_threads"])
            require(row["status"] in ("complete", "unresolved"), "No accepted decision")
            result.update(evaluate(reader, db, rid, data, case, audit=result))
            result["passed"] = bool(result["usage"] and not result["unknown_usage"])
        except (ValueError, sqlite3.Error) as exc:
            result["audit_error"] = str(exc)
        finally:
            db.rollback()
            path = folder / (case + "-scores.json")
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(canonical(result))
            tmp.replace(path)
    return result


def main():
    study_gate.legacy_entry("museum_chain.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("freeze", "prepare", "check", "run", "score", "_run", "_score")
    )
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--folder", type=Path, default=ROOT / "trial")
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.action == "freeze":
        return freeze()
    if args.action == "prepare":
        prepare(folder)
    manifest, data = verified(folder)
    if args.action in ("prepare", "check"):
        oracle(data)
        print(
            json.dumps(
                dict(
                    protocol=manifest["protocol"],
                    folder=str(folder),
                    commitment=digest(canonical(manifest)),
                    fixture=FIXTURE,
                    tokens=manifest["tokens"],
                    cpu_threads=manifest["cpu_threads"],
                    cases=manifest["cases"],
                    calls_per_case=manifest["options"]["max_calls"],
                ),
                indent=2,
            )
        )
        return
    cases = args.cases or CASES
    require(len(set(cases)) == len(cases) and set(cases) <= set(CASES), "Unexpected case")
    if args.action.startswith("_"):
        [case] = cases
        require(
            REPO == folder / "source"
            and sources() == manifest["code"]
            and OPTIONS == manifest["options"],
            "Run only the frozen snapshot",
        )
        with (folder / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with Client(folder / "state", max_workers=1) as client:
                if args.action == "_run":
                    with client.complete_reader.controller.local_pool.reserve():
                        dispatch(client.complete_reader, folder, manifest, case, data)
                result = score(client.complete_reader, folder, manifest, case, data)
                print(json.dumps(result, indent=2), flush=True)
                if not result["passed"]:
                    raise SystemExit(1)
        return
    failed = []
    for case in cases:
        status = subprocess.run(
            [
                sys.executable,
                "-m",
                "benchmarks.museum_chain",
                "_" + args.action,
                case,
                "--folder",
                str(folder),
            ],
            cwd=folder / "source",
            env=dict(os.environ, MYRMIA_CPU_THREADS=str(verify_threads(manifest))),
        )
        if status.returncode:
            failed.append(case)
    if failed:
        raise SystemExit("Failed museum cases: " + ", ".join(failed))


if __name__ == "__main__":
    study_gate.legacy_entry("museum_chain.main")
    main()
