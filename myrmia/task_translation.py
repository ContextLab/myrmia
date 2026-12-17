"""Reconstruct the declaration stream and bind its meaning to a Lean certificate."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from . import task_logic as logic
from .task_graph import require

THEOREMS = ("interpreted", "delivered")


def _validate(c):
    def identifier(value):
        return (
            type(value) is str
            and bool(value)
            and value[0].isalpha()
            and all(x.isalnum() for x in value)
        )

    def number(value):
        return type(value) is int and 0 < value < 10**76

    require(type(c.kind) is str and type(c.args) is tuple, "Malformed declaration")
    if c.kind == "query":
        who, edition, labels, scopes = c.args
        require(
            (who is None or identifier(who))
            and (edition is None or number(edition))
            and type(labels) is tuple
            and labels
            and all(map(identifier, labels))
            and type(scopes) is tuple
            and all(map(number, scopes)),
            "Invalid query tokens",
        )
    elif c.kind == "subject":
        require(len(c.args) == 1 and identifier(c.args[0]), "Invalid subject")
    else:
        arity = {"default": 1, "selection": 1, "choice": 2, "override": 2}
        require(
            arity.get(c.kind) == len(c.args) and all(map(number, c.args)),
            "Invalid edition directive",
        )


def _render(c):
    # Independent inverse of the clause parser. Each alternative here has
    # exactly the same typed declarations. Unknown bytes prohibit publication.
    args = c.args
    if c.kind != "query":
        yield {
            "subject": "Start at {}",
            "default": "Use edition {}",
            "override": "For step {} use edition {}",
            "choice": "Use either edition {} or edition {}",
            "selection": "The selected edition is {}",
        }[c.kind].format(*args)
        return
    who, edition, labels, scopes = args
    names = " then ".join(labels)
    if scopes:
        require(len(labels) == len(scopes) and who is not None and edition is None)
        names = " then ".join(f"{name} in edition {x}" for name, x in zip(labels, scopes))
    if who is None:
        require(edition is None)
        yield f"Follow {names} and return every endpoint"
    elif edition is None:
        yield f"From {who} follow {names} and return every endpoint"
    else:
        yield f"Return everyone reached from {who} by {names} in edition {edition}"
        yield f"In edition {edition}, from {who} follow {names} and return every endpoint"


def declarations(raw, spec):
    require(spec.status == "defined" and spec.goal is not None, "Expected a defined instruction")
    require(sha256(raw).hexdigest() == spec.digest, "Instruction changed")
    subjects, labels, defaults, choices, selections, overrides = [], [], [], [], [], []
    end = 0
    explicit = False
    for i, c in enumerate(spec.clauses):
        _validate(c)
        require(
            type(c.begin) is int and type(c.end) is int and 0 <= end <= c.begin < c.end <= len(raw)
        )
        require(raw[end : c.begin].strip() == (b"." if i else b""), "Unassigned bytes")
        require(raw[c.begin : c.end] in (v.encode() for v in _render(c)), "Changed declaration")
        end = c.end
        if c.kind == "query":
            require(not labels)
            subject, edition, names, scopes = c.args
            explicit = bool(scopes)
            labels.extend(names)
            if subject is not None:
                subjects.append(subject)
            if edition is not None:
                defaults.append(edition)
            overrides.extend(enumerate(scopes, 1))
        elif c.kind == "choice":
            choices.append(c.args)
        elif c.kind == "override":
            overrides.append(c.args)
        else:
            {"subject": subjects, "default": defaults, "selection": selections}[c.kind].extend(
                c.args
            )
    require(labels and raw[end:].strip() in (b"", b"."), "Unassigned suffix")

    # The grammar distinguishes fully scoped steps from independent edits.
    # They lower to the same relation only after checking admissibility.
    require(not explicit or not (defaults or choices), "Explicit scopes preclude defaults")
    if choices:
        fixed = {i for i, _ in overrides}
        require(any(i not in fixed for i in range(1, len(labels) + 1)), "Unused edition choice")

    # Declarations constrain a value by equality. Repeating an equality
    # has no effect. Never deduplicate ordered path steps or original facts.
    def distinct(rows):
        return list(dict.fromkeys(rows))

    return (
        distinct(subjects),
        labels,
        distinct(defaults),
        distinct(choices),
        distinct(selections),
        distinct(overrides),
    )


def certificate(raw, spec, pages, answer, key):
    subjects, labels, defaults, choices, selections, overrides = declarations(raw, spec)
    extras = ["target", "entity", *subjects, *labels, *defaults, *selections]
    extras.extend(x for pair in choices for x in pair)
    extras.extend(x for _, x in overrides)
    proof = logic._specialize(spec.goal, pages, answer, key, extra_labels=extras)
    template = Path(__file__).with_name("EditionLogic.lean").read_bytes()
    require(
        sha256(template).hexdigest()
        == "904e5ce90ccfb86cffefe3868ad8108ece35943bb52392d39de0fc81442de6ed",
        "Changed translation checker",
    )
    index = {label: i for i, label in enumerate(proof.symbols)}

    def ids(xs):
        return [index[x] for x in xs]

    pairs = [(index[a], index[b]) for a, b in choices]
    edits = [(i, index[x]) for i, x in overrides]
    # Only generated lists of natural numbers and pairs enter the template.
    source = (
        proof.source
        + template.decode()
        + f"""
namespace Myrmia
def declarations : Editions :=
  ⟨{ids(subjects)}, {ids(labels)}, {ids(defaults)}, {pairs}, {ids(selections)}, {edits}⟩
def issued : Option Contract :=
  declarations.compile {index["target"]} {index["entity"]} specification.binding
theorem interpreted : issued = some specification := by rfl
theorem delivered : ∃ request, issued = some request ∧
    Solves request original partition chosen published :=
  ⟨specification, interpreted, certified⟩
#print axioms interpreted
#print axioms delivered
end Myrmia
"""
    )
    return replace(proof, source=source)
