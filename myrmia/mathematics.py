"""Model-written, kernel-checked proofs over a small language of Nat goals.

Only validated expressions and tactics enter Lean. A failed attempt never extends
the local context. Proof scripts and checked statements are portable Lean source.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import secrets
import subprocess
from tempfile import TemporaryDirectory

from . import lean, ledger
from .native import require
from .native_worker import Worker

DEFINITIONS = """namespace Myrmia
def tri : Nat → Nat
  | 0 => 0
  | n+1 => tri n + (n+1)
def oddSum : Nat → Nat
  | 0 => 0
  | n+1 => oddSum n + (2*n+1)
"""

# The proof assistant never sees raw model text or arbitrary Lean commands.
TOKEN = re.compile(r"tri|oddSum|[a-z]|[0-9]{1,9}|[()+*\-<≤=]")
RULES = (
    "tri",
    "oddSum",
    "Nat.add_assoc",
    "Nat.add_comm",
    "Nat.mul_comm",
    "Nat.mul_succ",
    "Nat.succ_mul",
    "Nat.mul_add",
    "Nat.add_mul",
    "Nat.mul_assoc",
)
TACTICS = ("omega", "rfl", "ac_rfl", "assumption", "simp", "simp_all", "grind")


def natural(statement):
    """Recognize a relation between first-order Nat expressions. No declarations."""
    require(type(statement) is str and len(statement) <= 320, "Expected a short Nat proposition")
    tokens = statement.split()
    require(
        tokens and " ".join(tokens) == statement and all(TOKEN.fullmatch(t) for t in tokens),
        "Separate allowed math tokens with one space",
    )
    pos = 0

    def take():
        nonlocal pos
        require(pos < len(tokens), "Incomplete expression")
        pos += 1
        return tokens[pos - 1]

    def atom():
        t = take()
        if t == "(":
            expression()
            require(take() == ")", "Unbalanced parentheses")
        elif t in ("tri", "oddSum"):
            # A function takes a single variable here, never a compound Lean term.
            require(re.fullmatch("[a-z]", take()), "Expected a variable")
        else:
            require(re.fullmatch("[a-z]|0|[1-9][0-9]*", t), "Expected a natural number or variable")

    def expression():
        atom()
        while pos < len(tokens) and tokens[pos] in ("+", "-", "*"):
            take()
            atom()

    expression()
    require(take() in ("<", "≤", "="), "Expected a relation")
    expression()
    require(pos == len(tokens), "Unexpected term")
    return {t for t in tokens if len(t) == 1 and t.isalpha()}


@dataclass(frozen=True)
class Goal:
    conclusion: str
    premises: tuple[str, ...] = ()

    def declaration(self):
        require(type(self.premises) is tuple and len(self.premises) <= 16, "Too many premises")
        variables = set().union(*(natural(x) for x in (self.conclusion, *self.premises)))
        binders = "(" + " ".join(sorted(variables)) + " : Nat) " if variables else ""
        hypotheses = "".join(f"(h{i} : {p}) " for i, p in enumerate(self.premises))
        return f"theorem result {binders}{hypotheses}: {self.conclusion} := by"


def tactic(text):
    """Allow only a small constructive vocabulary and bounded tactic composition."""
    require(type(text) is str and len(text) <= 480, "Invalid tactic sequence")
    if re.fullmatch(r"(?:apply Nat\.le_trans h[0-9]{1,2}\n  ){0,15}exact h[0-9]{1,2}", text):
        return text
    steps = text.split(" <;> ")
    require(len(steps) <= 5, "Too many tactics")
    for step in steps:
        if step in TACTICS or re.fullmatch("induction [a-z]", step):
            continue
        m = re.fullmatch(r"(?:simp|simp_all) \[([A-Za-z_., ]+)\]", step)
        require(m and all(t in RULES for t in m[1].split(", ")), "Unknown Lean tactic")
    return text


def program(goal, script):
    return (
        DEFINITIONS
        + ("set_option linter.unusedVariables false in\n" if goal.premises else "")
        + goal.declaration()
        + "\n  "
        + tactic(script)
        + "\n#print axioms result\nend Myrmia\n"
    )


class Kernel:
    def __init__(self, *, install=True):
        self.command = lean.toolchain(install=install)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("LEAN_")}
        info = subprocess.run(
            [*self.command, "--version"],
            env=self.env,
            timeout=30,
            check=True,
            capture_output=True,
            text=True,
        )
        require("version " + lean.VERSION + "," in info.stdout, "Unexpected Lean version")

    def _check(self, code):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Proof.lean"
            path.write_text(code, encoding="utf-8")
            result = subprocess.run(
                [*self.command, "-DwarningAsError=true", "Proof.lean"],
                cwd=folder,
                env=self.env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode:
                require(
                    result.returncode == 1
                    and "Proof.lean:" in result.stdout
                    and "error" in result.stdout,
                    "Lean checker failed to run normally",
                )
                return False, (result.stdout + result.stderr)[:600]
            try:
                lean.audit(result.stdout, ["result"])
            except ValueError:
                # A type-correct proof may depend on an unapproved axiom.
                # Reject it and let the bounded search try its other tactics.
                return False, "Unapproved or missing Lean axiom audit: " + result.stdout[:320]
            return True, result.stdout.strip()

    def verify(self, goal, script):
        return self._check(program(goal, script))


class Writer:
    """Use the same one-slot local worker, tokenizer and receipts as the reader."""

    def __init__(self, client, *, context=1024, calls=64):
        self.kernel = Kernel()
        self.limit = calls
        self.turns = []
        self.key = secrets.token_bytes(32)
        self.worker = Worker(
            context, 1, self.key, pool=client.complete_reader.controller.local_pool
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.worker.close()

    def generate(self, text, grammar, limit):
        require(len(self.turns) < self.limit, "Proof call budget reached")
        req = dict(slot=0, seq=len(self.turns) + 1, text=text, grammar=grammar, limit=limit)
        expected = self.worker.prepare(text, limit)
        out, receipt = self.worker.infer(0, req)
        ledger.authenticate(self.key, req, receipt, out, self.worker.identity, expected)
        self.turns.append(dict(request=req, reply=out, receipt=receipt))
        return out

    def transitivity(self, goal):
        """Construct a proof one tactic at a time, with typed backtracking.

        Each continuation sees the current target and original hypotheses.
        Never add a premise or reuse one twice on a branch.
        """
        statement = goal.declaration()
        parts = [s.split(" ≤ ") for s in (*goal.premises, goal.conclusion)]
        require(all(len(p) == 2 for p in parts), "Expected inequalities using ≤")
        start, target = parts.pop()
        history = []

        def search(left, used, path):
            allowed = {}
            for i, (a, b) in enumerate(parts):
                if i in used or a != left:
                    continue
                tactic_text = ("exact " if b == target else "apply Nat.le_trans ") + f"h{i}"
                allowed[tactic_text] = (i, b)
            while allowed:
                text = (
                    "Continue this Lean 4 proof. Use a given inequality to reach the target. "
                    "Select a matching hypothesis. Use exact to finish, or apply Nat.le_trans "
                    "with a hypothesis to advance. Do not repeat a previous step.\n"
                    + statement
                    + "\n  "
                    + "\n  ".join(path)
                    + f"\nCurrent goal: {left} ≤ {target}\nNext tactic:"
                )
                import json

                step = self.generate(text, "root ::= " + " | ".join(map(json.dumps, allowed)), 32)
                i, b = allowed.pop(step)
                history.append(dict(goal=left + " ≤ " + target, script=step))
                if b == target:
                    body = "\n  ".join([*path, step])
                    accepted, feedback = self.kernel.verify(goal, body)
                    history[-1].update(accepted=accepted, feedback=feedback)
                    if accepted:
                        return program(goal, body)
                else:
                    proof = search(b, used | {i}, [*path, step])
                    if proof:
                        return proof
            return None

        return search(start, set(), []), history

    def compose(self, goal, attempts=4):
        """Generate tactic sequences from a vocabulary, without a solver template."""
        statement = goal.declaration()
        history = []
        prefix = (
            "Write a Lean 4 proof body. Use only tactics, separated by <;>. "
            "Use the definitions below if needed. Return only the proof.\n"
            + DEFINITIONS
            + statement
            + "\n"
        )
        for _ in range(attempts):
            text = prefix
            if history:
                last = history[-1]
                text += (
                    "The previous proof did not pass:\n  "
                    + last["script"]
                    + "\nLean feedback:\n"
                    + last["feedback"][:300]
                    + "\nTry a different proof of the same statement.\n"
                )
            script = self.generate(text + "  ", composition_grammar(goal), 192)
            validate_composition(goal, script)
            valid, feedback = self.kernel.verify(goal, script)
            history.append(dict(script=script, feedback=feedback, accepted=valid))
            if valid:
                return program(goal, script), history
            if any(t["script"] == script for t in history[:-1]):
                break  # greedy decoding would repeat this state
        return None, history

    def prove(self, goal, attempts=4):
        """Search for a complete tactic sequence. Only Lean can accept a candidate."""
        statement = goal.declaration()
        history = []
        allowed = strategies(goal)
        for _ in range(attempts):
            if not allowed:
                break
            recursive = "tri " in statement or "oddSum " in statement
            text = (
                "Write a Lean 4 proof. Return only a proof body. For linear Nat constraints "
                "use omega, including strict inequalities. For a recursive function, "
                "use induction on its index, simplify all goals with the definition and "
                "product rules, then finish with arithmetic.\n"
                + (DEFINITIONS if recursive else "")
                + statement
                + "\n"
            )
            if history:
                text += (
                    "The last attempt failed.\n"
                    + history[-1]["script"]
                    + "\n"
                    + history[-1]["feedback"][:240]
                    + "\n"
                )
            text += "Lean proof body:"
            script = self.generate(text, grammar(allowed), 128)
            require(script in allowed, "Unexpected proof body")
            allowed.remove(script)
            valid, feedback = self.kernel.verify(goal, script)
            history.append(dict(script=script, feedback=feedback, accepted=valid))
            if valid:
                return program(goal, script), history
            # Failed prefixes cannot be recovered by appending another tactic.
            # Exclude them for the next grammar. Keep all other alternatives.
            if "Tactic" in feedback and "failed" in feedback and "case " not in feedback:
                failed = script.split(" <;> ")[0]
                if failed in TACTICS:
                    allowed = [t for t in allowed if t.split(" <;> ")[0] != failed]
        return None, history


def strategies(goal):
    """Enumerate bounded combinations of induction, simplification and closure.

    The index and available rewrites depend only on syntax. Every candidate
    must be generated by the model and checked against the original statement.
    """
    goal.declaration()
    tokens = " ".join((goal.conclusion, *goal.premises)).split()
    definitions = [d for d in ("tri", "oddSum") if d in tokens]
    options = list(TACTICS)
    if definitions:
        bases = [f"induction {tokens[i + 1]}" for i, t in enumerate(tokens) if t in definitions]
        groups = [
            ["Nat.mul_succ", "Nat.succ_mul"],
            ["Nat.mul_succ", "Nat.succ_mul", "Nat.mul_add"],
            ["Nat.mul_add", "Nat.add_mul"],
            [],
        ]
        for base in dict.fromkeys(bases):
            for group in groups:
                simplify = "simp_all [" + ", ".join(definitions + group) + "]"
                for terminal in ("omega", "grind", "rfl"):
                    options.append(" <;> ".join([base, simplify, terminal]))
    elif ("≤" in tokens or "<" in tokens) and "=" not in goal.conclusion:
        # Select an arithmetic solver for inequality goals. Assumption and
        # syntactic normalization rarely close nontrivial order relations.
        options = ["omega", "grind"]
    elif "*" in tokens:
        options.extend(
            [
                "simp_all [Nat.mul_add, Nat.add_mul] <;> ac_rfl",
                "simp_all [Nat.mul_comm]",
                "simp_all [Nat.mul_assoc]",
            ]
        )
    return options


def grammar(allowed):
    import json

    return "root ::= " + " | ".join(json.dumps(tactic(t)) for t in allowed)


def composition_atoms(goal):
    variables = sorted(set().union(*(natural(x) for x in (goal.conclusion, *goal.premises))))
    return (*TACTICS, *("induction " + v for v in variables))


def validate_composition(goal, script):
    atoms = composition_atoms(goal)
    for step in tactic(script).split(" <;> "):
        if step not in atoms:
            require(
                step.startswith(("simp [", "simp_all [")) and step.count(", ") < 4,
                "Tactic outside composition grammar",
            )


def composition_grammar(goal):
    """Bound both the number of steps and the length of each rewrite list."""
    import json

    atoms = composition_atoms(goal)
    return "\n".join(
        [
            'root ::= step (" <;> " step){0,4}',
            "step ::= "
            + " | ".join(map(json.dumps, atoms))
            + ' | ("simp [" | "simp_all [") rule (", " rule){0,3} "]"',
            "rule ::= " + " | ".join(map(json.dumps, RULES)),
        ]
    )


@dataclass(frozen=True)
class Bound:
    """One premise x[i] + left <(=) x[i+1] + right, with optional common offset."""

    left: int
    right: int
    strict: bool
    offset: int

    def expression(self, a, b):
        require(
            all(type(x) is int and 0 <= x <= 999999 for x in (self.left, self.right, self.offset))
            and type(self.strict) is bool
            and self.left >= self.right,
            "Invalid natural bound",
        )
        op = "<" if self.strict else "≤"
        return f"{a} + {self.left} + {self.offset} {op} {b} + {self.right} + {self.offset}"

    def distance(self):
        return self.left - self.right + int(self.strict)


def chain(writer, bounds, target, *, measure=True):
    """A balanced tree of separately proved universal lemmas, then one Lean recheck.

    The controller computes intermediate bounds, never the proof tactics. Keep
    the requested bound fixed at the root, even if it is not provable.
    """
    require(
        2 <= len(bounds) <= 256 and type(target) is int and 0 <= target <= 999999,
        "Unsupported chain size or target",
    )
    require(all(type(b) is Bound for b in bounds), "Expected numeric bounds")
    hypotheses = [b.expression(f"x{i}", f"x{i + 1}") for i, b in enumerate(bounds)]
    steps = []
    proofs = []

    def node(i, j):
        if j - i == 1:
            b = bounds[i]
            args = (b.expression("a", "b"),)
            depth = 0
            distance = b.distance()
            application = f"x{i} x{j} h{i}"
        else:
            k = (i + j) // 2
            left, d1, left_depth = node(i, k)
            right, d2, right_depth = node(k, j)
            depth = max(left_depth, right_depth) + 1
            args = (f"a + {d1} ≤ b", f"b + {d2} ≤ c")
            distance = target if j - i == len(bounds) else d1 + d2
            application = f"x{i} x{k} x{j} {left} {right}"
        goal = Goal(f"a + {distance} ≤ " + ("b" if j - i == 1 else "c"), args)
        code, attempts = writer.prove(goal, attempts=5)
        require(code, f"Unproved interval [{i}, {j})")
        name = f"step{len(steps)}"
        steps.append(
            goal.declaration().replace("theorem result", "theorem " + name)
            + "\n  "
            + tactic(attempts[-1]["script"])
        )
        local = f"p{len(proofs)}"
        proofs.append(f"  have {local} := {name} {application}")
        return local, distance, depth

    last, _, depth = node(0, len(bounds))
    variables = " ".join(f"x{i}" for i in range(len(bounds) + 1))
    binder = "\n".join(f"    (h{i} : {s})" for i, s in enumerate(hypotheses))
    statement = (
        f"theorem result ({variables} : Nat)\n{binder}\n    : x0 + {target} ≤ x{len(bounds)} := by"
    )
    code = DEFINITIONS + "\n".join(
        steps + [statement] + proofs + [f"  exact {last}", "#print axioms result", "end Myrmia", ""]
    )
    valid, feedback = writer.kernel._check(code)
    require(valid, feedback)
    return code, dict(
        depth=depth,
        steps=len(steps),
        statement_tokens=len(writer.worker.encode(statement)) if measure else None,
        audit=feedback,
    )
