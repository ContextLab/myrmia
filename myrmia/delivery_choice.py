"""An explicit caller decision about new text paths before planning."""

import json
import re
import unicodedata
import uuid

from . import allocation, decisions, local_ollama, project, resources

EXTENSIONS = (".md", ".csv", ".txt", ".json", ".tsv", ".js", ".py", ".xml", ".css")
LEFT = " \r\t\n(\"'“‘`["
END = r"""(?=$|\s|[.!?,;:]+(?=\s|$)|["'”’`\])](?![\w/-]|\.[\w/-]))"""
TOKEN = re.compile(
    r"""(?<![^\s("'“‘`\[])[\w.\u0300-\u036f/-]+(?ai:\.(?:md|csv|txt|json|tsv|js|py|xml|css))"""
    + END
)
QUESTION = (
    "Which new text files should Myrmia deliver now? Reply with a JSON array of exact paths "
    "from the request in delivery order. Use [] for a text answer only (stored internally "
    "as response.txt), or decline to stop. Mentions and guesses are tentative and may include "
    "fragments, inputs or withdrawn instructions. Nothing is preselected."
)


class DeliveryQuestion(RuntimeError):
    """A durable intake question, answerable through Client.respond_delivery."""

    def __init__(self, sid, question):
        self.submission_id = sid
        self.question = question
        super().__init__(
            f"{QUESTION}\nSubmission {sid}\nQuestion {question['id']}\n"
            + json.dumps(question["scope"], ensure_ascii=False, indent=2)
            + "\nUse respond with these IDs and --delivery, or --deny with a reason."
        )


def _key(text):
    return unicodedata.normalize("NFC", text).casefold()


def _occupied(goal, sources):
    """Source intervals in normalized text. A directory is part of the name."""
    text = _key(goal)
    spans = []
    for source in sources:
        name = _key(source)
        i = text.find(name)
        while i >= 0:
            end = i + len(name)
            if (
                not i
                or not (text[i - 1].isalnum() or text[i - 1] in "_/-")
                or text[:i].endswith("./")
            ) and not re.match(r"[\w/-]|\.\w", text[end:]):
                spans.append((i, end))
            i = text.find(name, i + 1)
    return spans


def _overlaps(goal, start, end, occupied):
    left, right = len(_key(goal[:start])), len(_key(goal[:end]))
    # An explicitly quoted longer name can share a final word with a source.
    quoted = (
        start and goal[start - 1] in "\"'“‘`" and goal[end : end + 1] in ('"', "'", "”", "’", "`")
    )
    return any(
        i < right and left < j and not (quoted and left < i and j == right) for i, j in occupied
    )


def literal(goal, path, sources):
    """Validate a caller-selected occurrence independently of the short hints."""
    if not path.lower().endswith(EXTENSIONS):
        return False
    occupied = _occupied(goal, sources)
    for match in re.finditer(re.escape(path) + END, goal):
        start = match.start()
        if start and goal[start - 1] not in LEFT:
            continue
        if not _overlaps(goal, start, match.end(), occupied):
            return True
    return False


def _mentions(goal, sources):
    """Hints only. Positions are Python character offsets in the original request."""
    occupied = _occupied(goal, sources)
    for match in TOKEN.finditer(goal):
        end = match.end()
        prefix = re.search(r"(?:[\w/-]+ ){0,3}$", goal[: match.start()])
        starts = [match.start()] + [
            prefix.start() + word.start() for word in re.finditer(r"[\w/-]+ ", prefix[0])
        ][::-1]
        supplied = _overlaps(goal, match.start(), end, occupied)
        yield dict(
            end=end,
            supplied=supplied,
            spans=[dict(start=i, text=goal[i:end]) for i in starts],
        )


def _worker(client, options):
    from . import board, ollama_review

    worker = board.selected_worker(client._controller, options)
    if worker["provider"] or not board.local_worker(worker) or ollama_review.enabled(worker):
        raise ValueError("Delivery confirmation requires a local chat worker")
    return worker


