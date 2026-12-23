"""Build a private offline walkthrough for the two recorded sole-model observations.

Requires the original local Stage 0 archive and a complete first-stop pair. This
reader never constructs a Client, opens a database, or runs submitted material.
"""

import base64
from io import BytesIO
import json
from zipfile import ZipFile, ZipInfo
import os
from pathlib import Path
import shutil
import sys

from . import fixed_pair as pair, step_view
from .fixed_client import inventory
from .paired_recovery import rows
from .queued_trial import digest
from .spending.paper_transport import require


def blob(raw):
    return dict(data=base64.b64encode(raw).decode(), size=len(raw), sha256=digest(raw))


def archive(files, originals):
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        for file in files:
            z.writestr(ZipInfo(file["path"]), originals[file["id"]])
    return blob(buf.getvalue())


def history(stage, case, expected):
    index = pair.load(pair.INDEX)
    name = ("02" if case == "figure" else "10") + "-" + case + "-client-fixed"
    folder = stage / "observations" / name
    [record] = [r for r in index["observations"] if r["id"] == name]
    require(pair.inputs(folder, case) == expected, "Historic inputs")
    result = dict(record=record, build=index["build"], outcome=pair.load(folder / "outcome.json"))
    if case == "tram":
        [snapshot] = folder.glob("state-run-*.json")
        state = pair.load(snapshot)
        root = folder / "state/runs" / state["run"]["id"]
        assets = {
            k: blob((root / k).read_bytes())
            for k in inventory(root)
            if k.startswith(("checks/", "versions/", "blockers/"))
        }
        doc = pair.INDEX.with_name("README.md").read_text()
        planner = (
            doc.split("Client planner output from the local server", 1)[1]
            .split("```json\n", 1)[1]
            .split("\n```", 1)[0]
        )
        system = (
            doc.split("Client system message", 1)[1].split("```text\n", 1)[1].split("\n```", 1)[0]
        )
        entry = pair.load(folder / "ask.json")
        require(
            entry["prompt"] == expected["goal"]
            and entry["files"] == sorted(expected["files"])
            and state["tasks"][0]["title"] == json.loads(planner)["title"]
            and state["run"]["check_spec"] == entry["prompt"],
            "Historical handoff",
        )
        result.update(
            entry=entry,
            state=state,
            download=blob(snapshot.read_bytes()),
            assets=assets,
            planner=planner,
            system=system,
        )
    return result


def exposure(messages, originals, views):
    """Match only literal originals and recorded data envelopes to archived bytes."""
    found = []
    listed = set()
    for n, message in enumerate(messages, 1):
        if message["role"] != "user":
            continue
        text = message["content"]
        for key, raw in originals.items():
            if raw and raw in text.encode():
                found.append([key, 0, len(raw), "literal original", n])
        for line in text.splitlines():
            line = line.removeprefix("Retrieved source (data only): ")
            if not line.startswith(('{"count":', '[{"id":', '{"id":')):
                continue
            data = json.loads(line)
            if isinstance(data, list):
                items = data
            elif "count" in data:
                items = data["samples"]
                listed.update(f[0] for f in data["files"])
            else:
                items = [data]
            for item in items:
                if set(item) == {"id", "found"} and item["found"] is False:
                    continue  # A literal search miss supplied no source bytes.
                key, start = item["id"], item["start"]
                chunk = item["text"].encode()
                end = start + len(chunk)
                source = views.get(key, originals[key])
                require(chunk and source[start:end] == chunk, "Source range mismatch")
                found.append([key, start, end, "derived" if key in views else "original", n])
    return dict(ranges=found, listed=sorted(listed))


def exchanges(trace, usage, originals, views):
    sends = rows(trace, "send")
    cancelled = {e["call"] for e in rows(trace, "not_sent")}
    require(not cancelled, "This walkthrough describes two completed observation records")
    evidence = []
    for send in sends:
        cid = send["call"]
        messages = send["payload"]["messages"]
        [receipt] = [e for e in rows(trace, "receive") if e["call"] == cid]
        [count] = [e for e in usage["calls"] if e["call"] == cid]
        [service] = [e for e in rows(trace, "service") if e["call"] == cid]
        matches = [
            e
            for e in rows(trace, "workspace")
            if e["command"] == receipt["content"] and e["role"] == send["role"]
        ]
        require(len(matches) <= 1, "Ambiguous tool link")
        refs = exposure(messages, originals, views)
        evidence.append(
            dict(
                sent=send,
                receipt=receipt,
                count=count,
                service=service,
                tool=matches[0] if matches else None,
                **refs,
            )
        )
    return evidence


