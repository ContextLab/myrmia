"""On-demand continuation policy. Only the existing send transaction can spend."""

import json
import re

from . import communication, project

FIELDS = {
    "list": {"prefix"},
    "read": {"offset", "find", "cells"},
    "outline": {"start", "end", "cells"},
    "notes": set(),
    "note": set(),
}
FINAL = " Final call. Return only the requested {task} from available evidence. No more tools or command examples. Flag missing facts."


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Use each field once")
    return obj


def parse(text, *, pool=None):
    obj = json.loads(text, object_pairs_hook=unique)
    if pool and pool.targeted:
        pool.specific = communication.wrong_form(obj, pool.search, bool(pool.session.files))
    if not isinstance(obj, dict) or len(FIELDS.keys() & obj.keys()) != 1:
        raise ValueError("Send a single workspace operation")
    (verb,) = FIELDS.keys() & obj.keys()
    if obj.keys() - {verb} - FIELDS[verb]:
        raise ValueError("Unknown field for " + verb)
    return obj


def command_summary(text):
    """Bare workspace objects are not completed internal document summaries."""
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.I)
    if re.match(r"^\s*(?:MYRMIA|LOOKUP)\b[\s:`*=(\-]*?(?:json\s*)?[\[{]", text, re.I):
        return True
    try:
        obj = json.loads(text)
    except (ValueError, RecursionError):
        return bool(
            re.match(r"^\s*[\[{]", text)
            and re.search(r'"(?:list|read|outline|notes?|query|find|question)"\s*:', text)
        )
    fields = FIELDS.keys() | {"query", "find", "question"}
    return any(
        isinstance(item, dict) and item.keys() & fields
        for item in (obj if isinstance(obj, list) else [obj])
    )


def headed_command(text):
    """Recognize a standalone command example in a summary. Never execute it."""
    title, _, body = text.strip().partition("\n")
    heading = re.fullmatch(
        r"#{1,6}[ \t]+(MYRMIA|LOOKUP)(?:[ \t]+#+)?", title.rstrip(), re.IGNORECASE | re.ASCII
    )
    return bool(heading and _summary_object(body, heading[1].upper()))


def abbreviated_command(text):
    """Match only an ellipsis and a single command example, never explanatory prose."""
    prefix = re.match(r"^\s*(?:\.\.\.|…)", text)
    return bool(prefix and _summary_object(text[prefix.end() :], None))


def _summary_object(body, heading):
    body = body.strip()
    if body.startswith("```"):
        opening, _, rest = body.partition("\n")
        body, _, closing = rest.rpartition("\n")
        if opening.rstrip().lower() not in ("```", "```json") or closing.strip() != "```":
            return False

    def invalid(value):
        raise ValueError(value)

    try:
        obj = json.loads(
            body,
            object_pairs_hook=unique,
            parse_constant=invalid,
            parse_float=invalid if heading is None else float,
        )
    except (ValueError, RecursionError):
        return False
    if not isinstance(obj, dict):
        return False
    keys = obj.keys()
    if heading is None:
        # Without a heading require a concrete operand. Do not broaden the
        # planner or writer filters, or use the object to perform an action.
        for key, value in obj.items():
            if key in {"list", "read", "outline", "notes", "offset", "skip", "start", "end"}:
                if type(value) is not int or value < 0:
                    return False
            elif key == "cells":
                if type(value) is not bool:
                    return False
            elif not isinstance(value, str) or (key != "prefix" and not value.strip()):
                return False
        if keys & {"node", "query"}:
            heading = "LOOKUP"
    if heading == "LOOKUP":
        return ("query" in keys and keys <= {"query", "kind", "cursor"}) or (
            bool(keys & {"query", "node"})
            and keys <= {"query", "kind", "node", "scope", "skip", "offset"}
        )
    return any(verb in keys and keys - {verb} <= options for verb, options in FIELDS.items())


