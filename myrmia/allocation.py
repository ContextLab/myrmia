"""Price work on the public ask and board paths against the original limits."""

import hashlib
import json
import math
import platform
import re
import time

from . import delivery_scope, document_time, resources


# Use the same action vocabulary for a standalone instruction and one
# following a request for analysis. Keep the complete original for the model.
_DELIVER = r"give|include|deliver|provide|return|create|generate|produce|build|send|write|supply|save|output|make"
_EDIT = r"apply(?=[^;\n]*\b(?:patch|diff)\b)|implement|patch|modify|fix|update|refactor|migrate|add|remove|change|edit|revise"
_MODIFIERS = r"(?:(?!(?:for|to|from|on|in|of|about|with|by|as|using|how|that|which|into|without|like|and|or)\b)[\w-]+\s+){0,8}?"
_OUTPUT = re.compile(
    # Match modifiers of the requested object, stopping at a new phrase
    # such as "a summary of the app" or "suggestions for a patch".
    rf"(?i)\b(?:{_DELIVER})\s+"
    rf"{_MODIFIERS}"
    r"(patch|diff|pull request|workbook|spreadsheet|pdf|zip|project folder|application|app|web ?site)\b"
)
_PATH = resources.FILE_TOKEN
_QUOTED_PATH = re.compile(r"""(?<!\w)([`'"])((?:(?!\1)[^\n])+?\.\w+)\1""")
_NAME = re.compile(
    rf"""(?i)\b(?:{_DELIVER})\s+(?:both\s+)?(?:(?:an?|the)\s+|(?:(?:the following|these|the|another|an?|two|three|four|five|\d+)\s+)?(?:new\s+)?files?(?:\s*:\s*|\s+)|[^\n]*?\b(?:as|to|named|called)\s+)??[`'"]?({_PATH})"""
)
# Only a direct writing instruction can turn "in" into a destination.
# An unrestricted preposition would capture sources like "data in sales.csv".
_IN_FILE = re.compile(
    rf"(?i)^(?:write|save|create|produce|generate|output)\s+"
    r"(?:(?:a|an|the|short|brief|final|new|quick|small|separate|detailed)\s+){0,4}?"
    r"(?:note|brief|summary|table|report|memo|letter|checklist|list|outline|handoff|file)"
    r"\s+(?:for\s+(?:(?:the|our|my|your|a)\s+)?"
    r"(?:(?!(?:each|every|all|any|per|listed|named|using|from|with|about|in|of)\b)[\w-]+\s+){0,2}"
    r"(?:team|manager|staff|board|committee|client|customer|director|lead|editor|reader|audience|organizer|coordinator)\s+)?"
    rf"""in\s+[`'"]?({_PATH})"""
)
_ALTERNATIVE = re.compile(rf"""(?i)[`'"]?\s+or\s+(?:in\s+)?[`'"]?{_PATH}""")
_MORE_NAMES = re.compile(
    rf"""(?i)(?:,\s*(?:(?:and|plus)\s+)?|\s+plus\s+)(?=(?:in\s+)?[`'"]?{_PATH}|(?:a|an|the)\s+|(?:pdf|zip|patch|diff|workbook|spreadsheet)\b)"""
)
_EXPORT = re.compile(
    r"(?i)(?<![\w./-])(?:buttons?|export|click|controls?|download|user can|allow\w* users?|let\w* users?)(?![\w./-])"
)


def requested_edit(part, files):
    """An imperative edit or a request for a corrected copy of a source."""
    if edit := re.match(rf"(?i)^({_EDIT})\b", part):
        return edit[1].lower()
    if match := re.match(
        rf"(?i)^(?:{_DELIVER})\s+(?:(?:me|us|a|an|the|fully)\s+)*"
        r"(?:corrected|modified|updated|fixed|edited|revised|refactored)\s+"
        r"(?:(?:copy|version) of\s+)?(?:the\s+)?",
        part,
    ):
        target = part[match.end() :].lstrip("'\"`").casefold()
        if any(
            f.get("path") and re.match(re.escape(f["path"].casefold()) + r"(?![\w/-]|\.\w)", target)
            for f in files
        ):
            return "modify"
    return None


def _requirements(goal, files, *, locations=None, alternatives=None):
    """Find concrete delivery obligations separately from the name of a file."""
    names, required = [], []
    # Retain a delivery verb over a comma-separated filename list. The
    # normal instruction splitter handles advice and source prepositions.
    goal = re.sub(
        r"(?im)(?:^|(?<=[.!?;]))[ \t]*(?:for example|for instance|e\.g\.)[,: ]+.*?(?=[.!?;](?:\s|$)|$)",
        "",
        goal,
    )
    # Protect quoted names from the clause splitter, including "a and b.csv".
    quoted = {}
    tag = "output_path_"
    while tag in goal:
        tag += "_"

    def protect(match):
        name = match[2]
        key = f"{tag}{len(quoted)}.{name.rsplit('.', 1)[1]}"
        quoted[key] = name
        return key

    goal = _QUOTED_PATH.sub(protect, goal)
    goal = re.sub(r"(?i)(\bfiles?\s*:)[ \t]*\r?\n", r"\1 ", goal)
    goal = re.sub(r"(?i),\s+or\s+", " or ", goal)
    goal = _MORE_NAMES.sub(" and ", goal)
    for part in resources.instructions(goal, shared=_DELIVER, location=_IN_FILE):
        # A name attached to an input noun is not a destination marker.
        part = re.sub(
            r"(?i)(\b(?:of|from|using|with|about|based on|between|compare)\s+(?:(?:the|a|an|source|input|attached|file|files|document|data)\s+)*)(?:named|called)\s+",
            r"\1",
            part,
        )
        if match := _IN_FILE.match(part):
            name = quoted.get(match[1], match[1])
            names.append(name)
            if locations is not None:
                locations.append(name)
            if alternatives is not None and _ALTERNATIVE.match(part, match.end()):
                alternatives.append(name)
        for match in _NAME.finditer(part):
            prefix = part[: match.start(1)]
            if _EXPORT.search(prefix) or (match.start() and match[0].lower().startswith("output ")):
                continue
            # "According to ..." and "changes to ..." describe sources.
            # Reserve a bare "to FILE" destination for file-writing actions.
            if re.search(r"""(?i)\bto\s+[`'"]?$""", prefix) and (
                not re.match(r"(?i)(?:write|save|output|send)\b", match[0])
                or re.search(
                    r"""(?i)\b(?:according|referring|references) to\s+[`'"]?$""",
                    prefix,
                )
            ):
                continue
            if re.search(r"(?i)\b(?:patch|diff) to\s+[`'\"]?$", prefix) and not match[
                1
            ].lower().endswith((".patch", ".diff")):
                continue
            name = quoted.get(match[1], match[1])
            names.append(name)
            if alternatives is not None and _ALTERNATIVE.match(part, match.end()):
                alternatives.append(name)
        # An explicit format can follow the object, as in "return the
        # fix as a unified diff". Keep source references out of this rule.
        if re.match(rf"(?i)^(?:{_DELIVER})\b", part) and not _EXPORT.search(part):
            for suffix in re.split(r"(?i)\s+(?:as|in the form of)\s+", part)[1:]:
                if (fmt := _OUTPUT.match("Return " + suffix)) and not re.match(
                    _PATH, fmt.string[fmt.start(1) :], re.I
                ):
                    item = fmt[1].lower()
                    required.append("patch" if item == "diff" else item)
        for match in _OUTPUT.finditer(part):
            if _EXPORT.search(part[: match.start()]) or re.match(
                _PATH, part[match.start(1) :], re.I
            ):
                continue
            item = match[1].lower()
            required.append("patch" if item == "diff" else item)
        if quoted:
            for key, original in quoted.items():
                part = part.replace(key, original)
        edit = requested_edit(part, files)
        if edit and (
            edit in ("patch", "apply")
            or (
                files
                and (
                    edit in ("refactor", "implement", "migrate", "modify", "fix", "edit")
                    or re.search(
                        r"(?i)\b(?:implementation|source|code|feature|files?|repository|project|support|options?|controls?|function|module|class|component|dependency|tests?|bug|interface|logic)\b",
                        part,
                    )
                    or any(
                        f.get("path") and f["path"].split("/")[-1].casefold() in part.casefold()
                        for f in files
                    )
                )
            )
        ):
            required.append("project change")
    return names, required


def brief(goal, files):
    """Recognize narrow output contracts. Preserve unclassified requests."""
    return _classify(goal, files, *_requirements(goal, files))


