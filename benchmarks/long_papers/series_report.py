"""Blind grading packets, private walkthroughs and public aggregate results."""

import json
import os
import sys

from . import capacity_report as report, paper_series as series
from .capacity_trial import ORDER, read, require, smoke, trial
from .series_audit import diagnostics
from .series_metrics import analysis


def packets(replayed, directory, *, prepare):
    """Validate all votes before calling any native evaluator."""
    verified = []
    for i, (manifest, source, results) in enumerate(replayed):
        blind = report.packet_for(manifest, source, results)
        folder = directory / str(i)
        path = folder / "blind.json"
        if prepare:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not path.exists():
                trial.save(path, blind)
        require(read(path) == blind, "Changed blind packet")
        digest = smoke.digest(blind)
        if prepare:
            print(i, digest, len(blind["replies"]))
            continue
        votes = [read(folder / f"review-{j}.json") for j in (1, 2)] if blind["replies"] else []
        decisions = report.verify_votes(blind, votes)
        verified.append((decisions, dict(packet=digest, reviews=[smoke.digest(v) for v in votes])))
    return verified


def assemble(items, replayed, verified, root, directory):
    require(len(verified) == len(replayed) <= len(items), "Incomplete voting")
    papers = []
    for i, (row, _) in enumerate(items):
        if i >= len(replayed):
            papers.append(
                dict(assignment=row, arms={k: dict(state="unstarted") for k in row["order"]})
            )
            continue
        folder = root / str(i)
        manifest, source, results = replayed[i]
        decisions, proof = verified[i]
        grades = report.scores(manifest, source, results, decisions) if results else {}
        paper = report.summarize(folder, manifest, results, grades, source.text)
        paper.update(proof)
        for k in results:
            data = read(folder / k / "capture.json")
            paper["arms"][k].update(diagnostics(data, k))
        if results:
            html = report.reading(folder, source, results, grades, index=i)
            (directory / str(i) / "walkthrough.html").write_text(html)
        papers.append(paper)
    require(all(set(p["arms"]) == set(ORDER) for p in papers), "Wrong routes")
    return dict(papers=papers, **analysis(papers))


def main(action):
    directory = series.ROOT / "review"
    root = series.SERIES
    replayed = series.replay()
    verified = packets(replayed, directory, prepare=action == "prepare")
    if action == "prepare":
        return
    summary = assemble(series.assignments(), replayed, verified, root, directory)
    stopped = (root / "stop.json").exists()
    terminal = root / ("stop.json" if stopped else "complete.json")
    summary.update(
        commit=read(root / "freeze.json")["commit"],
        terminal=trial.digest(terminal.read_bytes()),
        assessment=trial.digest((series.PUBLIC / "assessment.md").read_bytes()),
        stopped=stopped,
    )
    if stopped:
        stop = read(terminal)
        summary["stop"] = {k: stop[k] for k in ("index", "phase", "error")}
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    os.umask(0o077)
    require(
        __debug__ and sys.argv[1:] in (["prepare"], ["score"]),
        "Enable assertions and choose prepare or score",
    )
    main(sys.argv[1])
