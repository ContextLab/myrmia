"""Run without grading. Only this program and the local model choose what to read."""

import argparse
from io import BytesIO
import json
import os
from pathlib import Path

from examples.content.source_review import EvidenceReview, SourceReview
from examples.content.record import MODEL, Recorder, add
from examples.content.trials import HERE, SMALL, requests
from examples.content.window import tokenizer, fresh
from examples.content.links import cases as linked
from myrmia import ContentReader, ContentTree, LocalChat
from myrmia.content_navigator import ContentNavigator
from myrmia.content_review import ContentReview
from myrmia.content_work import ALONE, INLINE, ContentWorker, Job
from myrmia.content_window import ContentWindow


def unseen():
    return [
        case
        for group in ("prose", "books")
        for case in json.loads((HERE / "cases" / f"{group}.json").read_text())
    ]


def small():
    case = json.loads((HERE / "cases/small.json").read_text())
    return dict(case, window=4096)


def middle():
    return json.loads((HERE / "cases/middle.json").read_text())


def combined(name="combined"):
    case = json.loads((HERE / "cases" / (name + ".json")).read_text())
    return dict(case, window=4096, stream=True)


def history():
    return json.loads((HERE / "cases/history.json").read_text())


class FullTranscript(ContentWindow):
    """Use one measured whole input. Never substitute a selection for the control."""

    def _prepare(self, request, prompt, previous):
        return Job(request), previous

    def contribute(self, job, snapshot=None):
        data = self._inline(snapshot, self.reader.window * 8)
        if data is None:
            raise ValueError("Full transcript exceeds the control allowance")
        return self._answer(snapshot, job.prompt(INLINE if snapshot else ALONE) + data)


def manual():
    (case,) = json.loads((HERE / "cases/manual.json").read_text())
    pasted = (
        "\n\n".join(name + "\n" + text for _, name, text in case["sources"])
        + "\n\n"
        + case["request"]
    )
    return [
        case,
        dict(id="manualpaste", title="Documentation in one message", sources=[], request=pasted),
    ]


def continuation(case):
    if case["id"] in ("manual", "manualpaste"):
        return json.loads((HERE / "cases/manual-follow.json").read_text())["request"]
    if case["id"] == followup()["id"]:
        return followup()["request"]
    return None


def later():
    return json.loads((HERE / "cases" / "later.json").read_text())


def holdout():
    return [
        c
        for name in ("nonfiction", "message")
        for c in json.loads((HERE / "cases" / (name + ".json")).read_text())
    ]


def regression():
    return [c for c in requests() if c["id"] in ("readingguide", "workshop")] + fresh() + linked()


def development():
    return [c for c in requests() if c["id"] in ("questions", "fresh")] + unseen()


def cases():
    return development() + regression() + holdout()


def followup():
    return json.loads((HERE / "cases" / "follow.json").read_text())


def run(folder, case, count, mode):
    name = mode + "-" + case["id"]
    rec = Recorder(folder, name)
    db = folder / (name + ".db")
    if db.exists() or rec.path.exists():
        raise FileExistsError(name)
    with ContentTree(db, page_bytes=3000) as t:
        for kind, label, text in case["sources"]:
            add(t, rec, kind, label, text)
        before = t.root
    turns = [case["request"], *case.get("more", [])]
    if after := continuation(case):
        turns.append(after)
    for n, request in enumerate(turns):
        with ContentTree(db) as t:
            if t.root != before:
                raise ValueError("Snapshot changed on restart")
            if n:
                rec(dict(action="resume", root=t.root))
            window = case.get("window", SMALL)
            if mode == "single" and case.get("more"):
                window = 131072
            elif mode == "single" and case.get("window"):
                window = SMALL
            elif mode == "single":
                size = (
                    len(request.encode())
                    + sum(s.size + len(s.name.encode()) + 64 for s in t.sources(t.root))
                    if t.root
                    else len(request.encode())
                )
                window = next(v for v in (SMALL, 131072, 430080) if v >= size + 4096)
            reader = ContentReader(
                t, LocalChat(MODEL, timeout=1800), profile=MODEL, window=window, record=rec
            )
            try:
                worker = {
                    "relate": ContentNavigator(reader, count),
                    "retained": ContentNavigator(reader, count),
                    "parts": ContentReview(reader, count),
                    "verify": SourceReview(reader, count),
                    "single": FullTranscript(reader, count)
                    if case.get("more") or case.get("window")
                    else ContentWorker(reader),
                    "backed": EvidenceReview(reader, count),
                    "window": ContentWindow(reader, count),
                }[mode]
                if mode == "single" and case.get("window"):
                    # Match the navigator’s output allowance even on the full-context control.
                    worker.limit = case["window"] // 8 if case["window"] < 6144 else 1200
                    worker.room = window - 256 - 2 * worker.limit
                if case.get("stream") and not n and mode == "relate":
                    worker.turn_stream(BytesIO(request.encode()))
                else:
                    worker.turn(request)
            except Exception as exc:
                rec(dict(action="failure", root=t.root, text=f"{type(exc).__name__}: {exc}"))
                return False
            before = t.root
    return True


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--controls", choices=["all", "new", "none"], default="all")
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--small", action="store_true", help="Compare 4K and 16K on a long message")
    kind.add_argument("--middle", action="store_true", help="A correction inside a long paste")
    kind.add_argument(
        "--combined", action="store_true", help="Two files, a streamed request and a follow-up"
    )

    kind.add_argument("--history", action="store_true", help="Three turns with a growing history")
    kind.add_argument(
        "--manual", action="store_true", help="Compare the same text as files and as one message"
    )
    kind.add_argument(
        "--parts", action="store_true", help="Test independent checks on numbered requests"
    )
    args = parser.parse_args()
    count = tokenizer(MODEL)
    args.folder.mkdir(parents=True, exist_ok=False)
    controls = {"all": cases(), "new": holdout(), "none": []}[args.controls]
    if args.small or args.middle or args.combined:
        samples = (
            [combined(), combined("combined2")]
            if args.combined
            else [middle() if args.middle else small()]
        )
        results = [
            run(args.folder, case, count, mode) for case in samples for mode in ("single", "relate")
        ]
        if not all(results):
            raise SystemExit("Recorded incomplete attempts")
        return
    if args.history:
        if args.controls == "none":
            if not run(args.folder, history(), count, "retained"):
                raise SystemExit("Recorded incomplete attempt")
            return
        results = [
            run(args.folder, history(), count, mode) for mode in ("single", "relate", "backed")
        ]
        if not all(results):
            raise SystemExit("Recorded incomplete attempts")
        return
    if args.manual:
        results = [
            run(args.folder, c, count, m) for m in ("single", "relate", "verify") for c in manual()
        ]
        if not all(results):
            raise SystemExit("Recorded incomplete attempts")
        return
    targets = cases()
    if args.parts:
        targets = [c for c in development() if c["id"] in ("questions", "fresh")] + later()
        controls = {"all": targets, "new": later(), "none": []}[args.controls]
    results = [run(args.folder, c, count, mode) for mode in ("single", "window") for c in controls]
    results.extend(run(args.folder, c, count, "parts" if args.parts else "relate") for c in targets)
    if not all(results):
        raise SystemExit("Recorded incomplete attempts")


if __name__ == "__main__":
    main()
