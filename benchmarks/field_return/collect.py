"""Normalize both private capture layouts. No live requests."""

import re
from datetime import datetime
from pathlib import Path

from benchmarks.field_return.freeze import BASE, ROUTES, cases, read
from benchmarks.field_return.report import NAMES, TARGETS, derive, published
from benchmarks.queued_trial import DIGEST, MODEL, digest
from myrmia.usage import summarize


def clock(value):
    return datetime.fromisoformat(value).timestamp()


def streams(out, first, n):
    cli = n in (1, 6)
    lines = []
    args = []
    if first or cli:
        cmd = "request" if first else "ask"
        entries = [cmd, "wait"] if n == 1 else [cmd]
        records = []
        for key in entries:
            m = read(out / (key + (".json" if first else ".command.json")))
            records.append(m)
            args.append({"command": m["args" if first else "argv"], "exit": m["exit"]})
            for channel in ("stdout", "stderr"):
                text = (out / (key + "." + channel)).read_text()
                if text:
                    if "Traceback" in text:
                        text = text.splitlines(keepends=True)[-1]
                        channel = "exception · last line of Python traceback"
                    lines.append({"label": key + " · " + channel, "text": text})
        start = records[0]["start"] if first else clock(records[0]["started"])
        stop = records[-1]["end"] if first else clock(records[-1]["ended"])
    else:
        data = (out / "intake.stdout").read_text().splitlines()
        calls = [
            text
            for text in data
            if re.match(r"^\S+ (?:start submit_prompt|returned |exception )", text)
        ]
        start = clock(calls[0].split()[0])
        stop = clock(calls[-1].split()[0])
        for item in calls[1:]:
            text = re.sub("0x[0-9a-f]+", "[address]", item.split(" ", 1)[1])
            lines.append({"label": "Operator log · Python call", "text": text})
        args.append(
            {"command": "python captures/intake.py", "exit": int((out / "intake.exit").read_text())}
        )
    if not cli:
        script = (out / ("request.py" if first else "intake.py")).read_text()
        args.append({"caller": script})
    m = read(out / ("register.json" if first else "register.command.json"))
    registration = {
        "command": m["args" if first else "argv"],
        "exit": m["exit"],
        "seconds": round(
            m["end"] - m["start"] if first else clock(m["ended"]) - clock(m["started"]), 3
        ),
    }
    if n == 1 and not first:
        registration["discovery"] = (out / "discovery.md").read_text()
    return {
        "registration": registration,
        "streams": lines,
        "commands": args,
        "start": start,
        "stop": stop,
    }, round(stop - start, 3)


def resources(out, first):
    if first:
        pre = read(out / "pre.json")
        post = read(out / "post.json")
        assert (
            not pre["connected"]
            and not pre["unresolved"]
            and not post["connected"]
            and not post["unresolved"]
        )
        disk = pre["disk"] / 2**30
        pct = pre["memory"]
        records = [(s["active"], s["installed"], s["version"]) for s in [pre, post]]
    else:
        text = (out / "intake.stdout").read_text()
        match = re.search(r"free pct, GiB (\d+) ([.\d]+)", text)
        pct, disk = int(match[1]), float(match[2])
        assert (
            read(out / "pre.connections.command.json")["exit"] == 1
            and not (out / "pre.connections.stdout").read_bytes()
        )
        records = []
        for label in ("pre", "post"):
            [info] = [v for v in read(out / (label + ".tags.json"))["models"] if v["name"] == MODEL]
            records.append(
                (
                    read(out / (label + ".ps.json"))["models"],
                    info,
                    read(out / (label + ".version.json")),
                )
            )
    contexts = []
    for active, info, version in records:
        assert info["digest"] == DIGEST and version["version"] == "0.40.25"
        assert (
            not active
            or len(active) == 1
            and active[0]["digest"] == DIGEST
            and active[0]["context_length"] == 262144
        )
        contexts.append([a["context_length"] for a in active])
    return {
        "free_GiB": disk,
        "memory_percent": pct,
        "contexts": contexts,
        "ollama": "0.40.25",
        "model_digest": DIGEST,
    }


