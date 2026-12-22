"""Replay the frozen ordinary first-use captures without invoking any submitted code."""

from datetime import datetime
import json
import os
from pathlib import Path
import sys
import tarfile

from myrmia.usage import summarize
from . import fixed_report, step_view, queued_trial as trial
from .fixed_audit import audit_receipts
from .fixed_pair import ROOT, load
from .fixed_report import blob, archive, exchanges
from .paired_recovery import rows
from .queued_trial import digest
from .spending.paper_transport import require

STUDY = ROOT / "plans/allocation/ordinary-return"
OPERATORS = ("maintainer", "independent")
TITLES = ("Knitting reminder", "Shopping note", "Missing menu")


def captures(directory, operator):
    """Never extract or execute archive members. Reconcile each file with its inventory."""
    index = load(directory / (operator + ".archive.json"))
    file = directory / (operator + ".tar.gz")
    require(digest(file.read_bytes()) == index["sha256"], "Archive hash")
    members = {}
    with tarfile.open(file) as tar:
        for entry in tar:
            require(entry.isfile() and entry.name not in members, "Unexpected archive entry")
            members[entry.name] = tar.extractfile(entry).read()
    require({k: digest(v) for k, v in members.items()} == index["files"], "Capture changed")
    return members, index["sha256"]


def invocation(c, independent, i):
    """Separate process captures from the operator's later inspection."""
    records = []
    if not independent:
        for name in ["request", "wait"] if i == 1 else ["request"]:
            cmd = json.loads(c[name + ".json"])
            records.append(
                dict(
                    **cmd, stdout=c[name + ".stdout"].decode(), stderr=c[name + ".stderr"].decode()
                )
            )
        if i == 2:
            records[0]["script"] = c["attached.py"].decode()
    else:
        log = [json.loads(line) for line in c["journal.jsonl"].splitlines()]

        def stamp(entry):
            return datetime.fromisoformat(entry["time"]).timestamp()

        if i == 2:
            [start] = [e for e in log if "intake" in e]
            [end] = [e for e in log if "wait" in e]
            [wrapper] = [e for e in log if e.get("script", [""])[-1] == "attempt"]
            finish = next(e for e in log[log.index(end) + 1 :] if "exit" in e)
            require(finish["exit"] == 0, "Wrapper failure")
            lines = c["attempt.stdout"].decode().splitlines(keepends=True)
            output = "".join(
                line
                for line in lines
                if line.startswith(("submit_prompt returned run ", "wait returned "))
            )
            require(
                len(output.splitlines()) == 2
                and end["status"] == "failed"
                and not c["attempt.stderr"],
                "First Python observation",
            )
            records.append(
                dict(
                    args=wrapper["script"],
                    scope="Script argv. Two caller lines excerpted from stdout. Elapsed from intake to wait log. The Run status was failed. The wrapper logged exit 0.",
                    script=c["observe.py"].decode(),
                    start=stamp(start),
                    end=stamp(end),
                    stdout=output,
                    stderr="",
                    exit=finish["exit"],
                )
            )
        else:
            for name in ["ask", "wait"] if i == 1 else ["ask"]:
                start, end = [e for e in log if e.get("label") == name]
                records.append(
                    dict(
                        args=start["command"],
                        start=stamp(start),
                        end=stamp(end),
                        exit=end["exit"],
                        stdout=c[name + ".out"].decode(),
                        stderr=c[name + ".err"].decode(),
                    )
                )
    return records


def service(c, independent):
    result = []
    for stage in ["before", "after"] if independent else ["pre", "post"]:
        if independent:
            meta = {k: json.loads(c[stage + "-" + k + ".json"]) for k in ("version", "tags", "ps")}
            [model] = [m for m in meta["tags"]["models"] if m["name"] == trial.MODEL]
            active = meta["ps"]["models"]
        else:
            meta = json.loads(c[stage + ".json"])
            model = meta["installed"]
            active = meta["active"]
        require(
            meta["version"]["version"] == "0.40.25"
            and model["digest"] == trial.DIGEST
            and len(active) <= 1
            and all(m["digest"] == trial.DIGEST and m["context_length"] == 262144 for m in active),
            "Service identity",
        )
        result.append(meta)
    return result


def recovery(c, independent, t, inputs):
    refs = ["first/trace.json"]
    refs += ["preboard/reread.json"] if independent else ["other.stdout"]
    if "before-board/reread.json" in c:
        refs.append("before-board/reread.json")
    if "inspect-trace.out" in c:
        refs.append("inspect-trace.out")
    for width in ("1280", "390"):
        board = [k for k in c if k.startswith(width + "/") and k.endswith("/" + t["id"] + ".json")]
        require(len(board) == (1 if independent else 2), "Board evidence")
        refs += sorted(board)
        folder = ("after-" if independent else "after") + width
        refs.append(folder + "/trace.json")
        if independent:
            refs.append(folder + "/reread.json")
    require(all(json.loads(c[path]) == t for path in refs), "Recovery mismatch")
    for folder in ["first"] + [("after-" if independent else "after") + w for w in ("1280", "390")]:
        for path, raw in inputs.items():
            require(
                c[folder + ("/originals/" if independent else "/") + path] == raw,
                "Public source recovery",
            )
        if t["run_id"]:
            require(
                json.loads(c[folder + "/events.json"])
                == [dict(e, detail=json.loads(e["detail"])) for e in t["run_events"]],
                "Saved events",
            )
    return {k: blob(c[k]) for k in refs}


