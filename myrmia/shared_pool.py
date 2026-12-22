"""On-demand continuation policy. Only the existing send transaction can spend."""

import json
import re

from . import project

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


def parse(text):
    obj = json.loads(text, object_pairs_hook=unique)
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


class Pool:
    def __init__(self, session, role, meta, planning):
        self.session = session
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

    def hint(self):
        free = self.balance()
        if free is None:
            return "Calls are shared. Avoid repeated operations."
        return f"Shared optional calls now: {free}. " + (
            "Prefer finishing. Extra calls compete with recovery."
            if free <= 2
            else "Use only for missing evidence."
        )

    def start(self, call, operation):
        self.parent = call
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

    def assess(self, answer, *, native=False):
        useful, key = self.progress(answer, native)
        self.seen.add(key)
        if self.meta.get("source_progress"):
            useful = True
        self.minimum = 1 if useful else 2
        if not useful:
            if self.corrected or self.balance() in (0, 1):
                self.log("refused", reason="no progress")
                return False
            self.corrected = True
        self.log("proposed", progress=useful)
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

    def cue(self, last, answer, native, write):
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
            task = (
                "JSON plan"
                if self.planning
                else "summary"
                if self.meta.get("section")
                else "response"
            )
            return (" Finish now." if self.planning else "") + FINAL.format(task=task)
        if not self.progress(answer, native)[0]:
            return (
                " No progress. Finish now or use a different valid operation for missing evidence."
            )
        if left is not None and left <= 2:
            return " Finish if possible. Another lookup may use a recovery call."
        return ""
