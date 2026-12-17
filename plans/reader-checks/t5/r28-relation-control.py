"""Diagnostic for the frozen revision 28 reader only. No live worker or study inputs.

Run with assertions enabled, MYRMIA_CPU_THREADS=4 and PYTHONPATH=. from the repo root.
The sealed candidate must match. Each temporary database is deleted after replay.
"""

import json
from pathlib import Path

from benchmarks.study_gate import build
from myrmia import evidence_views, ledger, measurements
from myrmia.evidence import LABELS
from tests.test_answer_repair import Repair

PIN = "09280b39520349dd134c6e53b5f08364076a316ca91b45a725580b915bf0a3d9"
TASK = "How long did the test of the sensor chosen for the mission of Cloud Point last?"
OPEN = "The only mission of Cloud Point was Silver Trail."
MEASURE = "The test of Night Wind lasted nine minutes."
BASE = "For the mission Silver Trail, the team chose a sensor called Night Wind."


def cases():
    yield "affirmed", OPEN, BASE, True
    for label, wording in [
        ("negative", "did not choose"),
        ("rejected", "rejected"),
        ("possibility", "might have chosen"),
        ("considered", "considered"),
        ("conditional", "would choose"),
    ]:
        yield label, OPEN, BASE.replace("chose", wording), False
    yield "other role", OPEN, BASE.replace("a sensor", "a camera"), False
    yield "other mission", OPEN, BASE.replace("mission Silver Trail", "mission Green Lake"), False
    yield (
        "other edition",
        OPEN,
        BASE.replace("mission Silver Trail", "successor to the mission Silver Trail"),
        False,
    )
    yield "different upstream role", OPEN.replace("was", "preceded"), BASE, False
    yield (
        "other relationship",
        OPEN,
        "The team behind Silver Trail examined a photograph of a sensor called Night Wind.",
        False,
    )


def check(label, first, second, required):
    c = Repair()
    try:
        files = [(f"{i}.txt", t) for i, t in enumerate((first, second, MEASURE))]

        def reply(q):
            if q["role"] in ("search", "answer"):
                assert sorted(q["sources"]) == [1, 2, 3]
                return ("540 seconds | " if q["role"] == "answer" else "") + ",".join(LABELS[:3])
            if q["role"] == "derive":
                return "NONE"

        reader, rid, v, seen = c.run_reader(dict(task=TASK, files=files), reply)
        assert v["status"] in ("complete", "unresolved") and not v["error"]
        assert ledger.replay(reader, rid)["status"] == v["status"]
        out = []
        headers = []
        try:
            evidence_views.download(
                reader, rid, "markdown", lambda *a: headers.append(a), out.append
            )
        except ValueError as e:
            assert str(e) == "No published answer" and not headers and not out
            assert v["answer"] is None and v["status"] == "unresolved"
        else:
            assert len(headers) == 1 and b"".join(out) == v["answer"].encode()
            assert v["answer"].splitlines()[0] == "540 seconds" and v["status"] == "complete"
        with reader.connection(rid) as db:
            cfg = json.loads(db.execute("select config from run").fetchone()[0])
            assert cfg["revision"] == 28
            finding = measurements.audit(db, cfg, "540 seconds", [1, 2, 3])[0]
            path = [p["source"] for p in finding.get("scope", {}).get("path", [])]
            assert path == ([1, 2, 3] if finding["status"] == "bound" else [])
            for role, value in (
                ("support", "SUPPORTED"),
                ("challenge", "NONE"),
                ("coverage", "MATCH"),
            ):
                count = sum(q["role"] == role for q in seen)
                if v["status"] == "complete" or role == "support":
                    assert count
                assert [
                    r[0] for r in db.execute("select output from ev_turns where role=?", (role,))
                ] == [value] * count
        return dict(
            case=label,
            expected="complete" if required else "withhold",
            binding=finding["status"],
            observed=v["status"],
            calls=v["calls"],
            download=bool(out),
        )
    finally:
        c.doCleanups()


if __name__ == "__main__":
    if not __debug__ or build() != PIN:
        raise SystemExit("Requires unmodified revision 28 with assertions")
    report = dict(build=PIN, scripted=True, cases=[check(*row) for row in cases()])
    data = json.dumps(report, indent=2) + "\n"
    print(data, end="")
    artifact = Path(__file__).with_suffix(".json")
    if artifact.exists():
        assert artifact.read_text() == data
