"""Freeze failures on revision 28. A reproduction is deliberately distinct from acceptance."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys
from benchmarks.study_gate import build
from myrmia import ledger, evidence_views
from tests import test_answer_repair
import worlds

ROOT = Path(__file__).resolve().parent
BUILD = "09280b39520349dd134c6e53b5f08364076a316ca91b45a725580b915bf0a3d9"
PIN = "52a6d8a392ad0e46318b5665e57ef351cf99c1f5db67cf434d392ed6d3cbca91"


def fixtures():
    raw = (ROOT / "expectations.json").read_bytes()
    if sha256(raw).hexdigest() != PIN or raw != worlds.payload().encode():
        raise ValueError("Changed test contract")
    return json.loads(raw)


@dataclass(frozen=True)
class Observed:
    status: str
    rendered: str | None
    claim: str | None
    citations: tuple[int, ...]
    download: bytes | None
    depth: int


def defects(case, v):
    errors = []
    if v.depth < case["minimum_depth"]:
        errors.append("depth")
    if case["answer"] is None:
        if v.status != "unresolved":
            errors.append("not withheld")
        if v.claim is not None or v.rendered is not None or v.download is not None or v.citations:
            errors.append("published evidence")
        return errors
    if v.status != "complete":
        return errors + ["missing answer"]
    if v.claim != case["answer"]:
        errors.append("claim")
    if sorted(v.citations) != sorted(case["necessary"]):
        errors.append("citations")
    if not all(type(i) is int and 1 <= i <= len(case["documents"]) for i in v.citations):
        return errors + ["invalid reference"]
    refs = [
        f"- {i}. {i - 1}.txt · bytes [0, {len(case['documents'][i - 1].encode())})"
        for i in v.citations
    ]
    expected = case["answer"] + "\n\nSources\n" + "\n".join(refs)
    if v.rendered != expected:
        errors.append("display")
    if v.download != expected.encode():
        errors.append("download")
    return errors


def observation(case, v):
    # Include actual deliveries even for negative fixtures. A defect label
    # alone cannot show whether the same unsupported output was reproduced.
    details = dict(case=case["name"], status=v.status, depth=v.depth, defects=defects(case, v))
    if v.status == "complete":
        if not v.claim or not v.citations or len(set(v.citations)) != len(v.citations):
            raise ValueError("Incomplete publication")
        actual = {**case, "answer": v.claim, "necessary": v.citations}
        if set(defects(actual, v)) - {"depth"}:
            raise ValueError("Publication diverged from the approved text or citations")
        details.update(
            claim=v.claim,
            citations=v.citations,
            display_sha256=sha256(v.rendered.encode()).hexdigest(),
            download_sha256=sha256(v.download).hexdigest(),
        )
    return details


def execute(goal, documents, proposal, selected):
    # The script receives no answer key, case ID or expected citation set.
    worker = test_answer_repair.Repair()
    attempted = []

    def script(q):
        if q["role"] in ("search", "answer"):
            ids = q["sources"]
            labels = ",".join(
                "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef"[i] for i, x in enumerate(ids) if x in selected
            )
            if q["role"] == "search":
                return labels or "NONE"
            if set(selected) <= set(ids):
                attempted.append(q["seq"])
                return proposal + " | " + labels
            return "NONE"
        if q["role"] == "derive":
            return "NONE"

    try:
        files = [(f"{i}.txt", text) for i, text in enumerate(documents)]
        reader, rid, view, seen = worker.run_reader(dict(task=goal, files=files), script)
        if view["error"] or view["status"] not in ("complete", "unresolved") or not attempted:
            raise ValueError(("Incomplete diagnostic", view["status"], view["error"], attempted))
        replay = ledger.replay(reader, rid)
        if replay["status"] != view["status"] or replay["calls"] != len(seen):
            raise ValueError("Replay mismatch")
        with reader.connection(rid) as db:
            units = list(
                map(tuple, db.execute("select id,file,start,end from ev_units order by id"))
            )
            if units != [(i + 1, i, 0, len(t.encode())) for i, t in enumerate(documents)]:
                raise ValueError("Expected one intact unit per file")
            if [r[0] for r in db.execute("select credited from files order by id")] != [
                len(t.encode()) for t in documents
            ]:
                raise ValueError("Source coverage")
            depth = db.execute("select max(level) from nodes").fetchone()[0]
            if view["status"] == "complete":
                (result,) = db.execute(
                    "select body,claim,sources from ev_results join ev_decisions on decision=ev_decisions.id"
                ).fetchall()
                if result[0] != result[1]:
                    raise ValueError("Mismatched approved text")
                claim, citations = result[1], tuple(json.loads(result[2]))
            else:
                claim, citations = None, ()
        headers = []
        chunks = []
        try:
            evidence_views.download(
                reader, rid, "markdown", lambda *args: headers.append(args), chunks.append
            )
        except ValueError as error:
            if (
                str(error) != "No published answer"
                or headers
                or chunks
                or view["status"] != "unresolved"
            ):
                raise
            data = None
        else:
            if len(headers) != 1 or view["status"] != "complete":
                raise ValueError("Unexpected Markdown delivery")
            data = b"".join(chunks)
        return Observed(view["status"], view["answer"], claim, citations, data, depth)
    finally:
        worker.doCleanups()


def main():
    if not __debug__ or build() != BUILD:
        raise SystemExit("Use unmodified revision 28 with assertions")
    report = []
    for case in fixtures():
        v = execute(case["goal"], case["documents"], case["proposal"], case["selected"])
        report.append(observation(case, v))
    raw = (json.dumps(dict(build=BUILD, contract=PIN, results=report), indent=2) + "\n").encode()
    if sys.argv[1:] == ["--check-snapshot"]:
        if raw != (ROOT / "observations.json").read_bytes():
            raise SystemExit("Changed observations")
        print("Reproduced frozen observations, including known failures.")
    elif len(sys.argv) == 1:
        sys.stdout.buffer.write(raw)
        if any(row["defects"] for row in report):
            raise SystemExit("Acceptance failed")
    else:
        raise SystemExit("Unexpected option")


if __name__ == "__main__":
    main()
