"""Public correctness fixtures and reference algorithms. No reader or study imports.

Only the numbered texts or explicitly selected scripted inputs cross the worker
boundary. Expectations, permutations, worlds and answer keys stay with the observer.
"""

from dataclasses import dataclass, replace
from hashlib import sha256
from itertools import product
import re
import json


def exact(originals, pages):
    """Reassemble accepted non-overlapping owned bytes in input occurrence order."""
    index = offset = 0
    for source, begin, data in pages:
        if type(source) is not int or type(begin) is not int or type(data) is not bytes:
            return False
        if (source, begin) != (index, offset) or index >= len(originals):
            return False
        original = originals[index]
        if not data and original or original[offset : offset + len(data)] != data:
            return False
        offset += len(data)
        if offset == len(original):
            index += 1
            offset = 0
    return index == len(originals)


def graph_cases():
    """Enumerate every world. Compute answer sets by simple flat set projection."""
    edges = tuple(product(range(2), repeat=3))
    singles = ((0,), (1,))
    queries = tuple((path,) for path in singles + tuple(product(range(2), repeat=2)))
    queries += tuple(product(singles, repeat=2)) + (((0, 1, 0),), ((0, 1), (1, 0)))
    for mask in range(256):
        facts = tuple(edge for i, edge in enumerate(edges) if mask & (1 << i))
        for start in range(2):
            for query in queries:
                answers = {0, 1}
                for path in query:
                    reachable = {start}
                    for step in path:
                        reachable = {b for a, r, b in facts if a in reachable and r == step}
                    answers.intersection_update(reachable)
                yield facts, start, query, tuple(sorted(answers))


@dataclass(frozen=True)
class Reading:
    wording: tuple
    goal: tuple
    edges: tuple
    targets: tuple


def readings():
    words = (
        "Return everyone reached from Ada by writing then editing in edition 1",
        "In edition 1, from Ada follow writing then editing and return every endpoint",
    )
    one = ("Ada", ("writing", 1), ("editing", 1))
    other = ("Ada", ("writing", 1), ("editing", 2))
    common = (("Ada", "writing", 1, "Ben"), ("Ben", "editing", 1, "Cal"))
    first = common + (("Ben", "editing", 2, "Cal"),)
    second = common + (("Ben", "editing", 2, "Dee"),)
    return (
        Reading(words, one, first, ("Cal",)),
        Reading(words, one, second, ("Cal",)),
        Reading(
            (
                "From Ada follow writing in edition 1 then editing in edition 2 and return every endpoint",
            ),
            other,
            second,
            ("Dee",),
        ),
    )


def relation(goal, edges):
    start, left, right = goal
    return tuple(
        sorted(
            {
                end
                for a, r, i, b in edges
                for c, s, j, end in edges
                if a == start and c == b and (r, i) == left and (s, j) == right
            }
        )
    )


def arithmetic(expression):
    """Independent recursive descent for small differential cases only."""
    tokens = iter(re.findall(r"[0-9]+|[^ \t\r\n\v\f]", expression))
    token = next(tokens, None)

    def advance():
        nonlocal token
        token = next(tokens, None)

    def value(precedence):
        current = token
        advance()
        if current == "(":
            number = value(0)
            if token != ")":
                raise ValueError("Missing closing delimiter")
            advance()
        elif current is not None and current.isascii() and current.isdigit():
            number = int(current)
        else:
            raise ValueError("Missing operand")
        while (priority := {"+": 1, "-": 1, "*": 2}.get(token, 0)) > precedence:
            op = token
            advance()
            operand = value(priority)
            number = (
                number + operand
                if op == "+"
                else number - operand
                if op == "-"
                else number * operand
            )
        return number

    result = value(0)
    if token is not None:
        raise ValueError("Unexpected token")
    return result


def deep_expressions():
    yield "(" * 1_000_000 + "10 - (12 - 9) * 2" + ")" * 1_000_000, 4
    # Each pair of frames maps x to 7 - (3 + x) = 4 - x. Even repeats cancel.
    yield "7-(3+(" * 10_000 + "29" + "))" * 10_000, 29


