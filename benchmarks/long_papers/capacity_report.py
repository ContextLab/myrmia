"""Offline review packets, scoring and a private walkthrough of the closed arms."""

import json
import os
import sys

from benchmarks import guided, short_grade, short_papers as short
from benchmarks.field_return import report
from myrmia import communication

from . import capacity_trial as experiment, followup, format_reader, grade, process, study
from .capacity_trial import require, trial

LABELS = {
    "A": "12 KB · local allowances",
    "W": "96 KB · shared pool",
    "D": "Direct Qwen",
    "S": "96 KB · local allowances",
    "P": "12 KB · shared pool",
}


def packet_for(manifest, source, results):
    cases = {}
    for _, text in results.values():
        if study.qasper.prediction(source, manifest["question"], text) is not None:
            cases[trial.digest(text.encode())] = text
    return dict(prompt=source.prompt, paper=source.text, replies=dict(sorted(cases.items())))


def verify_votes(packet, readings):
    require(len(readings) == (2 if packet["replies"] else 0), "Need independent assessments")
    for vote in readings:
        require(
            vote["packet"] == experiment.smoke.digest(packet)
            and set(vote["decisions"]) == set(packet["replies"]),
            "Wrong packet",
        )
        for item in vote["decisions"].values():
            require(
                item["decision"] in ("supported", "unsupported", "uncertain")
                and isinstance(item["why"], str)
                and item["why"].strip(),
                "Missing judgment",
            )
    return {k: [v["decisions"][k]["decision"] for v in readings] for k in packet["replies"]}


def scores(manifest, source, results, judgments):
    train = json.loads(short.verified(study.DATA / study.qasper.TRAIN))
    paper = grade.selected(train[manifest["paper"]], manifest["question"])
    native = short_grade.evaluator(study.DATA)
    out = {}
    for key, (summary, answer) in results.items():
        score = short.scores(native, source, manifest, paper, answer)
        votes = []
        if not score["full"]["missing"]:
            votes = judgments[trial.digest(answer.encode())]
        score.update(votes=votes, supported=votes == ["supported"] * 2)
        out[key] = score
    return out


def prepare(data, packet):
    """Extend the archived paper reader only for this comparison."""
    followup.prepare(data, packet)
    events = data["trace"]["events"]
    for step, link in zip(data["steps"], data["flow"], strict=True):
        # Passage assignment and literal matching can identify the very same
        # bytes. Keep repeated reads in different messages visible.
        passage = link.get("passage")
        if passage and passage.get("message"):
            span = (passage["start"], passage["end"], passage["message"])
            step["ranges"] = [r for r in step["ranges"] if (r[1], r[2], r[4]) != span]
        [send] = report.rows(events[slice(*step["span"])], "send")
        messages = send["payload"]["messages"]
        first = next(m["content"] for m in messages if m["role"] == "user")
        for block in (communication.HELP, communication.DOCUMENT, communication.LOOKUP):
            if block in first and block not in packet.text and block not in packet.prompt:
                step["guides"].append(block.strip())


def labels(script, *, series=False):
    # Older reports pin the original script. Match only the template, never
    # prompt text, and fail visibly if the template changes.
    edits = {
        '"The prompt contains command guidance. See Changes for any operations that ran."': '["MYRMIA", "LOOKUP"].filter(k => guides.some(g => g.includes(k))).join(" · ") + '
        '" guidance in prompt. See Changes for operations."',
        'link.node ? "Child summary" : "Merged summary"': 'd.steps[source]?.title === "Section reader" ? "Section summary" : "Child summary"',
        '"Calls at send"': '"Calls at dispatch"',
    }
    if series:
        edits['link.node ? "Child summary" : "Merged summary"'] = "child.label"
        edits['summaries === 1 ? " summary" : " summaries"'] = (
            'summaries === 1 ? " prior result" : " prior results"'
        )
    for old, new in edits.items():
        require(script.count(old) == 1, "Paper reader changed")
        script = script.replace(old, new)
    return script


def reading(folder, packet, results, grades, *, index=None):
    records = {}
    for arm in results:
        data = experiment.read(folder / arm / "capture.json")
        if arm != "D":
            prepare(data, packet)
            if index is not None:
                from .series_files import enrich

                enrich(data)
        records[f"{index or 0}-{arm}"] = dict(
            arm=arm,
            context=262144,
            source=dict(prompt=packet.prompt, inputs={"paper.txt": packet.text}),
            data=data,
            score=grades[arm],
        )
    html = guided.focus_on_open(format_reader.render(records))
    start, marker, rest = html.rpartition("const arms = ")
    require(marker and "function messages" in rest, "No labels")
    html = (
        start
        + marker
        + json.dumps(LABELS)
        + ";\n"
        + labels(rest.split("\n", 1)[1], series=index is not None)
    )
    require(report.record(html) == records, "Recording changed")
    return html


def summarize(folder, manifest, results, grades, text):
    data = {}
    stop = folder / "failure.json"
    failure = experiment.read(stop) if stop.exists() else {}
    for key in experiment.ORDER:
        if key not in results:
            if key in failure["attempted"]:
                state = "interrupted"
            elif key in failure["opened"]:
                state = "preflight stop"
            else:
                state = "unstarted"
            data[key] = dict(state=state)
            continue
        summary, _ = results[key]
        row = data[key] = dict(
            state="closed",
            **summary,
            score=grades[key],
            receipt=trial.digest((folder / (key + ".json")).read_bytes()),
        )
        if key == "D":
            continue
        capture = experiment.read(folder / key / "capture.json")
        metrics = process.measure(capture, text)
        # The old completeness flag requires a merge. A single section can go
        # straight to the writer. Retain comparable counts without that flag.
        row["process"] = {
            name: metrics[name]
            for name in (
                "roles",
                "nodes",
                "saved",
                "linked_sections",
                "linked_merges",
                "writer_inputs",
                "writer_excerpts",
                "writer",
                "reviews",
                "followups",
                "commands",
                "command_errors",
                "usage_by_role",
                "held",
            )
        }
    seal = folder / ("failure.json" if (folder / "failure.json").exists() else "complete.json")
    return dict(assignment=manifest, receipt=trial.digest(seal.read_bytes()), arms=data)


def main(action):
    manifest, source, results = experiment.replay()
    packet = packet_for(manifest, source, results)
    root = experiment.ROOT
    path = root / "blind.json"
    if action == "prepare":
        if not path.exists():
            trial.save(path, packet)
        require(experiment.read(path) == packet, "Changed grading packet")
        print(
            "Packet",
            experiment.smoke.digest(packet),
            len(packet["replies"]),
            "distinct parseable replies",
        )
        return
    require(
        action == "score" and experiment.read(path) == packet, "Prepare or verify the packet first"
    )
    readings = (
        [experiment.read(root / f"review-{i}.json") for i in (1, 2)] if packet["replies"] else []
    )
    decisions = verify_votes(packet, readings)
    grades = scores(manifest, source, results, decisions)
    summary = summarize(experiment.SERIES, manifest, results, grades, source.text)
    summary["reviews"] = [experiment.smoke.digest(r) for r in readings]
    html = reading(experiment.SERIES, source, results, grades)
    (root / "walkthrough.html").write_text(html)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    os.umask(0o077)
    if not __debug__ or sys.argv[1:] not in (["prepare"], ["score"]):
        raise SystemExit("Enable assertions and choose prepare or score")
    main(sys.argv[1])
