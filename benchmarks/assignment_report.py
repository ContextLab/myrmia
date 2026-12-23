"""Replay the unassisted seven requests, preserving all model and controller records."""

import json
import re
from pathlib import Path

from benchmarks.assignment import BASE, OUT, ROOT, gate, read, rows, trial, verify_case, questions
from benchmarks.work_order.protocol import decode

PAGE = ROOT / "walkthrough.html"
HEAD = "c4e079c88f551e941d51b53485e1ae2964515f78"
STAMP = "9a6894265b97881dfabb0dcc136b1688ad6ae0a92bc5d0a6a65c008fe21639a4"
HERE = Path(__file__).parent
START = '<script id="study" type="application/json">'


def score(case, data, votes):
    trace = data["trace"]
    pub = (trace["result_manifest"] or {}).get("publication")
    approved = [
        decode(e["detail"])
        for e in trace["run_events"]
        if e["type"] == "check" and e["task_id"] == trace["run"]["root_task_id"]
    ]
    reviewed = bool(
        pub
        and pub["current"]
        and approved
        and approved[-1]["passed"]
        and approved[-1]["attempt"] == pub["version"]
        and trace["run"]["status"] == "completed"
    )
    paths = set(data["files"]) == set(case["expected"] or ["response.txt"])
    assert len(votes) == 2 and all(
        v["paths"] is paths and type(v["content"]) is bool and v["reason"] for v in votes
    )
    content = all(v["content"] for v in votes)
    return dict(
        content=content,
        paths=paths,
        reviewed=reviewed,
        passed=reviewed and content and paths,
        votes=votes,
    )


def assemble():
    freeze = read(OUT / "freeze.json")
    complete = read(OUT / "complete.json")
    cases = questions()
    readers = [read(BASE / f"votes-{i}.json") for i in (1, 2)]
    records, scores, resources = {}, {}, {}
    initial = read(OUT / "initial.json")
    gate.validate(initial, before=True)
    assert not initial["active"]
    from benchmarks.name_trial import validate_load

    validate_load(read(OUT / "load.json"))
    gate.validate(read(OUT / "preload-resources.json"), before=True)
    for i, c in enumerate(cases):
        key = c["id"]
        folder = OUT / key
        assert trial.digest((folder / "verified.json").read_bytes()) == complete[key]
        data = read(folder / "verified.json")
        assert data["first"] == read(folder / "first.json")
        resources[key] = {}
        for phase in ("before", "after"):
            info = read(folder / f"{phase}.json")
            gate.validate(info, before=phase == "before")
            trial.loaded(info)
            resources[key][phase] = dict(
                disk=info["disk"],
                memory=info["memory"],
                version=info["version"],
                active=info["active"][0]["digest"],
                context=info["active"][0]["context_length"],
                connected=info["connected"],
                unresolved=info["unresolved"],
            )
        for phase in ("initial", "reopened"):
            assert data["trace"] == read(folder / f"{phase}-trace.json")
            assert data["usage"] == read(folder / f"{phase}-usage.json")
            assert data["digests"] == read(folder / f"{phase}-files.json")
            for ref in ((data["trace"]["result_manifest"] or {}).get("publication") or {}).get(
                "files", []
            ):
                name = ref.split("/", 2)[2]
                assert (folder / phase / ref).read_bytes() == data["files"][name].encode()
        opaque = "response-" + str((i * 5 + 3) % 7)
        for j in (1, 2):
            [packet] = [p for p in read(BASE / f"packet-{j}.json") if p["id"] == opaque]
            assert packet == dict(
                id=opaque,
                prompt=c["prompt"],
                expected=c["expected"],
                rubric=c["checks"],
                files=data["files"],
            )
        votes = [r[opaque] for r in readers]
        records[key] = data
        scores[key] = score(c, data, votes)
    return dict(freeze=freeze, cases=cases, records=records, scores=scores, resources=resources)


def digest(data):
    return trial.digest(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())


def record():
    return decode(PAGE.read_text().split(START, 1)[1].split("</script>", 1)[0])


def verify(data):
    assert digest(data) == STAMP
    f = data["freeze"]
    assert f["head"] == HEAD and data["cases"] == questions()
    assert f["order"] == list(data["records"]) == [c["id"] for c in questions()]
    assert all(trial.digest(Path(k).read_bytes()) == v for k, v in f["inputs"].items())
    count = 0
    for c in data["cases"]:
        k = c["id"]
        row = data["records"][k]
        count += verify_case(c, row)
        tr = row["trace"]
        assert not rows(tr, "child_preflight")
        [draft] = rows(tr, "draft")
        assert draft["fields"]["subtasks"] == []
        assert len(tr["tasks"]) == 1 and not tr["tasks"][0]["parent_id"]
        result = data["scores"][k]
        assert result == score(c, row, result["votes"])
    assert count == 27
    return count


