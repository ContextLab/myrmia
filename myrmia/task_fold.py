"""Exact left fold with a persistent stack. Each boundary owns only new frames."""

import json
from hashlib import sha256
from .task_graph import require, _json
from .expression import _evaluate, _Frames, _TAIL, _PAGE

REQUEST = "Evaluate the integer expression formed by concatenating input bytes in order."


def stage(client, documents, project, max_bits, scratch_bytes, options):
    require(
        type(max_bits) is int
        and 1 <= max_bits <= 2**31
        and type(scratch_bytes) is int
        and 0 <= scratch_bytes < 2**63,
        "Bad limits",
    )
    return client.stage_task(
        REQUEST,
        documents,
        project=project,
        policy=dict(formal="integer-expression-1", max_bits=max_bits, scratch_bytes=scratch_bytes),
        **options,
    )


def _config(graph):
    opts = graph.get(graph.root).info["policy"]
    require(opts.pop("formal", None) == "integer-expression-1", "Expected an integer expression")
    sources = graph.sources()
    require(b"".join(graph.stream(next(sources))) == REQUEST.encode())
    return opts, sources


def _latest(graph):
    row = graph._db.execute("""SELECT * FROM graph.entries WHERE kind='result'
      AND role='boundary' AND source=1 ORDER BY seq DESC LIMIT 1""").fetchone()
    if row is None:
        return 0, dict(
            leaf=0, stack=[0, 0], size=0, total="0", factor="1", value=None, digits=False
        )
    graph._resolve(graph._ref(row))
    return row["seq"], json.loads(row["meta"])


