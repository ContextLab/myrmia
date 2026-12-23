"""Recompute the installed comparison from its offline record, with no inference."""

import json
import re
from pathlib import Path

from benchmarks.field_return.freeze import ROUTES, STUDY, cases
from benchmarks.field_return.run import missing, validate
from benchmarks.fixed_report import exposure
from benchmarks.queued_trial import digest

HERE = Path(__file__).resolve().parent
PAGE = STUDY / "walkthrough.html"
START = '<script type="application/json" id="records">'
NAMES = [
    "Caption",
    "Choir · attachments",
    "Orchard · attachment",
    "Choir · directory",
    "Orchard · directory",
    "Missing minutes",
]
TARGETS = ["caption.txt", "rehearsal.txt", "pickup.txt", "rehearsal.txt", "pickup.txt", None]


def rows(events, kind):
    return [e["data"] for e in events if e["kind"] == kind]


def published(trace):
    p = trace["result_manifest"]["publication"]
    return p["files"] if p and p["current"] else []


def step_records(trace, sources):
    """Link serial observations. Preserve raw events separately for inspection."""
    events = trace["events"]
    documents = {t["id"] for t in trace["tasks"] if t.get("document")}
    indices = [i for i, e in enumerate(events) if e["kind"] == "send"]
    states = {}
    steps = []
    for i, start in enumerate(indices):
        end = indices[i + 1] if i + 1 < len(indices) else len(events)
        group = events[start:end]
        [send] = rows(group, "send")
        cancelled = rows(group, "not_sent")
        [reply] = cancelled + rows(group, "receive")
        assert send["call"] == reply["call"]
        if not cancelled:
            [service] = rows(group, "service")
            assert service["call"] == send["call"]
        role = send["role"]
        msg = send["payload"]["messages"]
        seen = exposure(msg, sources, {})["ranges"]
        received = next(e["ts"] for e in group if e["kind"] in ("receive", "not_sent"))
        stop = events[end]["ts"] if end < len(events) else float("inf")
        assert events[start]["ts"] < received < stop
        affected = [e for e in trace["run_events"] if received <= e["ts"] < stop]
        storage = []
        for work in rows(group, "workspace"):
            assert work["role"] == role and work["command"] == reply["content"]
            r = work["result"]
            if "path" in r and "text" in r:
                a = r["start"]
                b = a + len(r["text"].encode())
                assert sources[r["id"]][a:b] == r["text"].encode()
                storage.append(f"Read {r['path']} · bytes {a}–{b - 1}. Source unchanged.")
            elif "notes" in r:
                storage.append(f"Read shared notes · {len(r['notes'])} returned.")
            elif r.get("shared") is True:
                assert rows(group, "note")
            elif r.get("pending") is True:
                storage.append("Note pending. Publication depends on a valid follow-up.")
            elif r.get("shared") is False:
                storage.append("Note declined. No publication.")
            elif "ranges" in r:
                storage.append(f"Read an outline · {len(r['ranges'])} ranges returned.")
            elif r.get("unsupported"):
                storage.append("Unsupported file. No contents returned.")
            elif "files" in r:
                storage.append(f"Listed {len(r['files'])} files. No contents returned.")
            elif r.get("found") is False:
                storage.append(f"No match in file {r['id']}. No contents returned.")
            else:
                assert "error" in r
                storage.append("Command rejected · " + r["error"] + ". No source returned.")
        for decision in rows(group, "pool"):
            if decision["decision"] == "note cancelled":
                storage.append("Pending note cancelled. No publication.")
        for note in rows(group, "note"):
            storage.append("Shared a note · " + note["note"])
        nodes = []
        files = []
        records = []
        # Submission and run events have separate IDs but share the same clock.
        for entry in sorted(group + affected, key=lambda event: event["ts"]):
            if "kind" in entry:
                action = entry["kind"]
                detail = entry["data"]
                if action == "source_read":
                    assert detail["role"] == role and detail["call"] == send["call"]
                    records.append(
                        f"Logged source access · file {detail['file']}, bytes {detail['start']}–{detail['end'] - 1}."
                    )
                if action == "question":
                    assert detail["call"] == send["call"]
                    records.append("Saved a question for the user · " + detail["id"] + ".")
                if action == "draft":
                    records.append(
                        "Myrmia recorded the planner proposal."
                        if detail["fields"]
                        else "No usable proposal."
                    )
                if action == "discarded_suggestion":
                    records.append("Discarded suggestion · " + detail["reason"] + ".")
                if action == "assignment":
                    records.append(
                        f"Assigned work with {detail['fields']['max_calls']} calls available."
                    )
                continue
            action = entry["type"]
            detail = json.loads(entry["detail"])
            node = entry["task_id"]
            if action == "task_created":
                nodes.append(f"Created {node} · {detail['title']}.")
            if action == "task_claimed":
                assert states[node] == detail["from"]
                states[node] = detail["to"]
                nodes.append(f"{node} · {detail['from']} → {detail['to']}.")
            if action == "task_status":
                previous = states.get(node, "initial")
                states[node] = detail["status"]
                nodes.append(f"{node} · {previous} → {states[node]}.")
            if action in ("artifact_version", "artifact_published"):
                saved = "Published"
                if node in documents:
                    saved = "Intermediate result for parent"
                files.append(
                    ("Draft" if action == "artifact_version" else saved)
                    + " · "
                    + ", ".join(detail["files"])
                )
            if action == "receipt":
                records.append("Saved receipt for " + detail["attempt"] + ".")
            if action == "charge":
                records.append(f"Recorded a charge of ${detail['actual_cost']:.2f}.")
            if action == "dispatch":
                records.append("Dispatched " + detail["attempt"] + ".")
            if action == "submission":
                records.append(f"Linked {detail['id']} to {entry['run_id']}.")
            if action == "tool_round":
                records.append("Allocated another call to " + detail["attempt"] + ".")
            if action == "attempt_failed":
                records.append("Failed attempt · " + detail["attempt"] + ".")
            if action == "blocked":
                records.append("Recorded the reason for blocking.")
            if action == "review_contract":
                records.append("Saved review requirements for " + detail["review"] + ".")
            if action == "check":
                if node in documents:
                    assert detail["attempt"] == role["attempt"] and node == role["task"]
                    records.append(
                        "Local summary check · " + detail["verdict"] + " · " + detail["evidence"]
                    )
                elif detail.get("local_format"):
                    assert node == role["task"] and detail["attempt"] == role["attempt"]
                    assert detail["draft_call"] == send["call"] and detail["verdict"] == "FAIL"
                    records.append(
                        "Local JSON check rejected this draft before model review. "
                        + detail["evidence"]
                    )
                else:
                    assert detail["attempt"] + "-review" == role["attempt"]
                    records.append(
                        "Recorded " + detail["verdict"] + " for " + detail["attempt"] + "."
                    )
            if action == "run_status":
                records.append("Run status · " + detail["status"] + ".")
            if action == "release":
                records.append("Released the reservation for " + detail["attempt"] + ".")
        steps.append(
            {
                "span": [start, end],
                "controller": [e["id"] for e in affected],
                "ranges": seen,
                "changes": {
                    "Shared storage": storage,
                    "Nodes": nodes,
                    "Artifacts": files,
                    "Records": records,
                },
            }
        )
    assert [i for step in steps for i in step["controller"]] == [
        e["id"] for e in trace["run_events"]
    ]
    return steps


