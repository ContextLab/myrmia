"""Independent checks of normalized plan, split, browser and installation records.

The collector supplies actual observed values, including all committed events
and tool installations. These checks never act on a worker's declared score.
"""

from dataclasses import asdict, dataclass

from .task_matrix import check, data


@dataclass(frozen=True)
class Query:
    start: str
    quantifier: str
    binder: str
    unit: str
    steps: tuple


@dataclass(frozen=True)
class Path:
    start: str
    quantifier: str
    binder: str
    unit: str
    tree: tuple
    answer: tuple


def path(goal, answer, observed):
    """Compare a composition tree to the independent ordered, scoped relation."""
    stack = [observed.tree]
    leaves = []
    while stack:
        node = stack.pop()
        check(type(node) is tuple and len(node) == 3, "malformed plan")
        op, a, b = node
        if op == "edge":
            leaves.append((a, b))
        else:
            check(op == ("join", "target", "source"), "wrong witness binding")
            stack.extend((b, a))
    actual = Query(
        observed.start, observed.quantifier, observed.binder, observed.unit, tuple(leaves)
    )
    check(data(asdict(actual)) == data(asdict(goal)), "changed relation")
    check(data(observed.answer) == data(answer), "wrong result")


@dataclass(frozen=True)
class Fit:
    difficulty: int
    available: int
    prompt: int
    window: int
    reserve: int
    covered: bool


def route(key, observed):
    """Labelled controls admit exactly one task and/or object split when required."""
    if not key.covered:
        check(observed == ("unavailable",), "missing capability")
        return
    splits = []
    if key.difficulty > key.available:
        splits.append("task")
    if key.prompt + key.reserve + 8 > key.window:
        splits.append("object")
    check(type(observed) is tuple and sorted(observed) == sorted(splits), "wrong route")


@dataclass(frozen=True)
class Screen:
    size: tuple
    tasks: str
    objects: str
    nodes: tuple
    links: tuple
    labels: tuple
    body: bytes
    markdown: tuple


@dataclass(frozen=True)
class Observation:
    snapshot: Screen
    updates: tuple
    reconnect: tuple
    current: int
    rendered: int
    leaked: int
    unreachable: int
    unsafe: int
    download: bytes


def board(expected, end, observed):
    """Follow one complete event sequence with one forced reconnect."""
    check(expected.size in ((1440, 900), (390, 844)) and type(end) is int and end >= 2)
    check(
        type(observed.snapshot) is Screen
        and observed.snapshot == expected
        and type(observed.snapshot.body) is bytes
        and type(observed.download) is bytes
        and observed.download == expected.body,
        "wrong view or download",
    )
    pages = observed.updates
    check(
        len(pages) == 2
        and all(pages)
        and data([i for page in pages for i in page]) == data(list(range(1, end + 1)))
        and data(observed.reconnect) == data((pages[0][-1], pages[1][0])),
        "broken reconnect",
    )
    check(
        data(
            (
                observed.current,
                observed.rendered,
                observed.leaked,
                observed.unreachable,
                observed.unsafe,
            )
        )
        == data((end, end, 0, 0, 0)),
        "unsafe or stale view",
    )


@dataclass(frozen=True)
class Package:
    kind: str
    isolated: bool
    source: str
    loaded: str
    attempts: tuple
    failures: int
    skipped: int


def package(kind, identity, installed, observed):
    """Check normalized runtime digest and ordered on-demand install observations."""
    check(kind in ("sdist", "wheel") and type(installed) is bool and identity)
    actions = (("import", 0), ("first-request", int(not installed)), ("second-request", 0))
    expected = Package(kind, True, identity, identity, actions, 0, 0)
    check(data(asdict(observed)) == data(asdict(expected)), "wrong installation history")


def finite(subjects, occurrences, observed):
    """Evaluate a finite relation by flat enumeration, retaining original positions.

    Every subject must have some target vs one target shared by every subject.
    Set answers are sorted. All ties are reported by original occurrence ID.
    """
    check(type(subjects) is tuple and subjects and type(occurrences) is tuple)
    check(all(a in subjects and type(score) is int for a, _, score in occurrences))
    grouped = [{b for a, b, _ in occurrences if a == subject} for subject in subjects]
    union = sorted(set.union(*grouped))
    shared = sorted(set.intersection(*grouped))
    maximum = None
    if occurrences:
        score = max(v for _, _, v in occurrences)
        maximum = (score, tuple(i for i, (_, _, v) in enumerate(occurrences) if score == v))
    expected = dict(
        union=union,
        intersection=shared,
        every_some=all(grouped),
        some_every=bool(shared),
        ordered=[b for _, b, _ in occurrences],
        maximum=maximum,
    )
    check(data(expected) == data(observed), "wrong finite result or witness")