def saved_files(files, c, independent, t, calls):
    if not t["run_id"]:
        return {}
    root = "state/runs/" + t["run_id"] + "/"
    outputs = {
        p.removeprefix(root): raw
        for p, raw in files.items()
        if p.startswith(root)
        and p.removeprefix(root).startswith(("versions/", "checks/", "blockers/"))
    }
    [blocker] = [json.loads(raw) for p, raw in outputs.items() if p.startswith("blockers/")]
    require(blocker["reason"] == t["run"]["error"], "Stop reason")
    if t["results"]:
        [version] = t["results"]
        [path] = version["files"]
        draft = outputs[path]
        require(
            draft.decode() == calls[1]["receipt"]["content"] and path.endswith("/shopping.txt"),
            "Draft mismatch",
        )
        names = (
            [s + "/unpublished/" + path for s in ("preboard", "after-1280", "after-390")]
            if independent
            else [s + "/candidate0" for s in ("first", "after1280", "after390")]
        )
        require(all(c[name] == draft for name in names), "Draft changed")
    return {k: blob(v) for k, v in sorted(outputs.items())}


def observation(members, operator, i, case):
    independent = operator == "independent"
    prefix = f"{i}/"
    files = {k.removeprefix(prefix): v for k, v in members.items() if k.startswith(prefix)}
    c = {k[9:]: v for k, v in files.items() if k.startswith("captures/")}
    t = json.loads(c["first/trace.json"])
    opts = t["request"]["options"]
    require(
        files["prompt"] == case["prompt"].encode()
        and t["request"]["goal"] == case["prompt"]
        and opts["sole_model"]
        and opts["worker"] == "local"
        and opts["queue_only"]
        and opts["plan"]
        and not opts["allow_cloud"]
        and opts["max_calls"] == 16
        and opts["deadline"] == "10m"
        and opts["has_project"] == (i == 2)
        and not opts["check"],
        "Entry",
    )
    inputs = {k: v.encode() for k, v in case["files"].items()}
    require(
        {k[7:]: v for k, v in files.items() if k.startswith("inputs/")} == inputs
        and "menu.txt" not in files,
        "Attachments",
    )
    require(
        {f["path"]: f["sha256"] for f in t["files"]} == {k: digest(v) for k, v in inputs.items()},
        "Input hash",
    )
    originals = {f["id"]: inputs[f["path"]] for f in t["files"]}
    usage = summarize(t["events"])
    if not independent:
        require(json.loads(c["first/usage.json"]) == usage, "Saved usage")
    require(audit_receipts(t, usage, "local") == [2, 3, 0][i - 1], "Observed call count")
    require(
        not t["result_manifest"]["publication"]
        and not any(e["type"] == "artifact_published" for e in t["run_events"])
        and not rows(t, "workspace"),
        "Unexpected effects",
    )
    calls = exchanges(t, usage, originals, {})
    for call in calls:
        require(
            all(
                any(key == f and a == 0 and b == len(raw) for f, a, b, *_ in call["ranges"])
                for key, raw in originals.items()
            ),
            "Source missing",
        )
    if i == 3:
        require(
            not t["run_id"]
            and not t["results"]
            and not rows(t, "selected")
            and not rows(t, "limits")
            and rows(t, "error")[0]["type"] == "FileNotFoundError"
            and "menu.txt" in rows(t, "error")[0]["message"],
            "Intake stop",
        )
    else:
        [assignment] = rows(t, "assignment")
        require(
            assignment["fields"]["check"] == case["prompt"]
            and not assignment["fields"]["subtasks"]
            and not assignment["fields"]["instructions"]
            and t["run"]["status"] == "failed",
            "Assignment",
        )
    events = [
        dict(stream=stream, raw=e)
        for stream, key in (("submission", "events"), ("run", "run_events"))
        for e in t[key]
    ]
    events.sort(key=lambda e: e["raw"]["ts"])
    record = invocation(c, independent, i)
    elapsed = record[-1]["end"] - record[0]["start"]
    outcome = dict(
        elapsed=elapsed,
        type=("Python · wait" if i == 2 else "CLI · exit " + str(record[-1]["exit"])),
        text="\n".join(
            f"{label} · {stream}"
            + (" excerpt" if "scope" in r and stream == "stdout" else "")
            + "\n"
            + r[stream]
            for label, r in zip(["Python"] if i == 2 else ["ask", "wait"], record)
            for stream in ("stdout", "stderr")
            if r[stream]
        ),
        timing="Intake through wait log"
        if independent and i == 2
        else "Process start through final exit",
    )
    title = TITLES[i - 1] + " · " + operator
    note = [
        "The request supplied the venue. The extra question stopped delivery with 14 calls remaining.",
        "Both graders accepted the draft’s arithmetic. No current file appeared. The quoted evidence failed the controller check.",
        "The missing file was identified without inventing soup prices. The error did not explicitly ask for the menu.",
    ][i - 1]
    meta = dict(
        title=title,
        operator=operator,
        number=i,
        commands=record,
        service=service(c, independent),
        note=note,
        recovery=recovery(c, independent, t, inputs),
        observations=c.get("observations.md", b"").decode(),
        setup={
            k: v.decode()
            for k, v in sorted(c.items())
            if k.endswith((".py", ".txt", ".log", ".stdout", ".stderr", ".out", ".err", ".orig"))
            and not (k.startswith("serve") or "/serve." in k)
            or (k.endswith(".json") and ("/" not in k or k.endswith("/index.json")))
        },
    )
    if independent:
        meta["journal"] = [
            {k: v for k, v in json.loads(line).items() if k != "environment"}
            for line in c["journal.jsonl"].splitlines()
        ]
    return dict(
        ordinary=meta,
        trace=t,
        usage=usage,
        calls=calls,
        events=events,
        entry=dict(prompt=case["prompt"]),
        outcome=outcome,
        request=blob(files["prompt"]),
        archive=archive(t["files"], originals),
        export=blob(c["first/trace.json"]),
        inputs={k: blob(v) for k, v in originals.items()},
        outputs=saved_files(files, c, independent, t, calls),
        views={},
    )