def _classify(goal, files, names, required):
    unreadable = [f for f in files if not f["text"]]
    if unreadable:
        from . import project

        # A file named as an explicit exclusion is not a request to read it.
        # Keep other instructions intact, including separate binary requests.
        original = goal
        # A how-to question exempts only its own instruction. Reading an
        # attached source may still be an explicit prerequisite elsewhere.
        goal = "\n".join(
            clause
            for clause in project.without_exclusions(goal).splitlines()
            if not re.match(
                r"(?i)^(?:(?:explain|describe|show me|tell me)\s+)?how (?:to|(?:do|can|would|should|could) (?:i|we|one))\b",
                resources.lead(clause),
            )
        )
        # The object of "show" or "compare" may be a recorded property.
        # Leave other actions intact, including separate requests for content.
        properties = re.sub(
            rf"(?i)\b(?:show|compare|describe|read|report|extract)\s+(?:me\s+)?(?:the\s+)?(?={project.METADATA}\b)",
            "",
            goal,
        )
        content = re.search(
            r"(?i)\b(?:read|say|says|show|contain\w*|summari[sz]e|transcribe|extract|analy[sz]e|interpret|review|compare|describe|explain|contents?|findings? of|according to|based on)\b",
            properties,
        )
        # A readable PDF may share a folder with an unrelated image or an
        # unreadable PDF. Its filename is not a request for either binary.
        binary_goal = goal.casefold()
        readable_pdfs = [f["path"].casefold() for f in files if f.get("derived")]
        for path in readable_pdfs:
            if path in binary_goal:
                binary_goal = re.sub(
                    r"(?<![\w./-])" + re.escape(path) + r"(?![\w/-]|\.\w)", "", binary_goal
                )
        if readable_pdfs and not any(
            f.get("path", "").casefold().endswith(".pdf") for f in unreadable
        ):
            binary_goal = re.sub(r"\bpdf\b", "", binary_goal)
        explicit = re.search(r"\b(?:pdf|image|screenshot|video|recording|binary)\b", binary_goal)
        mentioned = any(f.get("path") and f["path"].casefold() in binary_goal for f in unreadable)
        metadata = re.search(rf"(?i)\b{project.METADATA}\b", goal)
        entire = re.search(
            r"(?i)\b(?:all|every|each|these)\s+(?:(?:of|the|attached|uploaded|provided|input|project|source)\s+)*(?:files?|documents?|attachments?)\b",
            goal,
        )
        # Excluding every unreadable attachment still permits a text-only summary.
        if entire and goal != original:
            excluded = [
                f
                for f in unreadable
                if f.get("path")
                and f["path"].casefold() in original.casefold()
                and f["path"].casefold() not in goal.casefold()
            ]
            if len(excluded) == len(unreadable):
                entire = None
        if not content and (explicit or mentioned) and project.exclusive(files, original):
            # A text source can name a PDF without the user asking to open it.
            explicit = mentioned = False
        if (explicit or mentioned or ((entire or len(unreadable) == len(files)) and content)) and (
            not metadata or content
        ):
            return "binary", "reading a binary attachment"
        goal = original
    if required:
        return "artifact", required[0]
    if names:
        return "artifact", "named file"
    lead = resources.lead(goal)
    if (
        resources.ADVICE.match(lead)
        or "?" in goal
        or re.match(
            r"(?i)(?:summari[sz]e|compare|answer|list|translate|calculate|return|say|give a text answer)\b",
            lead,
        )
    ):
        return "text", "reviewed response"
    return "unknown", "scope needs inspection"


def supplied(session, room=1800, *, readable_only=False, proposal=None, task=None):
    """Use the same rendered range inventory as the actual small-file handoff."""
    from . import project

    if not session.files:
        return True
    selected = project.selection(session, proposal, task=task)
    entries = [f for f in session.files if not selected or f["id"] in selected]
    if not readable_only and not all(f["text"] for f in entries):
        return False
    if session.request["origin"] == "ask" and not session.request["options"].get("has_project"):
        # The classic inline text path renders complete workspace files on
        # both producer and review turns up to the document tree threshold.
        return sum(f["size"] + len(f["path"].encode()) + 16 for f in entries) <= 7900
    if room < 160:
        return False
    data = json.loads(project.overview(session.root, session.files, min(1800, room), selected))
    full = {
        s["id"] for s in data.get("samples", []) if s.get("start") == 0 and s.get("next") is None
    }
    return selected <= full if selected else len(full) == sum(f["text"] for f in session.files)


def assigned_reads(session, parts, proposal=None, *, persisted=False, sampled=None):
    """Each explicitly scoped reader needs its own continuation for omitted text."""
    from . import project

    if not session.request["options"].get("has_project"):
        return {}
    selected = project.selection(session, proposal)
    options = session.request["options"] if proposal is None else proposal
    fields = [session.request["goal"], options.get("instructions")]
    if options.get("mode") != "exact":
        fields.append(options.get("check"))
    text = "\n".join(filter(None, fields))
    view = project.overview(session.root, session.files, 1800, selected)
    unseen = project.unseen(session.files, view, "")

    def retained(text, scope, task):
        # Reopening selected files invalidates old evidence, not instructions
        # for sources that are still in scope. Replay changes in event order.
        if not persisted:
            return project.read_targets(session.files, text, scope)
        initial = project.exclusive(session.files, text, parent=scope if task != root else None)
        targets = project.read_targets(session.files, text, initial)
        changes = session.events("source_selection") + session.events("revised_reads")
        for event in sorted(changes, key=lambda e: e["id"]):
            data = event["data"]
            if event["kind"] == "source_selection":
                selected_now = set(data["files"])
                targets = {i: v for i, v in targets.items() if i in selected_now}
                if task != root:
                    continue
                additions = project.read_targets(
                    session.files, data.get("instruction", ""), selected_now
                )
            elif data.get("task") == task:
                additions = {int(i): v for i, v in data.get("targets", {}).items()}
            else:
                continue
            for i, offsets in additions.items():
                targets.setdefault(i, set()).update(offsets)
        return targets

    root = session.store.get_run(session.row["run_id"])["root_task_id"] if persisted else None
    if sampled is None:
        sampled = {}

    def price(name, task, scope, missing, owner):
        positions = retained(task, scope, owner)
        due = {}
        for i, offsets in positions.items():
            if i not in missing:
                sampled.setdefault(name, []).extend((i, n) for n in sorted(offsets or {None}))
                continue
            omitted = {n for n in offsets if n >= missing[i]}
            if offsets - omitted:
                sampled.setdefault(name, []).extend((i, n) for n in sorted(offsets - omitted))
            if omitted or not offsets:
                due[i] = omitted
        return due

    targets = price("root", text, selected, unseen, root)
    result = {}
    remaining = {i: set(offsets) for i, offsets in targets.items()}

    def assign(owner, i, offsets):
        for n, group in enumerate(project.read_groups(session.root, session.files[i], offsets)):
            result[f"{owner}/file-{i}-{n}"] = dict(files=[i], offsets=group)

    for index, part in enumerate(parts or (), 1):
        if not isinstance(part, dict):
            continue
        scoped = project.child_selection(session.files, None, part)
        effective = project.child_selection(session.files, selected, part)
        child_view = project.overview(session.root, session.files, 1800, effective)
        missing = project.unseen(session.files, child_view, "")
        task = "\n".join(
            filter(None, (part.get("goal"), part.get("check") or part.get("check_spec")))
        )
        key = part["id"].split(":", 1)[1] if persisted else f"part-{index}"
        direct = price(key, task, effective, missing, part.get("id"))
        if not direct and scoped and key not in sampled:
            omitted = effective.intersection(missing)
            if len(omitted) == 1:
                direct = {i: set() for i in omitted}
            elif omitted:
                result[key] = dict(files=sorted(omitted))
        for i, offsets in direct.items():
            if i in remaining:
                if not offsets:
                    offsets = targets[i]
                remaining[i].difference_update(offsets)
                if not remaining[i]:
                    del remaining[i]
            assign(key, i, offsets)
    for i, offsets in remaining.items():
        assign("root", i, offsets)
    if result and not targets and "root" not in sampled:
        wanted = project.unseen(session.files, view, text, selected)
        if wanted and not any(set(item["files"]) <= set(wanted) for item in result.values()):
            result["root"] = dict(files=sorted(wanted))
    # Up to 15 project continuations per assignment, plus a separately priced required write.
    owners = [key.partition("/")[0] for key in result]
    if any(owners.count(owner) > 15 for owner in set(owners)):
        raise ValueError("Required file reads exceed one assignment’s project page limit.")
    return result


def record_reads(session, parts, *, persisted=False):
    sampled = {}
    tasks = assigned_reads(session, parts, persisted=persisted, sampled=sampled)
    if tasks or sampled or persisted:
        session.event("assigned_reads", tasks=tasks, sampled=sampled)
    return sampled


def discovery(session, proposal=None, *, parts=None):
    """A general folder lookup can be covered by a relevant scoped reader."""
    if not session.request["options"].get("has_project") or not session.files:
        return 0
    if parts is None:
        parts = session.request["options"].get("subtasks")
    sampled = {}
    assigned = assigned_reads(session, parts, proposal, sampled=sampled)
    from . import project

    if "root" in sampled or (
        not parts and project.metadata_only(session.files, session.request["goal"])
    ):
        return len(assigned)
    return max(
        len(assigned),
        int(
            not supplied(session, readable_only=True, proposal=proposal)
            and any(f["text"] for f in session.files)
        ),
    )


UNSUPPORTED = {"pdf", "workbook", "spreadsheet", "zip", "pull request", "project folder"}


def separate_patch_output(text):
    """A filename can name the patch itself or an independently requested output."""
    locations = []
    _requirements(text, [], locations=locations)
    if locations:
        return True
    for part in resources.instructions(text, shared=_DELIVER):
        if not re.match(rf"(?i)^(?:{_DELIVER})\b", part):
            continue
        if re.match(
            rf"(?i)^(?:{_DELIVER})\s+(?:me\s+)?(?:(?:an?|the|separate|updated|modified|changed|revised|new|full)\s+)*"
            r"(?:cop(?:y|ies)|source (?:code|files?)|(?:changed|updated|modified|revised) (?:source|files?))\b",
            part,
        ):
            return True
        for match in _NAME.finditer(part):
            prefix = part[: match.start(1)]
            if re.search(r"(?i)\b(?:patch|diff|it)\b", prefix):
                continue
            if re.search(
                r"(?i)\b(?:report|summary|table|document|notes|analysis|explanation|copy|file|script)\b",
                prefix,
            ):
                return True
    return False


def patch_conflict(required):
    """A patch may have its own filename. It cannot double as a modified project."""
    if "patch" in required and set(required) - {"patch", "named file"}:
        return "Unmet requirement: this route cannot supply both a patch and separate changed files or other artifacts."
    return None


