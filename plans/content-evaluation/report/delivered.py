"""Locate quotations inside originals actually delivered to the ordinary 4K writer."""

from myrmia.content_access import Range
from study import checked


def delivered(case, events, message):
    """Map byte intervals in one saved writer message to its ordered original entries."""
    (selection,) = (r for r in events if r["action"] == "ranges" and r["path"] == "answer")
    checked(selection["reminded"] and any(e["action"] == "skip_notes" for e in events))
    sources = case["sources"] + [["prompt", "User", case["request"]]]
    spans = []
    wire = message.encode()

    def include(index, start, end, position):
        kind, name, text = sources[index - 1]
        checked(1 <= index <= len(sources) and 0 <= start < end <= len(text.encode()))
        checked(text.encode()[start:end] == wire[position : position + end - start])
        spans.append(
            dict(entry=index, kind=kind, name=name, start=start, end=end, position=position)
        )

    tasks = [e for e in events if e["action"] == "task"]
    goal = (tasks[0]["text"] if tasks else case["request"]).encode()
    checked(wire.startswith(b"User goal\n" + goal) and wire.endswith(b"\n" + goal))
    for base in (len(b"User goal\n"), len(wire) - len(goal)):
        if tasks:
            (task,) = tasks
            offset = 0
            for item in task["slices"]:
                ref = Range(**item)
                checked(ref.ordinal == len(sources))
                piece = case["request"].encode()[ref.start : ref.end]
                where = goal.index(piece, offset)
                include(ref.ordinal, ref.start, ref.end, base + where)
                offset = where + len(piece)
        else:
            include(len(sources), 0, len(goal), base)
    offset = len(b"User goal\n") + len(goal)
    for i, row in enumerate(selection["ranges"]):
        ref = Range(**row)
        label = ref.label().encode()
        if i == 0:
            offset = wire.index(label, offset)
        checked(wire[offset:].startswith(label))
        offset += len(label)
        include(ref.ordinal, ref.start, ref.end, offset)
        checked((ref.kind, ref.name) == (spans[-1]["kind"], spans[-1]["name"][:96]))
        offset += ref.end - ref.start
    checked(offset <= len(wire) - len(goal))
    return sorted(spans, key=lambda s: s["position"])


def locate(attempt, quote):
    """Find literal matches in user inputs. Assistant text cannot establish an original."""
    checked(isinstance(quote, str) and quote.strip())
    prompt, part = attempt["prompt"].encode(), quote.encode()
    positions = []
    for ref in attempt["spans"]:
        if ref["kind"] not in ("prompt", "file"):
            continue
        start = ref["position"]
        stop = start + ref["end"] - ref["start"]
        at = prompt.find(part, start, stop)
        while at != -1:
            origin = ref["start"] + at - start
            positions.append(
                dict(
                    call=attempt["number"],
                    entry=ref["entry"],
                    kind=ref["kind"],
                    name=ref["name"],
                    message=at,
                    start=origin,
                    end=origin + len(part),
                )
            )
            at = prompt.find(part, at + 1, stop)
    checked(positions)
    return positions
