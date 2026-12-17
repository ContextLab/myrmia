"""Anchored bounded replay of the structural stream, independent of model use.

The controller retains Anchor and its key privately. A portable journal contains
only canonical, length-bounded data. Each support record credits the conjunction
of all its parents. A dependency update revokes all transitive consumers.
SQLite is trusted. A freshly built disk index cannot be supplied by the exporter.
"""

from dataclasses import asdict, dataclass
import hashlib
import hmac
import json
import os
import shutil
from pathlib import Path
import resource
import sqlite3
import sys
from time import monotonic

from .delivery import canonical, digest
from .ledger import tag
from .native import checksum, require

RECORD = 128 * 1024
CHUNK = 32 * 1024
EMPTY = "0" * 64
VERSION = "structure-v1"
SCHEMA = """
CREATE TABLE parts(i INTEGER PRIMARY KEY, doc INTEGER, unit INTEGER, data BLOB);
CREATE INDEX by_doc ON parts(doc,i);
CREATE TABLE vertex(id INTEGER PRIMARY KEY, live INTEGER);
CREATE TABLE edge(src INTEGER, dst INTEGER, PRIMARY KEY(src,dst)) WITHOUT ROWID;
"""


@dataclass(frozen=True)
class Budget:
    seconds: int = 180
    disk: int = 512 * 1024**2
    rss: int = 384 * 1024**2


def resident():
    scale = 1 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale


def files_size(folder):
    return sum(p.stat().st_size for p in folder.iterdir() if p.is_file())


def nat(n):
    return type(n) is int and 0 <= n < 2**63


def hex_digest(s):
    return isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)


def extend(head, line):
    return digest(bytes.fromhex(head) + line)


def seal(path, events, key, snapshot, candidate, mode="closure"):
    """Trusted producer. Keep the returned anchor outside the stream."""
    require(
        len(key) == 32
        and hex_digest(snapshot)
        and hex_digest(candidate)
        and mode in ("closure", "delivery"),
        "Bad replay policy",
    )
    head, n = EMPTY, 0
    with Path(path).open("xb") as stream:
        for n, event in enumerate(events, 1):
            line = canonical([n, event]) + b"\n"
            require(len(line) <= RECORD, "Oversized replay event")
            head = extend(head, line)
            stream.write(line)
    anchor = dict(
        version=VERSION,
        snapshot=snapshot,
        candidate=candidate,
        mode=mode,
        head=head,
        count=n,
        size=Path(path).stat().st_size,
    )
    return dict(anchor, mac=tag(key, anchor))


def authenticate(path, key, anchor):
    body = {k: v for k, v in anchor.items() if k != "mac"}
    require(
        len(key) == 32
        and anchor["version"] == VERSION
        and hmac.compare_digest(tag(key, body), anchor["mac"])
        and path.stat().st_size == anchor["size"],
        "Untrusted replay anchor",
    )


def decode(line, index):
    require(0 < len(line) <= RECORD, "Skipped or oversized replay event")
    record = json.loads(line)
    require(
        isinstance(record, list)
        and len(record) == 2
        and nat(record[0])
        and index == record[0]
        and canonical(record) + b"\n" == line
        and isinstance(record[1], list),
        "Skipped, repeated or malformed event",
    )
    return record[1]


def initial():
    return dict(
        cursor=0,
        offset=0,
        head=EMPTY,
        previous=EMPTY,
        phase="files",
        docs=0,
        size=0,
        pos=0,
        filehash=None,
        unit=None,
        remaining=0,
        first=1,
        last=0,
        leaves=0,
        root=0,
        edges=0,
        elapsed=0,
        peak_disk=0,
        peak_rss=0,
        fault="",
    )