def edit_targets(fields, files):
    """Identify attached paths directly governed by a requested edit."""
    from . import project

    targets = set()
    for field in fields:
        if not field:
            continue
        for sentence in re.split(r"[.!?;]+(?=\s|$)|\n", field):
            coordinated = False
            for part in resources.instructions(sentence):
                direct = requested_edit(part, files)
                if not direct and not coordinated:
                    continue
                subject = re.split(
                    r"(?i)\s+(?:using|based on|with|without|according to|except|not|instead of|from)\s+",
                    part,
                    maxsplit=1,
                )[0]
                if not direct and not any(
                    subject.strip(chr(34) + "'` ").casefold().startswith(f["path"].casefold())
                    for f in files
                ):
                    coordinated = False
                    continue
                if direct == "apply":
                    # The supplied patch is evidence, not the requested edit.
                    subject = re.split(r"(?i)\s+to\s+", subject, maxsplit=1)[-1]
                    subject = re.sub(r"(?i)\S+\.(patch|diff)\b", "", subject)
                ids = project.named(files, subject)
                targets.update(f["path"] for f in files if f["id"] in ids)
                coordinated = bool(ids)
    return sorted(targets)


def check_source_output(fields, files, name, required):
    """A single named output must be capable of carrying the requested edits."""
    from pathlib import Path

    if "project change" not in required or not name:
        return
    edits = [
        part
        for field in fields
        if field
        for part in resources.instructions(field)
        if requested_edit(part, files)
    ]
    targets = edit_targets(fields, files)
    locations = []
    for field in fields:
        if field:
            _requirements(field, files, locations=locations)
    separate = (
        name in locations
        or any(re.search(r"(?i)\bin[ -]place\b", part) for part in edits)
        or any(
            re.search(
                r"(?i)\b(report|results?|explanation|summary|analysis|notes?)\b", part[: m.start(1)]
            )
            for field in fields
            if field
            for part in resources.instructions(field)
            for m in _NAME.finditer(part)
            if m[1] == name
        )
    )
    if (
        separate
        or len(targets) > 1
        or any(Path(path).suffix.casefold() != Path(name).suffix.casefold() for path in targets)
    ):
        raise ValueError(
            f"Unmet requirement: a separate project change cannot be delivered in {name}."
        )


def check_page_outputs(name, required):
    """A file downloaded by a page is distinct from an extra deliverable."""
    missing = [item for item in required if item in UNSUPPORTED or item == "patch"]
    if name and not resources.html_output(name):
        missing.append(name)
    if missing:
        raise ValueError(
            f"Unmet requirement: separate {', '.join(missing)} cannot be delivered by the page route."
        )


def record_targets(session, *, validate=True):
    """Freeze explicit file sets before route selection, including stopped intakes."""
    options = session.request["options"]
    fields = (
        session.request["goal"],
        options.get("instructions"),
        options.get("check") if options.get("mode") != "exact" else None,
    )
    fields = [v for v in fields if isinstance(v, str)]
    locations, alternatives = [], []
    groups = [
        _requirements(field, session.files, locations=locations, alternatives=alternatives)
        for field in fields
    ]
    names = list(dict.fromkeys(name for found, _ in groups for name in found))
    required = list(dict.fromkeys(item for _, items in groups for item in items))
    if fields and options.get("delivery_scope"):
        decision = delivery_scope.assess(
            fields,
            names,
            required,
            page=any(resources.page_request(f) for f in fields),
            instructions=options.get("instructions"),
            workspace=session.request["origin"] != "ask",
        )
        if decision:
            if options.get("format") == "html" or options.get("mode") == "page":
                decision["action"] = "stop"
            session.event("withheld", **decision)
            if validate and decision["action"] == "stop":
                raise ValueError(
                    "File delivery withheld. Specify the work to do now in a separate request."
                )
            return
    if not names:
        return
    if any(resources.page_request(v) for v in fields) and not any(
        resources.html_output(name) for name in names
    ):
        required.append("single HTML page")
    session.event(
        "requested_files",
        version=1,
        filenames=names,
        in_place=any(
            re.search(r"(?i)(?<![\w./-])in[ -]place(?![\w./-]|\.\w)", part)
            for field in fields
            for part in resources.instructions(_QUOTED_PATH.sub("filename", field))
            if not re.match(r"(?i)^no\s+", part)
        ),
        outputs=required + ["named file"],
        edit_targets=edit_targets(fields, session.files) if "project change" in required else [],
    )
    if validate:
        validate_destinations(names)
        if alternatives:
            raise ValueError("Choose one output path instead of giving alternatives.")
        if locations:
            from .project import validate_paths

            try:
                validate_paths([*dict.fromkeys(locations), *(f["path"] for f in session.originals)])
            except ValueError as exc:
                raise ValueError("Choose a new output path distinct from the inputs.") from exc


def validate_destinations(names):
    from .project import validate_paths

    validate_paths(names)
    # A case-insensitive filesystem can merge distinct directory spellings
    # even when the leaf filenames differ. Publication needs exact paths.
    import unicodedata

    folders = {}
    for name in names:
        parts = name.split("/")
        if name != name.strip():
            raise ValueError("Remove leading and trailing spaces from the project path")
        if any(len(part.encode()) > 255 for part in parts):
            raise ValueError("Use a shorter project path component")
        for end in range(1, len(parts)):
            prefix = "/".join(parts[:end])
            key = unicodedata.normalize("NFC", prefix).casefold()
            if folders.setdefault(key, prefix) != prefix:
                raise ValueError("Use consistent directory names in each project path")
    if any(
        part.startswith(".") or part.casefold().startswith("child-")
        for name in names
        for part in name.split("/")
    ):
        raise ValueError("Choose a distinct, supported text output filename")


def targets(session):
    events = session.events("requested_files")
    return events[-1]["data"]["filenames"] if events else []


def grouped(names):
    return len(names) > 1 or any("/" in name for name in names)


def destinations(*fields):
    return list(
        dict.fromkeys(
            n for field in fields if isinstance(field, str) for n in _requirements(field, [])[0]
        )
    )


def html_instruction(part):
    return re.match(
        rf"(?i)^(?:{_DELIVER})\s+{_MODIFIERS}(?:html (?:page|file)|web ?page)\b(?![./-]\w)",
        part,
    )


def check_group_fields(names, *fields):
    """Reject explicit directions to remove or replace a promised output."""
    paths = "|".join(re.escape(n) for n in names)
    dest = rf"""\s+(?:the\s+)?(?:file\s+)?[`'"]?(?:{paths})(?![\w/-]|\.\w)"""
    for text in fields:
        if not text:
            continue
        for part in resources.instructions(_MORE_NAMES.sub(" and ", text), shared=_DELIVER):
            if html_instruction(part):
                raise ValueError("Unmet requirement: separate HTML page in a text file set.")
        for clause in re.split(r"[.!?;]+(?=\s|$)|\n", text):
            if re.match(
                rf"""(?i)^add\s+(?:(?:another|an?|new|file)\s+)*[`'"]?{_PATH}""",
                resources.lead(clause),
            ):
                raise ValueError("Start a new request to add to a file set.")
            # A planner can narrow the set after unrelated instructions in the
            # same sentence. Check every restricted writing clause.
            for restriction in re.finditer(
                rf"(?i)\b(?:(?:(do not|don['’]t|never)|only|just)\s+({_DELIVER})"
                rf"|({_DELIVER})\s+(?:only|just))\s+",
                clause,
            ):
                verb = restriction[2] or restriction[3]
                instruction = verb + " " + clause[restriction.end() :]
                if not _IN_FILE.match(instruction):
                    continue
                named = {path.casefold() for path in destinations(instruction)}
                expected = {path.casefold() for path in names}
                if named & expected and (restriction[1] or not expected <= named):
                    raise ValueError("Conflicting instructions for the requested file set.")
            if not any(name.casefold() in clause.casefold() for name in names):
                continue
            if re.search(
                rf"(?i)\b(?:(?:omit|skip|exclude|drop|leave out|avoid)(?:\s+(?:writing|making|creating|returning|including|delivering))?|rename|delete|remove|replace|instead of|not|(?:do not|don['’]t|never)\s+(?:{_DELIVER})){dest}",
                clause,
            ) or (
                re.search(
                    rf"(?i)\b(?:(?:only|just) (?:{_DELIVER}|keep)|(?:{_DELIVER}|keep) (?:only|just)){dest}",
                    clause,
                )
                and not all(name.casefold() in clause.casefold() for name in names)
            ):
                raise ValueError("Conflicting instructions for the requested file set.")


def select_group(session, worker, *, documents=False):
    names = targets(session)
    if not grouped(names):
        return False
    options = session.request["options"]
    check_group_fields(
        names, session.request["goal"], options.get("instructions"), options.get("check")
    )
    recorded = session.events("requested_files")[-1]["data"]
    if (
        (
            documents
            and not (
                options.get("route_agreement") == 1
                and session.events("route_bound")
                and not options.get("has_project")
                and supplied(session)
            )
        )
        or options.get("mode") in ("page", "exact")
        or options.get("project_tokenizer")
        or options.get("accounting")
        or worker["kind"] != "openai"
        or recorded["in_place"]
        or recorded["outputs"] != ["named file"]
        or any(
            not name.lower().endswith(
                (".txt", ".md", ".csv", ".json", ".py", ".css", ".js", ".xml", ".tsv")
            )
            for name in names
        )
    ):
        raise ValueError(
            "Unmet requirement: use a reviewed group of new text files with a chat worker and an optional project directory."
        )
    from .project import validate_paths

    validate_paths([*names, *(f["path"] for f in session.originals)])
    session.event("file_set", version=1, filenames=names)
    return True


