"""An offline concordance over the opening passages of Baum's first three Oz books.

Excerpts of the public domain texts from Project Gutenberg 55, 54 and 486.
The repo's examples/oz/README.md documents the source transcriptions.
"""

import json
import re
import tempfile
import time
from pathlib import Path

from . import documents
from .runs import create_run_tree
from .store import new_id
from .workers import register_scripted_responder

GOAL = "Find Dorothy in the three opening excerpts. Count each mention once and quote the first match per book."


def positions(text):
    return [len(text[: m.start()].encode()) for m in re.finditer(r"\bDorothy\b", text)]


def report(hits, quote):
    lines = []
    for name, offsets in sorted(hits.items()):
        lines.append(f"{name} · {len(offsets)} mentions")
        if offsets:
            start = min(offsets)
            excerpt = quote(name, start)[:105].decode(errors="ignore").strip()
            lines.append(f"Byte {start} · {excerpt}…")
    return "\n".join(lines) + "\n"


def read(request):
    folder = Path(request.workspace)
    if request.meta["document_start"] is not None:
        (path,) = folder.glob("passage-*.txt")
        hits = [request.meta["document_start"] + i for i in positions(path.read_text())]
        return json.dumps({request.meta["document_file"]: hits})
    merged = {}
    for child in folder.glob("child-*.txt"):
        for name, offsets in json.loads(child.read_text()).items():
            merged.setdefault(name, set()).update(offsets)
    if request.meta["section"]:
        return json.dumps({k: sorted(v) for k, v in sorted(merged.items())})
    # Reopen the saved sources through the same run-scoped lookup available to agents.
    pages = request.lookup("Dorothy", limit=12)

    def quote(name, start):
        for page in pages:
            left, right = page["bytes"]
            if page["file"] == name and left <= start and start + 105 <= right:
                return page["text"].encode()[start - left :]
        raise ValueError(f"First match missing from {name}")

    result = report(merged, quote)
    (folder / "references.txt").write_text(result)
    return result


def openings():
    return json.loads(Path(__file__).with_name("oz-openings.json").read_text(encoding="utf-8"))


def paced_read(request):
    time.sleep(1.1)
    return read(request)


register_scripted_responder("reading-live", paced_read)
register_scripted_responder("reading-demo", read)


def submit_reading(store, *, paced=False):
    """Check merged section offsets against an independent scan of the unsplit texts."""
    wid = "reading-live" if paced else "reading-demo"
    texts = openings()
    with tempfile.TemporaryDirectory() as tmp, store.atomic():
        existing = store.get_worker(wid)
        if existing and (existing["kind"], existing["model"]) != ("scripted", wid):
            raise ValueError("Reading demo worker ID is in use")
        store.upsert_worker(wid, "scripted", "Oz reader", model=wid, est_cost_per_call=0)
        paths = []
        for name, text in texts.items():
            path = Path(tmp, name)
            path.write_text(text, encoding="utf-8")
            paths.append(str(path))
        expected = report(
            {name: positions(text) for name, text in texts.items()},
            lambda name, start: texts[name].encode()[start:],
        )
        plan = dict(
            root=dict(
                id="references",
                worker=wid,
                title="Check Dorothy’s appearances",
                goal=GOAL,
                expected=dict(name="references.txt", content=expected),
            )
        )
        plan, _ = documents.attach(
            plan,
            paths,
            store.get_worker(wid),
            GOAL,
            None,
            tmp,
            "Reading Oz",
            32,
            documents.DocumentOptions(
                context=4096, section_bytes=1800, overlap_bytes=160, summary_bytes=600, fanout=2
            ),
        )
        return create_run_tree(
            store,
            GOAL,
            title="Reading Oz",
            plan=plan,
            run_id=new_id("reading"),
            max_calls=32,
            deadline_s=600,
        )
