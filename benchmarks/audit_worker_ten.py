"""Offline audit of the ten path trials, using only the source JSON and saved records.

The token counts, finish reasons and reopen flags are observations from the runner.
This checks consistency and bounds, without a tokenizer, graph database or model.
"""

import argparse
from collections import Counter
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT.parent / "plans/small-worker/ten"
MODELS = {"llama3b", "openjev9b", "qwen35b"}
LIMIT = 12
WINDOWS = (192, 64, 16, 4)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def equal(actual, expected, field):
    if encode(actual) != encode(expected):
        raise ValueError(f"{field}: expected {expected!r}, got {actual!r}")


def sources(case):
    # Never key by label. In trail-map-stock two files have exactly the same label.
    return {
        (i, j): row for i, (_, rows) in enumerate(case["files"], 1) for j, row in enumerate(rows)
    }


def targets(rows, names, edge):
    return sorted({y for n, x, r, y in rows if x in names and [n, r] == edge})


def reference(case):
    """Check hand labels left to right, then independently derive the full citation tree."""
    facts = sources(case)
    edges = case["edges"]
    names = [case["start"]]
    steps = []
    for edge in edges:
        names = targets(facts.values(), names, edge)
        steps.append(names)
    equal(case["steps"], steps, case["id"])
    lines = [f"Starting from {encode([case['start']])}, compute all over target (entity)."]

    @cache
    def visit(source, lo, hi):
        if hi == lo + 1:
            edition, relation = edges[lo]
            matches = {
                f"source {i}, row {j + 1}": y
                for (i, j), (n, x, r, y) in facts.items()
                if (n, x, r) == (edition, source, relation)
            }
            detail = "Matched " + ", ".join(matches) if matches else "No matching rows"
            action = f"Follow {encode(relation)} from {encode(source)} in scope {edition}. {detail}"
            result = list(matches.values())
        else:
            mid = (lo + hi) // 2
            first, intermediate = visit(source, lo, mid)
            rest = [visit(x, mid, hi) for x in intermediate]
            dependencies = [first, *(i for i, _ in rest)]
            action = "Follow each intermediate in order using steps " + ", ".join(
                map(str, dependencies)
            )
            result = [name for _, group in rest for name in group]
        number = len(lines)
        lines.append(f"{number}. {action}. Result {encode(result)}.")
        return number, result

    root, raw = visit(case["start"], 0, len(edges))
    equal(sorted(set(raw)), names, "citation tree")
    lines.append(f"Applying all to steps {root} gives {encode(names)}.")
    return "\n".join(lines)


