"""Finite relational goals, automatic splitting and independent witness replay.

Trusted inputs are the original goal and ordered pages of grounded facts.
No worker prediction supplies the denotation of a goal. Identifiers are
opaque nonempty text or nonnegative integers, never coerced between types.
"""

from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256

from .task_graph import require, _json

MODES = ("all", "ordered", "count", "every_some", "some_every", "maximum", "rank")


@dataclass(frozen=True)
class Goal:
    start: int | str
    relation: tuple
    mode: str = "all"
    binder: str = "target"
    unit: str = "entity"
    domain: tuple = ()
    scores: tuple = ()


@dataclass(frozen=True)
class Plan:
    contract: tuple
    # Postorder instruction stream, with explicit child ordinals.
    rules: tuple


@dataclass(frozen=True)
class Step:
    rule: int
    subject: int | str
    parents: tuple
    evidence: tuple
    values: tuple


@dataclass(frozen=True)
class Answer:
    seal: str
    plan: Plan
    steps: tuple
    roots: tuple
    answer: object


def _label(x):
    return type(x) is str and bool(x.strip()) or type(x) is int and 0 <= x < 2**256


def _same(left, right):
    if type(left) is not type(right):
        return False
    if type(left) in (tuple, list):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return type(left) in (str, int, bool, type(None)) and left == right


def _contract(goal):
    require(
        type(goal) is Goal
        and _label(goal.start)
        and type(goal.mode) is str
        and goal.mode in MODES
        and all(type(x) is str and x.strip() for x in (goal.unit, goal.binder)),
        "Invalid goal contract",
    )
    require(
        type(goal.domain) is tuple
        and all(map(_label, goal.domain))
        and len(set(goal.domain)) == len(goal.domain)
        and bool(goal.domain) == (goal.mode in ("every_some", "some_every")),
        "Expected an explicit quantifier domain",
    )
    require(
        type(goal.scores) is tuple
        and all(
            type(pair) is tuple and len(pair) == 2 and _label(pair[0]) and type(pair[1]) is int
            for pair in goal.scores
        )
        and len(dict(goal.scores)) == len(goal.scores)
        and (not goal.scores or goal.mode in ("maximum", "rank")),
        "Invalid scores",
    )
    return (goal.start, goal.mode, goal.binder, goal.unit, goal.domain, goal.scores)