class Fold:
    def __init__(self, db, state, anchor):
        self.db, self.s, self.anchor = db, state, anchor
        self.doc = hashlib.sha256()
        self.part = hashlib.sha256()
        if state["filehash"]:
            # Recreate the two unfinished SHA states from checked disk blocks.
            for uid, data in db.execute(
                "SELECT unit,data FROM parts WHERE doc=? ORDER BY i", (state["docs"],)
            ):
                self.doc.update(data)
                if state["unit"] and uid == state["leaves"]:
                    self.part.update(data)

    def step(self, event):
        db, s = self.db, self.s
        match event:
            case ["file", i, size, sha]:
                require(
                    s["phase"] == "files"
                    and not s["filehash"]
                    and nat(i)
                    and i == s["docs"] + 1
                    and nat(size)
                    and hex_digest(sha),
                    "Invalid occurrence",
                )
                s.update(docs=i, size=size, pos=0, filehash=sha)
                self.doc = hashlib.sha256()
            case ["read", i, start, length, observed]:
                require(
                    s["filehash"]
                    and not s["unit"]
                    and nat(i)
                    and i == s["last"] + 1
                    and nat(start)
                    and start == s["pos"]
                    and nat(length)
                    and (length or not s["size"])
                    and start + length <= s["size"]
                    and hex_digest(observed),
                    "Invalid ownership",
                )
                s.update(last=i, leaves=i, unit=observed, remaining=length)
                self.part = hashlib.sha256()
                db.execute("INSERT INTO vertex VALUES(?,1)", (i,))
            case ["data", raw]:
                require(
                    s["unit"]
                    and isinstance(raw, str)
                    and len(raw) == min(CHUNK, s["remaining"]) * 2,
                    "Wrong payload size",
                )
                data = bytes.fromhex(raw)
                require(data.hex() == raw, "Malformed source data")
                db.execute(
                    "INSERT INTO parts VALUES(?,?,?,?)", (s["cursor"], s["docs"], s["leaves"], data)
                )
                self.doc.update(data)
                self.part.update(data)
                s["pos"] += len(data)
                s["remaining"] -= len(data)
                if not s["remaining"]:
                    require(self.part.hexdigest() == s["unit"], "Wrong input payload")
                    s["unit"] = None
                    if s["pos"] == s["size"]:
                        require(self.doc.hexdigest() == s["filehash"], "Wrong original")
                        s["filehash"] = None
            case ["merge", i, kids]:
                require(
                    s["docs"]
                    and not s["filehash"]
                    and s["phase"] in ("files", "tree")
                    and nat(i)
                    and i == s["last"] + 1
                    and isinstance(kids, list)
                    and kids
                    and all(map(nat, kids))
                    and kids[-1] < i
                    and kids == list(range(s["first"], s["first"] + len(kids))),
                    "Missing or reordered handoff",
                )
                s.update(
                    phase="tree", first=kids[-1] + 1, last=i, root=i, edges=s["edges"] + len(kids)
                )
                db.execute("INSERT INTO vertex VALUES(?,1)", (i,))
                db.executemany("INSERT INTO edge VALUES(?,?)", ((kid, i) for kid in kids))
            case ["claim", i, parents]:
                require(s["first"] == s["root"], "Incomplete terminal handoff")
                require(
                    s["phase"] in ("tree", "support")
                    and nat(i)
                    and i == s["last"] + 1
                    and isinstance(parents, list)
                    and parents
                    and all(nat(p) and 0 < p < i for p in parents)
                    and parents[-1] == i - 1
                    and len(set(parents)) == len(parents),
                    "Missing, stale or cyclic premise",
                )
                db.execute("INSERT INTO vertex VALUES(?,1)", (i,))
                db.executemany("INSERT INTO edge VALUES(?,?)", ((p, i) for p in parents))
                s.update(phase="support", last=i, edges=s["edges"] + len(parents))
            case ["invalidate", i]:
                require(
                    s["phase"] in ("support", "invalidate") and nat(i) and 0 < i <= s["last"],
                    "Unknown invalidation",
                )
                db.execute(
                    """WITH RECURSIVE stale(x) AS (
                    SELECT ? UNION SELECT dst FROM edge JOIN stale ON src=stale.x)
                    UPDATE vertex SET live=0 WHERE id IN stale""",
                    (i,),
                )
                s["phase"] = "invalidate"
            case ["end", root, decision, output]:
                require(
                    nat(root)
                    and root == s["root"] == s["first"]
                    and nat(decision)
                    and decision == s["last"]
                    and output == self.anchor["candidate"]
                    and s["phase"] in ("tree", "support", "invalidate")
                    and (self.anchor["mode"] == "delivery" or decision > root),
                    "Incomplete terminal handoff",
                )
                if db.execute("SELECT 1 FROM vertex WHERE live=0 LIMIT 1").fetchone():
                    s["fault"] = "Stale support"
                s["phase"] = "done"
            case _:
                raise ValueError("Unknown event or invalid event shape")