def _key(suite, world, item):
    return sha256(f"myrmia/task-graph/v1/{suite}/{world}/{item}".encode()).hexdigest()


def permute(rows, suite, world):
    return tuple(
        rows[i] for i in sorted(range(len(rows)), key=lambda j: (_key(suite, world, j), j))
    )


@dataclass(frozen=True)
class Dispatch:
    parts: tuple
    links: tuple
    starts: tuple
    glossary: tuple
    destinations: tuple
    answer: tuple
    reason: str
    support: tuple

    @property
    def gap(self):
        return (1, "classification") if self.reason == "missing" else None


def dispatch_cases(domain):
    """Two distinct applications with the same dependency structure."""
    subject, field, destinations, names = (
        ("shipment", "depot", ("East", "West"), ("inspection", "seal", "permit")),
        ("observation", "archive", ("Pine", "Cedar"), ("focus", "timing", "exposure")),
    )[domain]
    keys = ("A", "B") if not domain else ("solar", "lunar")
    for variant in range(8):
        glossary = (
            ((1, keys[1]),),
            ((1, keys[0]),),
            (),
            ((1, keys[0]), (1, keys[1])),
            ((1, keys[1]), (2, keys[0])),
        )[variant if variant < 5 else 0]
        outcomes = tuple("failed" if variant == i + 5 else "passed" for i in range(3)) + keys
        rules = (
            f"Use edition 1. All three tests must pass. Which {field} is authorized for the {subject}? "
            "A destination must accept its class. Cite all tests and both acceptance rules.",
            f"Is the {subject} eligible under these same conditions? Justify each result.",
        )
        parts = list(rules)
        links = []
        starts = []
        for index, terminal in enumerate(outcomes):
            root = names[index] if index < 3 else destinations[index - 3]
            ids = [_key(f"binding-{domain}", index, j)[:24] for j in range(40)]
            starts.append(ids[0])
            lines = [
                (f"Test {root} starts at " if index < 3 else f"{root} accepts only the class at ")
                + ids[0]
                + "."
            ]
            facts = []
            for side, last in enumerate(
                (
                    terminal,
                    ("failed" if terminal == "passed" else "passed")
                    if index < 3
                    else keys[4 - index],
                )
            ):
                chain = ids[side::2] + [last]
                for a, b in zip(chain, chain[1:]):
                    facts.append(f"{a} leads to {b}.")
                    links.append((index + 3, a, b))
            parts.append("\n".join(lines + list(permute(facts, f"rows-{domain}", index))))
        parts.append(
            "Class register. "
            + " ".join(
                f"Edition {edition} classifies the {subject} as {category}."
                for edition, category in glossary
            )
        )
        if not glossary:
            parts.pop()
        answer = (destinations[variant != 1], True)
        reason = "authorized"
        if variant in (2, 3):
            answer = (None, None)
            reason = "missing" if variant == 2 else "conflict"
        elif variant >= 5:
            answer = (None, False)
            reason = f"failed {variant - 2}"
        yield Dispatch(
            tuple(parts),
            tuple(links),
            tuple(starts),
            glossary,
            destinations,
            answer,
            reason,
            tuple(range(1, len(parts) + 1)),
        )


def _paths(case):
    """Enumerate simple paths, including shorter competitors if introduced."""
    for part, start in enumerate(case.starts, 3):
        pending = [(start, ())]
        paths = []
        while pending:
            node, prefix = pending.pop()
            if node in prefix:
                raise ValueError("Cycle in independent fixture")
            successors = [b for i, a, b in case.links if i == part and a == node]
            if successors:
                pending.extend((b, prefix + (node,)) for b in successors)
            else:
                paths.append((prefix, node))
        yield paths


