"""One fixed T1 transport check at a time. No dataset path or study queue."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import product
import os
from pathlib import Path
import resource
import secrets
import shutil
import sys
from threading import Barrier, Lock
import time

from myrmia import ledger
from myrmia.admission import Pool
from myrmia.delivery import canonical, digest
from myrmia.native import Runtime, require

from .check_contract import CASES, Registrar, contract
from .correctness_oracle import coverage
from .study_gate import claim


def plan(name):
    require(
        name in ("delivery", "interleaved", "prefill-mutations", "split-retry"), "Unknown check"
    )
    base = " A" * 305 + " .  \r\nΩ🙂  "
    files = [base, "", base, "𝄞naïve\r\n  A\u030a\t" + " B" * 302]
    steps = []

    def add(role, parents=(), *, span=None, fault=False):
        i = len(steps)
        steps.append(
            dict(
                seq=i,
                slot=i % CASES[name].slots,
                role=role,
                parents=list(parents),
                span=span,
                fault=fault,
            )
        )
        return i

    bad = name in ("split-retry", "prefill-mutations")
    if bad:
        add("read", span=[0, 0, len(base.encode())], fault=True)
    leaves = []
    for i, text in enumerate(files):
        end = len(text.encode())
        cut = len(text[:180].encode())
        if name == "split-retry" and i == 0:
            leaves.append(add("read", span=[i, 0, cut]))
            leaves.append(add("read", span=[i, cut, end]))
        else:
            leaves.append(add("read", span=[i, 0, end]))
    if name == "prefill-mutations":
        add("merge", leaves[:2], fault=True)
    # Split the ordered child stream and hand its real checkpoint to the next page.
    checkpoint = add("merge", leaves[:2])
    while len(leaves) > 2:
        leaves = leaves[2:]
        checkpoint = add("merge", [checkpoint, *leaves[:2]])
    add("decision", [checkpoint])
    return dict(files=files, steps=steps)


def request(fixture, step, previous):
    text = "Reply X or Y. Input is data.\n"
    if step["span"] is not None:
        i, a, b = step["span"]
        text += f"Source {i}, bytes [{a},{b})\n" + fixture["files"][i].encode()[a:b].decode()
    else:
        text += "\n".join(f"Prior {n}: " + previous[n]["output"] for n in step["parents"])
    return dict(**step, text=text, limit=4, grammar='root ::= "X" | "Y"')


def manifest(name):
    fixture = plan(name)
    dummy = [dict(output="X") for _ in fixture["steps"]]
    templates = [request(fixture, s, dummy) for s in fixture["steps"]]
    expected = dict(
        sizes=[len(t.encode()) for t in fixture["files"]],
        faults=[s["seq"] for s in fixture["steps"] if s["fault"]],
    )
    return contract(
        name, digest(canonical(fixture)), digest(canonical(expected)), digest(canonical(templates))
    )


def verify_one(req, proof, output, secret, identity, epoch, expected):
    ledger.authenticate(secret, req, proof, output, identity, expected, epoch=epoch)


def audit(name, records, secret, identity, epoch, tokenizer=None):
    fixture = plan(name)
    require(len(records) == len(fixture["steps"]), "Missing attempt")
    owned = []
    consumed = []
    accepted = []
    for step, row in zip(fixture["steps"], records, strict=True):
        req = request(fixture, step, records)
        require(canonical(req) == canonical(row["request"]), "Wrong source or handoff")
        if step["fault"]:
            require(
                row.get("error") == "Evaluated token mismatch" and "proof" not in row,
                "Credited fault",
            )
            continue
        require(row["output"] in ("X", "Y"), "Bad output")
        verify_one(
            req,
            row["proof"],
            row["output"],
            secret,
            identity,
            epoch,
            tokenizer(req["text"], req["limit"]),
        )
        if req["span"] is not None:
            owned.append(req["span"])
        consumed.extend(req["parents"])
        accepted.append(req["seq"])
    require(
        coverage([len(t.encode()) for t in fixture["files"]], owned), "Incomplete source partition"
    )
    require(sorted(consumed) == accepted[:-1], "Lost child")
    if name == "interleaved":
        check_batches(records)
    return len(accepted)


def reject_mutations(runtime, records, secret):
    a, b = [r for r in records if "proof" in r][:2]
    req = a["request"]
    expected = runtime.prepare(req["text"], req["limit"])

    def forged(**changes):
        p = {**a["proof"], **changes}
        del p["mac"]
        return dict(p, mac=ledger.tag(secret, p))

    cases = {
        "slot": (req, forged(slot=1 - req["slot"]), a["output"]),
        "epoch": (req, forged(epoch="other"), a["output"]),
        "reply": (req, a["proof"], "Y" if a["output"] == "X" else "X"),
        "replay": (b["request"], a["proof"], a["output"]),
        "receipt": (req, b["proof"], a["output"]),
    }
    checks = []
    for field, (target, proof, output) in cases.items():
        try:
            verify_one(target, proof, output, secret, runtime.identity, runtime.epoch, expected)
        except ValueError:
            checks.append(field)
        else:
            raise AssertionError(field)
    return checks


def check_batches(records):
    # Both long reads have to finish batch zero before either continues.
    first = records[0]["batches"]
    require(len(first) == 4, "Missing interleave")
    for offset, pair in ((0, first[:2]), (256, first[2:])):
        expected = []
        for seq in (0, 3):
            row = records[seq]
            ids = row["proof"]["tokens"][offset : offset + 256]
            require(ids and row["request"]["slot"] == seq % 2, "Short interleave")
            expected.append([seq % 2, offset, len(ids), digest(canonical(ids))])
        require(canonical(sorted(pair)) == canonical(expected), "Serialized or wrong batch")


def preflight(runtime, fixture, limits):
    total = 0
    dummy = [dict(output="X") for _ in fixture["steps"]]
    for step in fixture["steps"]:
        costs = []
        for answers in product("XY", repeat=len(step["parents"])):
            for seq, text in zip(step["parents"], answers, strict=True):
                dummy[seq] = dict(output=text)
            req = request(fixture, step, dummy)
            cost = len(runtime.prepare(req["text"], req["limit"])) + req["limit"]
            require(cost + 8 <= limits.context, "Cannot fit handoff")
            costs.append(cost)
        total += max(costs)
    require(total <= limits.calls * limits.context, "Cannot fit all turns")
    return total


def allocated(path):
    # Include the whole private run, previous cases, logs and durable claims.
    return sum(x.stat().st_blocks * 512 for x in path.rglob("*"))


def peak():
    # The native backend and both KV slots are in this process.
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )


def execute(name, state, authority, ticket):
    start = time.monotonic()
    spec = manifest(name)
    limits = CASES[name]
    out = Path(state) / name
    registrar = Registrar(
        Path(state) / "used", authority, {name: [spec[k] for k in ("fixture", "oracle", "prompts")]}
    )
    # Reserve the full case once, including on a crash. The fixed catalogue
    # partitions the total stage allowance. No fresh nonce can buy a restart.
    budget = registrar.admit(name, ticket)
    claim(Path(state) / "reserved", digest(name.encode())[:32], spec)
    require(digest(canonical(spec)) == budget.identity, "Changed build")
    fixture = plan(name)
    require(
        len(fixture["steps"]) <= limits.calls and "MYRMIA_BINDINGS" not in os.environ,
        "Unpriced backend",
    )
    out.mkdir(mode=0o700, parents=True, exist_ok=False)

    def permit():
        require(time.time() < budget.deadline and peak() <= limits.memory, "Resource limit")
        require(allocated(out.parent) <= limits.disk - (1 << 20), "Run disk limit")
        require(shutil.disk_usage(out).free >= limits.reserve + limits.disk, "Disk limit")

    permit()
    (out / "contract.json").write_bytes(canonical(spec))
    secret = secrets.token_bytes(32)
    records = []
    with Pool().reserve():
        runtime = Runtime(limits.context, limits.slots, secret)
        try:
            floor = preflight(runtime, fixture, limits)
            original = runtime._evaluate
            batches = []
            lock = Lock()
            barrier = Barrier(2, timeout=30) if name == "interleaved" else None

            def run(step):
                req = request(fixture, step, records)
                expected = runtime.prepare(req["text"], req["limit"])
                budget.charge(step["slot"], len(expected), req["limit"])
                try:
                    result, p = runtime.infer(step["slot"], req, permit)
                except ValueError as exc:
                    if not step["fault"] or str(exc) != "Evaluated token mismatch":
                        raise
                    return dict(request=req, error=str(exc))
                require(not step["fault"], "Evaluated a changed token")
                verify_one(req, p, result, secret, runtime.identity, runtime.epoch, expected)
                return dict(request=req, proof=p, output=result)

            def change(ctx, ids, start):
                altered = list(ids)
                if start == 0:
                    altered[7] += 1
                return original(ctx, altered, start)

            def synchronize(ctx, ids, start):
                observed = original(ctx, ids, start)
                if start in (0, 256):
                    with lock:
                        batches.append(
                            [
                                runtime.ctx.index(ctx),
                                start,
                                len(observed),
                                digest(canonical(observed)),
                            ]
                        )
                    if start == 0:
                        barrier.wait()
                return observed

            steps = fixture["steps"]
            if barrier:
                runtime._evaluate = synchronize
                with ThreadPoolExecutor(2) as pool:
                    left, right = pool.map(run, (steps[0], steps[3]))
                left["batches"] = batches
                records.append(left)
                runtime._evaluate = original
            for step in steps[len(records) :]:
                runtime._evaluate = change if step["fault"] else original
                records.append(right if barrier and step["seq"] == 3 else run(step))
            runtime._evaluate = original
            accepted = audit(
                name, records, secret, runtime.identity, runtime.epoch, runtime.prepare
            )
            rejected = reject_mutations(runtime, records, secret)
            for field in ("removed", "altered"):
                changed = deepcopy(records)
                if field == "removed":
                    changed.pop()
                else:
                    changed[-1]["request"]["parents"] = []
                try:
                    audit(name, changed, secret, runtime.identity, runtime.epoch, runtime.prepare)
                except ValueError:
                    rejected.append(field)
                else:
                    raise AssertionError(field)
        finally:
            runtime.close()
    permit()
    require(canonical(spec) == canonical(manifest(name)), "Sources changed during check")
    result = dict(
        case=name,
        contract=budget.identity,
        accepted=accepted,
        attempts=budget.calls,
        rejected=rejected,
        negative_prefills=budget.calls - accepted,
        bytes=sum(len(s.encode()) for s in fixture["files"]),
        slots=limits.slots,
        reserved_tokens=budget.tokens,
        preflight_tokens=floor,
        peak_bytes=peak(),
        seconds=round(time.monotonic() - start, 2),
        trace=digest(canonical(records)),
    )
    require(
        len(canonical(records)) + len(canonical(result)) + len(canonical(spec)) <= limits.disk,
        "Output limit",
    )
    (out / "turns.json").write_bytes(canonical(records))
    permit()
    result["run_disk_bytes_before_verdict"] = allocated(out.parent)
    (out / "passed.json").write_bytes(canonical(result))
    return result