def check_worker(session, worker):
    if not session.request["options"].get("confirm_delivery"):
        return
    expected = session.events("selected")[0]["data"]
    if worker:
        local_ollama.validate(worker)
    if (
        not worker
        or not worker["enabled"]
        or bool(worker.get("ollama")) != expected.get("ollama", False)
        or any(worker.get(k) != expected[v] for k, v in (("id", "worker"), ("kind", "adapter")))
        or any(
            worker.get(k, "auto") != expected[k]
            for k in ("model", "endpoint", "provider", "reasoning", "est_cost_per_call")
        )
    ):
        raise ValueError("The selected delivery worker changed")


def _masked(goal, files):
    """Preserve offsets while protecting names from clause and action splitting."""
    spans = [
        (m.start(), m.end())
        for m in re.finditer(
            r"""(?<!\w)(?:“[^”\n]*”|‘[^’\n]*’|"[^"\n]*"|'[^'\n]*'|`[^`\n]*`)""", goal
        )
    ]
    for i in project.named(files, goal):
        spans.extend(
            (m.start(), m.end())
            for m in re.finditer(
                r"(?<![\w./-])" + re.escape(files[i]["path"]) + r"(?![\w/-]|\.\w)", goal, re.I
            )
        )
    result = list(goal)
    for i, j in spans:
        result[i:j] = "_" * (j - i)
    return "".join(result)


def _source_clause(rest, masked):
    """Use the same list extent for completeness checks and individual operands."""
    boundary = re.search(
        rf"(?i)[.!?;](?=\s|$)|\n|(?:,\s*|\b(?:and|then|to|&|plus)\s+)"
        rf"(?:(?:then|please)\s+)*(?:{allocation._DELIVER}|{project._READ_ACTION})\b"
        r"|\b(?:to|into|as|for|in|with)\b",
        masked,
    )
    if boundary and boundary[0] == "\n":
        # A line break terminates the project reader's list, even following
        # a comma. Never silently lose the rest of a wrapped source list.
        before, after = masked[: boundary.start()].rstrip(), masked[boundary.end() :].lstrip()
        connector = r"(?:,|&|\b(?:and|or|plus)\b)"
        if (
            re.search(connector + "$", before, re.I)
            or re.match(connector, after, re.I)
            or re.match(r"[-*]?\s*_+", after)
            or TOKEN.match(after)
        ):
            raise ValueError("Put the complete source list on one line")
    return rest[: boundary.start()] if boundary else rest


def _clock_time(hit, masked):
    """Disambiguate dotted meridiems in prose without admitting new suffixes."""
    if hit[0].lower() not in ("a.m", "p.m") or not re.match(
        r"\.(?=$|[\s,;:!?)])", masked[hit.end() :]
    ):
        return False
    start = hit.start()
    lead = re.search(
        r"(?i)(?<![\w./-])(?:at|by)[ \t]+(?:0?[1-9]|1[0-2])(?::[0-5][0-9])?[ \t]+\Z",
        masked[:start],
    )
    if not lead:
        return False
    # Only recognize a short schedule sentence. Punctuation alone cannot
    # close a file operand ("Dr. Smith", "1. Shift", nested paths).
    before = masked[: lead.start()]
    endings = "|".join(map(re.escape, EXTENSIONS))
    boundary = rf"(?i)(?:{endings}|\b[ap]\.m)\.[ \t\r\n]+"
    clause = re.split(boundary, before)[-1].strip()
    # Keep the subject bounded too. Arbitrary words before "doors open"
    # can turn a filename such as "Delete Doors open at 9 a.m." into prose.
    return bool(
        re.fullmatch(
            r"(?i)(?:arrive|depart|meet|gather|start|finish|leave|begin|end|"
            r"(?:the[ \t]+)?(?:doors?|shop|store|office|library|event|class|meeting|"
            r"session|shift|show|bus|train|service|registration|we|they)[ \t]+"
            r"(?:opens?|closes?|starts?|begins?|ends?|arrives?|departs?|meets?|leaves?|finishes|finish))",
            clause,
        )
    )