def parse_dispatch(parts):
    """Recover the entire binding inventory from public text, without the answer key."""
    if len(parts) not in (7, 8):
        raise ValueError("Incomplete assignment")
    questions = re.fullmatch(
        r"Use edition 1\. All three tests must pass\. Which (depot|archive) is authorized for the "
        r"(shipment|observation)\? A destination must accept its class\. Cite all tests and both acceptance rules\.",
        parts[0],
    )
    if not questions:
        raise ValueError("Changed question")
    field, subject = questions.groups()
    choices = {
        ("depot", "shipment"): (("inspection", "seal", "permit"), ("East", "West"), ("A", "B")),
        ("archive", "observation"): (
            ("focus", "timing", "exposure"),
            ("Pine", "Cedar"),
            ("solar", "lunar"),
        ),
    }
    if (field, subject) not in choices or parts[
        1
    ] != f"Is the {subject} eligible under these same conditions? Justify each result.":
        raise ValueError("Changed eligibility")
    tests, dests, keys = choices[field, subject]
    starts = []
    links = []
    labels = set()
    for part, name in enumerate(tests + dests, 3):
        header, *facts = parts[part - 1].split("\n")
        prefix = f"Test {name} starts at " if part < 6 else f"{name} accepts only the class at "
        start = re.fullmatch(re.escape(prefix) + r"([0-9a-f]{24})\.", header)
        if not start or len(facts) != 40:
            raise ValueError("Missing binding")
        starts.append(start[1])
        options = keys if part >= 6 else ("failed", "passed")
        ends = []
        for row in facts:
            match = re.fullmatch(r"([0-9a-f]{24}) leads to ([a-zA-Z0-9]+)\.", row)
            if not match or match[1] in labels:
                raise ValueError("Malformed or duplicated binding")
            source, target = match.groups()
            labels.add(source)
            if target in options:
                ends.append(target)
            elif not re.fullmatch(r"[0-9a-f]{24}", target):
                raise ValueError("Invalid target")
            links.append((part, source, target))
        if len(ends) != 2:
            raise ValueError("Invalid terminal count")
    if len(parts) == 7:
        return tuple(starts), tuple(sorted(links)), (), dests
    if not parts[7].startswith("Class register. "):
        raise ValueError("Missing register")
    records = parts[7][len("Class register. ") :]
    glossary = []
    for record in records.split(". ") if records else []:
        match = re.fullmatch(
            r"Edition ([12]) classifies the " + subject + r" as (\w+)", record.removesuffix(".")
        )
        if not match or match[2] not in keys:
            raise ValueError("Invalid classification")
        glossary.append((int(match[1]), match[2]))
    if records != " ".join(
        f"Edition {i} classifies the {subject} as {key}." for i, key in glossary
    ):
        raise ValueError("Malformed register")
    return tuple(starts), tuple(sorted(links)), tuple(glossary), dests


def routes(case):
    return tuple(tuple(choices) for choices in _paths(case))


def counterfactuals(case):
    """Alter each consumed mapping separately, redirecting it to the opposing branch."""
    for part, options in enumerate(routes(case), 3):
        ((ids, terminal),) = options
        others = {a: b for i, a, b in case.links if i == part and a not in ids}
        roots = set(others) - set(others.values())
        if len(roots) != 1:
            raise ValueError("Alternative must have a unique start")
        foil = roots.pop()
        for a, b in zip(ids, ids[1:] + (terminal,)):
            target = others.pop(foil)
            parts = list(case.parts)
            parts[part - 1] = parts[part - 1].replace(
                f"{a} leads to {b}.", f"{a} leads to {target}."
            )
            links = tuple((i, x, target if x == a else y) for i, x, y in case.links)
            yield replace(case, parts=tuple(parts), links=links)
            foil = target
        if others or foil == terminal:
            raise ValueError("Alternative must have opposite outcome")


def _same(left, right):
    # Python equality accepts True for 1 and False for 0.
    return json.dumps(left, allow_nan=False) == json.dumps(right, allow_nan=False)


def _from_text(case):
    starts, links, glossary, destinations = parse_dispatch(case.parts)
    if not _same(
        (starts, links, glossary, destinations),
        (case.starts, tuple(sorted(case.links)), case.glossary, case.destinations),
    ):
        raise ValueError("Text disagrees with binding inventory")
    return replace(case, starts=starts, links=links, glossary=glossary, destinations=destinations)