def checkpoint(work, anchor, key, s, budget, page, monitor, slot):
    # Start charging the pause before signing. The resume boundary is the
    # next process's start, so validation is timed exactly once.
    index = checksum(work / slot)
    sampled = monitor()
    body = dict(
        anchor=anchor["mac"],
        state=s,
        index=index,
        merge_edges=True,
        slot=slot,
        sampled=sampled,
        budget=asdict(budget),
        page=page,
    )
    path = work / "checkpoint"
    tmp = work / "pending"
    with tmp.open("wb") as output:
        output.write(canonical(dict(body, mac=tag(key, body))))
        output.flush()
        os.fsync(output.fileno())
    monitor()
    tmp.replace(path)
    if os.name == "posix":
        fd = os.open(work, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    monitor()


def restart(work, stream, anchor, key, budget, page, started):
    path = work / "checkpoint"
    require(path.stat().st_size <= RECORD, "Oversized checkpoint")
    body = json.loads(path.read_bytes())
    mac = body.pop("mac")
    slot = body.get("slot", "index.db")
    require(
        hmac.compare_digest(mac, tag(key, body))
        and body["anchor"] == anchor["mac"]
        and body.get("merge_edges") is True
        and slot in ("index.db", "alternate.db")
        and body["index"] == checksum(work / slot)
        and body["budget"] == asdict(budget)
        and body["page"] == page,
        "Changed checkpoint, replay policy or index",
    )
    require(started >= body["sampled"], "Replay checkpoint clock changed")
    s = body["state"]
    s["elapsed"] += started - body["sampled"]
    require(s["elapsed"] <= budget.seconds, "Replay time budget")
    head = EMPTY
    for _ in range(s["cursor"]):
        head = extend(head, stream.readline(RECORD + 1))
    require(head == s["head"] and stream.tell() == s["offset"], "Changed replay prefix")
    s["previous"] = mac
    return s, slot


def replay(path, anchor, key, work, page=37, budget=Budget(), *, pause=None, resume=False):
    """A pause returns only a checkpoint. A stop never returns an acceptance."""
    started = monotonic()
    path, work = Path(path), Path(work)
    authenticate(path, key, anchor)
    require(nat(page) and 1 <= page <= 1024, "Invalid replay page")
    require(path.stat().st_size < budget.disk, "Replay disk budget")
    if not resume:
        work.mkdir(mode=0o700)
    with path.open("rb") as stream:
        slot = "index.db"
        if resume:
            s, prior = restart(work, stream, anchor, key, budget, page, started)
            # Never mutate the index owned by the last durable checkpoint.
            # Reuse only the inactive slot, including after a mid-copy crash.
            slot = "alternate.db" if prior == "index.db" else "index.db"
            for suffix in ("", "-journal", "-wal", "-shm"):
                (work / (slot + suffix)).unlink(missing_ok=True)
            (work / "pending").unlink(missing_ok=True)
            require(
                files_size(work) + path.stat().st_size + (work / prior).stat().st_size
                <= budget.disk,
                "Replay disk budget",
            )
            shutil.copyfile(work / prior, work / slot)
            with (work / slot).open("rb+") as copied:
                os.fsync(copied.fileno())
        else:
            s = initial()
        previous = s["elapsed"]
        db = sqlite3.connect(work / slot, isolation_level=None)
        try:
            db.execute("PRAGMA cache_size=-2048")
            db.execute("PRAGMA temp_store=FILE")
            db.execute("PRAGMA journal_mode=DELETE")
            available = (
                budget.disk - path.stat().st_size - files_size(work) + (work / slot).stat().st_size
            )
            db.execute(f"PRAGMA max_page_count={max(1, available // 4096)}")
            if not resume:
                db.executescript(SCHEMA)
            fold = Fold(db, s, anchor)

            def monitor():
                sampled = monotonic()
                s["elapsed"] = previous + (sampled - started)
                s["peak_rss"] = max(s["peak_rss"], resident())
                s["peak_disk"] = max(s["peak_disk"], files_size(work) + path.stat().st_size)
                require(s["elapsed"] <= budget.seconds, "Replay time budget")
                require(s["peak_rss"] <= budget.rss, "Replay memory budget")
                require(s["peak_disk"] <= budget.disk, "Replay disk budget")
                return sampled

            monitor()
            while s["cursor"] < anchor["count"]:
                db.execute("BEGIN")
                for _ in range(min(page, anchor["count"] - s["cursor"])):
                    line = stream.readline(RECORD + 1)
                    s["cursor"] += 1
                    fold.step(decode(line, s["cursor"]))
                    s["head"] = extend(s["head"], line)
                s["offset"] = stream.tell()
                monitor()
                db.commit()
                if pause is not None and pause <= s["cursor"] < anchor["count"]:
                    db.close()
                    checkpoint(work, anchor, key, s, budget, page, monitor, slot)
                    return dict(paused=True, cursor=s["cursor"])
            require(
                not stream.read(1) and s["phase"] == "done" and s["head"] == anchor["head"],
                "Wrong journal commitment or missing terminal event",
            )
            require(
                db.execute("SELECT count(*) FROM edge").fetchone()[0] == s["edges"]
                and db.execute("SELECT count(*) FROM vertex").fetchone()[0] == s["last"],
                "Incomplete disk traversal",
            )
            stale = db.execute("SELECT count(*) FROM vertex WHERE live=0").fetchone()[0]
            db.close()
            monitor()
            return dict(
                paused=False,
                stale=stale,
                accepted=not s["fault"],
                error=s["fault"],
                head=s["head"],
                edges=s["edges"],
                reads=s["leaves"],
                seconds=s["elapsed"],
                rss=s["peak_rss"],
                disk=s["peak_disk"],
            )
        finally:
            db.close()


def reference(path, anchor, key):
    """Independent finite specification. No SQLite, checkpoints or fold implementation."""
    from collections import deque

    path = Path(path)
    authenticate(path, key, anchor)
    head = EMPTY
    queue, claims, bad = deque(), {}, set()
    merges = {}
    count = edges = reads = docs = index = 0
    terminal = False
    tree = False
    with path.open("rb") as stream:

        def next_event():
            nonlocal index, head
            line = stream.readline(RECORD + 1)
            index += 1
            head = extend(head, line)
            return decode(line, index)

        while index < anchor["count"]:
            op, *args = next_event()
            if op == "file":
                require(not tree, "Late file")
                doc, size, expected = args
                docs += 1
                require(doc == docs and nat(doc) and nat(size), "Invalid occurrence")
                text = bytearray()
                while True:
                    action, uid, start, length, observed = next_event()
                    reads += 1
                    require(
                        action == "read"
                        and nat(uid)
                        and reads == uid
                        and nat(start)
                        and start == len(text)
                        and nat(length)
                        and (length or not size),
                        "Invalid ownership",
                    )
                    unit = bytearray()
                    while True:
                        channel, raw = next_event()
                        block = bytes.fromhex(raw)
                        require(
                            channel == "data"
                            and block.hex() == raw
                            and len(block) == min(CHUNK, length - len(unit)),
                            "Wrong payload size",
                        )
                        unit.extend(block)
                        if len(unit) == length:
                            break
                    require(digest(unit) == observed, "Wrong input payload")
                    text.extend(unit)
                    queue.append(uid)
                    if len(text) >= size:
                        break
                require(len(text) == size and digest(text) == expected, "Wrong original")
                count = reads
            elif op == "merge":
                node, kids = args
                require(
                    not claims
                    and not bad
                    and nat(node)
                    and node == count + 1
                    and kids
                    and len(kids) <= len(queue)
                    and all(nat(k) and k == queue.popleft() for k in kids),
                    "Missing or reordered handoff",
                )
                tree = True
                merges[node] = set(kids)
                edges += len(kids)
                count = node
                queue.append(node)
            elif op == "claim":
                node, parents = args
                require(len(queue) == 1, "Incomplete terminal handoff")
                require(
                    tree
                    and not bad
                    and nat(node)
                    and node == count + 1
                    and parents
                    and parents[-1] == count
                    and all(nat(p) and 1 <= p <= count for p in parents)
                    and len(parents) == len(set(parents)),
                    "Missing, stale or cyclic premise",
                )
                claims[node] = set(parents)
                edges += len(parents)
                count = node
            elif op == "invalidate":
                require(
                    claims and len(args) == 1 and nat(args[0]) and 0 < args[0] <= count,
                    "Unknown invalidation",
                )
                bad.add(args[0])
            elif op == "end":
                root, decision, output = args
                require(
                    index == anchor["count"]
                    and tree
                    and list(queue) == [root]
                    and nat(root)
                    and nat(decision)
                    and decision == count
                    and output == anchor["candidate"]
                    and (anchor["mode"] == "delivery" or claims),
                    "Incomplete terminal handoff",
                )
                terminal = True
            else:
                raise ValueError("Unknown event or invalid event shape")
        require(
            terminal and not stream.read(1) and head == anchor["head"],
            "Wrong journal commitment or missing terminal event",
        )
    for node, parents in (merges | claims).items():
        if not bad.isdisjoint(parents):
            bad.add(node)
    return dict(
        stale=len(bad),
        accepted=not bad,
        error="Stale support" if bad else "",
        head=head,
        edges=edges,
        reads=reads,
    )
