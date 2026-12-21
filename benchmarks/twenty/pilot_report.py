"""Build from a pilot capture directory with --build, or audit the published records."""

import argparse
from pathlib import Path
from collections import Counter

from audit import check_run, sha
from observe import digest, read
from report import ROOT, capture, compact

HERE = Path(__file__).resolve().parent
STUDIES = {
    "verification-pilot": "fbbd0c5597452edbbf77f704ad07f075821dec43f3c9f73abd2f705c7bcf609b",
    "support-results": "b1535e7952415f1f3cc265a3f729622f4a4def9a1a0c886e8892e750249dc5a2",
    "linked-repeat": "bbe5051fcdb2c25f59a92a970e6495f51c70559e47e82173be78141da6656bec",
    "linked-fresh": "3d1b29ea4167ed2d98f90054492a26bd9f5d8dd350fc7abe5b8857afafee951e",
    "verdict-repeat": "c17d3b202c90983ad93235e9b3be79c78a989577d2c079db58a283f8affa7329",
    "verdict-fresh": "6e1949ca16bb112406f1831d25fced085a8a410f01e3afe9c68112030e856cc1",
    "result-repeat": "4973f315c02710fcab7a72eda06412ff034a2bce8ad0162da07c0c23bf47b7b9",
    "result-followup": "53d0100a1ba486b3f3b0830eaf2fe4e50f2266a4b2e91461f21609d35a348059",
    "result-new": "7fb71274f712e780895be2a750673d94d345858282b3d6607fd30ebad0b72d07",
    "evidence-repeat": "643d4d71d19821a6b3f4f39093d0e3a9de6f4f3edb5f8a2ae709afd7285290fa",
    "evidence-new": "1e65c2494cd518e1ce91a46ed37e290d73e0ee6e245b229ffc0e28fbbe40343c",
    "format-repeat": "6c4a266484869472bc7582ad589bb5683f5df4d382f47abb64a8eb6db47f777a",
    "format-new": "e65d7d254ac1594f34318792c5c837d7d98fca45e5f810fc38168fd6f7a62874",
    "whole-repeat": "bf03f9996ccf0786b2d01478c572c21ea98d38d6ae1cdbe05d0e534ee0c098e1",
    "whole-new": "96ea86ae8353ef8d883032e52effd0003549facf701e2a851e72270244ac7521",
    "reliability-repeat": "52a4eaaa132657c93809f0e44685a344ba02ac67abcb41fedfe39cfe4b368907",
    "reliability-new": "065791b45a1032081cd08c1ccdd1a6ec56c6f9b07064327a69582d6e8046776e",
}


# Pin each missing reply to a specific observed transport event.
TIMEOUTS = {
    ("format-repeat", 2): ("35626bc5578b4cf5a0e17ee1a32f2904",),
    ("format-repeat", 1): ("dc78a37828314c1a8ff0a3b291bf11dd",),
    ("evidence-repeat", 4): ("62adeac06efb40dd896bbfbc17de4106",),
    ("result-followup", 2): ("3c4af0ecf09d4f26bf15c6a26d10ebb9",),
    ("result-repeat", 1): ("bfa42758b4714345b6acf0b463659f8c",),
}
NO_REPLY = "No public reply. The call timed out."


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--study", choices=STUDIES, default="verification-pilot")
    return parser


def page(data, out):
    template = (HERE / "pilot.html").read_text(encoding="utf-8")
    labels = {
        "support-results": "Conclusions and quotations",
        "linked-repeat": "Clarification and calculations · repeat",
        "linked-fresh": "Clarification and calculations · fresh",
        "verdict-repeat": "Table checks and verdicts · repeat",
        "verdict-fresh": "Table checks and verdicts · fresh",
        "result-repeat": "Checking the requested result · first repeat",
        "result-followup": "Checking the requested result · second repeat",
        "result-new": "Checking the requested result · new requests",
        "evidence-repeat": "Tracing table evidence · repeated requests",
        "evidence-new": "Tracing table evidence · new requests",
        "format-repeat": "One approval format · repeated requests",
        "format-new": "One approval format · new requests",
        "whole-repeat": "Whole-answer review · repeated requests",
        "whole-new": "Whole-answer review · new requests",
        "reliability-repeat": "Verification reliability · repeated requests",
        "reliability-new": "Verification reliability · new requests",
    }
    if label := labels.get(out.name):
        template = template.replace("VERIFICATION PILOT", label.upper()).replace(
            "Four verification trials", label
        )
    if out.name.startswith(("evidence-", "format-", "whole-", "reliability-")):
        marker = " if(call.prior)"
        template = template.replace(
            marker,
            """ if(call.check){
  const evidence=r.events.find(e=>e.kind==='review_links' && e.data.review===call.attempt);
  if(evidence)fold(panel,'Recorded evidence locations',evidence.data);
 }
"""
            + marker,
        )
    if out.name.startswith(("format-", "whole-", "reliability-")):
        marker = " if(call.prior)"
        template = template.replace(
            marker,
            """ if(call.role==='verify'){
  const rule=r.events.find(e=>e.kind==='run / review_contract' && e.data.review===call.attempt);
  if(rule?.data.approval_format)fold(panel,'Recommended format · see sent prompt above',rule.data.approval_format);
 }
"""
            + marker,
        )
    if out.name.startswith(("whole-", "reliability-")):
        marker = "  if(rule?.data.approval_format)"
        template = template.replace(
            marker,
            "  if(rule?.data.answer_checks)fold(panel,'Whole answer rules',rule.data.answer_checks);\n"
            + marker,
        )
    if out.name.startswith("reliability-"):
        marker = "  if(rule?.data.approval_format)"
        template = template.replace(
            marker,
            "  if(rule?.data.required_fixes)fold(panel,'Required format corrections by review number',rule.data.required_fixes);\n"
            + marker,
        )
    if any(name == out.name for name, _ in TIMEOUTS):
        template = template.replace("+call.finish);", "+(call.finish??'timeout'));").replace(
            "show(panel,call.reply)", f"show(panel,call.reply??'{NO_REPLY}')"
        )
    return template.replace("__RECORDS__", compact(data).replace("<", r"\u003c"))


