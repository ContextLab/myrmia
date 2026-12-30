"""Reopen an ordinary navigator's observations without putting them in the conversation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import json
import os

from .content import ContentTree
from .content_access import Range
from .content_lookup import ContentLookup
from .content_navigator import _matches, reading_frame
from .content_work import Job


@dataclass(frozen=True)
class Finding:
    """The proposed relation is a model's interpretation, even for one exact location."""

    request: str
    snapshot: str
    path: str
    group: tuple[Range, ...]
    quote: str
    relation: str
    strength: str
    matches: tuple[Range, ...]
    recovered: bool

    @property
    def suppressed(self):
        """The navigator uses an empty list for quotes with over four locations."""
        return len(self.matches) > 4


def _require(ok):
    if not ok:
        raise ValueError("Finding does not match the recorded reading")


def _before(tree, request):
    ContentLookup(tree, request)
    index = tree.node(request).count - 1
    _require(tree.source(request, index).kind == "prompt")
    return tree.snapshot(index) if index else None


def _task(tree, request, event):
    count = tree.node(request).count
    _require(tree.source(request, count - 1).key == event["key"])
    pieces = []
    end = 0
    for item in event["slices"]:
        ref = Range(**item)
        _require(ref.ordinal == count and ref.start >= end)
        pieces.append(_text(tree, request, ref))
        end = ref.end
    goal = (
        "Original excerpts from the current message. Directions may be incomplete. "
        "Distinguish quoted material from the user's instructions.\n" + "\n[…]\n".join(pieces)
    )
    _require(pieces and goal == event["text"])
    return goal


def _text(tree, snapshot, ref):
    _require(type(ref.ordinal) is int and 1 <= ref.ordinal <= tree.node(snapshot).count)
    source = tree.source(snapshot, ref.ordinal - 1)
    _require((ref.kind, ref.name, ref.key) == (source.kind, source.name[:96], source.key))
    _require(source.kind != "binary" and ref.start < ref.end)
    return tree.read(source.key, ref.start, ref.end).decode()


def _locations(group, quote):
    return tuple(dict.fromkeys(_matches(group, quote)))


def _coordinates(matches):
    return [[r.ordinal, r.start, r.end] for r in matches]


def _originals(group, matches):
    # Reuse the verified bytes, including when a short phrase occurs thousands of times.
    blocks = [(r, text.encode()) for r, text in group]
    for m in matches:
        for r, body in blocks:
            if r.ordinal == m.ordinal and r.start <= m.start and m.end <= r.end:
                yield body[m.start - r.start : m.end - r.start].decode()
                break
        else:
            raise ValueError("Match is outside its reading group")


def _check_matches(reported, expected):
    # Plain equality would also accept True or 1.0 as an occurrence number.
    _require(reported == [asdict(r) for r in expected])
    _require(all(type(r[k]) is int for r in reported for k in ("ordinal", "start", "end")))