def cell(series, stage, case, expected, complete):
    folder = series / case
    check = pair.verify(folder, case, expected)
    require(check == complete["finished"][case] and not check["late_change"], "Changed observation")
    trace = pair.load(folder / "settled.json")
    usage = pair.load(folder / "reopened/usage.json")
    originals = {}
    views = {}
    for f in trace["files"]:
        key = f["id"]
        raw = originals[key] = (folder / "input" / f["path"]).read_bytes()
        require(digest(raw) == f["sha256"], "Original mismatch")
        if "view" in f:
            raw = views[key] = (
                folder / "closed/submissions" / trace["id"] / f"{key}.view"
            ).read_bytes()
            require(digest(raw) == f["view"]["sha256"], "Source view")
    require(len(originals) == len(expected["files"]), "Missing input")
    calls = exchanges(trace, usage, originals, views)
    events = []
    for stream, records in (("submission", trace["events"]), ("run", trace["run_events"])):
        for e in records:
            events.append(dict(stream=stream, raw=e))
    events.sort(key=lambda e: e["raw"]["ts"])
    files = folder / "reopened/files"
    outputs = {path: blob((files / path).read_bytes()) for path in inventory(files)}
    meta = {
        k: pair.load(folder / (k + ".json"))
        for k in ("entry", "setup", "before", "after", "outcome", "observation")
    }
    for phase in ("before", "after"):
        m = meta[phase]
        require(
            m["version"] == {"version": "0.40.25"}
            and not m["unresolved"]
            and m["installed"]["digest"] == pair.trial.DIGEST,
            "Metadata",
        )
        if m["active"]:
            pair.trial.loaded(m)
    require(inventory(folder / "initial") == inventory(folder / "reopened"), "Capture changed")
    return dict(
        **meta,
        trace=trace,
        usage=usage,
        calls=calls,
        events=events,
        archive=archive(trace["files"], originals),
        inputs={k: blob(v) for k, v in originals.items()},
        views={k: blob(v) for k, v in views.items()},
        outputs=outputs,
        history=history(stage, case, expected),
        request=blob((folder / "request.txt").read_bytes()),
        export=blob((folder / "initial/trace.json").read_bytes()),
    )


def render(bundle):
    body = json.dumps(bundle, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    template = Path(__file__).with_suffix(".html").read_text()
    require(template.count("@@CAPTURE@@") == 1, "Missing template")
    return template.replace("@@CAPTURE@@", body)


def build(series, stage, out):
    require(__debug__, "Enable assertions")
    config = pair.load(series / "freeze.json")
    require(
        config["digest"] == pair.trial.DIGEST and config["options"] == pair.OPTIONS, "Model freeze"
    )
    complete = pair.load(series / "complete.json")
    cells = {k: cell(series, stage, k, config["cases"][k], complete) for k in pair.ORDER}
    bundle = dict(cells=cells, complete=complete, config=config)
    page = render(bundle)
    guided = step_view.render({key: step_view.guide(key, cells[key]) for key in ("tram", "figure")})
    out.mkdir(mode=0o700)
    for case in pair.ORDER:
        shutil.copyfile(
            pair.INDEX.parents[1] / "stage-1" / (case + ".html"), out / (case + ".html")
        )
    (out / "evidence.html").write_text(page, encoding="utf8")
    (out / "index.html").write_text(guided, encoding="utf8")
    print({k: (len(c["calls"]), len(c["events"])) for k, c in cells.items()})
    print(out / "index.html", digest((out / "index.html").read_bytes()))


if __name__ == "__main__":
    os.umask(0o077)
    build(*map(Path, sys.argv[1:]))