def outputs(goal, files, instructions=None, check=None, *, allowed=None):
    """A filename is independent of the requested content and acceptance check."""
    fields = [goal] + [v for v in (instructions, check) if v and v != goal]
    if any(not isinstance(v, str) for v in fields):
        raise ValueError("Use text for the goal, instructions and acceptance check")
    from . import project

    text = "\n".join(fields)
    project.require_inputs(files, text, project.exclusive(files, text))
    requested = [_requirements(v, files) for v in fields]
    requests = [_classify(v, files, names, items) for v, (names, items) in zip(fields, requested)]
    names = list(dict.fromkeys(name for paths, _ in requested for name in paths))
    validate_destinations(names)
    if allowed is not None:
        check_group_fields(allowed, *fields)
    if allowed is not None and names != allowed:
        raise ValueError("Unmet requirement: the requested file set changed.")
    if len(names) > 1 and allowed is None:
        raise ValueError("Multiple requested output names. Specify the primary output.")
    required = list(dict.fromkeys(item for _, items in requested for item in items))
    if names:
        required.append("named file")
    if "patch" in required and separate_patch_output(text):
        required.append("separate output")
    for kind, out in requests:
        if kind == "binary":
            return kind, out, None, required
    if required:
        return (
            "artifact",
            next((v for v in required if v != "named file"), required[0]),
            None if allowed is not None else next(iter(names), None),
            required,
        )
    return *requests[0], None, required


def root_outputs(session, goal, files, instructions, check):
    """A caller decision replaces tentative filenames only at the root."""
    if delivery_scope.held(session):
        from . import project

        fields = list(dict.fromkeys(v for v in (goal, instructions, check) if v))
        if (
            goal != session.request["goal"]
            or session.events("withheld")[-1]["data"]["action"] != "answer"
        ):
            raise ValueError("Withheld file delivery conflicts with the request")
        text = "\n".join(fields)
        project.require_inputs(files, text, project.exclusive(files, text))
        for field in fields:
            kind, output = _classify(field, files, [], [])
            if kind == "binary":
                return kind, output, None, []
        return "text", "reviewed response", None, []
    if session and session.request["options"].get("confirm_delivery"):
        events = session.events("requested_files")
        if (
            len(events) != 1
            or not events[0]["data"].get("confirmed")
            or goal != session.request["goal"]
            or instructions
            or check
            and check != goal
        ):
            raise ValueError("Changed delivery contract")
        names = targets(session)
        if names:
            return "artifact", "named file", None if grouped(names) else names[0], ["named file"]
        return "text", "reviewed response", None, []
    return outputs(
        goal,
        files,
        instructions,
        check,
        allowed=targets(session) if session and session.events("file_set") else None,
    )


def contract(session, *, text_only, instructions=None, check=None):
    kind, output, filename, required = root_outputs(
        session,
        session.request["goal"],
        session.files,
        instructions,
        check,
    )
    options = session.request["options"]
    exact = options.get("mode") == "exact"
    if exact and options.get("filename"):
        filename = options["filename"].strip()
        if "named file" not in required:
            required.append("named file")
    session.event(
        "requirements",
        version=2,
        output=output,
        outputs=required,
        filename=filename,
        edit_targets=edit_targets((session.request["goal"], instructions, check), session.files)
        if "project change" in required
        else [],
        check_range=[0, len(check.encode())] if check else None,
        source_range=[0, len(session.request["goal"].encode())],
        verification="exact file"
        if exact
        else "model review"
        if text_only
        else "job-specific check",
        qualification="unresolved" if kind == "unknown" else "output form only",
        kind_of_request=kind,
        source=(
            "caller delivery decision and original goal"
            if options.get("confirm_delivery")
            else "original goal"
        )
        + (" and accepted instructions" if instructions else "")
        + (" and review check" if check else "")
        + (" and exact filename" if exact else ""),
        instructions_range=[0, len(instructions.encode())] if instructions else None,
        evidence=[f["id"] for f in session.files],
        unreadable=[f["id"] for f in session.files if not f["text"]],
        reviewed_text_only=text_only or delivery_scope.held(session),
        **({"answer_only": True} if delivery_scope.held(session) else {}),
    )
    if kind == "binary":
        raise ValueError(f"Unmet requirement: {output}. Supply a readable text source.")
    if text_only and kind == "artifact":
        raise ValueError(
            f"Unmet requirement: {output}. This route returns reviewed text only. No artifact was delivered."
        )
    return kind


def revise_reads(session, task, text, scope):
    """Merge new read positions with the unfinished assignment before repricing."""
    from . import project

    if not session.request["options"].get("has_project"):
        return False
    view = project.overview(session.root, session.files, 1800, scope)
    missing = project.unseen(session.files, view, "")
    targets = project.read_targets(session.files, text, scope)
    if not targets:
        return False
    rid = session.row["run_id"]
    due = session.store.reads_due(rid)
    sampled = []
    for i, offsets in targets.items():
        sampled.extend((i, n) for n in sorted(offsets) if i not in missing or n < missing[i])
        if i not in missing and not offsets:
            sampled.append((i, None))
        for key, item in list(due.items()):
            if key and key.partition("/")[0] != task:
                continue
            if item["files"] and i not in item["files"]:
                continue
            offsets.update(item.get("offsets", []))
            if item.get("offset") is not None:
                offsets.add(item["offset"])
            del due[key]
        if i not in missing:
            continue
        pending = {n for n in offsets if n >= missing[i]}
        if offsets and not pending:
            continue
        for n, group in enumerate(project.read_groups(session.root, session.files[i], pending)):
            due[f"{task}/file-{i}-{n}"] = dict(files=[i], offsets=group)
    if sum(key and key.partition("/")[0] == task for key in due if key) > 15:
        raise ValueError("Required file reads exceed one assignment’s project page limit.")
    session.event(
        "revised_reads",
        task=task,
        sampled=sampled,
        targets={str(i): sorted(v) for i, v in targets.items()},
        tasks={key or "*": item for key, item in due.items()},
    )
    return True


def check_revision(session, text, task_id=None):
    """A continuation cannot silently change the selected delivery route."""
    if not session or not text:
        return
    specs = session.events("requirements")
    if not specs:
        return
    original = specs[-1]["data"]
    if session.request["options"].get("confirm_delivery") and (
        _requirements(text, session.files)[0] or resources.page_request(text)
    ):
        raise ValueError("Start a new request to change confirmed destinations.")
    if session.events("file_set"):
        check_group_fields(targets(session), text)
    if session.events("file_set") and (
        _requirements(text, session.files)[0] or resources.page_request(text)
    ):
        raise ValueError("Start a new request to change a file set.")
    kind, _, filename, requested = outputs(text, session.files)
    if kind == "binary":
        raise ValueError(
            "Unmet requirement: reading a binary attachment. Supply readable material in a new request."
        )
    prior = set(original.get("outputs", [original["output"]]))
    run = session.store.get_run(session.row["run_id"])
    if task_id and task_id != run["root_task_id"]:
        from . import project

        # A child has its own input window, check and workspace. Updating a
        # note alone cannot change these or the parent’s handoff contract.
        scoped = project.selection(session, task=task_id)
        selected = project.exclusive(session.files, text)
        if (
            (selected and selected != scoped)
            or (scoped and not selected and project.named(session.files, text) - scoped)
            or requested
            or resources.page_request(text)
        ):
            raise ValueError(
                "Start a new request to change an assignment’s sources or deliverable."
            )
        revise_reads(session, task_id, text, scoped)
        return
    task = session.store.get_task(run["root_task_id"])
    name = json.loads(task["expected"])["name"] if task["expected"] else task["reply_name"]
    if (
        (resources.page_request(text) and not resources.html_output(name))
        or (filename and filename != name)
        or set(requested) - prior - {"named file"}
    ):
        raise ValueError(
            "Unmet output requirement. Start a new request for a different deliverable."
        )

    check_source_output((text,), session.files, name, requested)
    if "project change" in requested:
        additional = set(edit_targets((text,), session.files)) - set(
            original.get("edit_targets", [])
        )
        if additional:
            if name:
                raise ValueError("Use a new request for a different source edit.")
            session.event("additional_edits", paths=sorted(additional))
    if session.files:
        from . import project

        named = project.named(session.files, text)
        prior_files = project.selection(session)
        selected = project.exclusive(session.files, text, parent=prior_files)
        if not selected and prior_files and named - prior_files:
            if re.search(r"(?i)\binstead\b", text) and len(named - prior_files) == 1:
                selected = named - prior_files
            else:
                raise ValueError(
                    "Conflicting source selection. Specify which files to use with 'Use only ...'."
                )
        if not session.request["options"].get("has_project"):
            if selected and selected != prior_files:
                raise ValueError("Start a new request to change the selected text attachments.")
            return
        if selected:
            named = selected
            children = session.store.list_tasks(parent_id=run["root_task_id"])
            for child in children:
                project.child_selection(session.files, selected, child)
            session.event(
                "source_selection",
                files=sorted(selected),
                changed=selected != prior_files,
                instruction=text,
            )
            if selected != prior_files:
                if "root" in record_reads(session, children, persisted=True):
                    return
            if supplied(session, readable_only=True):
                session.event("source_supplied", files=sorted(selected))
                return
        if revise_reads(session, run["root_task_id"], text, selected or prior_files):
            return
        if named:
            overview = project.overview(
                session.root, session.files, 1800, project.selection(session)
            )
            missing = (
                set(project.unseen(session.files, overview, text, selected or prior_files)) & named
            )
            reads = session.current_source_events("source_read")
            if missing and (
                session.store.discovery_pending(run["id"])
                or not reads
                or reads[-1]["data"]["file"] not in missing
            ):
                session.event(
                    "discovery", files=sorted(missing), reason="user selected incomplete source"
                )


