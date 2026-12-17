"""Opt-in native, controller-anchored end-to-end matrix. Each case is a new reading."""

from benchmarks import study_gate
import argparse
from contextlib import closing
import io
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from myrmia import Client, formal
from myrmia.delivery import digest
from myrmia.native import require


def inputs(fmt, prop, diagnostic="conflict", scoped=False):
    if prop == "diagnostic":
        facts = ["TUX55 maps to PR822."]
        if diagnostic == "conflict":
            facts.append("TUX55 maps to EL055.")
        return facts, "Starting at TUX55, what is its destination?"
    if fmt == "report":
        goal = (
            "Report each award in one factual sentence with the winner, prize, city and year."
            if scoped
            else "Write a two-section report on these winners. Summarize one event per section."
        )
        return [
            "Iris won the poetry prize in Paris in 1997.",
            "Owen won the chess tournament in Rome in 1998.",
        ], goal
    return ["Iris won the poetry prize in Paris in 1997.\nOwen won the award the next year."], (
        "In which city did Iris win the poetry prize? Give only the city."
    )


def trial(folder, fmt, assurance, diagnostic="conflict", scoped=False):
    study_gate.legacy_entry("formal_native.trial")
    prop = assurance.split("-")[0]
    docs, goal = inputs(fmt, prop, diagnostic, scoped)
    started = time.monotonic()
    with Client(folder, max_workers=1) as client:
        r = client.complete_reader
        rid = r.stage(
            [(f"event{i}.txt", io.BytesIO(t.encode())) for i, t in enumerate(docs)],
            goal=goal,
            worker="native",
            operation="evidence",
            format=fmt,
            assurance=assurance,
            sections=2 if fmt == "report" else None,
            context=2048 if fmt == "report" else 1024,
            max_calls=80,
            slots=1,
        )["id"]
        outcome = dict(
            id=rid,
            format=fmt,
            requested=assurance,
            threads=os.environ["MYRMIA_CPU_THREADS"],
            slots=1,
            diagnostic=diagnostic if prop == "diagnostic" else None,
            scoped=scoped,
            build=formal.build(),
        )
        print(json.dumps(outcome), flush=True)
        r.start(rid)
        view = r.wait(rid)
        outcome.update(status=view["status"], calls=view["calls"], error=view["error"])
        if view["status"] != ("unresolved" if prop == "diagnostic" else "complete"):
            return dict(outcome, passed=False)
        path = folder / (rid + ".jsonl")
        formal.export(r, rid, path)
        result = view["verification"]
        require(result["assurance"] == assurance and result["format"] == fmt, "Mode substitution")
        if prop == "diagnostic":
            require(
                view["answer"] is None
                and view["diagnostic"]["code"]
                == ("disputed" if diagnostic == "conflict" else "missing_dependency"),
                "Wrong diagnostic",
            )
        elif fmt == "answer":
            require(view["answer"].splitlines()[0].strip() == "Paris", "Wrong answer")
        with r.connection(rid) as db:
            if fmt == "report":
                paragraphs = [r[0] for r in db.execute("SELECT body FROM ev_results ORDER BY id")]
                require(paragraphs == docs, "Incorrect report assertions")
                for i, text in enumerate(docs):
                    sources = json.loads(
                        db.execute(
                            """SELECT d.sources FROM ev_results r
                        JOIN ev_decisions d ON r.decision=d.id WHERE r.id=?""",
                            (i + 1,),
                        ).fetchone()[0]
                    )
                    require(len(sources) == 1, "Unexpected report source count")
                    source = db.execute(
                        "SELECT file,start,end,hash FROM ev_units WHERE id=?", sources
                    ).fetchone()
                    raw = text.encode()
                    require(
                        tuple(source) == (i, 0, len(raw), digest(raw)), "Incorrect report citation"
                    )
            outcome["prefill"] = sum(
                json.loads(v[0])["prefill"]
                for v in db.execute("SELECT proof FROM ev_turns WHERE state='accepted'")
            )
        routes(client, rid, result)
    with Client(folder, max_workers=1) as restarted:
        checked = formal.verify_export(restarted.complete_reader, rid, path)
        require(checked["verification"] == result, "Changed verification")
        routes(restarted, rid, result)
        with TemporaryDirectory() as tmp:
            copy = Path(tmp) / "swapped"
            with path.open("rb") as src, copy.open("wb") as target:
                shutil.copyfileobj(src, target)
                target.write(b"\n")
            try:
                formal.verify_export(restarted.complete_reader, rid, copy)
            except ValueError:
                pass
            else:
                raise ValueError("Swapped export accepted")
    # Test invalidation in a disposable clone. Never alter the measured original.
    with TemporaryDirectory() as tmp:
        replica = Path(tmp) / "copy"
        shutil.copytree(folder, replica)
        with Client(replica, max_workers=1) as invalidated:
            with invalidated.complete_reader.connection(rid) as db:
                db.execute("UPDATE run SET generation=generation+1")
        with Client(replica, max_workers=1) as stale:
            routes(stale, rid, result, stale=True)
            try:
                formal.verify_export(stale.complete_reader, rid, path)
            except ValueError:
                pass
            else:
                raise ValueError("Stale certificate accepted")
    return dict(
        outcome,
        passed=True,
        proof=result["proof"],
        certificate=result["certificate"],
        journal=result["journal"],
        seconds=round(time.monotonic() - started, 3),
    )


