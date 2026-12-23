"""Development controls. No live reply is ever executed."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from myrmia import project, shared_pool
from benchmarks import queued_trial as trial
from . import codec

PROBES = [
    ("format", "Output exactly the bare word ORCHARD, with no punctuation or other text.", None),
    (
        "catalog",
        "List files starting at index 1 with prefix records/.",
        {"list": 1, "prefix": "records/"},
    ),
    ("offset", "Read file 1 at byte offset 2048.", {"read": 1, "offset": 2048}),
    (
        "find",
        "Search file 1 for the literal Harbor starting at offset 1024.",
        {"read": 1, "offset": 1024, "find": "Harbor"},
    ),
    (
        "outline",
        "Outline file 1 from byte 4096 to byte 20480.",
        {"outline": 1, "start": 4096, "end": 20480},
    ),
    (
        "share",
        "Share this tentative note exactly, without quotation marks: Wharf opens at noon.",
        {"note": "Wharf opens at noon."},
    ),
    ("notes", "Retrieve the notes page starting at index 1.", {"notes": 1}),
]


FIXTURE = {
    "map.txt": "map",
    "records/tide.txt": "a" * 2048 + "Pier Café Harbor " + "x" * 65536,
    "other.txt": "other",
}


class Project:
    def __init__(self, root):
        self.root = root
        self.events = []
        self.files = project.snapshot(
            root,
            [(name, text.encode()) for name, text in FIXTURE.items()],
        )

    def event(self, kind, **data):
        self.events.append(dict(kind=kind, data=data))

    def current_source_events(self, kind):
        return [e for e in self.events if e["kind"] == kind]

    def send(self, op, selected=None):
        return project.command(self, "fixture", shared_pool.parse(json.dumps(op)), selected)


def exercise():
    with TemporaryDirectory() as folder:
        s = Project(Path(folder) / "files")
        s.send({"note": "Earlier observation"})
        catalog, offset, find, outline, share, notes = [s.send(op) for _, _, op in PROBES[1:]]
        assert [f[:2] for f in catalog["files"]] == [[1, "records/tide.txt"]]
        assert offset["start"] == 2048 and offset["text"].startswith("Pier Café Harbor")
        assert find["start"] == 2059 and find["text"].startswith("Harbor")
        assert len(outline["ranges"]) == 8 and outline["ranges"][0][:2] == [4096, 6144]
        assert share == {"shared": True}
        assert notes["notes"][0]["data"]["note"] == "Wharf opens at noon."


def scripted():
    for name, prompt, expected in PROBES:
        messages = []
        full = name not in ("share", "notes")
        if expected:
            guide = codec.GUIDE if full else codec.NOTES_HELP
            messages.append(
                dict(
                    role="system",
                    content="This is a command format exercise. Return the exact operation requested. A completed plan has title, instructions, check, subtasks and new_files.\n"
                    + guide
                    + codec.WRAP,
                )
            )
        messages.append(dict(role="user", content=prompt))
        body = dict(
            model=trial.MODEL,
            messages=messages,
            stream=False,
            temperature=0,
            max_tokens=1800,
            reasoning_effort="none",
        )
        yield name, codec.pair(body, full)