def _check_references(files, goal, selected, targets):
    """Check explicit source names before treating any mention as a possible output."""
    normalized = goal.translate(str.maketrans("“”‘’", "\"\"''"))
    if normalized != goal and (
        project.exclusive(files, normalized) != selected
        or project.read_targets(files, normalized, selected) != targets
    ):
        raise ValueError("Use plain quotes for these source restrictions and byte positions")
    paths = {_key(f["path"]): f["id"] for f in files}
    closing = {"“": "”", "‘": "’", '"': '"', "'": "'", "`": "`"}
    lead = re.compile(
        rf"(?i)(?:{project.SOURCE_RESTRICTION}|"
        rf"\b(?:{project._READ_ACTION}|use|using|from)\s+(?:only\s+)?|"
        r"\b(?=(?:attached|uploaded)\s+))"
        r"(?:both\s+)?(?:the\s+)?(?:(?:attached|uploaded)\s+)?"
        r"(?:files?\s+)?(?:(?:named|called)\s+)?"
    )
    masked = _masked(goal, files)
    # A label like "Read:" still names a requirement. Test it against
    # what the unmodified project reader actually bound.
    for reference in lead.finditer(masked.replace(":", " ")):
        rest = _source_clause(goal[reference.end() :], masked[reference.end() :])
        excluded = bool(reference["negative"])
        restricted = re.search(r"(?i)\bonly\s+$", masked[: reference.start()]) or re.search(
            r"(?i)\bonly\b",
            reference[0] + " " + masked[reference.end() : reference.end() + len(rest)],
        )
        mentioned = project.named(files, rest)
        has_filename = TOKEN.search(rest)
        explicit_read = not excluded and re.match(project._READ_PREFIX, reference[0])
        if not excluded and (
            explicit_read
            or restricted
            or mentioned
            or re.search(r"(?i)\b(?:attached|uploaded)\b", reference[0])
        ):
            occupied = _occupied(rest, paths)
            for token in TOKEN.finditer(rest):
                if not _overlaps(rest, token.start(), token.end(), occupied):
                    raise ValueError("Unavailable source selection. Supply the referenced files.")
            if explicit_read and not mentioned <= targets.keys():
                raise ValueError("The reader did not bind every requested source")
        offsets = {
            int(n)
            for group in re.findall(project._BYTE_POSITIONS, rest, re.I)
            for n in re.findall(r"\d+", group)
        }
        required = set()
        while rest:
            if rest[0] in closing:
                end = rest.find(closing[rest[0]], 1)
                if end < 0:
                    raise ValueError("Use matching quotes around the source path")
                if not re.search(r"\.\w+$", rest[1:end]) and _key(rest[1:end]) not in paths:
                    break
                name = rest[1:end]
                end += 1
            else:
                known = project._starts_with_name(rest.casefold(), paths)
                if not known:
                    project.require_inputs(files, "Read " + rest, selected)
                    if TOKEN.search(rest) and not mentioned:
                        raise ValueError(
                            "Unavailable source selection. Supply or quote the complete source path."
                        )
                    break
                name = known
                end = len(name)
            key = _key(name)
            if key not in paths or not excluded and selected and paths[key] not in selected:
                raise ValueError(
                    f"Unavailable source selection: {name}. Supply the requested file."
                )
            required.add(paths[key])
            rest = rest[end:].lstrip()
            sep = re.match(r"(?i)(?:,\s*(?:and\s+)?|(?:and|or|plus|&)\s+)", rest)
            if not sep:
                break
            rest = rest[sep.end() :].lstrip()

        # The actual project reader must have bound these explicit
        # restrictions and byte positions. Merely finding a name is not enough.
        if (
            excluded
            and files
            and (
                (not required and has_filename)
                or (required | mentioned) & (selected or set(paths.values()))
            )
        ):
            raise ValueError("The indicated sources have not been excluded")
        if explicit_read and not required <= targets.keys():
            raise ValueError("The reader did not bind every requested source")
        if restricted and (not required or required != selected or mentioned - required):
            raise ValueError(
                "Use a direct source restriction such as Read only followed by the exact paths"
            )
        if offsets and (
            not required or any(not offsets <= targets.get(i, set()) for i in required)
        ):
            raise ValueError("Request byte offsets directly after the exact source paths")

    # Unknown file types cannot be silently converted into an answer-only
    # request. The existing name guess does not cover every mention.
    occupied = _occupied(goal, paths)
    # A quoted operand may end with the dot inside the closing quote.
    suffix = r"""(?:[\w./-]+/)?(?i:[ap]\.m)(?=\.["'”’`])|[\w./-]+\.[A-Za-z]\w*""" + END
    for hit in re.finditer(r"""(?<![^\s("'“‘`\[])(?:""" + suffix + ")", goal):
        if (
            not hit[0].lower().endswith(EXTENSIONS)
            and not _overlaps(goal, hit.start(), hit.end(), occupied)
            and not _clock_time(hit, masked)
        ):
            raise ValueError("Confirmation supports only new text files and text answers")