class Pool:
    def __init__(self, session, role, meta, planning):
        self.session = session
        version = session.request["options"].get("communication_version")
        self.revised = version in (2, 3, 4, 5, 6, 7, 8, communication.VERSION)
        self.targeted = version in (3, 4, 5, 6, 7, 8, communication.VERSION)
        self.turn_estimates = version == communication.VERSION
        self.deferred_hint = None
        self.next_hint = None
        self.specific = ""
        self.search = False
        self.refusal = "Tool loop stopped by run limits: no progress"
        self.role = role
        self.meta = meta
        self.planning = planning
        self.seen = set()
        self.corrected = False
        self.minimum = 0
        self.pending_note = None
        self.parent = None
        self.operation = None

    def balance(self):
        s = self.session
        if self.planning:
            return (
                None
                if s.limit is None
                else max(0, s.limit - s.used - s.minimum - s.planning_margin)
            )
        rid = s.row["run_id"]
        with s.store._lock:
            left = s.store.available_calls(s.store.get_run(rid))
            return None if left is None else max(0, left - s.store.unfunded_calls(rid))

    def log(self, decision, **fields):
        self.session.event(
            "pool",
            role=self.role,
            previous_call=self.parent,
            decision=decision,
            operation=self.operation,
            optional=self.balance(),
            **fields,
        )

    def hint(self, room):
        """Use the former inclusion threshold even if the new text is shorter."""
        free = self.balance()
        if free is None:
            text = "Calls are shared. Avoid repeated operations."
            return text if len(text) < room else None
        original = f"Shared optional calls now: {free}. " + (
            "Prefer finishing. Extra calls compete with recovery."
            if free <= 2
            else "Use only for missing evidence."
        )
        if len(original) >= room:
            return None
        if not self.turn_estimates:
            return original
        # The first execution turn is already reserved. Planning pays at send.
        left = max(0, free - int(self.planning))
        unit = "call" if left == 1 else "calls"
        text = f"~{left} shared spare {unit} after turn 1. " + (
            "Tools may cost retries." if left <= 2 else "Use only for known gaps."
        )
        if self.meta.get("meter_project") or self.meta.get("budget"):
            self.deferred_hint = text
            return None
        return text

    def start(self, call, operation):
        self.parent = call
        self.specific = ""
        self.operation = operation
        self.minimum = 0
        if self.balance() != 0:
            return True
        if operation == "workspace" and not self.planning:
            s = self.session
            if s.store.document_spare_calls(s.row["run_id"], self.role["task"]):
                return True
        self.log("refused", reason="no spare calls")
        return False

    def note(self, obj, selected):
        text = project.valid_note(obj["note"])
        self.pending_note = dict(
            author=self.role, note=text, scope=sorted(selected) if selected else None
        )
        return dict(pending=True)

    def publish(self, call, valid):
        if not self.pending_note:
            return
        with self.session.store.atomic():
            if (
                valid
                and self.meta.get("current_inputs", lambda: True)()
                and not self.meta.get("stopped", lambda: False)()
            ):
                self.session.event("note", **self.pending_note)
                self.log("note published", call=call)
            else:
                self.log("note cancelled", call=call)
            self.pending_note = None

    def replaces_preview(self, answer):
        """Only compact a single-file prompt when this page supplies all its bytes."""
        if len(self.session.files) != 1:
            return False
        obj = json.loads(answer)
        return (
            obj.get("id") == 0
            and obj.get("start") == 0
            and not obj.get("view")
            and obj.get("text")
            and obj.get("next") is None
            and len(obj["text"].encode()) == self.session.files[0]["size"]
        )

    def progress(self, answer, native):
        if native:
            useful = answer not in (
                "No matching passage or completed summary.",
                "No literal match in this snapshot.",
            )
            key = ("lookup", answer)
        else:
            obj = json.loads(answer)
            useful = not (
                "error" in obj
                or obj.get("unsupported")
                or obj.get("found") is False
                or any(k in obj and not obj[k] for k in ("files", "notes", "text", "ranges"))
            )
            key = (
                ("note", self.pending_note["note"]) if self.pending_note else ("workspace", answer)
            )
        if key in self.seen:
            useful = False
        return useful, key

    def problem(self, answer, native):
        useful, key = self.progress(answer, native)
        if useful:
            return None
        if self.operation == "bare":
            return "bare"
        if not native and (error := json.loads(answer).get("error")):
            return (
                "repeated" if error.startswith("No progress from repeated operation") else "invalid"
            )
        return "repeated" if key in self.seen else "empty"

    def assess(self, answer, *, native=False):
        useful, key = self.progress(answer, native)
        problem = self.problem(answer, native) if not useful else None
        self.seen.add(key)
        if self.meta.get("source_progress"):
            useful = True
        self.minimum = 1 if useful else 2
        if not useful:
            if self.corrected or self.balance() in (0, 1):
                if self.revised:
                    if not self.corrected:
                        self.refusal = (
                            "Insufficient optional calls for correction (" + problem + ")."
                        )
                    elif problem in ("bare", "invalid"):
                        self.refusal = "Reply protocol failed after correction (" + problem + ")."
                    else:
                        self.refusal = "Lookup made no progress after correction (" + problem + ")."
                self.log(
                    "refused", reason="no progress", problem=problem, correction_used=self.corrected
                )
                return False
            self.corrected = True
        self.log("proposed", progress=useful, problem=problem)
        return True

    def admitted(self):
        """Recheck after queueing, inside submission admission, before charging."""
        if not self.minimum:
            return True
        left = self.balance()
        if left is not None and left < self.minimum and not self.meta.get("source_progress"):
            self.log("refused", reason="capacity changed")
            return False
        return True

    def cue(self, last, answer, native, write, *, compact=False):
        self.next_hint = None
        left = self.balance()
        if not self.planning:
            s = self.session
            reads = {
                k
                for k in s.store.unclaimed_reads(s.row["run_id"])
                if k is None or k.partition("/")[0] == self.role["task"]
            }
            if progress := self.meta.get("source_progress"):
                reads.discard(progress["assigned"])
            elif left is not None:
                left -= 1
            if reads and not last:
                return " Use MYRMIA read for outstanding required evidence before finishing."
            if write:
                return " Use write_file for the required changes. A follow-up is reserved after writing."
        elif left is not None:
            left -= 1
        if last or (left is not None and left <= 0):
            if self.revised:
                return " Finish now. Final call. No more tools. " + (
                    communication.compact_summary(self)
                    if compact and self.meta.get("section")
                    else communication.finish(self)
                )
            task = (
                "JSON plan"
                if self.planning
                else "summary"
                if self.meta.get("section")
                else "response"
            )
            return (" Finish now." if self.planning else "") + FINAL.format(task=task)
        if self.turn_estimates and left is not None and not compact:
            self.next_hint = f"Estimated shared spare calls after this turn: {left}."
        if problem := self.problem(answer, native):
            if self.revised:
                if compact:
                    return (
                        communication.compact_summary(self)
                        if self.meta.get("section")
                        else " No progress. Correct the operation or finish in the assigned format."
                    )
                return communication.correction(self, problem)
            return (
                " No progress. Finish now or use a different valid operation for missing evidence."
            )
        message = (
            " Finish if possible. Another lookup may use a recovery call."
            if left is not None and left <= 2
            else ""
        )
        if self.revised and self.meta.get("section"):
            message += communication.compact_summary(self)
        return message