class ContentFindings:
    """Record one reader at a time in a separate ContentTree. Positions start at one.

    Use as ContentReader's record callback, optionally forwarding the same events
    to a trace. Read by a pinned notebook root and occurrence after any restart.
    """

    LABEL = "Navigator finding 1"
    _ROLE = 0x4D594E42  # MYNB, a notebook. User text cannot set a database role.

    def __init__(self, originals: ContentTree, notebook: ContentTree, *, record=None):
        paths = [t._db.execute("PRAGMA database_list").fetchone()[2] for t in (originals, notebook)]
        if originals is notebook or (all(paths) and os.path.samefile(*paths)):
            raise ValueError("Use a separate notebook database")
        self.originals = originals
        self.notebook = notebook
        if originals._db.execute("PRAGMA application_id").fetchone()[0] == self._ROLE:
            raise ValueError("The originals database is a notebook")
        role = notebook._db.execute("PRAGMA application_id").fetchone()[0]
        if role != self._ROLE:
            if role or notebook.root:
                raise ValueError("Use an empty tree or an existing notebook")
            notebook._db.execute(f"PRAGMA application_id = {self._ROLE}")
        if notebook.root:
            for i in {1, notebook.node(notebook.root).count}:
                _before(originals, self._item(notebook.root, i)["request"])
        self.record = record
        self._request = self._group = self._goal = None
        self._pending = []

    def __call__(self, event):
        if self.record is not None:
            self.record(event)
        action = event["action"]
        _require(not self._pending or action in ("anchor", "append"))
        if action == "append":
            self._request = self._group = self._goal = None
            self._pending = []
            if event["kind"] == "prompt":
                root = event["root"]
                _require(
                    self.originals.root == root and _before(self.originals, root) == event["before"]
                )
                index = self.originals.node(root).count - 1
                _require(self.originals.source(root, index).key == event["key"])
                self._request = root
        elif action == "task":
            _require(self._request and self.originals.root == self._request and not self._group)
            self._goal = _task(self.originals, self._request, event)
        elif action == "ranges":
            self._group = None
            self._pending = []
            if event["path"].startswith("read "):
                root = event["key"]
                _require(self._request and root)
                if self._goal is None:
                    _require(root == _before(self.originals, self._request))
                else:
                    _require(root == self._request)
                refs = tuple(Range(**r) for r in event["ranges"])
                _require(refs)
                self._group = (root, event["path"], refs)
        elif action in ("gather", "anchor"):
            _require(self._group and self.originals.root == self._request)
            root, path, refs = self._group
            _require((event["key"], event["path"]) == (root, path))
            group = [(r, _text(self.originals, root, r)) for r in refs]
            if action == "gather":
                self._read(event, group)
            else:
                self._save(event, group)

    def _read(self, event, group):
        goal = self._goal
        if goal is None:
            index = self.originals.node(self._request).count - 1
            source = self.originals.source(self._request, index)
            _require(source.size <= len(event["prompt"].encode()))
            goal = self.originals.read(source.key).decode()
        job = Job(goal)
        first, last = reading_frame("\n".join((goal, job.assignment, job.deliverable, job.check)))
        block = "".join(r.label() + t for r, t in group)
        _require(event["prompt"] == first + block + last)
        self._pending = []
        if "error" in event or event["reply"]["finish"] != "stop":
            return
        try:
            rows = json.loads(event["reply"]["text"].strip())
        except ValueError:
            return
        fields = ("quote", "relation", "strength")
        if isinstance(rows, list):
            self._pending = [
                tuple(x[k] for k in fields)
                for x in rows[:12]
                if isinstance(x, dict) and all(isinstance(x.get(k), str) for k in fields)
            ]

    def _save(self, event, group):
        values = event["quote"], event["relation"], event["strength"]
        _require(self._pending and self._pending[0] == values)
        finding = Finding(
            self._request,
            *self._group,
            *values,
            _locations(group, values[0]),
            self._goal is not None,
        )
        _check_matches(event["matches"], () if finding.suppressed else finding.matches)
        item = {f.name: getattr(finding, f.name) for f in fields(finding)}
        item["group"] = [asdict(r) for r in finding.group]
        item["matches"] = _coordinates(finding.matches)
        self.notebook.append("tool", self.LABEL, json.dumps(item, separators=(",", ":")))
        self._pending.pop(0)

    def _item(self, root, position):
        node = self.notebook.source(root, position - 1)
        _require(node.kind == "tool" and node.name == self.LABEL)
        return json.loads(self.notebook.read(node.key))

    def _reopen(self, item):
        tree = self.originals
        _require(item["group"] and item["snapshot"])
        item["group"] = tuple(Range(**r) for r in item["group"])
        recorded = item.pop("matches")
        previous = _before(tree, item["request"])
        _require(type(item["recovered"]) is bool)
        _require(item["snapshot"] == (item["request"] if item["recovered"] else previous))
        group = [(r, _text(tree, item["snapshot"], r)) for r in item["group"]]
        matches = _locations(group, item["quote"])
        _require(
            recorded == _coordinates(matches) and all(type(v) is int for r in recorded for v in r)
        )
        f = Finding(**item, matches=matches)
        return f, tuple(_originals(group, matches))

    def open(self, root: str, position: int) -> tuple[Finding, tuple[str, ...]]:
        """Open a stored observation and all original occurrences in its reading group."""
        ContentLookup(self.notebook, root)
        if type(position) is not int or position < 1:
            raise IndexError(position)
        return self._reopen(self._item(root, position))

    def for_request(self, root, request):
        """Yield only this request's observations from a fixed notebook snapshot."""
        _before(self.originals, request)
        if root is None:
            return
        ContentLookup(self.notebook, root)
        for i in range(1, self.notebook.node(root).count + 1):
            item = self._item(root, i)
            if item["request"] == request:
                yield (i, *self._reopen(item))