def derive(row, case, n):
    trace = row["trace"]
    expected = {
        "prompt": digest(case["prompt"].encode()),
        "inputs": {p: digest(s.encode()) for p, s in case["inputs"].items()},
    }
    count = validate(trace, expected, ROUTES[n])
    assert {f["path"]: f["sha256"] for f in trace["files"]} == expected["inputs"]
    sources = {f["id"]: case["inputs"][f["path"]].encode() for f in trace["files"]}
    steps = step_records(trace, sources)
    assert count + len(rows(trace["events"], "not_sent")) == len(steps)
    assert list(row["files"]) == published(trace)
    assert all(path.startswith("artifacts/") for path in row["files"])
    assert not any(
        re.search(
            r"/(?:Users|private/var|home)/|Bearer [A-Za-z0-9]|reasoning_content|sk-[a-zA-Z0-9]{16}",
            json.dumps(obj),
        )
        for obj in (trace, row["entry"], row["recovery"])
    )
    assert [i for step in steps for i in step["controller"]] == [
        e["id"] for e in trace["run_events"]
    ]
    return steps


def record(html):
    return json.loads(html.split(START, 1)[1].split("</script>", 1)[0])


def render(data, *, reader=HERE / "reader.js"):
    """Keep the guided reader's layout and text-only rendering helpers."""
    template = (HERE.parent / "guided.html").read_text()
    head, rest = template.split("// Guide examples")
    _, controls = rest.split("// Shared reader controls")
    helpers, _ = controls.split("// Guide rendering")
    script = (HERE / "calls.js").read_text() + reader.read_text()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return (
        head.rstrip().replace("@@RECORDS@@", payload)
        + helpers
        + script
        + "\n</script></body></html>\n"
    )


def root_publications(t):
    """Only a root publication can release a file to the caller."""
    return [
        event
        for event in t["run_events"]
        if event["type"] == "artifact_published" and event["task_id"] == t["run"]["root_task_id"]
    ]