def build(out):
    assert digest("freeze.json") == STUDIES[out.name]
    freeze = read("freeze.json")
    assert all(digest(k) == v for k, v in freeze["hashes"].items())
    cases = read("cases.json")
    grades = read("adjudicated.json")
    counts = read("counts.json")
    for c in cases:
        key = f"{c['id']:02}"
        path = Path("1-candidate") / key
        row = capture(path, "candidate", freeze, counts)
        row.update(grades[key])
        for call, note in zip(row["calls"], row.pop("notes"), strict=True):
            call["note"] = note
        c["run"] = row
    data = dict(freeze=freeze, cases=cases)
    (out / "observations.json").write_text(compact(data) + "\n", encoding="utf-8")
    (out / "index.html").write_text(page(data, out), encoding="utf-8")


def audit(out):
    import json

    data = read(out / "observations.json")
    freeze = read(out / "freeze.json")
    assert digest(out / "freeze.json") == STUDIES[out.name] and data["freeze"] == freeze
    assert (out / "index.html").read_text(encoding="utf-8") == page(data, out)
    hashes = freeze["hashes"]
    for f in ("pilot.py", "launch.py", "observe.py"):
        assert digest(HERE / f) == hashes[f]
    assert digest(out / "protocol.txt") == hashes["protocol.md"]
    assert digest(out / "cases.json") == hashes["cases.json"]
    if out.name.startswith(
        ("linked-", "verdict-", "result-", "evidence-", "format-", "whole-", "reliability-")
    ):
        assert hashes["cases.json"] in (out / "protocol.txt").read_text(encoding="utf-8")
        if out.name == "evidence-repeat":
            original = [
                case
                for study in ("result-followup", "result-new")
                for case in read(out.parent / study / "cases.json")[1:3]
            ]
            assert read(out / "cases.json") == [
                dict(case, id=i) for i, case in enumerate(original, 1)
            ]
        elif out.name == "format-repeat":
            repeats = read(out.parent / "evidence-repeat/cases.json")[:3] + [
                read(out.parent / "evidence-new/cases.json")[1]
            ]
            assert read(out / "cases.json") == [
                dict(case, id=i) for i, case in enumerate(repeats, 1)
            ]
        elif out.name == "whole-repeat":
            repeats = (
                read(out.parent / "format-repeat/cases.json")[1:2]
                + read(out.parent / "format-new/cases.json")[:3]
            )
            assert read(out / "cases.json") == [
                dict(case, id=i) for i, case in enumerate(repeats, 1)
            ]
        elif out.name == "reliability-repeat":
            repeats = (
                read(out.parent / "whole-repeat/cases.json")[2:]
                + read(out.parent / "whole-new/cases.json")[:2]
            )
            assert read(out / "cases.json") == [
                dict(case, id=i) for i, case in enumerate(repeats, 1)
            ]
        elif out.name.endswith("-repeat"):
            assert digest(out.parent / "support-results/cases.json") == hashes["cases.json"]
        if out.name == "result-followup":
            assert digest(out.parent / "verdict-fresh/cases.json") == hashes["cases.json"]
    if out.name.startswith(("result-", "evidence-", "format-", "whole-", "reliability-")):
        earliest = read(out.parent / (out.name.partition("-")[0] + "-repeat") / "freeze.json")
        assert freeze["builds"] == earliest["builds"]
        assert freeze["installed_sources"] == earliest["installed_sources"]
        assert hashes["protocol.md"] == earliest["hashes"]["protocol.md"]
        assert freeze["options"] == earliest["options"]
        assert freeze["model"] == earliest["model"]
    assert sha(freeze["builds"]["candidate"] + "\n") == hashes["candidate/revision"]
    inputs = read(out / "cases.json")
    requests = [{k: r[k] for k in ("id", "prompt", "files")} for r in inputs]
    assert sha(json.dumps(requests, ensure_ascii=False, indent=2)) == hashes["requests.json"]
    (block,) = freeze["order"]
    assert [c["id"] for c in inputs] == block["ids"] == [1, 2, 3, 4]
    previous = freeze["utc"]
    totals = Counter()
    for c, original in zip(data["cases"], inputs, strict=True):
        assert all(c[k] == v for k, v in original.items())
        row = c["run"]
        setup = row["setup"]
        assert setup["group"] == block["group"] and setup["started"] >= previous
        previous = setup["started"] + row["first"]["seconds"]
        check_run(c, "candidate", row, freeze, timeouts=TIMEOUTS.get((out.name, c["id"]), ()))
        calls = row["calls"]
        for call in calls:
            totals.update(sends=1, messages=len(call["payload"]["messages"]))
            if call["usage"] is None:
                totals.update(timeouts=1)
                continue
            totals.update(
                generated=call["usage"]["completion_tokens"],
                inputs=call["usage"]["prompt_tokens"],
                public_estimate=call["visible_estimate"],
            )
        totals.update([row["grade"]])
        totals.update(row["checks"])
        totals.update(seconds=row["first"]["seconds"])
        print(c["id"], row["grade"], round(row["first"]["seconds"], 2), [x["role"] for x in calls])
    print(totals)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = arguments(__doc__)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    folder = ROOT.parent / args.study
    if args.build:
        build(folder)
    audit(folder)