def dispatch_oracle(case):
    case = _from_text(case)
    links = list(_paths(case))
    if len(links) != 5 or any(len(p) != 1 for p in links):
        raise ValueError("Ambiguous chain")
    values = [p[0][1] for p in links]
    if any(v not in ("passed", "failed") for v in values[:3]):
        raise ValueError("Broken test binding")
    keys = ("A", "B") if case.destinations == ("East", "West") else ("solar", "lunar")
    if any(v not in keys for v in values[3:]):
        raise ValueError("Broken acceptance binding")
    current = {category for version, category in case.glossary if version == 1}
    if not current:
        return (None, None), "missing"
    if len(current) > 1:
        return (None, None), "conflict"
    if "failed" in values[:3]:
        return (None, False), f"failed {3 + values.index('failed')}"
    matches = [name for name, key in zip(case.destinations, values[3:]) if key in current]
    if not matches:
        return (None, False), "no accepting destination"
    if len(matches) > 1:
        return (None, True), "multiple destinations"
    return (matches[0], True), "authorized"


def verify_chains(case, count, window):
    try:
        if not _same(dispatch_oracle(case), (case.answer, case.reason)) or not _same(
            case.support, tuple(range(1, len(case.parts) + 1))
        ):
            return False
        original = routes(_from_text(case))
        # Validate the full fixture even when an early blocker decides the answer.
        keys = ("A", "B") if case.destinations == ("East", "West") else ("solar", "lunar")
        terminals = tuple(paths[0][1] for paths in original)
        failed = [f"failed {i}" for i, x in enumerate(terminals[:3], 3) if x == "failed"]
        if terminals[3:] != keys or failed != (
            [case.reason] if case.reason.startswith("failed ") else []
        ):
            return False
        if any(len(paths[0][0]) != 20 for paths in original):
            return False
        legal_registers = {
            "missing": [()],
            "conflict": [((1, keys[0]), (1, keys[1]))],
            "authorized": [((1, keys[0]),), ((1, keys[1]),), ((1, keys[1]), (2, keys[0]))],
        }
        if case.glossary not in legal_registers.get(case.reason, [((1, keys[1]),)]):
            return False
        if len(case.parts) != (7 if case.reason == "missing" else 8):
            return False
        for alt in counterfactuals(case):
            changed = routes(_from_text(alt))
            if sum(a[0][1] != b[0][1] for a, b in zip(original, changed)) != 1:
                return False
            if case.reason == "authorized" and dispatch_oracle(alt) == (case.answer, case.reason):
                return False
    except (IndexError, KeyError, ValueError, TypeError):
        return False
    all_paths = list(_paths(case))
    if len(all_paths) != 5 or any(len(options) != 1 for options in all_paths):
        return False
    labels = [item for paths in all_paths for item in paths[0][0]]
    length = count(" ".join(labels))
    return (
        len(set(labels)) == len(labels) == 100
        and type(length) is int
        and type(window) is int
        and length > window > 0
    )


ORDER = ("specification", "alternatives", "probes", "assessment", "route", "candidate", "verified")


def example_history(version=1):
    return [
        dict(stage=step, version=version, input=list(ORDER[:i])) for i, step in enumerate(ORDER)
    ]


def audit_history(events):
    if not events or len(events) % len(ORDER):
        raise ValueError("Incomplete order")
    for i, event in enumerate(events):
        version, step = divmod(i, len(ORDER))
        if set(event) != {"version", "input", "stage"}:
            raise ValueError("Unexpected event fields")
        if type(event["version"]) is not int or event["version"] != version + 1:
            raise ValueError("Changed version")
        if event["stage"] != ORDER[step] or event["input"] != list(ORDER[:step]):
            raise ValueError("Pre-answer order")


class Script:
    """Fault injector used only by synthetic tests with known local keys."""

    def __init__(self, mode):
        self.mode = mode
        self.seen = []

    def __call__(self, prompt, right, wrong):
        self.seen.append(prompt)
        return {
            "correct": {"answer": right},
            "wrong": {"answer": wrong},
            "echo": {"answer": prompt},
            "abstain": {"abstain": True},
            "overconfident": {"answer": wrong, "confidence": 1},
        }[self.mode]