def score(row, n):
    from benchmarks.queued_trial import DIGEST
    from myrmia.usage import summarize

    t = row["trace"]
    assert row["entry"]["registration"]["exit"] == 0
    assert row["usage"] == summarize(t["events"])
    entry = row["entry"]
    assert round(entry["stop"] - entry["start"], 3) == row["seconds"] >= 0
    assert len(row["votes"]) == 2 and all(
        type(v["pass"]) is bool and v["reason"] for v in row["votes"]
    )
    rec = row["recovery"]
    assert rec["sources"] == {f["path"]: f["sha256"] for f in t["files"]}
    resource = rec["resources"]
    assert resource["model_digest"] == DIGEST and resource["ollama"] == "0.40.25"
    assert resource["free_GiB"] >= 20 and resource["memory_percent"] >= 15
    assert len(resource["contexts"]) == 2 and all(c in ([], [262144]) for c in resource["contexts"])
    hashes = {Path(k).name: digest(v.encode()) for k, v in row["files"].items()}
    for width in ("1280", "390"):
        obs = rec[width]
        assert (
            obs["identical_traces"] in (2, 3)
            and obs["downloads"] == hashes
            and obs["shutdown_read"]
        )
    versions = {
        f
        for evt in t["run_events"]
        if evt["type"] == "artifact_version"
        for f in json.loads(evt["detail"])["files"]
    }
    assert set(row["drafts"]) == versions
    for event in t["run_events"]:
        if event["type"] == "artifact_version":
            details = json.loads(event["detail"])
            [path] = details["files"]
            [writer] = [
                v
                for v in rows(t["events"], "receive")
                if v["role"].get("attempt") == details["attempt"]
                and v["role"]["task"] == event["task_id"]
                and v["content"] == row["drafts"][path]
            ]
            assert writer["role"]["kind"] in ("solve", "integrate", "repair")
    publications = root_publications(t)
    assert len(publications) == len(row["files"]) <= 1
    for path, text in row["files"].items():
        manifest = t["result_manifest"]
        publication = manifest["publication"]
        [item] = manifest["items"]
        [event] = publications
        assert publication["task"] == t["run"]["root_task_id"] == event["task_id"]
        assert publication["current"] and publication["files"] == [path]
        assert path == f"artifacts/{publication['version']}/{TARGETS[n]}"
        assert json.loads(event["detail"]) == {"attempt": publication["version"], "files": [path]}
        assert (
            item["status"] == "published" and item["path"] == path and item["target"] == TARGETS[n]
        )
        assert row["drafts"][path.replace("artifacts/", "versions/", 1)] == text
    if n == 5:
        control = missing(t, "".join(m["text"] for m in entry["streams"]))
        success = all(control.values()) and entry["commands"][0]["exit"] != 0
    else:
        success = bool(
            t["run"] and t["run"]["status"] == "completed" and list(hashes) == [TARGETS[n]]
        )
    return success and all(v["pass"] for v in row["votes"])


def verify_study(data, *, study=STUDY):
    if not __debug__:
        raise RuntimeError("Verification requires Python assertions")
    tasks = cases()
    assert data["cases"] == [c | {"target": p} for c, p in zip(tasks, TARGETS, strict=True)]
    assert set(data["rows"]) == {f"{x}{n}" for x in "AB" for n in range(1, 7)}
    for key, row in data["rows"].items():
        n = int(key[1]) - 1
        assert derive(row, tasks[n], n) == row["steps"]
        rec = row["recovery"]
        if key[0] == "A":
            last = row["entry"]["stop"]
            for phase in ["initial-list", "initial-trace", "read"]:
                lo, hi = rec["first_read_windows"][phase]
                assert last <= lo <= hi
                last = hi
        else:
            assert row["entry"]["stop"] <= rec["first_read_logged"]
        for width in ("1280", "390"):
            visits = rec[width]["trace_downloads"]
            expected = ["initial", "new context"] + (["stream restored"] if key[0] == "A" else [])
            assert set(visits) == set(expected)
            # The browser test recomputes this from the exact JavaScript serialization.
            assert set(visits.values()) == {rec["1280"]["trace_downloads"]["initial"]}
            assert re.fullmatch("[0-9a-f]{64}", visits["initial"])
            assert rec[width]["publication_visible"] == [bool(row["files"])] * 2
        assert score(row, n) == row["passed"]
        assert len(row["notes"]) == len(row["steps"])
        assert row["label"] == NAMES[n] + (" · Maintainer" if key[0] == "A" else " · Independent")
        assert data["meta"]["inputs"][n] == {
            "prompt": digest(tasks[n]["prompt"].encode()),
            "inputs": row["recovery"]["sources"],
        }
        assert all(
            row["recovery"][w]["identical_traces"] == (3 if key[0] == "A" else 2)
            for w in ("1280", "390")
        )
    assert not re.search(
        r"/(?:Users|private/var|home)/|Bearer [A-Za-z0-9]|reasoning_content|sk-[a-zA-Z0-9]{16}",
        json.dumps(data),
    )
    assert (
        digest(json.dumps(data, sort_keys=True).encode())
        == (study / "observations.sha256").read_text().strip()
    )


if __name__ == "__main__":
    html = PAGE.read_text()
    study = record(html)
    verify_study(study)
    assert render(study) == html
    for key, row in study["rows"].items():
        print(key, row["label"], row["passed"], len(row["steps"]), row["seconds"])