def _expand(items, style):
    require(items, "Empty relation")
    # Reassociate ordered paths, preserving the target-to-source binder.
    todo = [(0, len(items))]
    built = []
    while todo:
        a, b = todo.pop()
        if a < 0:
            r = built.pop()
            built.append(("via", "target", "source", built.pop(), r))
        elif a + 1 == b:
            built.append(items[a])
        else:
            mid = {"left": b - 1, "right": a + 1, "balanced": (a + b) // 2}[style]
            todo.extend([(-1, -1), (mid, b), (a, mid)])
    return built[0]


def _rule(op, args, children):
    require(
        type(op) is str
        and type(args) is tuple
        and type(children) is tuple
        and all(type(i) is int and i >= 0 for i in children),
        "Invalid operator",
    )
    if op == "edge":
        require(len(args) == 2 and all(map(_label, args)) and not children, "Invalid scoped atom")
    elif op == "filter":
        require(
            len(children) == 1 and all(map(_label, args)) and len(set(args)) == len(args),
            "Invalid filter",
        )
    else:
        require(
            op in ("via", "union", "both")
            and len(children) == 2
            and args == (("target", "source") if op == "via" else ()),
            "Wrong join or binder",
        )


def plan(goal, style="balanced"):
    """Split paths recursively. No answers or data are visible during planning."""
    header = _contract(goal)
    require(style in ("left", "right", "balanced"), "Unknown split")
    rules = []
    outputs = []
    todo = [(goal.relation, None)]
    while todo:
        term, finish = todo.pop()
        if finish is not None:
            op, args, n = finish
            children = tuple(outputs[-n:]) if n else ()
            if n:
                del outputs[-n:]
            _rule(op, args, children)
            outputs.append(len(rules))
            rules.append((op, args, children))
            continue
        require(type(term) is tuple and term, "Expected a relation")
        op, *parts = term
        require(type(op) is str, "Bad operator name")
        if op == "path":
            todo.append((_expand(parts, style), None))
            continue
        n = {"edge": 0, "via": 2, "both": 2, "union": 2, "filter": 1}.get(op)
        require(n is not None and len(parts) >= n, "Unknown or incomplete rule")
        args = tuple(parts[: len(parts) - n])
        if op == "filter":
            require(len(args) == 1, "Bad filter shape")
            args = args[0]
        todo.append((None, (op, args, n)))
        if n:
            todo.extend((child, None) for child in reversed(parts[-n:]))
    return Plan(header, tuple(rules))


def _canonical(p):
    """Normalize associative via nodes only. Preserve nesting of other operations."""
    require(type(p) is Plan and type(p.rules) is tuple and p.rules, "Missing plan")
    stack = []
    for index, rule in enumerate(p.rules):
        require(type(rule) is tuple and len(rule) == 3, "Malformed rule")
        op, args, kids = rule
        _rule(op, args, kids)
        if kids:
            require(tuple(stack[-len(kids) :]) == kids, "Missing, circular or reordered premises")
            del stack[-len(kids) :]
        stack.append(index)
    require(len(stack) == 1, "Unused subplan")
    result = []
    todo = [(stack[0], False)]
    while todo:
        i, inside_path = todo.pop()
        if i is None:
            result.append(None)
            continue
        op, args, kids = p.rules[i]
        if op != "via" or not inside_path:
            result.append((op, args))
            todo.append((None, False))
        todo.extend((k, op == "via") for k in reversed(kids))
    return result


def _requested(relation):
    """Walk input syntax independently of the split algorithm and instruction stack."""
    result = []
    todo = [(relation, False)]
    while todo:
        term, joined = todo.pop()
        if term is None:
            result.append(None)
            continue
        require(type(term) is tuple and term and type(term[0]) is str, "Invalid request")
        op = term[0]
        if op == "path":
            require(len(term) > 1, "Empty path")
            if len(term) == 2:
                todo.append((term[1], joined))
                continue
            op, args, children = "via", ("target", "source"), term[1:]
        elif op == "via":
            require(len(term) == 5 and _same(term[1:3], ("target", "source")), "Invalid binding")
            args, children = term[1:3], term[3:]
        elif op == "edge":
            require(len(term) == 3 and all(map(_label, term[1:])), "Invalid atom")
            args, children = term[1:], ()
        elif op == "filter":
            require(
                len(term) == 3
                and type(term[1]) is tuple
                and all(map(_label, term[1]))
                and len(set(term[1])) == len(term[1]),
                "Invalid filter",
            )
            args, children = term[1], term[2:]
        else:
            require(op in ("both", "union") and len(term) == 3, "Invalid operator")
            args, children = (), term[1:]
        if not joined or op != "via":
            result.append((op, args))
            todo.append((None, False))
        for child in reversed(children):
            require(child is not None, "Missing child")
            todo.append((child, op == "via"))
    return result


def validate(goal, p):
    header = _contract(goal)
    require(
        type(p) is Plan
        and _same(p.contract, header)
        and _same(_canonical(p), _requested(goal.relation)),
        "Plan changed the question",
    )
    return True


def _seal(pages, context):
    require(type(pages) is tuple and type(context) is str, "Expected frozen inputs")
    h = sha256(_json(["myrmia.facts.1", context]).encode())
    for page in pages:
        require(
            type(page) is tuple
            and all(type(f) is tuple and len(f) == 4 and all(map(_label, f)) for f in page),
            "Expected ordered fact occurrences",
        )
        h.update(b"\n")
        h.update(_json(page).encode())
    return h.hexdigest()


def _ordered(values):
    return tuple(sorted(set(values), key=lambda x: (type(x) is str, x)))


def _finish(goal, groups):
    mode = goal.mode
    if mode == "every_some":
        return all(groups)
    if mode == "some_every":
        return bool(set.intersection(*map(set, groups)))
    values = groups[0]
    if mode == "count":
        return len(values)
    if mode == "ordered":
        return values
    unique = _ordered(values)
    if mode == "all":
        return unique
    scores = dict(goal.scores)
    require(set(unique) <= scores.keys(), "Missing ranking witness")
    if mode == "rank":
        return tuple(sorted(unique, key=lambda y: -scores[y]))
    if not unique:
        return None
    best = max(scores[y] for y in unique)
    return (best, tuple(y for y in unique if scores[y] == best))


def execute(goal, pages, proposal=None, *, context="", lookup=None):
    """Run each dependent right branch at the actual intermediate witness."""
    p = plan(goal) if proposal is None else proposal
    validate(goal, p)
    seal = _seal(pages, context)
    steps = []
    done = {}
    root = len(p.rules) - 1
    subjects = goal.domain or (goal.start,)
    agenda = [(root, x) for x in reversed(subjects)]
    while agenda:
        key = agenda[-1]
        i, x = key
        if key in done:
            agenda.pop()
            continue
        op, args, kids = p.rules[i]
        facts = []
        refs = [(child, x) for child in kids[:1]]
        if op == "via" and refs[0] in done:
            refs.extend((kids[1], z) for z in steps[done[refs[0]]].values)
        elif op in ("both", "union"):
            refs.append((kids[1], x))
        pending = [k for k in refs if k not in done]
        if pending:
            agenda.extend(reversed(pending))
            continue
        ids = tuple(done[k] for k in refs)
        inputs = [steps[j].values for j in ids]
        if op == "edge":
            values = []
            for page, rows in enumerate(pages):
                lookup_key = (args[0], x, args[1])
                if lookup is None:
                    indices = (n for n, row in enumerate(rows) if row[:3] == lookup_key)
                else:
                    indices = lookup.select(lookup_key, rows, file=page + 1)
                for n in indices:
                    facts.append((page, n))
                    values.append(rows[n][-1])
        elif op == "via":
            values = [b for group in inputs[1:] for b in group]
        elif op == "both":
            allowed = set(inputs[1])
            values = [y for y in inputs[0] if y in allowed]
        elif op == "union":
            values = inputs[0] + inputs[1]
        else:
            values = [y for y in inputs[0] if y in args]
        done[key] = len(steps)
        steps.append(Step(i, x, ids, tuple(facts), tuple(values)))
        agenda.pop()
    roots = tuple(done[root, x] for x in subjects)
    return Answer(seal, p, tuple(steps), roots, _finish(goal, [steps[i].values for i in roots]))


def verify(goal, pages, answer, *, context=""):
    """Bottom-up replay. Rebuild exact premise IDs, exhaustive source hits and each result."""
    require(type(answer) is Answer and answer.seal == _seal(pages, context), "Originals changed")
    validate(goal, answer.plan)
    rules = answer.plan.rules
    require(type(answer.steps) is tuple and type(answer.roots) is tuple, "Missing steps")
    known = {}
    used = set()

    def lookup(i, x):
        require((i, x) in known, "Unverified or missing child")
        return known[i, x]

    for pos, step in enumerate(answer.steps):
        require(
            type(step) is Step
            and type(step.rule) is int
            and 0 <= step.rule < len(rules)
            and _label(step.subject)
            and (step.rule, step.subject) not in known,
            "Invalid execution",
        )
        op, args, kids = rules[step.rule]
        x = step.subject
        deps = []
        witnesses = []
        want = []
        if op == "edge":
            for a, page in enumerate(pages):
                for b, f in enumerate(page):
                    if f[:3] == (args[0], x, args[1]):
                        witnesses.append((a, b))
                        want.append(f[-1])
        else:
            left = lookup(kids[0], x)
            deps.append(left)
            xs = answer.steps[left].values
            if op == "via":
                for z in xs:
                    right = lookup(kids[1], z)
                    deps.append(right)
                    want.extend(answer.steps[right].values)
            elif op == "filter":
                want.extend(item for item in xs if item in args)
            else:
                right = lookup(kids[1], x)
                deps.append(right)
                ys = answer.steps[right].values
                if op == "union":
                    want.extend((*xs, *ys))
                else:
                    want.extend(y for y in xs if y in ys)
        require(
            type(step.values) is tuple
            and _same(
                (tuple(deps), tuple(witnesses), tuple(want)),
                (step.parents, step.evidence, step.values),
            ),
            "Wrong premise, citation or result",
        )
        used.update(deps)
        known[step.rule, x] = pos
    roots = tuple(lookup(len(rules) - 1, x) for x in (goal.domain or (goal.start,)))
    require(
        _same(roots, answer.roots) and used.union(roots) == set(range(len(known))),
        "Changed root or extra steps",
    )
    _projection(goal, [answer.steps[i].values for i in roots], answer.answer)
    return True


def _projection(goal, rows, reported):
    """Check conditions on the published value without invoking the producer."""
    mode = goal.mode
    first = rows[0]
    if mode == "every_some":
        expected = not any(len(row) == 0 for row in rows)
    elif mode == "some_every":
        expected = any(all(v in row for row in rows[1:]) for v in first)
    elif mode == "ordered":
        expected = first
    elif mode == "count":
        expected = len(first)
    elif mode == "maximum" and not first:
        expected = None
    else:
        scores = dict(goal.scores)
        found = set(first)
        if mode in ("maximum", "rank"):
            require(found <= scores.keys(), "Unscored candidate")
        if mode == "maximum":
            require(
                type(reported) is tuple and len(reported) == 2 and type(reported[0]) is int,
                "Missing maximum",
            )
            bound = reported[0]
            require(all(scores[v] <= bound for v in found), "Nonmaximal bound")
            found = {v for v in found if scores[v] == bound}
            require(found, "No extremal witness")

        def key(v):
            return (-scores[v] if mode == "rank" else 0, int(isinstance(v, str)), v)

        expected = tuple(sorted(found, key=key))
        if mode == "maximum":
            expected = (bound, expected)
    require(_same(reported, expected), "Wrong projection")


@dataclass(frozen=True)
class Proof:
    source: str
    symbols: tuple
    version: str


def _specialize(goal, pages, answer, context, *, extra_labels=()):
    from pathlib import Path
    from .lean import VERSION
    from .task_query import instruction

    verify(goal, pages, answer, context=context)
    template = Path(__file__).with_name("TaskLogic.lean").read_bytes()
    require(
        sha256(template).hexdigest()
        == "4f1d34d2098a9f9facbb226ef532717195872fcb74f9fd359908d186ec0cc050",
        "Changed kernel declarations",
    )
    labels = {*extra_labels, goal.start, goal.binder, goal.unit, *goal.domain, *dict(goal.scores)}
    for page in pages:
        for fact in page:
            labels.update(fact)
    for op, args, _ in answer.plan.rules:
        if op != "via":
            labels.update(args)
    symbols = _ordered(labels)
    index = {label: str(i) for i, label in enumerate(symbols)}

    def ids(xs):
        return "[" + ",".join(index[x] for x in xs) + "]"

    def facts(rows):
        return "[" + ",".join("⟨" + ",".join(index[x] for x in f) + "⟩" for f in rows) + "]"

    def tree(group):
        if len(group) < 2:
            return "(.leaf " + facts(group[0] if group else ()) + ")"
        n = len(group) // 2
        return "(.split " + tree(group[:n]) + " " + tree(group[n:]) + ")"

    def render(op, args, children):
        if op == "edge":
            return f"(.edge {index[args[0]]} {index[args[1]]})"
        if op == "filter":
            return f"(.keep {ids(args)} {children[0]})"
        return f"(.{op} {children[0]} {children[1]})"

    # Separate direct interpretation of the caller's syntax, including paths.
    def requested(term):
        pieces = []
        pending = [term]
        while pending:
            node = pending.pop()
            if type(node) is str:
                pieces.append(node)
                continue
            op, *rest = node
            if op == "edge":
                pieces.append(render(op, rest, []))
            elif op == "path":
                pieces.append("(.via " * (len(rest) - 1))
                for child in reversed(rest[1:]):
                    pending.extend([")", child, " "])
                pending.append(rest[0])
            elif op == "filter":
                pieces.append(f"(.keep {ids(rest[0])} ")
                pending.extend([")", rest[1]])
            else:
                pieces.append(f"(.{op} ")
                pending.extend([")", rest[-1], " ", rest[-2]])
        return "".join(pieces)

    stack = []
    for op, args, kids in answer.plan.rules:
        children = [stack.pop() for k in kids][::-1]
        stack.append(render(op, args, children))
    value = answer.answer
    mode = {"every_some": "everySome", "some_every": "someEvery"}.get(goal.mode, goal.mode)
    if type(value) is bool:
        result = ".truth " + str(value).lower()
    elif type(value) is int:
        result = ".size " + str(value)
    elif value is None:
        result = ".missing"
    elif mode == "maximum":
        result = f".best ({value[0]}) {ids(value[1])}"
    else:
        result = ".ids " + ids(value)
    scores = "[" + ",".join(f"({index[x]}, {y})" for x, y in goal.scores) + "]"
    binding = int(
        sha256(
            _json(
                [
                    instruction(goal),
                    symbols,
                    answer.seal,
                    answer.plan.rules,
                    [tuple(vars(s).values()) for s in answer.steps],
                    answer.roots,
                    value,
                ]
            ).encode()
        ).hexdigest(),
        16,
    )
    original = requested(goal.relation)
    # Definitional equality can expand the entire evaluator for unrelated tree shapes.
    match_plan = "rfl" if original == stack[0] else "simp only [specification, chosen, run, assoc]"
    code = (
        template.decode()
        + f"""
namespace Myrmia
set_option maxHeartbeats 4000000
set_option maxRecDepth 8192
def original : List Fact := {facts(f for page in pages for f in page)}
def partition : Pages := {tree(pages)}
def specification : Contract := ⟨{original}, {index[goal.start]}, .{mode},
  {index[goal.binder]}, {index[goal.unit]}, {ids(goal.domain)}, {scores}, {binding}⟩
def chosen : Task := {stack[0]}
def published : Value := {result}
theorem certified : Solves specification original partition chosen published := by
  apply solves
  · rfl
  · intro fs
    {match_plan}
  · decide +kernel
#print axioms assoc
#print axioms decomposition
#print axioms boundToOriginal
#print axioms solves
#print axioms certified
end Myrmia
"""
    )
    return Proof(code, symbols, VERSION)


def _kernel(proof, install, *, extra_theorems=()):
    import os
    import subprocess
    import tempfile
    from pathlib import Path
    from .lean import audit, toolchain

    exe = toolchain(install=install)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "TaskCheck.lean"
        path.write_text(proof.source, encoding="utf8")

        def run(*args):
            return subprocess.run(
                [*exe, *args],
                cwd=tmp,
                timeout=180,
                text=True,
                capture_output=True,
                env={k: v for k, v in os.environ.items() if not k.startswith("LEAN_")},
            )

        version = run("--version")
        require(
            version.returncode == 0 and "version " + proof.version + "," in version.stdout,
            "Wrong checker",
        )
        result = run("-DwarningAsError=true", "-M2048", "-s32768", str(path))
        require(result.returncode == 0, "Kernel rejected derivation or exceeded a limit")
        audit(
            result.stdout,
            ("assoc", "decomposition", "boundToOriginal", "solves", "certified", *extra_theorems),
        )


def prove(goal, pages, answer, *, context="", install=True):
    """Kernel-check only trusted generated syntax. Never run worker-supplied code."""
    proof = _specialize(goal, pages, answer, context)
    _kernel(proof, install)
    return proof


def check_proof(goal, pages, answer, proof, *, context="", install=True):
    expected = _specialize(goal, pages, answer, context)
    require(
        type(proof) is Proof and proof == expected and _same(proof.symbols, expected.symbols),
        "Proof differs from reconstructed statement or assumptions",
    )
    _kernel(expected, install)
    return True