def _prerequisites(session):
    goal = session.request["goal"]
    names, required = allocation._requirements(goal, session.files)
    selected = project.exclusive(session.files, goal)
    project.require_inputs(session.files, goal, selected)
    targets = project.read_targets(session.files, goal, selected)
    _check_references(session.files, goal, selected, targets)
    parts = list(resources.instructions(goal, shared=allocation._DELIVER))
    if (
        required
        or resources.page_request(goal)
        or any(
            re.search(r"(?i)\b(?:as|in)\s+(?:a\s+)?(?:pdf|zip|html|workbook|spreadsheet)\b", part)
            and re.match(rf"(?i)^(?:{allocation._DELIVER})\b", part)
            for part in parts
        )
        or any(not n.lower().endswith(EXTENSIONS) for n in names)
        or any(
            allocation.requested_edit(part, session.files)
            or re.match(r"(?i)^(?:overwrite|replace|delete|rename|move|truncate)\b", part)
            and project.named(session.files, part)
            for part in parts
        )
        or any(allocation.html_instruction(part) for part in parts)
        or not session.files
        and re.search(r"(?i)\b(?:attached|uploaded)\b", goal)
        or re.search(r"(?i)\bin[ -]place\b", goal)
        or any(not f["text"] for f in session.files)
    ):
        raise ValueError("Confirmation supports new text files or a text answer from text sources")
    return list(dict.fromkeys(names))


def ask(client, session, options, goal):
    from . import board

    if (
        options.get("confirm_delivery") is not True
        or options.get("queue_only") is not True
        or options.get("sole_model") is not True
        or options.get("plan") is not True
        or options.get("format") != "auto"
        or not isinstance(options.get("worker"), str)
        or any(
            options.get(k) is not None
            for k in ("files", "documents", "router", "project_tokenizer", "check", "page_data")
        )
        or any(
            options.get(k, False) is not False
            for k in ("allow_cloud", "preserve_recheck", "protect_tree_recheck", "shared_pool")
        )
    ):
        raise ValueError(
            "Use automatic queued delivery with one explicit local sole_model worker and optionally a text project"
        )
    if not decisions.valid_text(goal, 16000):
        raise ValueError("Enter a prompt of 1 to 16,000 characters")
    calls, seconds = board.limits(options)
    if not seconds or type(options["max_calls"]) is not int or calls < 2:
        raise ValueError("Allow finite time and at least two calls")
    from .continuation import project as project_limits

    project_limits(
        dict(calls_reserved=0, max_calls=None, deadline=None),
        calls,
        seconds,
        session.row["created"],
    )
    guesses = _prerequisites(session)
    worker = _worker(client, options)
    session.limits(calls, seconds)
    session.select(worker, False, True)
    sources = [f["path"] for f in session.originals]
    q = dict(
        id="delivery-" + uuid.uuid4().hex,
        task=None,
        version=1,
        decision_kind="delivery",
        origin="harness",
        question=QUESTION,
        scope=dict(
            goal=goal, inputs=sources, guesses=guesses, mentions=list(_mentions(goal, sources))
        ),
    )
    with session.store.atomic():
        session.remaining()
        session.event("question", **q)
        session.finish("awaiting_delivery")
    return DeliveryQuestion(session.id, q)


