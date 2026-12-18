"""Compile a controlled policy in unordered text into ordinary finite rule jobs.

Words naming tests, subjects and destinations are data. The grammar, including
the closed collection of alternatives, is the semantic assumption.
"""

from dataclasses import dataclass
import json
import re

from . import task_rules
from .task_graph import _json, require
from .task_work import Limits

_COUNTS = dict(one=1, two=2, three=3, four=4, five=5, six=6)
_QUESTION = re.compile(
    r"Use edition ([1-9][0-9]*)\. (All|At least one of) (\w+) tests must pass\. "
    r"Which (\w+) is authorized for the (\w+)\? A destination must accept its class\. "
    r"Cite all tests and (both|all) acceptance rules\."
)
_ELIGIBLE = re.compile(r"Is the (\w+) eligible under these same conditions\? Justify each result\.")
_TEST = re.compile(r"Test (\w+) starts at (\w+)\.")
_ACCEPTS = re.compile(r"(\w+) accepts only the class at (\w+)\.")
_NEXT = re.compile(r"(\w+) leads to (\w+)\.")
_ENTRY = re.compile(r" Edition ([1-9][0-9]*) classifies the (\w+) as (\w+)\.")


@dataclass(frozen=True)
class Result:
    status: str
    destinations: tuple
    eligible: bool | None
    failed: tuple
    evidence: tuple


def compile_decision(parts):
    """Use exact source intervals. Unknown clauses invalidate the interpretation."""
    query = eligibility = register = None
    tests, options, steps = {}, {}, {}

    for i, text in enumerate(parts):
        require(type(text) is str and text.isascii() and text, "Expected ASCII policy text")
        if match := _QUESTION.fullmatch(text):
            require(query is None, "Multiple decision questions")
            query = (i, match)
            continue
        if match := _ELIGIBLE.fullmatch(text):
            require(eligibility is None, "Multiple eligibility questions")
            eligibility = (i, match)
            continue
        if text.startswith("Class register."):
            require(register is None, "Multiple class registers")
            register = (i, text)
            continue
        header, *lines = text.split("\n")
        test = _TEST.fullmatch(header)
        start = test or _ACCEPTS.fullmatch(header)
        require(start and lines, "Unknown or incomplete clause")
        group = tests if test else options
        label, first = start.groups()
        require(label not in group, "Repeated policy label")
        path = f"path{i}"
        table, links = [], {}
        offset = len(header) + 1
        for line in lines:
            edge = _NEXT.fullmatch(line)
            require(edge and edge[1] not in links, "Expected a functional table")
            links[edge[1]] = edge[2]
            table.append([(i, offset + edge.start(j), offset + edge.end(j)) for j in (1, 2)])
            offset += len(line) + 1
        require(first in links, "Missing starting row")
        # Test tables have a closed vocabulary. Classes are declared by
        # their terminal names and can differ between applications.
        terminals = set(links.values()) - links.keys()
        if test:
            require(terminals <= {"passed", "failed"}, "Unknown test result")
        else:
            require(all(t[0].isalpha() for t in terminals), "Unknown class label")
        steps[path] = ("path", (i, *start.span(2)), table)
        group[label] = i
        if test:
            steps[f"test{i}"] = ("is", path, "passed")
        else:
            steps[f"name{i}"] = ("field", (i, *start.span(1)))

    require(query and eligibility and options, "Missing decision obligations")
    index, question = query
    other, follow = eligibility
    edition, mode, count, _, subject, quantifier = question.groups()
    require(subject == follow[1], "Different subjects")
    expected = _COUNTS.get(count)
    if count.isdecimal() and not count.startswith("0"):
        expected = int(count)
    require(tests and len(tests) == expected, "Incomplete test inventory")
    require(quantifier == "all" or len(options) == 2, "Expected two alternatives")
    rows = []
    if register:
        n, text = register
        pos = len("Class register.")
        while pos < len(text):
            entry = _ENTRY.match(text, pos)
            require(entry and entry[2] == subject, "Invalid classification")
            rows.append([(n, *entry.span(1)), (n, *entry.span(3))])
            pos = entry.end()
    steps["class"] = ("unique", edition, rows, [])
    steps["conditions"] = ("all" if mode == "All" else "any", *(f"test{i}" for i in tests.values()))
    for i in options.values():
        steps[f"match{i}"] = ("equal", f"path{i}", "class")
        steps[f"allow{i}"] = ("all", "conditions", f"match{i}")
        steps[f"pick{i}"] = ("when", f"allow{i}", f"name{i}")
    steps["destinations"] = ("choices", *(f"pick{i}" for i in options.values()))
    steps["eligible"] = ("any", *(f"allow{i}" for i in options.values()))
    outputs = {
        "destinations": (index, 0, len(parts[index])),
        "eligible": (other, 0, len(parts[other])),
    }
    return steps, outputs, tests


class DecisionRun:
    def __init__(self, queue, tests):
        self.queue, self.graph, self.tests = queue, queue.graph, tests

    def solve(self, *, lookup=None, worker=None):
        require(lookup is None or worker is None, "Choose one worker strategy")
        if worker is not None:
            worker.bind(self.graph)
            self.queue.run(worker)
            return self.result()
        if lookup is not None:
            lookup.bind(self.graph)
        self.queue.run(lambda frame: task_rules.propose(frame, lookup=lookup))
        return self.result()

    def explain(self):
        """Reopen the originals and show the evidence for both conclusions."""
        return self._checked()[1]

    def result(self):
        return self._checked()[0]

    def _checked(self):
        from .task_explain import verify_decision

        result = self._evaluate()
        return result, verify_decision(self.graph, result)

    def _evaluate(self):
        report = self.queue.inspect()
        require(report.status == "complete", f"Unfinished decision: {report.status} {report.gaps}")
        choices = report.answers["@output:destinations"]
        allowed = report.answers["@output:eligible"]
        require(choices["kind"] == allowed["kind"], "Inconsistent decision")
        evidence = tuple(self.graph.sources())[1:]
        if choices["kind"] != "ok":
            return Result(choices["kind"], (), None, (), evidence)
        destinations = tuple(sorted(choices["value"]))
        require(bool(destinations) is allowed["value"], "Incompatible results")
        failed = tuple(
            sorted(label for label, i in self.tests.items() if f"test{i}" in allowed["failed"])
        )
        status = "authorized" if destinations else "failed" if failed else "no match"
        return Result(status, destinations, allowed["value"], failed, evidence)


def stage(client, parts, *, project, limits=Limits(context=8192, reply=2048), **options):
    parts = tuple(parts)
    steps, outputs, tests = compile_decision(parts)
    docs = [("clause", text.encode()) for text in parts]
    return DecisionRun(
        task_rules.stage(client, docs, steps, outputs, project=project, limits=limits, **options),
        tests,
    )


def open_decision(graph):
    sources = iter(graph.sources())
    spec = json.loads(b"".join(graph.stream(next(sources))))
    steps, outputs, tests = compile_decision(
        tuple(b"".join(graph.stream(r)).decode() for r in sources)
    )
    require(
        _json([steps, outputs]) == _json([spec["steps"], spec["outputs"]]), "Wrong decision plan"
    )
    return DecisionRun(task_rules.reopen(graph), tests)