def recovery(out, first, t, case, files):
    info = {
        "resources": resources(out, first),
        "first_read": "After exit · CLI listing, CLI trace, then Python manifest and file bytes"
        if first
        else "Public Client in operator script after settlement",
    }
    if first:
        info["first_read_windows"] = {}
        for phase in ["initial-list", "initial-trace", "read"]:
            command = read(out / (phase + ".json"))
            assert command["exit"] == 0
            info["first_read_windows"][phase] = [command["start"], command["end"]]
        assert read(out / "initial-trace.stdout") == t
        [listed] = read(out / "initial-list.stdout")
        assert listed["id"] == t["id"]
    else:
        if (out / "ask.command.json").exists():
            info["first_read"] = "Python Client after CLI exit"
        log = (out / "intake.stdout").read_text()
        info["first_read_logged"] = clock(re.search(r"(?m)^(\S+) first " + t["id"], log)[1])
    assert read(out / ("other.stdout" if first else "inspect-trace.stdout")) == t
    listing = read(out / ("listing.stdout" if first else "inspect-current.stdout"))
    assert listing == {k: v for k, v in t["result_manifest"].items() if k != "candidates"}
    info["reopened_via"] = (
        "Python public read and CLI trace and results"
        if first
        else "CLI trace and results, Python inspection"
    )
    info["sources"] = {}
    for name, source in case["inputs"].items():
        saved = (out / "first" / name) if first else (out / "inspect/originals" / name)
        assert saved.read_bytes() == source.encode()
        info["sources"][name] = digest(saved.read_bytes())
    for w in ("1280", "390"):
        post = out / (("after" if first else "post") + w)
        assert read(post / "trace.json") == t and read(post / "usage.json") == summarize(
            t["events"]
        )
        for name, source in case["inputs"].items():
            assert (post / ("" if first else "originals") / name).read_bytes() == source.encode()
        if first:
            assert "Reconnecting…" in (out / w / "disconnected.txt").read_text()
            assert "Local controller" in (out / w / "reconnected.txt").read_text()
            views = [out / w / "submission.txt", out / w / "fresh.txt"]
            sessions = ["initial", "stream restored", "new context"]
            paths = [
                out / w / entry["folder"] / entry["filename"]
                for entry in read(out / w / "index.json")
            ]
        else:
            sessions = ["initial", "new context"]
            dirs = [out / ("board" + w) / ("session" + k) for k in ("1", "2")]
            views = [folder / "inspect.txt" for folder in dirs]
            paths = []
            for folder in dirs:
                [trace_file] = (folder / "downloads").glob("*.json")
                assert read(trace_file) == t
                paths.extend(sorted((folder / "downloads").iterdir()))
        shown = ["Current publication ·" in view.read_text() for view in views]
        assert shown == [bool(files)] * 2, (w, shown)
        traces = [p for p in paths if p.suffix == ".json"]
        assert len(traces) == (3 if first else 2) and all(read(p) == t for p in traces)
        pubs = [p for p in paths if p.suffix != ".json"]
        assert len(pubs) == len(files)
        downloads = {}
        for index, (name, body) in enumerate(files.items()):
            base = Path(name).name
            [p] = [path for path in pubs if path.name == base]
            after = post / f"file{index}" if first else post / "files" / base
            assert p.read_bytes() == body.encode() == after.read_bytes()
            downloads[base] = digest(p.read_bytes())
        info[w] = {
            "trace_downloads": {
                session: digest(path.read_bytes())
                for session, path in zip(sessions, traces, strict=True)
            },
            "publication_visible": shown,
            "identical_traces": len(traces),
            "downloads": downloads,
            "shutdown_read": True,
        }
    return info