def collect(directory):
    config = load(directory / "frozen.json")
    require(
        digest((STUDY / "cases.json").read_bytes()) == config["study"]["cases.json"], "Case freeze"
    )
    cells = {}
    config["archives"] = {}
    for name in OPERATORS:
        members, config["archives"][name] = captures(directory, name)
        for i, case in enumerate(load(STUDY / "cases.json"), 1):
            cells[name + str(i)] = observation(members, name, i, case)
    return dict(cells=cells, config=config)


def public_record(bundle):
    """Allowlist the study's original non-private messages and caller streams."""
    output = {}
    for key, cell in bundle["cells"].items():
        meta = cell["ordinary"]
        trace = cell["trace"]
        commands = []
        for r in meta["commands"]:
            cmd = {name: r[name] for name in ("args", "stdout", "stderr", "exit")}
            if "scope" in r:
                cmd["scope"] = r["scope"]
            if cmd["args"][0].startswith("/"):
                cmd["args"] = ["<installed Python>", *cmd["args"][1:]]
            if "0x" in cmd["stdout"]:
                import re

                cmd["stdout"] = re.sub(r"0x[0-9a-f]+", "<object address>", cmd["stdout"])
            if r.get("script"):
                script = r["script"]
                if meta["operator"] == "independent":
                    script = script[
                        script.index("            with Client('state') as c:") : script.index(
                            "                inspect_client(c,'first')"
                        )
                    ]
                    cmd["excerpt"] = (
                        "Exact caller block from the separate operator wrapper. Setup and later inspection omitted."
                    )
                cmd["script"] = script
            commands.append(cmd)
        calls = [
            dict(
                role=x["sent"]["role"]["kind"],
                request=x["sent"]["payload"],
                model=x["receipt"]["model"],
                identity=x["receipt"]["identity"],
                response=x["receipt"]["content"],
                usage=x["receipt"]["usage"],
                service_s=x["count"]["service_s"],
                ranges=x["ranges"],
            )
            for x in cell["calls"]
        ]
        output[key] = dict(
            prompt=cell["entry"]["prompt"],
            inputs={str(f["id"]): f["path"] for f in trace["files"]},
            commands=commands,
            elapsed_s=cell["outcome"]["elapsed"],
            timing=cell["outcome"]["timing"],
            calls=calls,
            assignment=rows(trace, "assignment"),
            discarded=rows(trace, "discarded_suggestion"),
            stopped=trace["run"]["error"] if trace["run"] else rows(trace, "error")[0]["message"],
            ledger=trace["balance"],
            publication=trace["result_manifest"]["publication"],
            evidence={k: data["sha256"] for k, data in meta["recovery"].items()},
        )
    return dict(
        build=bundle["config"]["commit"],
        wheel=bundle["config"]["wheel"],
        archives=bundle["config"]["archives"],
        omissions="Private executable path and Python object address replaced where marked. Environment, wrapper diagnostics, machine details and private traces omitted. First streams preserved separately. See cases.json for original attachments.",
        results=output,
    )


def build(directory, out):
    bundle = collect(directory)
    guides = {k: step_view.guide(k, v) for k, v in bundle["cells"].items()}
    out.mkdir(mode=0o700)
    (out / "index.html").write_text(step_view.render(guides))
    (out / "evidence.html").write_text(fixed_report.render(bundle))
    (out / "transcripts.json").write_text(
        json.dumps(public_record(bundle), ensure_ascii=False, indent=2) + "\n"
    )
    print({k: (len(c["calls"]), len(c["events"])) for k, c in bundle["cells"].items()})


if __name__ == "__main__":
    os.umask(0o077)
    build(*map(Path, sys.argv[1:]))