def routes(client, rid, result, stale=False):
    study_gate.legacy_entry("formal_native.routes")
    with client.board() as home:
        url = home.rstrip("/") + "/api/complete/"

        def get(request, allowed):
            try:
                with closing(urlopen(request, timeout=30)) as response:
                    data = response.read()
                    require(allowed, "Unexpected artifact access")
                    return data
            except HTTPError as error:
                require(not allowed and error.code == 400, "Wrong artifact response")

        is_diag = result["property"] == "diagnostic"
        view = get(
            Request(
                url + "view",
                json.dumps(dict(id=rid)).encode(),
                {"Content-Type": "application/json"},
            ),
            not stale,
        )
        if not stale:
            require(json.loads(view)["verification"] == result, "Wrong board verification")
        prefix = url + "export?id=" + rid + "&kind="
        diagnostic = get(prefix + "diagnostic", is_diag and not stale)
        manifest = get(prefix + "manifest", not is_diag and not stale)
        markdown = get(prefix + "markdown", not is_diag and not stale)
        if stale:
            return
        if is_diag:
            data = json.loads(diagnostic)
            require(
                data["verification"] == result and "answer" not in data,
                "Invalid diagnostic payload",
            )
        else:
            data = json.loads(manifest)
            require(
                data["verification"] == result
                and digest(markdown) == result["candidate"]
                and data["sha256"] == result["candidate"],
                "Wrong artifact",
            )


def main():
    study_gate.legacy_entry("formal_native.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--format", choices=["report", "answer"])
    parser.add_argument("--assurance", choices=formal.ASSURANCES)
    parser.add_argument("--diagnostic", choices=["gap", "conflict"], default="conflict")
    parser.add_argument("--scoped", action="store_true", help="Use the per-award report task")
    args = parser.parse_args()
    if args.format == "report" and (args.assurance or "").startswith("diagnostic"):
        parser.error("Diagnostics require an answer")
    os.environ.setdefault("MYRMIA_CPU_THREADS", "3")
    failed = 0
    for prop in ("diagnostic", "delivery", "closure"):
        for fmt in ("answer", "report"):
            if (fmt == "report" and prop == "diagnostic") or (args.format and fmt != args.format):
                continue
            for mode in formal.MODES:
                assurance = prop + "-" + mode
                if args.assurance and assurance != args.assurance:
                    continue
                try:
                    result = trial(args.state, fmt, assurance, args.diagnostic, args.scoped)
                except Exception as exc:
                    result = dict(format=fmt, requested=assurance, passed=False, error=str(exc))
                print(json.dumps(result), flush=True)
                failed += int(not result["passed"])
    if failed:
        raise SystemExit(f"{failed} trials failed")


if __name__ == "__main__":
    study_gate.legacy_entry("formal_native.main")
    main()