def output_problem(session, paths, root):
    """Check the observed file shape before sending an answer for review."""
    from pathlib import Path

    requirements = session.events("requirements")
    if not requirements:
        return None
    spec = requirements[-1]["data"]
    output = spec["output"].lower()
    from .artifacts import result_path

    names = [result_path(p).as_posix() for p in paths]
    expected = spec.get("filename")
    if expected and expected not in names:
        return f"Unmet requirement: the requested file {expected} was not produced."
    patches = [p for p in paths if Path(p).suffix.lower() in (".patch", ".diff")]
    required = spec.get("outputs", [output])
    if problem := patch_conflict(required):
        return problem
    targets = set(spec.get("edit_targets", []))
    for event in session.events("additional_edits"):
        targets.update(event["data"]["paths"])
    if targets:
        # Versions use versions/<attempt>/<relative output path>. Comparing
        # basenames would let a different folder satisfy a required edit.
        saved = {result_path(p).as_posix(): Path(root, p) for p in paths}
        originals = {f["path"]: f["sha256"] for f in session.files}
        for source in sorted(targets):
            changed = saved.get(expected or source)
            if (
                changed is None
                or not changed.stat().st_size
                or hashlib.sha256(changed.read_bytes()).hexdigest() == originals[source]
            ):
                return f"Unmet project change: no changed version of {source} was delivered."
    if "project change" in required and len(patches) == len(paths):
        return "Unmet project change: a diff alone does not apply the edit."
    if "patch" in required or patches:
        for path in patches or paths:
            data = Path(root, path).read_text(errors="replace")
            if re.search(r"(?m)^--- .+\n\+\+\+ .+\n@@ .+@@", data) and re.search(
                r"(?m)^[+-](?![+-])", data
            ):
                return None
        return "A patch was requested but no unified diff was produced."
    if spec.get("kind_of_request") != "artifact":
        return None
    prose_only = all(
        Path(name).suffix.lower() in (".txt", ".md", ".rst", ".markdown") for name in names
    )
    if prose_only and set(required) & {"app", "application", "website", "web site"}:
        return "Unmet requirement: a written explanation alone cannot deliver an application or website."
    if (
        "project change" in required
        and not targets
        and prose_only
        and not any(f["path"] in names for f in session.files)
    ):
        return "Unmet project change: a separate explanation does not change the supplied files."
    if not targets and names == ["response.txt"] and output != "named file":
        return f"Unmet requirement: {output}. Only a text reply was produced."
    return None


