"""Compare a single ranked search with model-led follow-ups on the same sources."""

from benchmarks import study_gate
import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from examples.books import novels
from myrmia import PassageIndex, WorkerRequest, WorkerResult
from myrmia.workers import OpenAICompatWorker

OZ = (
    "Who was the Munchkin girl the Tin Woodman thought was waiting for him? "
    "Whom did she ultimately marry? Identify the chapters with the original account and her own words."
)
CODE = (
    "Users can start runs via the board or Python. Audit how max_calls is validated "
    "before a run is saved. Find a concrete input handled inconsistently, cite both paths, "
    "propose a fix and a regression test."
)


ARCHIVE = (
    "I want reproducible ZIP timestamps in shutil.make_archive. "
    "Where do the timestamps come from today? Trace the calls across modules. "
    "Suggest an opt-in change for both files and directory entries and a regression test."
)


def check_zip_times():
    """Reproduce the observed ZIP behavior on a directory and a file."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        directory = root / "example"
        directory.mkdir()
        data = directory / "note.txt"
        data.write_text("same contents")
        for year in [2000, 2020]:
            stamp = time.mktime((year, 5, 7, 12, 30, 0, 0, 0, -1))
            for path in [directory, data]:
                os.utime(path, (stamp, stamp))
            output = shutil.make_archive(str(root / str(year)), "zip", root, "example")
            with ZipFile(output) as archive:
                for name in ["example/", "example/note.txt"]:
                    if archive.getinfo(name).date_time != (year, 5, 7, 12, 30, 0):
                        raise AssertionError(f"Unexpected ZIP time for {name}")


def standard_library(root):
    """Use an explicit CPython Lib directory. Skip tests, GUI tools and generated configuration."""
    study_gate.legacy_entry("discovery.standard_library")
    skip = {"site-packages", "test", "tests", "idlelib", "ensurepip", "tkinter", "turtledemo"}
    return {
        p.relative_to(root).as_posix(): p.read_bytes().decode()
        for p in sorted(root.rglob("*.py"))
        if not p.is_symlink()
        and not (set(p.relative_to(root).parts) & skip)
        and not p.name.startswith("_sysconfigdata")
    }


def trial(files, question, worker, rounds, *, index=None):
    study_gate.legacy_entry("discovery.trial")
    index = index or PassageIndex(files)
    calls = []

    def complete(prompt):
        result = worker.run(
            WorkerRequest(prompt=prompt, temperature=0, max_output_tokens=650, timeout_s=240)
        )
        if not result.ok:
            raise RuntimeError(result.error)
        calls.append(
            dict(
                usage=result.usage,
                reply=result.content,
                sources=re.findall(r"^\[(P\d+)\] ", prompt, re.M),
                sha256=hashlib.sha256(prompt.encode()).hexdigest(),
            )
        )
        return result.content

    result = index.investigate(question, complete, rounds=rounds, prompt_bytes=16000)
    return dict(
        question=question,
        model=worker.model,
        rounds=rounds,
        prompt_bytes=16000,
        corpus=hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
        bytes=sum(len(t.encode()) for t in files.values()),
        counts=Counter(p.file for p in index.passages),
        calls=calls,
        searches=result.searches,
        unknown_ids=result.unknown_ids,
        locations={
            p.id: [p.file, p.heading, p.start, p.end, p.line, p.last_line]
            for p in index.passages
            if any(p.id in c["sources"] for c in calls)
        },
    )


def replay(files, question, records):
    """Rebuild rankings, prompts and citations using recorded responses, without a server."""
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    pair = [r for r in records if r["corpus"] == digest and r["question"] == question]
    if [r["rounds"] for r in pair] != [0, 2]:
        raise ValueError("No matching pair. Check the exact source files and version.")
    index = PassageIndex(files)
    for row in pair:
        calls = iter(row["calls"])

        class Recorded:
            model = row["model"]

            def run(self, request):
                call = next(calls)
                if hashlib.sha256(request.prompt.encode()).hexdigest() != call["sha256"]:
                    raise ValueError("Prompt differs from the recorded run")
                return WorkerResult(True, content=call["reply"], usage=call["usage"])

        current = trial(files, question, Recorded(), row["rounds"], index=index)
        if json.loads(json.dumps(current)) != row:
            raise ValueError("Replay differs from the recorded run")


def renamed(files):
    """Counterfactual control only. The search sees neither the mapping nor the originals."""
    return {
        name: text.replace("Nimmie", "Tavira").replace("Amee", "Lune").replace("Chopfyt", "Veldrin")
        for name, text in files.items()
    }


def main():
    study_gate.legacy_entry("discovery.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rename", action="store_true", help="Run the Oz name substitution control.")
    mode.add_argument(
        "--code", type=Path, help="Read Python files in this local directory instead of Oz."
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--replay", type=Path, help="Check recorded calls offline instead of invoking a model."
    )
    mode.add_argument(
        "--stdlib", type=Path, help="Index a CPython Lib folder and trace ZIP timestamps."
    )
    args = parser.parse_args()
    if not args.replay and not (args.output and args.model):
        parser.error("Supply --model and --output, or --replay.")
    if args.stdlib:
        check_zip_times()
        files = standard_library(args.stdlib)
        question = ARCHIVE
    elif args.code:
        files = {
            p.relative_to(args.code).as_posix(): p.read_bytes().decode()
            for p in sorted(args.code.rglob("*.py"))
            if not p.is_symlink()
        }
        question = CODE
    else:
        files = renamed(novels(True)) if args.rename else novels(True)
        question = OZ
    if args.replay:
        replay(files, question, [json.loads(line) for line in args.replay.read_text().splitlines()])
        print("Both runs match the recorded prompts, sources and answers.")
        return
    worker = OpenAICompatWorker("local", model=args.model)
    index = PassageIndex(files)
    with args.output.open("x", encoding="utf-8") as out:
        for rounds in (0, 2):
            record = trial(files, question, worker, rounds, index=index)
            print(json.dumps(record, ensure_ascii=False), file=out, flush=True)
            for call in record["calls"]:
                print(call["sources"], call["usage"], call["reply"], flush=True)


if __name__ == "__main__":
    study_gate.legacy_entry("discovery.main")
    main()