def collect(code, case, votes):
    n = int(code[1])
    first = code[0] == "A"
    root = Path((BASE / ("maintainer" if first else "independent")).read_text())
    out = root / str(n) / "captures"
    p = out / "first"
    t = read(p / "trace.json")
    entry, elapsed = streams(out, first, n)
    files = {}
    drafts = {}
    for j, path in enumerate(published(t)):
        file = p / ("file" + str(j)) if first else p / "files" / Path(path).name
        files[path] = file.read_bytes().decode()
    if first:
        for j, path in (read(p / "candidates.json") if t["run_id"] else {}).items():
            drafts[path] = (p / ("candidate" + j)).read_bytes().decode()
    else:
        for file in (out / "candidate").rglob("*.txt"):
            drafts[file.relative_to(out / "candidate").as_posix()] = file.read_bytes().decode()
    recovery_info = recovery(out, first, t, case, files)
    row = {
        "trace": t,
        "usage": read(p / "usage.json"),
        "entry": entry,
        "seconds": elapsed,
        "files": files,
        "drafts": drafts,
        "recovery": recovery_info,
        "votes": votes,
        "label": NAMES[n - 1] + (" · Maintainer" if first else " · Independent"),
        "interface": ("Queued CLI" if n in (1, 6) else "Python · submit_prompt")
        + " · "
        + ROUTES[n - 1],
    }
    row["steps"] = derive(row, case, n - 1)
    return row


def grades():
    results = {}
    for g in (1, 2):
        spec = read(BASE / f"grade-key{g}.json")
        votes = read(Path(spec["dir"]) / "votes.json")
        for code, vote in zip(spec["order"], votes, strict=True):
            results.setdefault(code, []).append(vote)
    return results


def build():
    tasks = cases()
    votes = grades()
    rows = {
        k: collect(k, tasks[n], votes[k])
        for n in range(6)
        for k in ("A" + str(n + 1), "B" + str(n + 1))
    }
    return {
        "meta": read(BASE / "frozen.json"),
        "cases": [c | {"target": p} for c, p in zip(tasks, TARGETS, strict=True)],
        "rows": rows,
    }


def annotate(data):
    from benchmarks.field_return.report import score

    for key, row in data["rows"].items():
        i = int(key[1])
        row["passed"] = score(row, i - 1)
        row["notes"] = [""] * len(row["steps"])
        row["comment"] = ""
        if row["steps"]:
            row["notes"][0] = (
                "Myrmia marked the suggested instructions incompatible. Open the proposal and assignment to see which work survived."
            )
        if i == 1:
            row["notes"][1] = (
                "The writer looked for shared notes. The result was empty. This cost a call even though the user supplied the line."
            )
        if i in (2, 3):
            row["comment"] = (
                "The filename was already recognized. Myrmia rejected the wording before preparing a document estimate, selecting a worker or sending a prompt. All 16 calls were unused."
            )
        if i == 4:
            row["notes"][1] = (
                "Both sources reached the writer. The parenthetical describes the superseded time and room."
            )
        if i == 6:
            row["comment"] = (
                "This deliberately absent attachment stopped intake before the budget was assigned. Both browser restarts preserved the error."
            )
    a = data["rows"]["A5"]
    a["notes"][0] = (
        "The planner saw the first 3,000 bytes. Myrmia retained a child assignment to search for corrections. The root writer never ran."
    )
    a["notes"][2] = "This lookup returned much of the same text as the preceding one."
    for key, index in [("A5", 3), ("B5", 1)]:
        data["rows"][key]["notes"][index] = (
            "The search result starts at byte 88,641. It omits the other orchard’s booking at 88,540 and the words ‘Correction to’ immediately before the match. It includes the other orchard’s dispatch note."
        )
    a["notes"][4] = (
        "The child speculates that RB-482 is a typo. Its claimed offset for the dispatch note is also off. The line starts at 88,810."
    )
    a["notes"][6] = (
        "The answer was in the log. Looking up RB-482 from the beginning could have distinguished the two orchards. Myrmia instead stopped for the user."
    )
    b = data["rows"]["B5"]
    b["notes"][0] = (
        "Here the planner kept the task with a single owner. The initial sample still omitted the late correction."
    )
    b["notes"][3] = (
        "The checker already received the retrieved passage. Its own command repeated the find key, so no new evidence came back."
    )
    b["notes"][4] = (
        "The entire draft appears between quotes with literal line breaks. The checker needed a valid JSON string. Myrmia recorded NO VERDICT and kept the file as a candidate."
    )
    return data


if __name__ == "__main__":
    from benchmarks.field_return.report import PAGE, render, verify_study

    result = annotate(build())
    verify_study(result)
    PAGE.write_text(render(result))
