"""Fit ordered original ranges to a measured input budget before asking one worker."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, replace
import heapq
import math
import re

from .content_access import Range, spans, words
from .content_work import ALONE, INLINE, ContentWorker, Job
from .documents import sections


def _queries(goal):
    # Give distinct parts of a request a turn even when one contains many rare words.
    parts = re.split(r"\n+|(?<=[.!?])\s+", goal)
    return [words(p) for p in parts if len(words(p)) >= 3] or [words(goal)]


def _join(refs):
    """Coalesce overlapping or consecutive spans of the same occurrence."""
    result = []
    for r in sorted(refs, key=lambda x: (x.ordinal, x.start)):
        if result and result[-1].ordinal == r.ordinal and r.start <= result[-1].end:
            result[-1] = replace(r, start=result[-1].start, end=max(r.end, result[-1].end))
        else:
            result.append(r)
    return result


def _rank(tree, key, goal, limit, *, require_match=False, width=980):
    queries = [words(goal)] if require_match else _queries(goal)
    wanted = {w for q in queries for w in q}

    def windows():
        return spans(tree, key, width, min(200, width // 4))

    size = 0
    seen = Counter()
    for _, s in windows():
        seen.update(set(words(s)) & wanted)
        size += 1
    weight = {w: math.log(1 + (size - seen[w] + 0.5) / (seen[w] + 0.5)) for w in wanted}
    heaps = [[] for _ in queries]
    for serial, (ref, s) in enumerate(windows()):
        tokens = words(s + " " + ref.name)
        terms = set(tokens)
        pairs = set(zip(tokens, tokens[1:]))
        for q, h in zip(queries, heaps, strict=True):
            shared = set(q) & terms
            if require_match and not set(q).intersection(words(s)):
                continue
            score = sum(weight[w] for w in sorted(shared))
            score += sum((weight[a] + weight[b]) / 2 for a, b in zip(q, q[1:]) if (a, b) in pairs)
            if ref.kind == "prompt":
                score += 1
            value = (score, serial, ref)
            if len(h) < limit:
                heapq.heappush(h, value)
            else:
                heapq.heappushpop(h, value)
    found = set()
    for line in zip(*(sorted(h, reverse=True) for h in heaps), strict=True):
        for _, _, ref in line:
            if ref not in found:
                found.add(ref)
                yield ref


class ContentWindow(ContentWorker):
    """Provide a model-specific token counter or use the conservative UTF-8 bound."""

    def __init__(self, reader, count=None, *, follow_links=False, fill=True):
        super().__init__(reader)
        self.follow_links = follow_links
        self.fill = fill
        self.count = count or (lambda s: len(s.encode()))
        self.limit = 1200
        self.room = reader.window - 256 - self.limit * 2
        if self.room < 1000:
            raise ValueError("Reserve room for a full answer")

    def _direct(self, job, snapshot, *, record=False):
        prefix = job.prompt(INLINE if snapshot else ALONE)
        data = self._inline(snapshot, self.reader.window * 8)
        if data is not None and self.count(prefix + data) <= self.room:
            return prefix + data
        if not snapshot:
            return None
        # Label overhead alone can fill the window. Never collapse readable text.
        empty = binary = 0
        for source in self.tree.sources(snapshot):
            if source.kind == "binary":
                binary += 1
            elif source.size:
                return None
            else:
                empty += 1
        message = job.prompt(
            f"The request alone. Empty text entries ({empty}). "
            f"Unavailable binary inputs ({binary}). Names are omitted."
        )
        if self.count(message) > self.room:
            return None
        if record:
            self.reader.record(dict(action="no_text", key=snapshot, empty=empty, binary=binary))
        return message

    def _prepare(self, request, prompt, previous):
        # Choose the direct path by tokens even when the request spans many pages.
        job = Job(request)
        header = job.prompt(INLINE if previous else ALONE)
        if self.count(header) <= self.room // 2:
            return job, previous
        if self._direct(job, previous) is not None:
            return job, previous
        return self._recover(request, prompt)

    def _recover(self, request, prompt):
        instruction = (
            "Read one part of a long message. Copy the user's actual task, requirements "
            "and corrections verbatim. Exclude quoted source material, examples and dialogue. "
            "Return only instructions, or NONE if all of this is background.\n"
        )
        self.reader.record(dict(action="request", key=prompt.key, root=self.tree.root))
        tasks = []
        for start, end, s in sections(request, self.reader.window - 1200, overlap=240):
            self.reader.record(dict(action="open", key=prompt.key, start=start, end=end))
            result = self.reader._call("extract", prompt.key, "request", instruction + s, 480)
            if result.upper().strip(".") != "NONE":
                tasks.append(result)
        if not tasks:
            recovered = self.reader.request_text(self.tree.root, prompt.key)
        elif self.count("\n".join(tasks)) > self.room // 4:
            recovered = self.reader._reduce(
                "instructions", prompt, "request", instruction, tasks, 640
            )
        else:
            recovered = "\n".join(tasks)
        self.reader.record(dict(action="task", key=prompt.key, text=recovered))
        return Job(recovered), self.tree.root

    def contribute(self, job, snapshot=None):
        direct = self._direct(job, snapshot, record=True)
        if direct is not None:
            return self._answer(snapshot, direct)
        if not snapshot:
            raise ValueError("Store oversized requests with turn()")
        prefix = job.prompt(
            "The request and ordered excerpts from original inputs. Some text was omitted. "
            "Bracketed labels identify each entry and its original byte offsets."
        )
        suffix = self._reminder(job)
        room = self.room - self.count(prefix) - self.count(suffix)
        # A repeated request is optional. Leave room to answer from real text.
        if suffix and room < min(2000, self.room // 2):
            suffix = ""
            room = self.room - self.count(prefix)
        if room < 500:
            raise ValueError("Too little space for original inputs")
        source_count = self.tree.node(snapshot).count
        last = self.tree.source(snapshot, source_count - 1)
        chosen = []

        def render(ref):
            return ref.label() + self.tree.read(ref.key, ref.start, ref.end).decode()

        if last.kind == "prompt" and last.size > 0:
            # Keep both edges within a quarter of the available excerpt space.
            for tail, width in ((False, 1300), (True, 900)):
                size = min(last.size, width)
                while size:
                    lo = last.size - size if tail else 0
                    raw = self.tree.read(last.key, lo, lo + size)
                    exact = raw.decode(errors="ignore").encode()
                    start = lo + raw.index(exact)
                    ref = Range(
                        source_count, last.key, start, start + len(exact), "prompt", last.name[:96]
                    )
                    if exact and self.count(render(ref)) <= room // 8:
                        chosen.append(ref)
                        break
                    size //= 2

        def combine(ranges):
            return prefix + "".join(map(render, ranges)) + suffix

        leads = self._select(job, snapshot, chosen, render, room)
        while chosen:
            ranges = _join(chosen)
            message = combine(ranges)
            if self.count(message) <= self.room:
                links = [leads[r] for r in chosen if r in leads]
                ranges, message = self._finish_ranges(ranges, message, combine, links)
                self.reader.record(
                    dict(
                        **({"reminded": True} if suffix else {}),
                        action="ranges",
                        key=snapshot,
                        path="answer",
                        ranges=[asdict(r) for r in ranges],
                        source_bytes=self.tree.node(snapshot).size,
                        retained=sum(r.end - r.start for r in ranges),
                        links=links,
                    )
                )
                return self._deliver(snapshot, message, job, links, ranges)
            chosen.pop()
        raise ValueError("No original ranges fit")

    def _finish_ranges(self, ranges, message, combine, links):
        return ranges, message

    def _deliver(self, snapshot, message, job, links, ranges):
        return self._answer(snapshot, message)

    def _reminder(self, job):
        return ""

    def _select(self, job, snapshot, chosen, render, room):
        source_count = self.tree.node(snapshot).count
        remaining = room - sum(self.count(render(r)) for r in chosen)
        leads = {}
        if self.follow_links and source_count > 1:
            from .content_links import linked

            for ref, via, parent in linked(self.tree, snapshot, job.goal):
                if ref in leads:
                    continue
                cost = self.count(render(ref))
                if cost <= remaining:
                    leads[ref] = dict(
                        ref=asdict(ref), via=via, parent=asdict(parent) if parent else None
                    )
                    chosen.append(ref)
                    remaining -= cost
                if remaining < 24:
                    break
        cross_source = any(
            edge["parent"] and edge["parent"]["ordinal"] != ref.ordinal
            for ref, edge in leads.items()
        )
        if self.fill or not cross_source:
            for ref in _rank(self.tree, snapshot, job.goal, max(16, self.reader.window // 64)):
                if ref in leads:
                    continue
                if remaining < 24:
                    break
                cost = self.count(render(ref))
                if cost <= remaining:
                    chosen.append(ref)
                    remaining -= cost
        return leads

    def _answer(self, key, prompt):
        size = self.count(prompt)
        if size > self.room:
            raise ValueError("The answer would exceed the requested window")
        self.reader.record(
            dict(
                action="measure",
                key=key,
                tokens=size,
                reserve=self.limit * 2,
                template=256,
                window=self.reader.window,
            )
        )
        return self.reader._call("work", key, "1", prompt, self.limit, measured=size + 256)