class Workspace:
    """Rebuild the small two-way source trees and their numeric handles in memory."""

    def __init__(self, case):
        tokens = ["path"]
        for edge in case["edges"]:
            tokens.extend(["edge", *edge, [3]])
        tokens.append([len(case["edges"]) + 1])
        request = encode([case["start"], "all", "target", "entity", [], [], tokens])
        files = [("request", request)] + [
            (label, json.dumps(rows, ensure_ascii=False)) for label, rows in case["files"]
        ]
        self.raw = [s.encode() for _, s in files]
        self.nodes, self.notes, self.files = [], [], []
        self.parts = {}
        self.seq = 4  # Top-level request, collection and link precede all file data.

        def add(kind, children=(), **fields):
            handle = self.seq
            self.seq += 1 + len(children)
            self.parts[handle] = children
            return dict(kind=kind, id=handle, **fields)

        def pack(items):
            # Branches are allocated when a third sibling arrives.
            levels = [[]]

            def push(item, level):
                if level == len(levels):
                    levels.append([])
                if len(levels[level]) == 2:
                    push(add("group", levels[level]), level + 1)
                    levels[level] = []
                levels[level].append(item)

            for item in items:
                push(item, 0)
            k = 0
            while k < len(levels) - 1:
                push(add("group", levels[k]), k + 1)
                k += 1
            return levels[-1]

        def originals():
            for i, (label, _) in enumerate(files):
                size = len(self.raw[i])
                width = 48 if i else 4096
                children = pack(
                    add("fragment", file=i, start=j, end=min(size, j + width))
                    for j in range(0, size, width)
                )
                source = add("source", children, file=i, label=label, size=size)
                self.files.append(source)
                yield source

        self.parts[2] = pack(originals())
        self.handles = {2, *(item["id"] for item in self.files)}

    def reply(self, command, size):
        check(len(command) == 1, "expected one command")
        op, value = next(iter(command.items()))
        if op == "note":
            check(
                isinstance(value, str) and value.strip() and len(value.encode()) <= 256, "bad note"
            )
            self.notes.append(dict(node=len(self.nodes), text=value, status="unverified"))
            return dict(posted=len(self.notes) - 1)
        if op in ("node", "read", "parts"):
            check(
                isinstance(value, list)
                and len(value) == 2
                and all(type(n) is int and 0 <= n < 2**63 for n in value),
                "bad pair",
            )
        else:
            check(op in ("files", "notes") and type(value) is int, "bad page request")
        if op in ("node", "read"):
            key, start = value
            if op == "read":
                check(0 <= key < len(self.raw), "unknown file")
                raw = self.raw[key]
            else:
                check(1 <= key <= len(self.nodes), "unknown node")
                raw = encode(self.nodes[key - 1]).encode()
            check(0 <= start <= len(raw), "bad offset")
            while 0 < start < len(raw) and raw[start] & 192 == 128:
                start -= 1
            text = raw[start : start + size].decode(errors="ignore")
            end = start + len(text.encode())
            result = dict(start=start, text=text, next=end if end < len(raw) else None)
            if op == "read":
                result["file"] = key
            return result
        count = max(1, min(2 if op == "notes" else 4, size // 48))
        if op == "parts":
            key, value = value
            check(key in self.handles, "unknown handle")
            items = self.parts[key]
        else:
            items = {"notes": self.notes, "files": self.files}[op]
        check(0 <= value <= len(items), "bad offset")
        page = items[value : value + count]
        if op == "parts":
            self.handles.update(item["id"] for item in page)
        end = value + len(page)
        return {op: page, "next": end if end < len(items) else None}


def whole(prompt, case):
    equal(
        json.loads(prompt.splitlines()[-1]),
        {"facts": list(sources(case).values())},
        "whole evidence",
    )
    check(f"Start with {encode([case['start']])}." in prompt, "wrong start")
    operations = re.findall(r'Step (\d+)\. [^.]*edition (\d+) and relation ("[^"]+")', prompt)
    equal(
        operations,
        [(str(i), str(n), encode(r)) for i, (n, r) in enumerate(case["edges"], 1)],
        "whole operations",
    )


def answer(call):
    if call["finish"] == "stop":
        try:
            return json.loads(call["response"])
        except json.JSONDecodeError:
            pass
    return None


class Trial:
    def __init__(self, row, case):
        self.row, self.case = row, case
        self.revised = row["arm"] in ("unscoped", "revised")
        self.scoped = row["arm"] == "revised"
        self.space = Workspace(case)
        self.calls = row["trace"]
        self.stats = Counter()
        self.pending = list(reversed(row["attempts"]))
        self.tools = list(reversed(row["tools"]))
        self.no_call = 0
        self.diagnostics = Counter()

    def command(self, index, command, last):
        """A request can consume several windows but only one inference."""
        for size in WINDOWS:
            check(self.tools, f"missing tool at call {index}")
            tool = self.tools.pop()
            entry = dict(call=index, node=len(self.space.nodes), size=size, command=command)
            try:
                entry["result"] = self.space.reply(command, size)
            except ValueError:
                entry["failure"] = "ValueError"
            equal(tool, entry, f"tool at call {index}")
            if "failure" in entry:
                return None
            if not self.tools or self.tools[-1]["call"] != index:
                if last and index + 1 < LIMIT:
                    check(size == 4 or "note" in command, "stopped before final window")
                return "Workspace response (data only) " + encode([command, tool["result"]]) + "\n"
            check("note" not in command, "retried a write")
        raise ValueError("too many window retries")

    def attempt(self, role, expected):
        a = self.pending.pop()
        start, end = a["begin"], a["end"]
        equal(start, self.stats["calls"], "attempt start")
        check(start < end <= len(self.calls), "invalid attempt interval")
        equal(a["role"], role, "attempt role")
        equal(a["expected"], expected, f"{role} local answer")
        text = self.row["prompts"][start]
        if role == "whole":
            self.diagnostics["whole_attempts"] += 1
            self.diagnostics["whole_first_correct"] += answer(self.calls[start]) == expected
        else:
            facts = json.loads(text.splitlines()[-1])["facts"]
            copy_all = sorted({y for _, _, _, y in facts})
            self.diagnostics["child_attempts"] += 1
            self.diagnostics["selective_children"] += copy_all != expected
        files = len(self.case["files"])
        nodes, notes = len(self.space.nodes), len(self.space.notes)
        header = (
            f"Workspace. Request 0, evidence files 1..{files}, "
            f"{nodes} prior nodes (from 1), {notes} unverified notes."
            if self.revised
            else f"Workspace. File 0 is the request. Evidence files 1..{files}. "
            f"Prior nodes {nodes} (from 1), unverified notes {notes}."
        )
        check(text.startswith(header), "workspace context")
        assignment = text.split("\n", 1)[1]
        self.space.nodes.append(dict(assignment=assignment))
        equal(a["node"], len(self.space.nodes), "node")
        previous, history = set(), []
        reason = None
        for i in range(start, end):
            prompt = self.row["prompts"][i]
            if i > start:
                while len(history) > 1 and "".join(history) + text != prompt:
                    history.pop(0)
                equal(prompt, "".join(history) + text, f"workspace history at call {i}")
            call = self.calls[i]
            value = answer(call)
            last = i == end - 1
            if not isinstance(value, dict):
                check(last, "continued after terminal response")
                if call["finish"] != "stop" or not call["response"].strip():
                    reason = "empty_reply"
                elif call["response"].lstrip().startswith("{"):
                    self.stats["requests"] += 1
                    reason = "malformed_command"
                break
            self.stats["requests"] += 1
            key = encode(value)
            if key in previous:
                self.stats["repeated"] += 1
                check(last, "continued after duplicate request")
                reason = "repeated"
                break
            previous.add(key)
            response = self.command(i, value, last)
            if response is None:
                check(last, "continued after failed tool")
                reason = "bad_request"
            elif last:
                reason = "budget" if end == LIMIT else "no_room"
                if reason == "no_room" and (self.revised or "note" not in value):
                    self.stats["no_room"] += 1
            else:
                history.append(response)
        valid = isinstance(value, list) and all(isinstance(s, str) and s.strip() for s in value)
        if valid:
            status = "accepted" if value == expected else "wrong"
        elif isinstance(value, list):
            status = "invalid"
        else:
            status = "error"
        accepted = value if status == "accepted" else None
        if self.revised and status == "error" and not reason:
            status = "invalid"
        equal(a["status"], status, f"{role} status")
        if status == "accepted" and role != "whole":
            self.diagnostics["selective_accepted"] += copy_all != expected
        if status == "wrong":
            self.diagnostics["same_set_wrong_format"] += set(value) == set(expected)
        equal(a["accepted"], accepted, f"{role} acceptance")
        abandoned = reason in ("bad_request", "malformed_command") and not self.revised
        ended = None if abandoned else status
        equal(a["ended"], ended, f"{role} completion")
        self.diagnostics["unfinished"] += ended is None
        if self.revised:
            equal(a["reason"], reason, f"{role} reason")
            if reason:
                self.stats["failure_" + reason] += 1
                self.space.nodes[-1]["reason"] = reason
        if a["ended"]:
            self.space.nodes[-1].update(status=status, result=accepted)
        self.stats["calls"] = end
        self.stats[status] += 1
        return accepted

    def step(self, number, subjects, edge):
        """Infer binary file splits from the ordered visible leaves, including budget cutoffs."""
        total = len(self.case["edges"])
        facts = sources(self.case)
        todo = [(1, len(self.case["files"]))]
        found = set()
        repairs = 0
        while todo:
            lo, hi = todo.pop()
            part = {pos: row for pos, row in facts.items() if lo <= pos[0] <= hi}
            expected = targets(part.values(), subjects, edge)
            rows = {
                pos: row for pos, row in part.items() if not self.scoped or [row[0], row[2]] == edge
            }
            if self.stats["calls"] == LIMIT or not rows:
                if self.stats["calls"] < LIMIT:
                    self.stats["empty_scope"] += 1
                self.no_call += 1
                repairs += 1
            else:
                check(self.pending, f"step {number} lacks a call")
                prompt = self.row["prompts"][self.stats["calls"]]
                data = json.loads(prompt.splitlines()[-1])
                span = f"Files {lo} through {hi}, starting at zero-based row 0."
                if span not in prompt and lo < hi:
                    mid = (lo + hi - 1) // 2
                    todo.extend([(mid + 1, hi), (lo, mid)])
                    self.stats["object_splits"] += 1
                    continue
                batch = {"facts": list(rows.values())}
                if self.scoped:
                    batch["positions"] = list(rows)
                check(span in prompt, "wrong file range")
                equal(data, batch, "batch source rows")
                verb = " is" if self.revised else ""
                check(
                    f"Overall goal: all endpoints from {encode(self.case['start'])} via "
                    f"[edition, relation] {encode(self.case['edges'])}."
                    in prompt
                    and f"Compute step {number} of {total}" in prompt
                    and f"Step {number}." in prompt
                    and f"Start with {encode(subjects)}" in prompt
                    and f"edition{verb} {edge[0]} and relation{verb} {encode(edge[1])}" in prompt,
                    f"wrong step {number} operation",
                )
                if self.attempt(f"step {number}", expected) is None:
                    repairs += 1
            found.update(expected)
        result = sorted(found)
        equal(result, self.case["steps"][number - 1], "checked union")
        self.space.nodes.append(
            dict(
                assignment=f"Checked union after step {number} of {total}",
                status="checked",
                result=result,
            )
        )
        if repairs:
            self.stats["exact"] += repairs
        return dict(step=number, subjects=subjects, edge=edge, result=result, repairs=repairs)

    def run(self):
        accepted = None
        handoffs = []
        if self.pending and self.pending[-1]["role"] == "whole":
            whole(self.row["prompts"][0], self.case)
            accepted = self.attempt("whole", self.case["steps"][-1])
        if accepted is None:
            self.stats["task_splits"] += 1
            subjects = [self.case["start"]]
            for i, edge in enumerate(self.case["edges"], 1):
                if not subjects:
                    break
                h = self.step(i, subjects, edge)
                handoffs.append(h)
                subjects = h["result"]
        check(not self.pending and not self.tools, "unused attempts or tools")
        equal(self.stats["calls"], len(self.calls), "covered calls")
        equal(self.row["handoffs"], handoffs, "handoffs")
        equal(self.row["counters"], dict(self.stats), "counters")
        return dict(
            **self.diagnostics,
            whole_accepted=int(accepted is not None),
            child_accepted=self.stats["accepted"] - int(accepted is not None),
            wrong=self.stats["wrong"],
            errors=self.stats["error"],
            invalid=self.stats["invalid"],
            attempts=len(self.row["attempts"]),
            handoffs=len(handoffs),
            requests=self.stats["requests"],
            tool_windows=len(self.row["tools"]),
            repairs=self.stats["exact"],
            no_call_repairs=self.no_call,
            trials_without_repairs=int(not self.stats["exact"]),
        )


def audit(row, case, explanation):
    trace = row["trace"]
    if row["arm"] in ("direct", "exact"):
        check(
            not {"tools", "attempts", "handoffs", "counters"}.intersection(row),
            "unexpected worker activity",
        )
    equal(row["expected"], case["steps"][-1], "target")
    equal(row["correct"], row["answer"] == case["steps"][-1], "score")
    check(len(row["prompts"]) == len(trace) <= LIMIT, "call count")
    check(0 <= row["seconds"] < float("inf"), "invalid timing")
    for i, (text, call) in enumerate(zip(row["prompts"], trace)):
        equal(call["prompt"], sha256(text.encode()).hexdigest(), f"call {i} digest")
        check(type(call["inputs"]) is int and 0 < call["inputs"] <= 1024 - 48, f"call {i} context")
        check(type(call["outputs"]) is int and 0 <= call["outputs"] <= 48, f"call {i} output")
        check(
            call["finish"] in ("length", "stop") and isinstance(call["response"], str),
            f"call {i} completion",
        )
        if row["arm"] != "direct":
            check(
                max(len(text.encode()), len(call["response"].encode())) <= 4096, "worker byte limit"
            )
    totals = Counter(
        trials=1,
        correct=int(row["correct"]),
        calls=len(trace),
        inputs=sum(c["inputs"] for c in trace),
        outputs=sum(c["outputs"] for c in trace),
        truncated=sum(c["finish"] == "length" for c in trace),
        milliseconds=round(1000 * row["seconds"]),
    )
    if row["arm"] == "direct":
        equal(row["eligible"], len(trace) == 1, "eligibility")
        check(len(trace) <= 1 and "reopened" not in row, "direct call count or reopen")
        if trace:
            whole(row["prompts"][0], case)
        equal(row["answer"], answer(trace[0]) if trace else None, "direct response")
        totals["eligible"] += int(row["eligible"])
    else:
        check(row["correct"] and row["reopened"] is True, "wrong or unreopened checked result")
        equal(row["explanation"], explanation, "cited facts")
        if row["arm"] == "exact":
            check(not trace, "exact used a model")
        else:
            totals.update(Trial(row, case).run())
    return totals


def validate(folder=DEFAULT, *, partial=False):
    """Return arm totals or raise ValueError. Partial mode checks available record prefixes."""
    cases = []
    for name in "ab":
        path = ROOT / f"worker_ten_{name}.json"
        raw = path.read_bytes()
        cases.extend(json.loads(raw))
    check(len(cases) == len({c["id"] for c in cases}) == 10, "expected ten distinct cases")
    explanations = {c["id"]: reference(c) for c in cases}
    totals, weights = {}, {}
    for phase, arms in [
        ("exact", ["exact"]),
        ("baseline", ["direct", "baseline"]),
        ("revised", ["revised"]),
        ("unscoped", ["unscoped"]),
    ]:
        path = Path(folder) / f"{phase}.jsonl"
        if partial and not path.exists():
            continue
        lines = path.read_bytes().splitlines(keepends=True)
        if partial and lines and not lines[-1].endswith(b"\n"):
            lines.pop()
        block = 1 + len(cases) * len(arms)
        models = {"openjev9b"} if phase == "unscoped" else MODELS
        size = block if phase == "exact" else block * len(models)
        check(
            len(lines) <= size and (partial or len(lines) == size),
            f"{path}: expected {size} lines, got {len(lines)}",
        )
        seen = set()
        for index, line in enumerate(lines):
            try:
                row = json.loads(line)
                pos = index % block
                if not pos:
                    # Human question wording changed between runs. Check the actual
                    # inputs, operations and answers in each capture against the cases.
                    for name in "ab":
                        digest = row["files"][f"worker_ten_{name}.json"]
                        check(re.fullmatch("[0-9a-f]{64}", digest), "invalid source digest")
                    model = "python"
                    if phase != "exact":
                        model = row["model"]
                        check(model in models and model not in seen, "duplicate or unknown model")
                        seen.add(model)
                        equal(row["phase"], phase, "phase")
                        check(re.fullmatch("[0-9a-f]{64}", row["weight"]), "invalid weight digest")
                        equal(row["weight"], weights.setdefault(model, row["weight"]), "weight")
                    continue
                j, k = divmod(pos - 1, len(arms))
                case, arm = cases[j], arms[k]
                equal([row["case"], row["model"], row["arm"]], [case["id"], model, arm], "trial")
                summary = audit(row, case, explanations[case["id"]])
                totals.setdefault(arm, {}).setdefault(model, Counter()).update(summary)
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise ValueError(f"{path}:{index + 1}: {exc}") from exc
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", default=DEFAULT, type=Path)
    parser.add_argument("--partial", action="store_true", help="check incomplete capture prefixes")
    args = parser.parse_args()
    print(json.dumps(validate(args.folder, partial=args.partial), indent=2))
