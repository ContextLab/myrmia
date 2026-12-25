"""Append-only content tree. A root is a permanent handle to an ordered snapshot."""

from __future__ import annotations

import codecs
import hashlib
import io
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterator


@dataclass(frozen=True)
class Node:
    key: str
    kind: str
    name: str
    size: int
    count: int
    level: int
    children: tuple[str, ...]
    data: bytes


def _digest(header, data):
    return hashlib.sha256(header.encode() + b"\0" + data).hexdigest()


class ContentTree:
    """One SQLite file per history. Use separate instances for independent readers.

    `page_bytes` bounds a text leaf, not a model prompt. Each append commits a
    new root atomically. Old roots, original bytes and individual pages stay readable.
    """

    kinds = ("file", "prompt", "response", "tool", "binary")

    def __init__(self, path: str | Path, *, page_bytes=None, fanout=None):
        self._db = sqlite3.connect(path, timeout=30)
        try:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS tree(
                    id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER,
                    width INTEGER, fanout INTEGER, head TEXT);
                CREATE TABLE IF NOT EXISTS nodes(
                    key TEXT PRIMARY KEY, header TEXT NOT NULL, data BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS roots(
                    ordinal INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL);
                CREATE TABLE IF NOT EXISTS summaries(
                    profile TEXT, node TEXT, text TEXT NOT NULL,
                    PRIMARY KEY(profile,node));
            """)
            self._encoding = self._db.execute("PRAGMA encoding").fetchone()[0]
            width = 6000 if page_bytes is None else page_bytes
            degree = 4 if fanout is None else fanout
            if type(width) is not int or width < 4 or type(degree) is not int or degree < 2:
                raise ValueError("Use at least four bytes per page and two children.")
            with self._db:
                self._db.execute("INSERT OR IGNORE INTO tree VALUES(1,1,?,?,NULL)", (width, degree))
                v, self.page_bytes, self.fanout = self._db.execute(
                    "SELECT version,width,fanout FROM tree WHERE id=1"
                ).fetchone()
                if (
                    v != 1
                    or page_bytes not in (None, self.page_bytes)
                    or fanout not in (None, self.fanout)
                ):
                    raise ValueError("This tree has a different format or page layout.")
        except BaseException:
            self.close()
            raise

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @property
    def root(self) -> str | None:
        return self._db.execute("SELECT head FROM tree").fetchone()[0]

    def snapshot(self, count: int) -> str:
        row = self._db.execute("SELECT key FROM roots WHERE ordinal=?", (count,)).fetchone()
        if not row:
            raise KeyError(count)
        return row[0]

    def node(self, key: str) -> Node:
        row = self._db.execute("SELECT header,data FROM nodes WHERE key=?", (key,)).fetchone()
        if not row:
            raise KeyError(key)
        header, data = row
        if _digest(header, data) != key:
            raise ValueError("Content does not match its address")
        kind, name, size, count, level, children = json.loads(header)
        return Node(key, kind, name, size, count, level, tuple(children), data)

    def _put(self, kind, children=(), *, name="", data=b"", level=0):
        keys = tuple(n.key for n in children)
        size = sum(n.size for n in children) if children else len(data)
        count = 1 if kind in self.kinds else sum(n.count for n in children)
        header = json.dumps([kind, name, size, count, level, keys], separators=(",", ":"))
        key = _digest(header, data)
        self._db.execute("INSERT OR IGNORE INTO nodes VALUES(?,?,?)", (key, header, data))
        return Node(key, kind, name, size, count, level, keys, data)

    def _extend(self, previous, child, kind):
        # Only rewrite the unfinished right edge. Full subtrees are reused.
        if previous is None:
            return child

        def spine(level):
            part = child
            for height in range(1, level + 1):
                part = self._put(kind, [part], level=height)
            return part

        def insert(parent):
            if parent.count == self.fanout**parent.level:
                return None
            parts = [self.node(k) for k in parent.children]
            last = insert(parts[-1])
            if last is not None:
                parts[-1] = last
            else:
                parts.append(spine(parent.level - 1))
            return self._put(kind, parts, level=parent.level)

        return insert(previous) or self._put(
            kind, [previous, spine(previous.level)], level=previous.level + 1
        )

    def _pages(self, stream, binary):
        # Fill across short reads. Never split a code point, even for a one-byte stream.
        buf = bytearray()
        offset = 0
        while True:
            if isinstance(stream, str):
                # Encode a bounded slice even if the caller already holds a large string.
                part = stream[offset : offset + self.page_bytes].encode()
                offset += self.page_bytes
            else:
                part = stream.read(self.page_bytes - len(buf))
            if not isinstance(part, bytes):
                raise TypeError("Supply a binary stream")
            buf.extend(part)
            if part and len(buf) < self.page_bytes:
                continue
            while len(buf) >= self.page_bytes or (not part and buf):
                page = bytes(buf[: self.page_bytes])
                if not binary:
                    try:
                        page.decode()
                    except UnicodeDecodeError as error:
                        if not part or error.reason != "unexpected end of data":
                            raise
                        page = page[: error.start]
                yield page
                del buf[: len(page)]
            if not part:
                break

    def append(
        self, kind: str, name: str, content: str | bytes | BinaryIO, *, nonblank=False
    ) -> str:
        """Return the new root. Streams must be binary. Only 'binary' permits invalid UTF-8."""
        if kind not in self.kinds or not isinstance(name, str) or not name:
            raise ValueError("Supply a source kind and name")
        if isinstance(content, bytes):
            content = io.BytesIO(content)
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            prev = self.root
            # Carry full groups upwards. Retain at most fanout pages per level.
            levels = []
            for raw in self._pages(content, kind == "binary"):
                if nonblank and raw.decode().strip():
                    nonblank = False
                current = self._put("blob" if kind == "binary" else "page", data=raw)
                i = 0
                while True:
                    if i == len(levels):
                        levels.append([])
                    levels[i].append(current)
                    if len(levels[i]) < self.fanout:
                        break
                    current = self._put("pages", levels[i], level=i + 1)
                    levels[i] = []
                    i += 1
            if nonblank:
                raise ValueError("Supply a request")
            tail = None
            for i, group in enumerate(levels):
                pending = group + ([tail] if tail else [])
                if pending:
                    tail = (
                        pending[0]
                        if len(pending) == 1
                        else self._put("pages", pending, level=i + 1)
                    )
            source = self._put(kind, [tail] if tail else [], name=name)
            new = self._extend(self.node(prev) if prev else None, source, "history")
            self._db.execute("INSERT INTO roots VALUES(?,?)", (new.count, new.key))
            self._db.execute("UPDATE tree SET head=?", (new.key,))
        return new.key

    def walk(self, key: str) -> Iterator[Node]:
        """Depth-first traversal in original order, including duplicate occurrences."""
        node = self.node(key)
        yield node
        for child in node.children:
            yield from self.walk(child)

    def sources(self, key: str) -> Iterator[Node]:
        node = self.node(key)
        if node.kind == "history":
            for child in node.children:
                yield from self.sources(child)
        elif node.kind in self.kinds:
            yield node
        else:
            raise ValueError("Expected a history or a source")

    def source(self, key: str, index: int) -> Node:
        """Look up a zero-based occurrence without enumerating earlier sources."""
        node = self.node(key)
        if type(index) is not int or not 0 <= index < node.count:
            raise IndexError(index)
        while node.kind == "history":
            for child in node.children:
                node = self.node(child)
                if index < node.count:
                    break
                index -= node.count
        return node

    def chunks(self, key: str, start=0, end=None) -> Iterator[bytes]:
        """Stream a half-open byte range of a page, original or entire subtree."""
        node = self.node(key)
        if end is None:
            end = node.size
        if type(start) is not int or type(end) is not int or not 0 <= start <= end <= node.size:
            raise ValueError("Invalid byte range")
        if start == end:
            return
        if not node.children:
            yield node.data[start:end]
            return
        for child in node.children:
            size = self.node(child).size
            if start < size:
                yield from self.chunks(child, max(0, start), min(size, end))
            start -= size
            end -= size
            if end <= 0:
                break

    def read(self, key: str, start=0, end=None) -> bytes:
        return b"".join(self.chunks(key, start, end))

    def find(self, key: str, needle: str | bytes) -> Iterator[tuple[int, int]]:
        """All (source ordinal, byte offset) matches, including overlap and page boundaries."""
        if isinstance(needle, str):
            needle = needle.encode()
        if not needle:
            raise ValueError("Empty query")
        for index, source in enumerate(self.sources(key)):
            for pos in self._positions(source.key, needle, 0):
                yield index, pos

    def _positions(self, key, needle, offset):
        """Find a nonempty byte string inside one source, starting at offset."""
        carry = b""
        for chunk in self.chunks(key, offset):
            data = carry + chunk
            pos = data.find(needle)
            while pos != -1:
                yield offset - len(carry) + pos
                pos = data.find(needle, pos + 1)
            offset += len(chunk)
            carry = data[1 - len(needle) :] if len(needle) > 1 else b""

    def summary(self, key: str, profile: str) -> str | None:
        row = self._db.execute(
            "SELECT text FROM summaries WHERE profile=? AND node=?", (profile, key)
        ).fetchone()
        return row[0] if row else None

    def _summary_bytes(self, key, profile, start, limit):
        """Return at most limit UTF-8 bytes of a saved guide and its total byte size."""
        row = self._db.execute(
            "SELECT rowid, typeof(text) FROM summaries WHERE profile=? AND node=?", (profile, key)
        ).fetchone()
        if row is None:
            return None
        if row[1] != "text":
            raise ValueError("Expected a text summary")
        if self._encoding == "UTF-8":
            return self._stored_bytes(row[0], start, limit)
        # A pre-existing database can be UTF-16. Count in UTF-8 without retaining the guide.
        decode = codecs.getincrementaldecoder(self._encoding)()
        part = bytearray()
        offset = total = 0
        while True:
            chunk, size = self._stored_bytes(row[0], offset, 8192)
            offset += len(chunk)
            data = decode.decode(chunk, final=offset == size).encode()
            part.extend(data[max(0, start - total) : max(0, start + limit - total)])
            total += len(data)
            if offset == size:
                return bytes(part), total

    def _stored_bytes(self, rowid, start, limit):
        if hasattr(self._db, "blobopen"):
            with self._db.blobopen("summaries", "text", rowid, readonly=True) as blob:
                size = len(blob)
                blob.seek(min(size, start))
                return blob.read(limit), size
        # Python 3.10 has no incremental blob API. Slice in SQLite.
        return self._db.execute(
            "SELECT substr(data, ?, ?), length(data) FROM "
            "(SELECT CAST(text AS BLOB) AS data FROM summaries WHERE rowid=?)",
            (min(start + 1, 2**63 - 1), limit, rowid),
        ).fetchone()

    def remember(self, key: str, profile: str, text: str):
        """Publish once. A different model or prompt should use a different profile."""
        self.node(key)
        if (
            not isinstance(profile, str)
            or not profile
            or not isinstance(text, str)
            or not text.strip()
        ):
            raise ValueError("Missing profile or summary")
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO summaries VALUES(?,?,?)", (profile, key, text))
            if self.summary(key, profile) != text:
                raise ValueError("Summary already exists for this profile")

    def check_quotes(self, key: str, answer: str) -> list[dict]:
        """Find exact double-quoted spans in originals. No semantic or attribution judgment."""
        results = []
        for quote in self.quoted_spans(answer):
            where = next(self.find(key, quote), None)
            results.append(
                dict(
                    text=quote,
                    source=where[0] if where else None,
                    offset=where[1] if where else None,
                )
            )
        return results

    @staticmethod
    def quoted_spans(answer):
        import re

        for match in re.finditer(r'"([^"\n]+)"|“([^”\n]+)”', answer):
            yield match[1] or match[2]