def identity(worker, slots, session):
    # No source content or model output is stored in the service history.
    fields = [
        resources.endpoint(worker),
        worker["model"],
        worker["provider"],
        worker.get("reasoning", "auto"),
        bool(session.request["options"].get("has_project")),
    ]
    if worker.get("ollama"):
        fields.append("ollama")
    return hashlib.sha256(
        json.dumps(
            [
                fields,
                slots,
                4,  # Earlier profiles mixed tool requests with completed answers.
                platform.machine(),
                platform.release(),
                session.request["options"].get("documents"),
                len(session.request["goal"].encode()).bit_length(),
                sum(f["size"] for f in session.files).bit_length(),
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()


def samples(store, key, *, bounds=None):
    with store._lock:
        rows = store._conn.execute(
            "SELECT role,seconds,complete FROM service_samples WHERE profile=? ORDER BY id DESC LIMIT 96",
            (key,),
        ).fetchall()
    groups = {}
    for role, seconds, ok in rows:
        groups.setdefault(role, []).append((seconds, ok))
    supported = resources.profile(groups)
    if bounds is not None:
        # An interrupted passage, lookup or write supplies a lower bound
        # only for its own class. Do not promote one stop to a supported profile.
        for role, rows in groups.items():
            if (
                role.startswith("read:") or role in ("write", "ack", "tool")
            ) and role not in supported:
                censored = [elapsed for elapsed, ok in rows if not ok]
                if censored:
                    bounds[role] = max(censored)
    return supported


def timing(
    session,
    worker,
    role,
    seconds,
    complete,
    call=None,
    *,
    turn=None,
    booked=None,
    medium_review=False,
    single_review=False,
):
    slots = session.store.service_slots
    role = "solve" if role == "integrate" else role
    if role in ("medium:verify", "plain:verify", "single:verify"):
        role = "verify"
    operation = booked or role.partition(":")[0]
    if turn == "incomplete":
        # A failed startup, malformed response or filter tells us nothing
        # about how long this input would take to process successfully.
        role = "failed:" + role
    elif turn in ("tool", "ack", "write"):
        role = turn
    elif turn in ("cached_tool", "cached_write", "cached_ack"):
        role = "cached:" + turn.removeprefix("cached_")
    elif turn == "cached":
        role = "cached:" + role
    from . import ollama_review

    if ollama_review.enabled(worker) and (medium_review or operation == "verify"):
        # A grouped job can include both ordinary child and medium root checks.
        role = ("single:" if single_review else "medium:" if medium_review else "plain:") + role
    key = identity(worker, slots, session)
    with session.store.atomic():
        session.store._conn.execute(
            "INSERT INTO service_samples(profile,role,seconds,complete) VALUES (?,?,?,?)",
            (key, role, seconds, int(complete)),
        )
        session.event(
            "service",
            call=call,
            operation=operation,
            service_class=role,
            turn=turn,
            elapsed_s=seconds,
            complete=complete,
            slots=slots,
            profile=key,
        )


def document_roles(session, nodes):
    """Retain service classes and dependency indices without source text."""
    session.document_dependencies = document_time.dependencies(nodes)
    session.document_roles = [
        resources.document_service(node["document"])[0] for node in nodes if node.get("document")
    ]


def _read_class(role, history):
    # Generic read profiles can describe a whole workload. An observed
    # section or merge class must never stand in for a different class.
    return "read" if "read" in history and role not in history else role


def _reader_roles(session, readers, history):
    roles = session.document_roles
    if len(roles) > readers:
        return ["read"] * readers
    matched = [_read_class(role, history) for role in roles]
    discovery = "tool" if session.request["options"].get("has_project") else "read"
    return matched + [discovery] * (readers - len(roles))


def _owner_roles(write):
    return ["write", "ack"] if write else ["solve"]


def _checks(worker, session):
    from . import ollama_review

    if not ollama_review.enabled(worker):
        return "verify", "verify"
    from . import single_review

    root = "medium:verify" if session.events("file_set") else "plain:verify"
    if worker.get("reasoning") == ollama_review.FILES and single_review.destination(session):
        root = "single:verify"
    return root, "plain:verify"


def _forecast_graph(store, rid, history, sizes=None, *, carrying=None, checks=("verify", "verify")):
    services = {}
    graph = store.unfinished(rid, document_services=services, write_roles=_owner_roles(True))
    if checks[0] != "verify":
        root = store.get_run(rid)["root_task_id"]
        actual = {a["id"]: a["task_id"] for a in store.list_attempts(rid)}
        for key, (op, deps) in graph.items():
            if op == "verify":
                owner = actual.get(key, key.partition("/")[0])
                graph[key] = (
                    checks[0] if owner == root and not key.endswith("/browser") else checks[1],
                    deps,
                )
    if carrying in graph:
        # This send already carries the page. Receipt satisfies the durable check.
        _, prior = graph.pop(carrying)
        graph = {
            node: (op, prior if deps == (carrying,) else deps) for node, (op, deps) in graph.items()
        }
    # A mandatory lookup is requested first. Keep the live attempt ID
    # on that send and price the continuation as the original producer.
    for key, (op, deps) in graph.items():
        if key.endswith("/discovery") and op == "read":
            (producer,) = deps
            original, prior = graph[producer]
            graph[producer] = ("tool", prior)
            graph[key] = (original, deps)
    for key, (role, size) in services.items():
        graph[key] = (_read_class(role, history), graph[key][1])
        if sizes is not None and size:
            sizes[key] = size
    return graph


def _remaining_steps(store, graph, profile, bounds=None):
    # Deduct elapsed service only while a transport actually holds a slot.
    with store._lock:
        active = dict(store.active_sends)
    now = time.monotonic()
    steps = []
    for key, (op, deps) in graph.items():
        duration = profile.get(op, {}).get("conservative", (bounds or {}).get(op, 0))
        if key in active:
            interval = active[key]
            start, end = interval
            # A later submission must still see a reader using its extra time.
            until = (
                end
                if isinstance(interval, resources.ExtendedSection)
                else min(start + duration, end)
            )
            duration = max(0, until - now)
        continuation = bool(deps) and (
            op in ("verify", "medium:verify", "plain:verify", "single:verify")
            or key.endswith(("/discovery", "/write"))
        )
        steps.append(resources.Step(key, duration, deps, continuation=continuation))
    return steps


def earlier_work(session, *, timed_only=False):
    """Synchronous work pauses the local queue even on a different endpoint."""
    store = session.store
    with store._lock:
        for run in store.list_runs(active_only=True):
            rid = run["id"]
            if rid == session.row.get("run_id"):
                break
            if timed_only and not run["deadline"]:
                continue
            if run["deadline"] and store.remaining_time(rid) <= 0:
                continue
            if store.has_submission(rid) and store.unfinished(rid):
                return True
    return False


def commitments(session, worker, *, running=()):
    """Rebuild the earlier queue from remaining operations, not expired forecasts."""
    from . import submission

    store = session.store
    slots = store.service_slots
    bookings = []
    unknown = 0
    # A cold task holds a real thread even when its estimated duration is
    # zero. Admission and cutoff can also observe live transports even
    # without a controller-supplied list of dispatched attempts.
    live = {}
    with store._lock:
        occupied = set(running).union(store.active_sends)
    for aid in occupied:
        attempt = store.get_attempt(aid)
        if attempt:
            live.setdefault(attempt["run_id"], set()).add(attempt["task_id"])
    cold = []
    horizon = 0

    def occupancy(row):
        return resources.occupancy(bookings, resources.endpoint(row), slots, store.executor_slots)

    with store._lock:
        for run in store.list_runs(active_only=True):
            rid = run["id"]
            if rid == session.row.get("run_id"):
                break
            if run["deadline"] and store.remaining_time(rid) <= 0:
                continue
            prior = submission.load(store, rid)
            if not prior:
                continue
            root = store.get_task(run["root_task_id"])
            other = store.get_worker(root["worker_id"]) if root else None
            if not other:
                continue
            if selected := prior.events("selected"):
                original = selected[-1]["data"]
                other = {
                    **other,
                    "ollama": original.get("ollama", False),
                    **{
                        k: original[k]
                        for k in ("model", "endpoint", "provider", "reasoning")
                        if k in original
                    },
                }
            bounds = {}
            history = samples(store, identity(other, slots, prior), bounds=bounds)
            graph = _forecast_graph(store, rid, history, checks=_checks(other, prior))
            if not graph:
                continue
            active = {}
            if rid in live:
                active = {
                    a["id"]: a["task_id"]
                    for a in store.list_attempts(rid)
                    if a["task_id"] in live[rid]
                }
            held = {
                owner
                for key, owner in active.items()
                if key in graph and graph[key][0] not in history
            }
            cold.extend(resources.endpoint(other) for _ in held)
            if not all(op in history for op, _ in graph.values()):
                unknown += 1
            steps = _remaining_steps(store, graph, history, bounds)
            schedule = resources.schedule(steps, slots, busy=occupancy(other))
            # A timeout bound is not an upper bound. Keep a live unknown
            # task on its lane through the forecast, even if it has already
            # outlasted the sample. Include its own remaining bound once.
            horizon = max(horizon, schedule.finish)
            bookings.extend(
                (resources.endpoint(other), start, end)
                for key, (_, start, end) in schedule.intervals.items()
                if end > start and active.get(key, key.partition("/")[0]) not in held
            )
    if horizon and cold:
        bookings.extend((server, 0, horizon) for server in cold)
    return occupancy(worker), unknown


def can_start(store, task, worker, running):
    """Recheck the producer and synchronous checks before claiming a thread."""
    from . import submission

    rid = task["run_id"]
    session = submission.load(store, rid)
    if not session or not worker:
        return True
    busy, _ = commitments(session, worker, running=running)
    if not busy:
        return True
    slots = store.service_slots
    bounds = {}
    history = samples(store, identity(worker, slots, session), bounds=bounds)
    graph = _forecast_graph(store, rid, history, checks=_checks(worker, session))
    tid = task["id"]
    pending = [key for key in graph if key.startswith(tid + "/")]
    if not pending:
        return True
    # An operation of unknown length cannot be assumed to fit into a
    # temporary gap before a reserved parallel phase.
    if any(graph[key][0] not in history for key in pending):
        siblings = sum(
            1 for aid in running if (attempt := store.get_attempt(aid)) and attempt["run_id"] == rid
        )
        return siblings + len({lane for lane, _, _ in busy}) < slots
    steps = _remaining_steps(store, graph, history, bounds)
    plan = resources.schedule(steps, slots, busy=busy)
    return plan.intervals[pending[0]][1] == 0


def check_isolation(session, worker):
    """An isolated waiter cannot advance the queue whose time it would use."""
    if session and worker and earlier_work(session, timed_only=True):
        raise ValueError("An earlier timed job needs the queue. Use submit_prompt and wait().")


def decide(
    session,
    worker,
    *,
    parts,
    readers=0,
    exact=False,
    browser=False,
    write=False,
    manual=False,
    eligible=True,
):
    """Choose between feasible proposals. Never silently drop user-specified work."""
    if rid := session.row.get("run_id"):
        run = session.store.get_run(rid)
        left = session.store.remaining_time(rid)
        balance = None if run["max_calls"] is None else run["max_calls"] - run["calls_reserved"]
    else:
        left = session.remaining()
        balance = None if session.limit is None else session.limit - session.used
    slots = session.store.service_slots
    bounds = {}
    history = samples(session.store, identity(worker, slots, session), bounds=bounds)
    reader_roles = _reader_roles(session, readers, history)
    cash = resources.cash_calls(
        session.request["options"].get("cloud_budget"), worker.get("est_cost_per_call")
    )
    busy, unknown = commitments(session, worker)
    dependencies = document_time.tree(session, readers)
    options = []
    owner_check, child_check = _checks(worker, session)
    for n in dict.fromkeys((parts, 0)):
        count = resources.minimum(
            parts=n, readers=readers, exact=exact, browser=browser, write=write
        )
        roles = set(_owner_roles(write))
        if n:
            roles.update(("solve", child_check))
        if not exact or browser:
            roles.add(owner_check)
        roles.update(reader_roles)
        row = dict(parts=n, minimum=count, timing="unknown")
        if balance is not None and balance < count:
            row["rejected"] = "insufficient calls for required work and checks"
        if cash is not None and cash < count:
            row["rejected"] = "cash budget cannot cover required work and checks"
        if not n and parts and (manual or not eligible):
            row["rejected"] = "required split or unqualified direct route"
        measured = roles <= history.keys()
        document = bool(session.document_roles and readers)
        if document:
            limit = resources.worker_limit(left is not None)
            excess = document_time.over_limit(roles, history, write, limit)
            row.update(reader_schedule="tree" if dependencies else "serial", worker_limit_s=limit)
            if excess:
                row["over_limit_s"] = excess
                row.setdefault("rejected", "worker limit: forecast_miss")
        if (
            document
            or measured
            or busy
            or roles.intersection(history)
            or roles.intersection(bounds)
        ):
            for mode in ("expected", "conservative") if measured else ("conservative",):
                profile = {k: history[k][mode] if k in history else bounds.get(k, 0) for k in roles}
                if owner_check != "verify":
                    profile.update(
                        verify=profile.get(owner_check, 0), child_verify=profile.get(child_check, 0)
                    )
                profile["save"] = resources.save_allowance(left)
                steps = resources.workload(
                    parts=n,
                    readers=readers,
                    reader_roles=reader_roles,
                    reader_dependencies=dependencies,
                    profile=profile,
                    exact=exact,
                    browser=browser,
                    write=write,
                )
                if document and mode == "conservative":
                    classes = (
                        reader_roles
                        + ["solve", child_check] * n
                        + _owner_roles(write)
                        + [owner_check] * (int(not exact) + int(browser))
                    )
                    row["pace"] = document_time.pace(
                        classes, history, bounds, left, resources.first_free(slots, busy)
                    )
                    row["timing_basis"] = "schedule" if measured else "serial reserve"
                if not measured:
                    # The dispatch cutoff budgets partially known service
                    # serially. Do not rely on speculative overlap at intake.
                    row["known_seconds"] = resources.first_free(slots, busy) + sum(
                        s.seconds for s in steps
                    )
                    if left is not None and row["known_seconds"] >= left:
                        row.setdefault("rejected", "forecast_miss")
                    continue
                estimate = resources.schedule(steps, slots, left, busy=busy)
                row[mode] = estimate.finish
                if mode == "conservative":
                    row.update(
                        timing=estimate.status, intervals=estimate.intervals, latest=estimate.latest
                    )
                    if estimate.status != "fits":
                        row.setdefault("rejected", estimate.status)
        options.append(row)
    valid = [o for o in options if not o.get("rejected")]
    chosen = valid[0] if valid else None
    if len(valid) > 1:
        if all("conservative" in o for o in valid):
            chosen = min(valid, key=lambda o: (o["conservative"], o["minimum"]))
        elif not browser and parts > 1 and slots == 1 and left is not None and eligible:
            # Unknown speed: one serial service cannot be presumed to work in parallel.
            chosen = valid[-1]
    session.event(
        "allocation",
        options=options,
        busy=busy,
        unknown_jobs=unknown,
        **(
            {
                "prior_planning_timeout": any(
                    e["data"].get("operation") in ("draft", "plan")
                    and e["data"].get("turn") == "timeout"
                    for e in session.events("service")
                )
            }
            if session.document_roles and not rid
            else {}
        ),
        slots=slots,
        available_calls=balance,
        remaining_s=left,
        profile=history,
        censored_bounds=bounds,
        manual=manual,
        selected=chosen["parts"] if chosen else None,
    )
    if chosen is None:
        raise ValueError("No admissible route: " + options[0]["rejected"])
    if not rid:
        session.route = dict(
            parts=chosen["parts"], readers=readers, exact=exact, browser=browser, write=write
        )
    return chosen["parts"]


def confirm(session, worker, plan):
    """Price the actual tree and competing work inside the creation transaction."""
    delivery_scope.check_plan(session, plan)
    if not session or not session.route:
        return
    nodes = (plan or {}).get("tasks", [])
    document_roles(session, nodes)
    readers = sum(bool(node.get("document")) for node in nodes)
    if (
        nodes
        and session.request["options"].get("route_agreement")
        and session.events("route_bound")
    ):
        raise ValueError("Document scope changed after planning")
    route = dict(
        session.route,
        parts=len(nodes) - readers,
        readers=readers + discovery(session, parts=nodes),
    )
    decide(session, worker, manual=True, **route)
    record_reads(session, nodes)


def protect_plan(session, *, readers=0, parts=0, exact=False, browser=False, write=False):
    """Retain the actual execution graph for every turn of a planning request."""
    session.work = dict(readers=readers, parts=parts, exact=exact, browser=browser, write=write)
    session.minimum = resources.minimum(**session.work)


def protect_execution(session, worker, readers, browser, *, adaptive=False, write=False):
    """Before optional routing or drafting, price the smallest supported route."""
    remaining = session.remaining()
    if earlier_work(session):
        session.event("direct", reason="preserve earlier queued work before optional planning")
        return True
    if remaining is None and not session.document_roles:
        return False
    bounds = {}
    history = samples(
        session.store, identity(worker, session.store.service_slots, session), bounds=bounds
    )
    owner_check, _ = _checks(worker, session)
    roles = (
        _reader_roles(session, readers, history)
        + _owner_roles(write)
        + [owner_check] * (1 + int(browser))
    )
    draft = history.get("plan" if adaptive else "draft", {}).get("conservative")
    if session.document_roles:
        excess = document_time.over_limit(
            roles, history, False, resources.worker_limit(remaining is not None)
        )
        if draft is not None and draft >= resources.ATTACHED_DRAFT_LIMIT:
            excess["draft"] = draft
        if excess:
            session.event("direct", reason="worker limit: forecast_miss", over_limit_s=excess)
            return True
    if remaining is None:
        return False
    missing = sorted(set(roles) - history.keys())
    if missing and draft is None and not set(roles).intersection(bounds):
        return False
    execution = sum(
        history.get(role, {}).get("conservative", bounds.get(role, 0)) for role in roles
    ) + resources.save_allowance(remaining)
    dependencies = document_time.tree(session, readers)
    if dependencies and not missing:
        profile = {k: v["conservative"] for k, v in history.items()}
        steps = resources.workload(
            readers=readers,
            reader_roles=roles[:readers],
            reader_dependencies=dependencies,
            browser=browser,
            write=write,
            profile=dict(
                profile, verify=profile[owner_check], save=resources.save_allowance(remaining)
            ),
        )
        execution = resources.schedule(steps, session.store.service_slots).finish
    skip = draft is None or execution + draft >= remaining
    session.event(
        "preflight",
        remaining_s=remaining,
        execution_s=execution,
        draft_s=draft,
        unknown_roles=missing,
        skip_optional=skip,
    )
    if skip:
        session.event("direct", reason="preserve execution and checks before optional planning")
    return skip


def share(remaining, operations):
    if remaining is None:
        return None
    if remaining <= 0:
        raise ValueError("Submission deadline expired")
    # Reserve a bounded share even for saving a small final result.
    return resources.allocate(
        remaining, [0] * max(1, operations), protected=resources.save_allowance(remaining)
    )[0]


def _recovering_draft(session, run, worker, attempt):
    """Only a fresh, unsent local document run following its own draft timeout."""
    from urllib.parse import urlsplit

    store = session.store
    if (
        run["calls_made"]
        or session.request["origin"] != "ask"
        or worker["kind"] != "openai"
        or worker["provider"]
        or urlsplit(resources.endpoint(worker)).hostname not in ("localhost", "127.0.0.1")
        or not session.events("discarded_plan")
    ):
        return False
    rid = run["id"]
    with store._lock:
        if store._conn.execute(
            "SELECT 1 FROM events WHERE run_id=? AND type='continued' LIMIT 1", (rid,)
        ).fetchone() or any(a["id"] != attempt for a in store.list_attempts(rid)):
            return False
    services = session.events("service")
    errors = session.events("transport_error")
    if not services or not errors:
        return False
    service, error = services[-1]["data"], errors[-1]["data"]
    return (
        service.get("operation") == "draft"
        and service.get("turn") == "timeout"
        and service.get("profile") == identity(worker, store.service_slots, session)
        and error.get("call") == service.get("call")
        and error.get("role", {}).get("worker") == worker["id"]
        and not earlier_work(session)
    )


def cutoff(session, req, role, worker, planning, *, queued=False):
    """Called after queueing. The current operation is included exactly once."""
    store = session.store
    rid = session.row["run_id"]
    req.meta.pop("section_extra_s", None)
    if queued:
        req.meta.pop("recovery", None)
    doc_sizes = {}
    weights = None
    bounds = {}
    history = samples(store, identity(worker, store.service_slots, session), bounds=bounds)
    owner_check, child_check = _checks(worker, session)
    if planning:
        if not queued:
            # A board draft can wait for an active producer and review. It
            # cannot itself advance an earlier job that is still queued.
            check_isolation(session, worker)
        seconds = session.remaining()
        if session.work:
            reader_roles = _reader_roles(session, session.work["readers"], history)
            future = (
                reader_roles
                + ["solve", child_check] * session.work["parts"]
                + _owner_roles(session.work["write"])
                + [owner_check] * (int(not session.work["exact"]) + int(session.work["browser"]))
            )
        else:
            future = ["read"] * max(0, session.minimum - 2) + ["solve", owner_check][
                : session.minimum
            ]
        balance = None if session.limit is None else session.limit - session.used
    else:
        run = store.get_run(rid)
        seconds = store.remaining_time(rid)
        progress = req.meta.get("source_progress")
        carrying = None
        if progress:
            carrying = (progress.get("assigned") or run["root_task_id"]) + "/discovery"
        graph = _forecast_graph(
            store, rid, history, doc_sizes, carrying=carrying, checks=(owner_check, child_check)
        )
        future = [op for key, (op, _) in graph.items() if key != role["attempt"]]
        balance = None if run["max_calls"] is None else run["max_calls"] - run["calls_made"]
    count = 1 + len(future)
    current = role["kind"] if planning else graph.get(role["attempt"], (role["kind"], ()))[0]
    lower = [bounds.get(op, 0) for op in [current, *future]]
    if planning:
        document = bool(session.document_roles)
    else:
        # Finished readers are absent from the live graph. Keep protecting
        # the writer and its review even after the final digest is ready.
        with store._lock:
            document = bool(doc_sizes) or bool(
                store._conn.execute(
                    "SELECT 1 FROM tasks WHERE run_id=? AND document IS NOT NULL LIMIT 1", (rid,)
                ).fetchone()
            )
    delay = 0
    if seconds is None:
        budget = None
    else:
        floors = [history.get(op, {}).get("conservative", 0) for op in [current, *future]]
        waiting = 0
        if queued and not planning:
            waiting = sum(
                a["status"] == "dispatched" and a["id"] != role["attempt"]
                for a in store.list_attempts(rid)
            )
        save = resources.save_allowance(seconds)
        busy, unknown = commitments(session, worker)
        delay = resources.first_free(store.service_slots, busy)

        def refuse(reason, **details):
            # This decision precedes a send. Keep it separate from the attempt
            # balance and from any earlier reply on the same node.
            if seconds > 0:
                session.event(
                    "time_stop",
                    role=role,
                    stage="queue" if queued else "service",
                    reason=reason,
                    service_class=current,
                    remaining_s=seconds,
                    calls_including_holds=balance,
                    mandatory=count,
                    save_s=save,
                    first_free_s=delay,
                    unknown_jobs=unknown,
                    slot_limit=store.service_slots,
                    **details,
                )

        def windows_for(*, hold=None, **kwargs):
            prices = floors if hold is None else [floors[0], hold]
            try:
                return resources.service_windows(seconds, prices, **kwargs)
            except ValueError as exc:
                # Record only the allocator's refusal, never a validation error.
                if exc.args == (resources.MANDATORY_MISS,):
                    if hold is None:
                        refuse(
                            "serial",
                            estimated_s=sum(floors),
                            lower_s=sum(lower),
                            unmeasured=floors.count(0),
                        )
                    else:
                        refuse("planning", current_s=prices[0], hold_s=prices[1])
                raise

        recovering = (
            queued
            and not planning
            and store.service_slots == 1
            and role["attempt"] in doc_sizes
            and not waiting
            and not busy
            and not unknown
            and _recovering_draft(session, run, worker, role["attempt"])
        )
        if recovering and seconds <= save + sum(floors) + sum(lower):
            # No acquisition is possible. Preserve an unsent trace even
            # when service_windows cannot assign the previous queue share.
            req.meta["queued_service"] = current
            req.meta["recovery"] = document_time.recovery_window(seconds, save, floors, lower, None)
            return 0
        if delay + save >= seconds:
            refuse("occupied")
            raise ValueError("Earlier work occupies remaining deadline: forecast_miss")
        if planning and session.work and (store.service_slots > 1 or busy) and all(floors[1:]):
            profile = {k: v["conservative"] for k, v in history.items()}
            if owner_check != "verify":
                profile.update(
                    verify=profile.get(owner_check, 0), child_verify=profile.get(child_check, 0)
                )
            steps = resources.workload(
                **session.work,
                reader_roles=reader_roles,
                reader_dependencies=document_time.tree(session, session.work["readers"]),
                profile=dict(profile, save=0),
            )
            hold = resources.schedule(steps, store.service_slots, busy=busy).finish
            budget = windows_for(hold=hold, protected=save)[0]
            if queued:
                # Time until a lane opens is already included in the hold. The
                # service cutoff is recomputed after acquiring the actual slot.
                budget += delay
        elif (
            not planning
            and (store.service_slots > 1 or busy)
            and all(floors)
            and role["attempt"] in graph
        ):
            steps = _remaining_steps(store, graph, history, bounds)
            estimate = resources.schedule(steps, store.service_slots, seconds - save, busy=busy)
            if estimate.status != "fits":
                refuse(estimate.status, finish_s=estimate.finish)
                raise ValueError("Remaining parallel schedule: " + estimate.status)
            job = role["attempt"]
            budget = floors[0] + max(
                0, estimate.latest[job] - (0 if queued else estimate.intervals[job][1])
            ) / len(steps)
            if queued:
                budget += estimate.intervals[job][1]
        else:
            if doc_sizes and store.service_slots == 1 and not waiting and not all(floors):
                # Cold serial estimate, in relative input bytes. Include a fixed
                # instruction/summary allowance and protect the owner and reviewer.
                keys = [role["attempt"], *(key for key in graph if key != role["attempt"])]
                weights = [2048 + doc_sizes[key] if key in doc_sizes else 6144 for key in keys]
                # Give a cold reader the same uncertainty margin as a measured
                # operation. Renormalization preserves downstream shares and
                # never draws from measured work, queuing or the save reserve.
                if keys[0] in doc_sizes and not floors[0]:
                    weights[0] *= resources.SERVICE_MARGIN
            # The queue-only waiting count also controls the sum below.
            # A sibling must disable borrowing without enlarging that sum.
            section = (
                not planning
                and role["attempt"] in doc_sizes
                and current.startswith("read:section:")
                and floors[0] >= resources.DISPATCH_TARGET
            )
            isolated = (
                not queued
                and store.service_slots == 1
                and not busy
                and not unknown
                and (section or 0 < floors[0] < resources.DISPATCH_TARGET)
                and not all(floors)
                and (
                    planning
                    or not any(
                        a["status"] == "dispatched" and a["id"] != role["attempt"]
                        for a in store.list_attempts(rid)
                    )
                )
            )
            windows = windows_for(
                protected=save + delay,
                weights=weights,
                lower=lower,
                dispatch=isolated and not section,
                section=isolated and section,
            )
            if isolated and section and windows[0] > floors[0]:
                req.meta["section_extra_s"] = windows[0] - floors[0]
            budget = sum(windows[: 1 + waiting]) + (delay if queued else 0)
    if queued:
        if seconds is not None and recovering:
            recovery = document_time.recovery_window(seconds, save, floors, lower, budget)
            req.meta["recovery"] = recovery
            budget = recovery["recovery_s"]
        req.meta["queued_service"] = current
        return budget
    if budget is not None and not math.isfinite(budget):
        raise ValueError("Invalid operation window")
    # On timeout there is no reply to classify. Use the actual booking
    # for this send, which may be a lookup before a required write.
    req.meta["booked_service"] = current
    details = {}
    if document:
        if extra := req.meta.get("section_extra_s"):
            details["section_extra_s"] = extra
        required = history.get(current, {}).get("conservative", 0)
        if not planning and role["attempt"] in graph:
            required = document_time.request_cost(graph, role["attempt"], history)
        req.meta["request_floor_s"] = required
        req.meta["continuation_s"] = max(
            0, required - history.get(current, {}).get("conservative", 0)
        )
        details.update(
            pace=document_time.pace([current, *future], history, bounds, seconds, delay),
            request_floor_s=required,
        )
    session.event(
        "allowance",
        role=role,
        remaining_s=seconds,
        remaining_calls=balance,
        mandatory=count,
        **details,
        service_class=current,
        **({"censored_lower_s": lower} if any(lower) else {}),
        **(
            {"weights": weights, "floors": floors, "basis": "document bytes for unmeasured roles"}
            if weights
            else {}
        ),
        seconds=budget,
        slot_limit=store.service_slots,
    )
    return budget


# An output form does not establish that the user permits a one-writer answer.
# Keep the incumbent route when the request names a workflow or outside input.
_WORKFLOW = re.compile(
    r"(?ix)\b(?:plan\w*|decompos\w*|sub[- ]?tasks?|split|parallel|independent(?:ly)?|"
    r"delegat\w*|assign\w*|agents?|workers?|models?|nodes?|tools?|browser|browse|web|"
    r"search\w*|look\s+up|research|internet|online|fetch|external|latest|current(?:ly)?|"
    r"today['’]?s?|live|citations?|sources?\s+outside|run|execut\w*|download|upload|"
    r"break|divide|distribute|separate|llms?|sub[- ]?problems?|before\s+answering|"
    r"invoke|call|functions?|read[- ]?file|\w+_\w+|plugins?|connectors?|commands?|"
    r"myrmia|draft\w*|work[- ]?orders?|workflows?|scratch[- ]?pads?|shared[- ]?notes?|"
    r"orchestrat\w*|rout(?:e|ing)|handoffs?|branches|stages?|phases?|sub[- ]?jobs?|"
    r"propos(?:e|als?)|outline|break\s+(?:it|this|that|the\s+task)\s+(?:down|up)|"
    r"combine|merge|writers?|solvers?|contributors?|bots?|checkers?|assistants?|researchers?|"
    r"gpt\w*|chatgpt|gemini|claude|llama\w*|qwen\w*|ollama|deepseek|copilot|"
    r"ask|reviewers?|assistants?|experts?|specialists?|evaluators?|collaborat\w*|"
    r"first\s+(?:have|get|obtain|check|prepare|draft)|cross[- ]?check|multi[- ]?step|"
    r"children|child|sub[- ]?agents?|teammates?|separately|other\s+people|team\s+members?|"
    r"consult|check\s+(?:with|against)|refer\s+to|according\s+to|wikipedia|google|bing|"
    r"calculator|interpreter|program|database|query|plugin|command|service|checkpoints?|"
    r"scripts?|terminal|shell|python|api|https?|www)\b"
)


def _inline_request(session):
    """Decline unknown dependencies in either the request or its acceptance check."""
    options = session.request["options"]
    names = {f["path"].casefold() for f in session.files}
    for text in (session.request["goal"], options.get("check") or ""):
        if _WORKFLOW.search(text):
            return False
        if not names and re.search(
            r"(?i)\b(?:attached|attachments?|upload\w*|files?|links?|sources?|documents?|datasets?|spreadsheet|workbook|repo(?:sitory)?|folder|appendix)\b",
            text,
        ):
            return False
        # A named dependency must be present. Reject unknown extensions too.
        if any(
            match.casefold() not in names
            for match in re.findall(r"(?i)\b[\w/-]+\.[a-z][\w.-]*\b", text)
        ):
            return False
        # Catch procedure requirements without relying on a list of tool or
        # provider names. Prefer the original planner in ambiguous cases.
        if re.search(
            r"(?i)\b(?:use|using|via|through|with the help of|have|instruct|recruit|get|send to|pass to|start by|begin by|by means of|work with)\s+(?:\w+[- ]+){0,5}(?:to |for |each |verify|check|solve|answer|calculate|evaluate|compute|compare|perform|confirm|before |first\b)|"
            r"(?:^|[.!?\n]\s*)\s*(?:please\s+)?(?:use|using|consult|access|open|visit|retrieve|obtain|read|gather|inspect|verify with|check with|load|launch|start by|begin by|work with)\b",
            text,
        ):
            return False
    return True


def draft_choice(session, worker, *, enabled, direct, readers):
    """Observe an optional spending choice. No new hold or change to verification."""
    remaining = None if session.limit is None else session.limit - session.used
    minimum = session.minimum
    pair = resources.minimum()
    options = session.request["options"]
    eligible = (
        direct
        and not readers
        and minimum == resources.minimum()
        and not options.get("has_project")
        and not options.get("accounting")
        and session.request["origin"] == "ask"
        and _inline_request(session)
        and worker["kind"] == "openai"
        and not worker["provider"]
        and worker["est_cost_per_call"] == 0
    )
    reason = "ineligible route"
    change = False
    known = window = required = None
    missing = []
    if eligible and remaining == minimum + pair:
        from . import documents

        # Screen the inline envelope before claiming the direct route. Allow for
        # repeated input, chat framing, tool help, checker evidence and generation.
        # Dispatch still fits actual messages including any subsequent feedback.
        probe = dict(worker, _remaining=session.remaining)
        size = documents.context(probe)
        window = probe.get("_verified")
        # Reuse this one measurement when constructing the immediate draft.
        # Dispatch still rechecks the active window independently.
        session.draft_window = (size, window)
        if window and options.get("context"):
            window = min(window, options["context"])
        total = len(session.request["goal"].encode()) + len((options.get("check") or "").encode())
        total += sum(f["size"] + len(f["path"].encode()) + 64 for f in session.files)
        required = 4 * total + 12288
        if not window or window < required:
            eligible = False
            reason = "unverified or insufficient space for reviewed direct text"
    available = session.remaining()
    if eligible:
        reason = "draft does not change repair headroom"
        if remaining == minimum + pair:
            estimates = samples(
                session.store, identity(worker, session.store.service_slots, session)
            )
            roles = ["solve", "verify", "repair", "verify"]
            missing = sorted(set(roles) - estimates.keys())
            times = [estimates.get(role, {}).get("conservative", 0) for role in roles]
            available = session.remaining()
            known = sum(times) + resources.save_allowance(available)
            if max(times) >= resources.worker_limit(session.deadline):
                reason = "known service time reaches the per-call limit"
            elif available is not None and known >= available:
                reason = "known service times exceed remaining window"
            else:
                change = True
                reason = "only a direct start leaves two sends after the first check"
    session.event(
        "draft_choice",
        eligible=eligible,
        enabled=enabled,
        proposed_skip=change,
        skip=enabled and change,
        reason=reason,
        remaining=remaining,
        mandatory=minimum,
        repair_pair=pair,
        after_direct=None if remaining is None else remaining - minimum,
        after_one_draft=None if remaining is None else remaining - minimum - 1,
        remaining_s=available,
        known_service_s=known,
        unknown_roles=missing,
        context_window=window,
        screen_bytes=required,
    )
    return enabled and change
