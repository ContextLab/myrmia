"""Build an offline HotpotQA results viewer after scoring and adjudication.

Run the frozen scorer first. This is a display export, not a replacement
for receipt replay. No worker instructions, secret keys or draft answers
are needed by the exported viewer.
"""

from benchmarks import study_gate
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from myrmia.delivery import canonical, digest
from .hotpot_v2_scoring import ARMS, METRICS, report, require

FIELDS = """
id status answer sources exhibits visible_pairs spans ends ranges calls probes unknown_usage
input_tokens output_tokens seconds usd peak_rss_bytes recovered scratchpad served_requests
shared_requests inquiries invalid unseen delivery_recall retrieval_recall citation_recall
visible_citation_recall unavailable retrieval scores
""".split()


def readonly(path):
    study_gate.legacy_entry("panel_report.readonly")
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def trace(folder, db, record):
    """Report only call topology and measured usage. Keep private prompts local."""
    study_gate.legacy_entry("panel_report.trace")
    rid, mode = record["id"], record["mode"]
    require(re.fullmatch("[0-9a-f]{32}", rid), "Invalid reading ID")
    path = folder / "state" / "complete" / (rid + ".db")
    turns = []
    legacy = {}
    if mode in ("matched", "reader"):
        with readonly(path) as state:
            legacy = {
                attempt + 1: (role, node)
                for attempt, role, node in state.execute(
                    "SELECT a.id,n.role,a.node FROM attempts a JOIN nodes n ON a.node=n.id"
                )
            }
    if mode in ("matched", "reader", "prefix", "full"):
        for seq, role, proof in db.execute(
            """SELECT seq,json_extract(request,'$.role'),proof
               FROM calls WHERE rid=? ORDER BY seq""",
            (rid,),
        ):
            role, node = legacy.get(seq, (role, None))
            turns.append(dict(seq=seq, role=role, node=node, proof=proof))
    else:
        with readonly(path) as state:
            for seq, role, node, status, parents, units, proof in state.execute(
                """SELECT seq,role,node,state,json_extract(request,'$.parents'),
                   json_extract(request,'$.sources'),proof FROM ev_turns ORDER BY id"""
            ):
                turns.append(
                    dict(
                        seq=seq,
                        role=role,
                        node=node,
                        state=status,
                        parents=json.loads(parents or "[]"),
                        units=json.loads(units or "[]"),
                        proof=proof,
                    )
                )
    for turn in turns:
        proof = json.loads(turn.pop("proof") or "{}")
        turn.update(input_tokens=proof.get("prefill"), output_tokens=proof.get("generated"))
    require(
        len(turns) <= record["calls"]
        and record["calls"] - sum(t["input_tokens"] is not None for t in turns)
        == record["unknown_usage"]
        and all(
            sum(t[k] or 0 for t in turns) == record[k] for k in ("input_tokens", "output_tokens")
        ),
        "Call trace disagrees with measured usage",
    )
    return turns


def decisions(folder, manifest, summary):
    study_gate.legacy_entry("panel_report.decisions")
    if manifest["kind"] == "development":
        require(not manifest["audit"], "Unexpected development audit")
        return {}
    audit = summary.get("audit", {})
    require(
        manifest["kind"] == "panel"
        and len(manifest["audit"]) == 64
        and set(manifest["modes"]) == set(ARMS)
        and len(manifest["ids"]) >= 128
        and "decisions_sha256" in audit,
        "Finish both blinded reviews and adjudication first",
    )
    data = json.loads((folder / "reviews/unblinded.json").read_bytes())
    require(digest(canonical(data)) == audit["decisions_sha256"], "Changed judgments")
    lookup = {
        (v["id"], v["mode"]): {
            k: v[k] for k in ("verdict", "invalid", "links", "adjudicated", "differs_from_gold")
        }
        for v in data
    }
    expected = {(qid, mode) for qid in manifest["audit"] for mode in ARMS}
    require(len(lookup) == len(data) and set(lookup) == expected, "Missing or repeated judgment")
    return lookup


def collect(folder):
    study_gate.legacy_entry("panel_report.collect")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    summary = json.loads((folder / "scores.json").read_bytes())
    reviews = decisions(folder, manifest, summary)
    rows = json.loads((folder / "items.json").read_bytes())
    require([r["id"] for r in rows] == manifest["ids"], "Wrong question order")
    modes = manifest["modes"]
    schedule = {tuple(pair): i for i, pair in enumerate(manifest["schedule"], 1)}
    require(len(schedule) == len(manifest["schedule"]) == len(rows) * len(modes), "Wrong schedule")
    checks = report(rows, modes)
    for key in (
        "n",
        "totals",
        "paired_joint_f1",
        "sensitivity",
        "annotation_defects",
        "unmappable_facts",
        "qa_metric_gate",
        "primary",
    ):
        require(summary[key] == checks[key], "Changed summary " + key)
    output = []
    with readonly(folder / "trial.db") as db:
        require(
            db.execute("SELECT hash FROM study").fetchall() == [(digest(canonical(manifest)),)],
            "Changed study",
        )
        for r in rows:
            item = {k: r[k] for k in ("id", "question", "answer", "gold")}
            item["arms"] = {}
            for mode in modes:
                record = r["arms"][mode]
                key = r["id"], mode
                require(
                    key in schedule
                    and key == (record["qid"], record["mode"])
                    and db.execute(
                        "SELECT score FROM scores WHERE qid=? AND mode=?", key
                    ).fetchall()
                    == [(canonical(record).decode(),)],
                    "Changed trial",
                )
                arm = {k: record[k] for k in FIELDS if k in record}
                arm.update(
                    trial=schedule[key], review=reviews.get(key), turns=trace(folder, db, record)
                )
                item["arms"][mode] = arm
            output.append(item)
    return dict(
        kind=manifest["kind"],
        study=digest(canonical(manifest)),
        modes=modes,
        metrics=METRICS,
        summary=summary,
        items=output,
    )


def render(data):
    template = Path(__file__).with_name("panel_template.html").read_text()
    # JSON is data. A question or model answer must never terminate its element.
    safe = canonical(data).decode().replace("<", r"\u003c")
    return template.replace("<!--DATA-->", safe)


def export(folder, target):
    study_gate.legacy_entry("panel_report.export")
    data = collect(folder)
    page = render(data)
    target.mkdir(parents=True, exist_ok=False)
    (target / "traces.json").write_bytes(canonical(data))
    (target / "index.html").write_text(page)
    print(len(data["items"]), "questions", len(data["modes"]), "methods", target)


if __name__ == "__main__":
    study_gate.legacy_entry("panel_report.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    export(args.folder, args.target)