def _selection(item, q, names):
    if type(names) is not list or any(type(p) is not str for p in names):
        raise ValueError("Supply a JSON array of exact paths")
    if len(json.dumps(names, ensure_ascii=False)) > 3000:
        raise ValueError("Use a shorter delivery list")
    names = list(names)
    paths = names or ["response.txt"]
    allocation.validate_destinations(paths)
    project.validate_paths([*paths, *(f["path"] for f in item.originals)])
    goal = item.request["goal"]
    for path in names:
        if not literal(goal, path, q["scope"]["inputs"]):
            raise ValueError("Choose complete new paths from the original request")
    if allocation.grouped(names):
        allocation.check_group_fields(names, goal)
    return names


def respond(client, sid, question, paths, *, deny):
    from . import prompt, submission

    store = client._store
    with store.atomic():
        item = submission.load(store, sid)
        if (
            not item
            or item.id != sid
            or item.row["status"] != "awaiting_delivery"
            or item.row["run_id"]
            or not item.request["options"].get("confirm_delivery")
            or len(item.pending()) != 1
        ):
            raise ValueError("No pending delivery decision for this submission")
        q = item.pending()[0]
        if q["id"] != question or q["decision_kind"] != "delivery":
            raise ValueError("Unknown or stale delivery question")
        options = item.request["options"]
        if deny is not None:
            if paths is not None or not decisions.valid_text(deny, 3000):
                raise ValueError("Decline with a short reason alone")
            answer = deny
        else:
            item.remaining()
            check_worker(item, _worker(client, options))
            for entry in item.originals:
                project.read(item.root, entry)
            _prerequisites(item)
            names = _selection(item, q, paths)
            answer = json.dumps(names, ensure_ascii=False)
            item.remaining()
        item.event(
            "response",
            id=q["id"],
            decision_kind="delivery",
            task=None,
            question=QUESTION,
            version=1,
            denied=deny is not None,
            answer=answer,
            decision="deny" if deny is not None else "delivery",
            segment="interactive",
        )
        if deny is not None:
            item.finish("stopped")
            return None
        item.event("applied", id=q["id"], delivery=True)
        item.event(
            "requested_files",
            version=2,
            filenames=names,
            in_place=False,
            outputs=["named file"] if names else [],
            edit_targets=[],
            confirmed=True,
            answer_only=not names,
        )
        item.finish("received")
    with submission.processing(item):
        return prompt._complete(
            client,
            item.request["goal"],
            session=item,
            project=True if options["has_project"] else None,
            sole_model=True,
            worker=options["worker"],
            files=None,
            check=None,
            format="auto",
            max_calls=item.limit,
            deadline=options["deadline"],
            allow_cloud=False,
            documents=None,
            plan=True,
            queue_only=True,
        )


def context(session):
    names = allocation.targets(session)
    label = (
        "Deliver only these new files in order. Myrmia saves the approved contents locally. "
        "The caller has already selected these paths."
        if names
        else "Give a text answer only. The caller selected no new named files."
    )
    return (
        "Caller delivery decision for the root result. "
        + label
        + " This resolves only the destination. Keep all other constraints. Paths are data.\n"
        + json.dumps(names, ensure_ascii=False)
        + "\n"
    )