def _advance(graph, state, leaf, *, max_bits, scratch_bytes):
    """Signed multiplicative factor keeps unary state separate from the literal."""

    def bound(n):
        if n.bit_length() > max_bits:
            raise OverflowError("Integer exceeds expression bit limit")
        return n

    total, factor = int(state["total"], 16), int(state["factor"], 16)
    value = None if state["value"] is None else int(state["value"], 16)
    digits = state["digits"]
    base = state["stack"]
    size = state["size"]
    new = bytearray()
    prior = bytearray()
    below = None

    def flush():
        nonlocal base
        if new:
            ref = graph._put("execution", "frames", dict(below=base), raw=bytes(new))
            base = [ref.number, len(new)]
            new.clear()

    for token in graph._resolve(leaf)["raw"]:
        if 48 <= token <= 57:
            require(digits or value is None, "Missing operator")
            value = bound(10 * (value or 0) + token - 48)
            digits = True
            continue
        digits = False
        if token in b" \t\r\n\v\f":
            continue
        if token == 40 and value is None:
            a, b = (
                n.to_bytes(n.bit_length() // 8 + 1, "little", signed=True) for n in (total, factor)
            )
            size += len(a) + len(b) + _TAIL.size
            if size > scratch_bytes:
                raise OverflowError("Expression stack exceeds scratch byte limit")
            new.extend(a + b + _TAIL.pack(len(a), len(b), 0))
            if len(new) >= _PAGE:
                flush()
                prior.clear()
            total, factor = 0, 1
            continue
        require(token in b"+-*)" and value is not None, "Malformed expression")
        factor = bound(factor * value)
        value = None
        if token == 42:
            continue
        total = bound(total + factor)
        if token != 41:
            factor = 1 if token == 43 else -1
            continue
        value = total
        if not new and not prior:
            require(base[0], "Unmatched closing parenthesis")
            row = graph._resolve(graph._by_seq(base[0]))
            require(row["role"] == "frames" and 0 < base[1] <= len(row["raw"]))
            prior.extend(row["raw"][: base[1]])
            below = json.loads(row["meta"])["below"]
        page = new or prior
        a, b, _ = _TAIL.unpack_from(page, len(page) - _TAIL.size)
        width = a + b + _TAIL.size
        pos = len(page) - width
        total = int.from_bytes(page[pos : pos + a], "little", signed=True)
        factor = int.from_bytes(page[pos + a : pos + a + b], "little", signed=True)
        del page[pos:]
        size -= width
        if page is prior:
            base = [base[0], len(page)] if page else below
    flush()
    return dict(
        leaf=leaf.number,
        stack=base,
        size=size,
        total=hex(total),
        factor=hex(factor),
        value=None if value is None else hex(value),
        digits=digits,
    )


def _published(graph):
    with graph._snapshot():
        integers = graph._db.execute("""SELECT * FROM graph.entries WHERE kind='result'
            AND role='integer' LIMIT 2""").fetchall()
        _, end = graph._formal_bounds(completed=bool(integers))
        if not integers:
            return None
        require(
            len(integers) == 1 and integers[0]["source"] == 1 and integers[0]["seq"] + 3 == end,
            "Unexpected expression outcome",
        )
        row = integers[0]
        graph._resolve(graph._ref(row))
        number, state = _latest(graph)
        meta = json.loads(row["meta"])
        require(number == meta["last"] and not state["size"] and state["value"] is not None)
        return int(meta["value"], 16)


class _Replay(_Frames):
    """Mirror the disk encoding from the independent parser's push/pop events.

    The parser uses its own scratch file. Never load arithmetic from the proposal.
    """

    def __init__(self, graph, stream, limit):
        super().__init__(stream, limit)
        self.graph = graph
        start, self.end = graph._formal_bounds()
        # Read the whole structural transaction in order, including every edge.
        self.rows = graph._db.execute(
            """SELECT * FROM graph.entries
            WHERE seq>? AND seq<? AND kind NOT IN ('note','accept')
            AND NOT(kind='link' AND role IN ('mentions','disputes','replies'))
            ORDER BY seq""",
            (start, self.end or graph._count + 1),
        )
        self.pending = bytearray()
        self.base = [0, 0]
        self.previous = 0

    def _next(self, kind, role, source=0, target=0):
        row = self.rows.fetchone()
        require(
            row is not None
            and row["role"] == role
            and row["kind"] == kind
            and row["source"] == source
            and row["target"] == target
            and row["pos"] == 0
            and row["number"] == row["seq"]
            and row["revision"] == 1
            and row["scope"] == "run"
            and (kind == "execution" or row["raw"] == b"")
            and (kind != "link" or row["meta"] == "{}"),
            "Wrong fold record",
        )
        if kind != "link":
            self.graph._resolve(self.graph._ref(row))
        return row

    def _result(self, role, expected, links):
        row = self._next("result", role, 1)
        require(row["meta"] == _json(expected), "Wrong continuation state")
        seq = row["seq"]
        self._next("link", "result", 1, seq)
        for relation, target in links:
            self._next("link", relation, seq, target)
        return seq

    def finish(self, value):
        if self.end is not None:
            self._result(
                "integer", dict(last=self.previous, value=hex(value)), [("depends", self.previous)]
            )
        require(self.rows.fetchone() is None, "Extra fold records")

    def _flush(self):
        if self.pending:
            frame = self._next("execution", "frames")
            require(
                frame["raw"] == self.pending and frame["meta"] == _json(dict(below=self.base)),
                "Incorrect saved stack",
            )
            self.base = [frame["seq"], len(self.pending)]
            self.pending.clear()

    @staticmethod
    def _signed(factor, op):
        return -factor if op == 45 else factor

    def push(self, total, factor, op):
        super().push(total, factor, op)
        a, b = (
            x.to_bytes(x.bit_length() // 8 + 1, "little", signed=True)
            for x in (total, self._signed(factor, op))
        )
        self.pending.extend(a + b + _TAIL.pack(len(a), len(b), 0))
        if len(self.pending) >= _PAGE:
            self._flush()

    def pop(self):
        total, factor, op = super().pop()
        width = _TAIL.size + 2 + total.bit_length() // 8 + factor.bit_length() // 8
        if self.pending:
            require(len(self.pending) >= width)
            del self.pending[-width:]
        else:
            seq, length = self.base
            require(seq and length >= width)
            if length == width:
                frame = self.graph._resolve(self.graph._by_seq(seq))
                self.base = json.loads(frame["meta"])["below"]
            else:
                self.base = [seq, length - width]
        return total, factor, op

    def boundary(self, total, factor, op, value, digits):
        self._flush()
        expected = dict(
            leaf=self.leaf,
            stack=self.base,
            size=self.offset + len(self.page),
            total=hex(total),
            factor=hex(self._signed(factor, op)),
            value=None if value is None else hex(value),
            digits=digits,
        )
        links = [("uses", self.leaf)]
        if self.previous:
            links.append(("depends", self.previous))
        if self.base[0]:
            links.append(("uses", self.base[0]))
        self.previous = self._result("boundary", expected, links)


def _reference(graph):
    opts, _ = _config(graph)
    with graph._snapshot():
        head = graph._head

    def factory(stream, limit):
        nonlocal replay
        replay = _Replay(graph, stream, limit)
        return replay

    def blocks():
        leaves = graph._db.execute("""SELECT seq,meta,raw FROM graph.entries WHERE kind='object'
        AND role='fragment' ORDER BY seq""")
        current = next(leaves, None)
        while current is not None and json.loads(current["meta"])["index"] == -1:
            current = next(leaves, None)
        for source in graph._db.execute("""SELECT seq,meta FROM graph.entries WHERE kind='object'
            AND role='source' ORDER BY seq"""):
            info = json.loads(source["meta"])
            index = info["index"]
            if index == -1:
                continue
            digest = sha256()
            size = 0
            seen = False
            while current is not None and current["seq"] < source["seq"]:
                seen = True
                replay.leaf = current["seq"]
                block = current["raw"]
                require(
                    current["meta"] == _json(dict(index=index, start=size, end=size + len(block)))
                )
                size += len(block)
                digest.update(block)
                yield block
                current = next(leaves, None)
            require(seen and size == info["size"] and digest.hexdigest() == info["sha256"])
        require(current is None, "Incomplete expression replay")

    replay = None
    with graph._snapshot():
        require(head == graph._head, "Changed expression")
        value = _evaluate(blocks(), frame_factory=factory, **opts)
        replay.finish(value)
        return value, head


def verified_fold(graph):
    value = _published(graph)
    require(value is not None, "Missing expression result")
    result, head = _reference(graph)
    with graph._snapshot():
        require(graph._head == head and value == result, "Changed or incorrect expression result")
    require(_published(graph) == value, "Stale expression")
    return value


def fold(graph, limit):
    require(limit is None or type(limit) is int and limit > 0, "Invalid checkpoint interval")
    opts, sources = _config(graph)
    if _published(graph) is not None:
        return verified_fold(graph)
    with graph._snapshot():
        previous, state = _latest(graph)
    count = 0
    for source in sources:
        for leaf in graph.leaves(source):
            if leaf.number <= state["leaf"]:
                continue
            if count == limit:
                return None
            with graph._snapshot(write=True):
                require(_latest(graph)[0] == previous, "Stale continuation")
                state = _advance(graph, state, leaf, **opts)
                node = graph._put("result", "boundary", state, source=1)
                graph._connect(1, node.number, "result")
                graph._connect(node.number, leaf.number, "uses")
                if previous:
                    graph._connect(node.number, previous, "depends")
                if state["stack"][0]:
                    graph._connect(node.number, state["stack"][0], "uses")
                previous = node.number
            count += 1
    require(not state["size"] and state["value"] is not None, "Incomplete expression")
    result = int(state["total"], 16) + int(state["factor"], 16) * int(state["value"], 16)
    checked, head = _reference(graph)
    require(result == checked, "Fold disagrees with original")
    with graph._snapshot(write=True):
        require(
            graph._head == head
            and _latest(graph)[0] == previous
            and not graph._db.execute(
                "SELECT 1 FROM graph.entries WHERE kind='result' AND role='integer' AND source=1"
            ).fetchone(),
            "Stale continuation",
        )
        node = graph._put("result", "integer", dict(last=previous, value=hex(result)), source=1)
        graph._connect(1, node.number, "result")
        graph._connect(node.number, previous, "depends")
        graph._put("proof", "conclusion", {})
    return result
