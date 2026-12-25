"""Bounded, read-only text lookups against one saved conversation."""

import codecs
import re
from dataclasses import dataclass

from .content import ContentTree

_UNSET = object()


def _label(src, number):
    name = src.name[:160].encode(errors="replace")
    return dict(
        source=number,
        kind=src.kind,
        name=name[:160].decode(errors="ignore"),
        shortened=len(src.name) > 160 or len(name) > 160,
        size=src.size,
    )


@dataclass(frozen=True)
class ContentLookup:
    """List, read, find, or follow a branch to a page. Follow lookup(**result["next"]).

    Source numbers start at one. Positions are zero-based UTF-8 bytes. All end
    positions are exclusive. The caller chooses the root once, outside the commands.
    """

    tree: ContentTree
    root: str
    profile: str | None = None

    def __post_init__(self):
        if self.profile is not None and (not isinstance(self.profile, str) or not self.profile):
            raise ValueError("Expected a saved guide profile")
        node = self.tree.node(self.root)
        if not node.count or self.tree.snapshot(node.count) != self.root:
            raise ValueError("Expected a saved history root")

    def __call__(self, action, *, source=_UNSET, offset=0, text=_UNSET, path=_UNSET):
        count = self.tree.node(self.root).count
        if type(offset) is not int or offset < 0:
            raise ValueError("Expected a byte position")
        if action in ("branch", "page"):
            if source is not _UNSET or text is not _UNSET:
                raise ValueError("Use a tree path only")
            return self._visit(action, "1" if path is _UNSET else path, offset, count)
        if path is not _UNSET:
            raise ValueError("Paths apply only to branch and page")
        source = 1 if source is _UNSET else source
        text = "" if text is _UNSET else text
        if type(source) is not int or not 1 <= source <= count:
            raise ValueError("Unknown source number")
        if not isinstance(text, str):
            raise ValueError("Expected a byte position and literal text")
        if action == "list" and offset == 0 and not text:
            end = min(count, source + 5)
            items = [_label(self.tree.source(self.root, n - 1), n) for n in range(source, end + 1)]
            more = dict(action=action, source=end + 1) if end < count else None
        elif action == "read" and not text:
            src = self._source(source, offset)
            if src.kind == "binary":
                return dict(
                    count=count, items=[_label(src, source)], next=None, unavailable="binary"
                )
            # Include the whole character containing a requested continuation byte.
            start = offset
            if start < src.size:
                while self.tree.read(src.key, start, start + 1)[0] & 0xC0 == 0x80:
                    start -= 1
            item = self._excerpt(src, source, start, start + 1024)
            items = [item]
            more = (
                dict(action=action, source=source, offset=item["end"])
                if item["end"] < src.size
                else None
            )
        elif action == "find" and text and len(text) <= 128 and len(text.encode()) <= 128:
            items, more = self._find(source, offset, text)
        else:
            raise ValueError("Use branch, page, list, read or find with 1 to 128 bytes of text")
        return dict(count=count, items=items, next=more)

    def _resolve(self, path):
        """Carry occurrence and byte position separately, even for shared nodes."""
        node = self.tree.node(self.root)
        # History levels, one source edge, then at most a binary tree of one-byte pages.
        depth = node.level + 1 + node.size.bit_length()
        if (
            not isinstance(path, str)
            or len(path) > 1 + depth * (1 + len(str(self.tree.fanout)))
            or not re.fullmatch(r"1(?:\.[1-9][0-9]*)*", path)
        ):
            raise ValueError("Expected a one-based tree path rooted at 1")
        first, start = 1, 0
        src = node if node.kind in self.tree.kinds else None
        for part in path.split(".")[1:]:
            index = int(part) - 1
            if index >= len(node.children):
                raise ValueError("Unknown child")
            for sibling in node.children[:index]:
                left = self.tree.node(sibling)
                if src is None:
                    first += left.count
                else:
                    start += left.size
            node = self.tree.node(node.children[index])
            if node.kind in self.tree.kinds:
                src = node
        item = dict(
            path=path,
            kind=node.kind,
            size=node.size,
            children=len(node.children),
            first_source=first,
            last_source=first if src else first + node.count - 1,
        )
        if src:
            item.update(source=_label(src, first), start=start, end=start + node.size)
        return node, item

    def _visit(self, action, path, offset, count):
        node, item = self._resolve(path)
        result = dict(count=count, items=[item], next=None)
        base = max(0, offset - 3)
        if action == "branch":
            guide = (
                self.tree._summary_bytes(node.key, self.profile, base, 1027)
                if self.profile
                else None
            )
            if guide is None:
                if offset:
                    raise ValueError("This branch has no saved summary")
                item["summary"] = None
                return result
            raw, size = guide
        elif node.kind == "blob":
            if offset > node.size:
                raise ValueError("Position exceeds page length")
            return dict(result, unavailable="binary")
        elif node.kind == "page":
            raw, size = node.data[base : base + 1027], node.size
        else:
            raise ValueError("Expected a leaf page")
        if offset > size:
            raise ValueError("Position exceeds available text")
        # Rewind at most three bytes to a character boundary, including on a resumed read.
        i = offset - base
        while i and offset < size and raw[i] & 0xC0 == 0x80:
            i -= 1
        start = base + i
        # Defer a partial last character only if another slice will follow.
        text, used = codecs.utf_8_decode(raw[i : i + 1024], "strict", start + 1024 >= size)
        end = start + used
        if action == "branch":
            item.update(summary=text, summary_start=start, summary_end=end, summary_size=size)
        else:
            item.update(text=text, text_start=item["start"] + start, text_end=item["start"] + end)
        if end < size:
            result["next"] = dict(action=action, path=path, offset=end)
        return result

    def _source(self, number, offset):
        src = self.tree.source(self.root, number - 1)
        if offset > src.size:
            raise ValueError("Position exceeds source length")
        return src

    def _excerpt(self, src, number, start, end):
        # Only the outer edges can split a code point. Stored text is valid UTF-8.
        raw = self.tree.read(src.key, start, min(src.size, end))
        text = raw.decode(errors="ignore")
        exact = text.encode()
        start += raw.index(exact)
        return dict(_label(src, number), start=start, end=start + len(exact), text=text)

    def _find(self, source, offset, text):
        needle = text.encode()
        items = []
        for n in range(source, self.tree.node(self.root).count + 1):
            cut = offset if n == source else 0
            src = self._source(n, cut)
            if src.kind == "binary":
                continue
            for pos in self.tree._positions(src.key, needle, cut):
                if len(items) == 3:
                    return items, dict(action="find", source=n, offset=pos, text=text)
                stop = pos + len(needle)
                item = self._excerpt(src, n, max(0, pos - 240), stop + 240)
                items.append(dict(item, match_start=pos, match_end=stop))
        return items, None