def render(data):
    # Share the board's call matching and display functions. Keep the standalone
    # page independent of the board service and the application's private state.
    static = HERE.parent / "myrmia/static"
    history = (static / "call_history.js").read_text().replace("export function ", "function ")
    view = (static / "walkthrough.js").read_text().split("export function offerWalkthrough")[0]
    view = view.replace('import { historyFor, promptHints } from "./call_history.js";', "")
    code = history + "\n" + view + "\n" + (HERE / "assignment_view.js").read_text()
    html = (HERE / "work_order/view.html").read_text()
    paired = "comparison" in data
    permission = data["freeze"].get("study") == "permission"
    handoff = data["freeze"].get("study") == "writer-handoff"
    lines = handoff or data["freeze"].get("study") == "line-review"
    reopened = lines or data["freeze"].get("study") == "reopened"
    # Omit the new sections entirely when reproducing earlier archived pages.
    if reopened:
        code = (HERE / "reopened_view.js").read_text() + "\n" + code
    else:
        code = re.sub(r"(?ms)^ *// BEGIN REOPENED\n.*?^ *// END REOPENED\n", "", code)
    if not handoff:
        code = re.sub(r"(?ms)^ *// BEGIN HANDOFF\n.*?^ *// END HANDOFF\n", "", code)
    if lines:
        # Instantiate the shared file walkthrough with this archive name.
        archive = data["freeze"]["study"]
        code = code.replace('"reopened"', f'"{archive}"').replace(
            '"reopened.json"', f'"{archive}.json"'
        )
    else:
        code = re.sub(r"(?ms)^ *// BEGIN LINES\n.*?^ *// END LINES\n", "", code)
    return (
        html.replace(
            "@@TITLE@@",
            "Writer handoff · Myrmia"
            if handoff
            else "File review · Myrmia"
            if lines
            else "File recovery · Myrmia"
            if reopened
            else "File permission · Myrmia"
            if permission
            else "Output decisions · Myrmia"
            if paired
            else "From request to delivery · Myrmia",
        )
        .replace(
            "@@SUBTITLE@@",
            f"{len(data['cases'])} paired requests · Qwen4 35B"
            if reopened
            else "12 new pairs + pool notice · Qwen4 35B"
            if permission
            else "16 paired requests · Qwen4 35B"
            if paired
            else "Seven unassisted requests · Qwen4 35B",
        )
        .replace(" / &nbsp; Planning", " / &nbsp; Delivery")
        .replace(
            "@@FOOTER@@",
            f"Replay {len(data['records'])} submissions offline. Compare opens the other setting at its request or outcome. Save record exports the whole study."
            if paired
            else "Offline replay of recorded calls. Save record exports all seven submissions, results and grades.",
        )
        .replace(
            "</style>",
            """
article:focus {outline:none}
article details {padding:6px 10px;margin:6px 0;font-size:15px}
.walk-box {padding:12px 0;border-top:1px solid #d7dfda}
.walk-box > strong {display:block;font-size:19px}
.walk-box p {margin:5px 0}
.walk-box pre {font-size:15px}
.walk-preview,.walk-write {font:inherit;border-left:3px solid #7daca0;margin-bottom:8px}
.walk-write {background:#eff8f5}
.walk-grid .walk-box > pre {max-height:21rem;overflow:auto}
.walk-model {font-weight:550;color:#10645c}
.walk-row > b {color:#254d47}
@media(min-width:750px){
.walk-row {display:grid;grid-template-columns:195px minmax(0,1fr);align-items:start}
.walk-row > :not(b){grid-column:2}
}
.walk-shortcuts {margin:8px 0}
.walk-row {margin:12px 0}
.walk-goal,.walk-reply,.walk-result {font:inherit;background:#f1f7f3}
.walk-grid {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,385px),1fr));gap:18px}
.walk-grid > div {min-width:0}
article small {text-transform:none;letter-spacing:0;font-weight:normal;font-size:15px}
</style>""",
        )
        .replace("@@CODE@@", code)
        .replace(
            "@@DATA@@",
            json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c"),
        )
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    data = record()
    print(verify(data), "calls")
    for k, result in data["scores"].items():
        print(k, "content", result["content"], "paths", result["paths"], "passed", result["passed"])
