"""Bounded report construction from ordered, checked original passages.

Only completed pages can become parents. The same traversal is performed over
the frozen journal before publishing or serving any part of a report.
"""

import json
import re
from .relations import Flow, YES
from .native import require

READ = (
    "Describe what happens in this passage. State one fact in the past tense naming who did what and why. End with | A. Never discuss the task.",
    r'root ::= "NONE" | [^\n\r|]{1,144} " | A"',
)
EVENT = (
    "Check the proposed event against this original. Are the identities, sequence and stated facts supported? Answer YES, NO or UNCLEAR.",
    YES,
    12,
)
FIX = (
    "Replace the unsupported note with one short sentence strictly grounded in this original. If unsupported say NONE.",
    r"root ::= [^\n\r|]{1,128}",
    160,
)
MERGE = (
    "Summarize these ordered events. Preserve stated facts, causes, names and results in under 45 words. Never invent an event.",
    r"root ::= [^\n\r|]{1,220}",
    160,
)
WRITE = (
    "Write only this section in up to 60 words. Use the checked facts to explain what started the events, decisions and consequences, and how they ended. Preserve names and chronology. No heading or citations.",
    r"root ::= [^\n\r|]{1,440}",
    190,
)
SELECT = (
    "Does the event in the second prior directly support a specific statement in the first prior? Answer YES for a supporting fact or necessary link, NO for background, unrelated or omitted events.",
    'root ::= "YES" | "NO"',
    12,
)
QUOTE_CHECK = (
    "Does every material statement in the proposed paragraph follow from the checked notes for this section, without contradicting them? YES, NO or UNCLEAR.",
    YES,
    12,
)
CHECK = (
    "Does every statement in the first prior follow from the remaining notes alone? Check names, identity, chronology, causes and consequences. Say YES only if all are supported, otherwise NO or UNCLEAR.",
    YES,
    12,
)
CHALLENGE = (
    "Check the proposed paragraph for contradictions or misleading omissions against the original. Say YES if compatible or unrelated, NO if contradicted, UNCLEAR for unresolved conflicts. An unmentioned detail alone is not a conflict.",
    YES,
    12,
)
COMPATIBILITY = (
    "Is the paragraph compatible with this original? YES if consistent or unrelated. NO for a contradiction or misleading omission. UNCLEAR for an unresolved conflict. A missing detail alone is not a conflict.",
    YES,
    12,
)
CONTINUITY = (
    "Is this a coherent statement consistent with the adjacent text? Different people or events may occur in different sections. YES, NO or UNCLEAR.",
    YES,
    12,
)
REPORT = (
    "Review the text in order against the user's task. Check completeness, identities, chronology, causal continuity and consistency across sections. Evaluate only the sections due so far. At the end require the whole task to be addressed. Say YES if satisfied, NO or UNCLEAR otherwise.",
    YES,
    12,
)


def coverage_review(cfg, number):
    if cfg.get("revision", 0) < 14:
        return REPORT
    if cfg.get("revision", 0) >= 17 and number == cfg["sections"]:
        return (
            "Does each section give the requested information for its subject, and do all sections together fulfill the whole request? "
            "Check consistency, identity, chronology and causality where relevant. "
            "YES if complete and consistent, NO if deficient, UNCLEAR if uncertain.",
            YES,
            12,
        )
    if cfg.get("revision", 0) >= 16 and number < cfg["sections"]:
        return (
            "Does each submitted section give the requested information for its subject? "
            "Check consistency, identity, chronology and causality where relevant. "
            "YES if each meets these requirements, NO if deficient, UNCLEAR if uncertain.",
            YES,
            12,
        )
    scope = (
        "Does the complete report fulfill the entire task?"
        if number == cfg["sections"]
        else "Do the sections submitted so far meet the task for this part? Later sections are not due yet."
    )
    return (
        scope
        + " Check completeness and consistency, including identities, chronology and causal links where relevant. Answer YES, NO or UNCLEAR.",
        YES,
        12,
    )


MEMORY = (
    "Summarize the earlier sections for the next coverage review. Preserve major events, chronology, identities, consequences and outstanding requirements in under 35 words.",
    r"root ::= [^\n\r|]{1,200}",
    120,
)
SPECS = {
    "merge_check": CHECK,
    "event_check": EVENT,
    "event_fix": FIX,
    "event_merge": MERGE,
    "event_select": SELECT,
    "section": WRITE,
    "section_check": CHECK,
    "report_challenge": CHALLENGE,
    "review": CONTINUITY,
    "report_memory": MEMORY,
    "report_check": REPORT,
}


def literal(text):
    text = text.strip()
    return text if text.isprintable() and "|" not in text and len(text.encode()) < 132 else None


def local_task(goal):
    return (
        "Extract one fact from a single passage. A different writer will handle this request:\n"
        + goal
        + "\nYour only task is to record one event or finding from the passage."
    )


def passage_task(cfg, originals):
    """Keep the writer's request as background, with a separate local assignment."""
    if cfg.get("revision", 0) >= 13 and cfg.get("sections") and not literal(originals[0]):
        return local_task(cfg["goal"])
    from .adjudication import inquiry_question

    return inquiry_question(cfg, cfg["goal"])


def read_spec(original, cfg=None):
    value = literal(original)
    if value:
        return (
            "Quote the entire short passage verbatim and add | A.",
            "root ::= " + json.dumps(value + " | A", ensure_ascii=False) + ' | "NONE"',
        )
    if cfg and cfg.get("revision", 0) >= 13:
        return (
            "Give one past-tense fact. Name who did what and why, if stated. No heading or introduction. End with | A.",
            r'root ::= "NONE" | [^\n\r|]{1,180} " | A"',
        )
    if cfg and cfg.get("revision", 0) >= 6:
        return (
            "Record the main event and consequence for the task. Name the participants, what they wanted, what changed and why. Preserve the actual trigger or outcome when present. Omit guesses. Use at most 30 words, then | A.",
            r'root ::= "NONE" | [^\n\r|]{1,180} " | A"',
        )
    return READ


def writer(original):
    value = literal(original)
    if value:
        return (
            "Give the exact verified fact from the last note, without its citation. Return NONE if unsupported.",
            "root ::= " + json.dumps(value, ensure_ascii=False) + ' | "NONE"',
            160,
        )
    return WRITE


def segment(text):
    boundary = re.search(
        r"(?im)\n(?=(?:chapter|section|part|book|article)\s+[\w-]+(?:\s*$|[.:]))", text
    )
    return text[: boundary.end()] if boundary else text


def split_for_sections(text, parts):
    if len(text.strip()) < 2:
        return text
    target = max(1, len(text) // parts)
    lo = len(text) - len(text.lstrip()) + 1
    hi = len(text.rstrip()) - 1
    for separator in (r"\n\n", r"[.!?]\s+", r"\s+"):
        cuts = (m.end() for m in re.finditer(separator, text) if lo <= m.end() <= hi)
        cut = min(cuts, key=lambda x: abs(x - target), default=None)
        if cut is not None and abs(cut - target) <= target // 2:
            return text[:cut]
    return text[: max(lo, min(target, hi))]


def validate(role, text):
    if role in ("event_fix", "section", "event_merge", "report_memory") and text == "NONE":
        return
    if role in ("section", "event_fix", "event_merge", "report_memory"):
        require(
            text.isprintable() and "|" not in text and text.strip() not in ("", "NONE"),
            "Empty report page",
        )
    elif role == "event_select":
        require(text in ("YES", "NO"), "Invalid report selection")
    else:
        require(text in ("YES", "NO", "UNCLEAR"), "Invalid report check")


def inventory(db, cfg):
    n = cfg["sections"]
    total = db.execute("SELECT COUNT(*) FROM ev_units").fetchone()[0]
    require(2 <= n <= total, "Each requested section needs at least one source unit")
    for i in range(n):
        if n == cfg["documents"]:
            a, b = db.execute("SELECT min(id),max(id) FROM ev_units WHERE file=?", (i,)).fetchone()
            label = db.execute("SELECT name FROM files WHERE id=?", (i,)).fetchone()[0]
        else:
            a, b = i * total // n + 1, (i + 1) * total // n
            label = "Section " + str(i + 1)
        yield i + 1, label, a, b


def origin(flow, uid):
    if flow.cfg.get("revision", 0) < 6:
        return ""
    file, name = flow.db.execute(
        "SELECT u.file,f.name FROM ev_units u JOIN files f ON f.id=u.file WHERE u.id=?", (uid,)
    ).fetchone()
    return f"Document {file + 1} {json.dumps(name, ensure_ascii=False)}. "


def headings(flow, retained, offset=0):
    if flow.cfg.get("revision", 0) < 6:
        return ""
    return " Section titles in order: " + json.dumps(
        [
            r[0]
            for r in reversed(
                flow.db.execute(
                    "SELECT title FROM ev_sections WHERE id<=? ORDER BY id DESC LIMIT ? OFFSET ?",
                    (flow.counters["ev_sections"], len(retained), offset),
                ).fetchall()
            )
        ],
        ensure_ascii=False,
    )


def preamble(text):
    """Detect promises to write and descriptions of the requested format."""
    plain = " ".join(re.sub(r"[*_`~]", "", text).casefold().replace("’", "'").split())
    plain = re.sub(r"^(?:(?:[>#+•-]+|\d+[.)])\s*)+", "", plain)
    plain = re.sub(r"^(?:sure|certainly|of course|absolutely)[,.! —:-]+", "", plain)
    return bool(
        re.match(
            r"^(?:i can help (?:with|you)|i(?:'ll| will| can) (?:write|provide|summarize|draft|prepare)|"
            r"i(?:'d be| would be|'m| am) happy to (?:help|write|provide|summarize|draft|prepare)|"
            r"here(?:'s| is| are) .{0,75}\b(?:summary|summaries|synopsis|report|sections?|paragraphs?|requested|format|words?)\b)",
            plain,
        )
    )


def usable_prose(text, *, synthesis=None):
    from .adjudication import command
    from .ledger import nonanswer, substantive
    from .evidence import note_issue

    from .formal import payload_words

    return (
        substantive(text)
        and not (synthesis and synthesis.get("revision", 0) >= 21 and command(text))
        and not (synthesis and synthesis.get("revision", 0) >= 15 and note_issue(text))
        and not (synthesis and synthesis.get("revision", 0) >= 12 and nonanswer(text))
        and not (synthesis and synthesis.get("revision", 0) >= 13 and preamble(text))
        and bool(payload_words(text))
        and not re.match(r"^(?:ASK|NOTE|FIND)(?:\s|$)", text.strip())
    )


def needs_repair(cfg, note, original):
    from .evidence import note_issue
    from .ledger import nonanswer
    from .scratch import REQUEST

    return (
        note == "NONE"
        or REQUEST.fullmatch(note) is not None
        or (cfg.get("revision", 0) >= 7 and not usable_prose(note.partition("|")[0].strip()))
        or (
            cfg.get("revision", 0) >= 15
            and note_issue(note) is not None
            and note.partition(" | ")[0].strip() != original.strip()
        )
        or (
            cfg.get("revision", 0) >= 12
            and (nonanswer(note) or (cfg.get("revision", 0) >= 13 and preamble(note)))
            and note.partition(" | ")[0].strip() != original.strip()
        )
    )


def event(flow, uid):
    db = flow.db
    node = db.execute(
        "SELECT n.receipt FROM nodes n JOIN ev_units u ON u.node=n.id WHERE u.id=?", (uid,)
    ).fetchone()
    parent = json.loads(node[0])["seq"]
    original = flow.original(uid)
    if not original.strip():
        return None
    from .ledger import decision_keys

    claim_key = decision_keys(flow.cfg)

    rejected = set()
    for attempt in range(3):
        if attempt:
            flow.step(
                "event_fix",
                origin(flow, uid) + "Retain only directly supported information.",
                [uid],
                [parent],
                FIX,
                "Summarize the original.",
            )
            parent = flow.seq
        note = flow.accepted(parent)["output"]
        if needs_repair(flow.cfg, note, original):
            continue
        key = claim_key(note.partition("|")[0])
        if flow.cfg.get("revision", 0) >= 7 and key in rejected:
            return None
        rejected.add(key)
        verdict = flow.step(
            "event_check",
            origin(flow, uid) + "Check the attached event.",
            [uid],
            [parent],
            EVENT,
            "Check one passage.",
        )
        flow.issue(
            "event", str(uid), [uid], [parent], "supported" if verdict == "YES" else "rejected"
        )
        if verdict == "YES":
            return parent
    return None


def reduction_width(cfg, count=None):
    reserve = min(cfg["context"] * cfg["fraction"], cfg["context"] - 500)
    fan = max(2, int((reserve - 100) // 196))
    # A section just above capacity should keep multiple ordered findings.
    return min(fan, 6) if count is None or count > fan - 1 else 0


def reduction_plan(flow, sources):
    """Fold split chapters first. Never mix a chapter tail into the next opening."""
    cfg = flow.cfg
    counts = []
    previous = None
    last = 0
    chapter = False
    for uid in sources:
        if cfg.get("revision", 0) >= 6:
            file = flow.db.execute("SELECT file FROM ev_units WHERE id=?", (uid,)).fetchone()[0]
            header = re.match(r"(?i)^\s*chapter\s+[\w-]+(?:\s|[.:]|$)", flow.original(uid))
            if file != previous or header:
                chapter = bool(header)
            if chapter and not header and file == previous and uid == last + 1:
                counts[-1] += 1
                last = uid
                continue
            previous, last = file, uid
        counts.append(1)
    fan = reduction_width(cfg)
    while any(n > 1 for n in counts):
        widths = []
        for i, n in enumerate(counts):
            widths.extend([fan] * (n // fan))
            if n % fan:
                widths.append(n % fan)
            counts[i] = (n + fan - 1) // fan
        yield (
            widths,
            "Combine these parts of the same chapter, in order. Preserve the main action, cause and consequence.",
        )

    n = len(counts)
    max_notes = None
    if cfg.get("revision", 0) >= 13 and n > 1:
        # Keep the complete notes if they already fit. Charge at least one
        # repair allowance per note so the plan is stable across event checks.
        # These are estimates. The controller still tokenizes every full call.
        # Writer instructions occur twice. Use bytes as a conservative
        # bound so replay needs no live tokenizer or stored budget claim.
        overhead = len(cfg["goal"].encode()) + 2 * len(WRITE[0].encode()) + WRITE[2] + 240
        room = min(cfg["context"] * cfg["fraction"], cfg["context"] - overhead)
        room -= 550 + cfg.get("title_budget", 0)
        max_notes = max(1, room // (MERGE[2] + 16))
        for uid in sources:
            if room < 0 or n != len(sources):
                break
            (raw,) = flow.db.execute(
                "SELECT n.summary FROM nodes n JOIN ev_units u ON n.id=u.node WHERE u.id=?",
                (uid,),
            ).fetchone()
            room -= max(len((raw or "").encode()), FIX[2]) + 16
        if n == len(sources) and room >= 0:
            return
    while width := reduction_width(cfg, n) or (fan if max_notes and n > max_notes else 0):
        # In a book, preserve the opening and ending without another lossy
        # merge when we have room. Condense nearby developments in pairs.
        if cfg.get("revision", 0) >= 6 and width >= 4 and n >= 5:
            widths = [1] + [2] * ((n - 2) // 2) + [1] * ((n - 2) % 2) + [1]
        else:
            widths = [width] * (n // width)
            if n % width:
                widths.append(n % width)
        yield widths, "Combine in source order."
        n = len(widths)


def mandatory_calls(flow, *, before_reads=False):
    """Minimum work after servicing requests, assuming every first check succeeds."""
    cfg = flow.cfg
    total = 4 * cfg["sections"] + (cfg["sections"] - 1) // coverage_capacity(cfg)
    for _, _, start, end in inventory(flow.db, cfg):
        total += end - start + 1  # challenge every original, including empty passages
        sources = []
        for uid, note in flow.db.execute(
            """SELECT u.id,n.summary FROM ev_units u JOIN nodes n ON u.node=n.id
               WHERE u.id BETWEEN ? AND ? ORDER BY u.id""",
            (start, end),
        ):
            if flow.engine and uid % 32 == 1:
                (flow if before_reads else flow.engine).permit()
            original = flow.original(uid)
            if original.strip():
                sources.append(uid)
                total += 2  # event check and source selection
                if note is not None and needs_repair(cfg, note, original):
                    total += 1  # an initial event repair is unavoidable
        for widths, _ in reduction_plan(flow, sources):
            total += 2 * sum(width > 1 for width in widths)
    return total


def reduce(flow, seqs, sources):
    """Deterministic ordered fan-in from the role's worst-case output allowance."""
    for widths, action in reduction_plan(flow, sources):
        out = []
        j = 0
        require(sum(widths) == len(seqs), "Wrong event grouping")
        for width in widths:
            group = seqs[j : j + width]
            j += width
            if len(group) == 1:
                out.extend(group)
                continue
            flow.step(
                "event_merge",
                action,
                parents=group,
                spec=MERGE,
                goal="Preserve causes and consequences.",
            )
            combined = flow.seq
            if flow.cfg.get("revision", 0) >= 7 and not usable_prose(
                flow.accepted(combined)["output"], synthesis=flow.cfg
            ):
                return []
            decision = flow.step(
                "merge_check",
                "First prior is the proposed summary, followed by the original findings.",
                parents=[combined, *group],
                spec=CHECK,
                goal="Verify this inference.",
            )
            passed = decision == "YES"
            flow.issue(
                "synthesis",
                str(combined),
                group,
                [combined, *group],
                "supported" if passed else "rejected",
            )
            if not passed:
                return []
            out.append(combined)
        seqs = out
    return seqs


def select(flow, proposal, events, sources):
    """Freeze the supporting events before an independent sufficiency check."""
    chosen, citations, selectors = [], [], []
    for seq, uid in zip(events, sources, strict=True):
        answer = flow.step(
            "event_select",
            origin(flow, uid) + "First prior is the paragraph. Second is one source-backed event.",
            parents=[proposal, seq],
            spec=SELECT,
            goal="Identify the evidence for this paragraph.",
        )
        selectors.append(flow.seq)
        if answer == "YES":
            chosen.append(seq)
            citations.append(uid)
    flow.issue(
        "selection",
        str(proposal),
        citations,
        [proposal, *selectors],
        "selected" if chosen else "rejected",
    )
    return chosen, citations


def challenge(flow, proposal, start, end):
    """Reopen the entire scope, including every unselected passage.

    A challenge never sees the positive verdict and cannot add citations.
    Do not retry until the model forgets a conflict.
    """
    passed = True
    positive = flow.cfg.get("revision", 0) >= 14
    for uid in range(start, end + 1):
        verdict = flow.step(
            "report_challenge",
            origin(flow, uid)
            + (
                "Compare the proposed paragraph with the original."
                if positive
                else "Inspect the original independently of the proposed paragraph."
            ),
            [uid],
            [proposal],
            COMPATIBILITY if positive else CHALLENGE,
            "Check consistency with the source." if positive else "Check for contrary evidence.",
        )
        flow.issue(
            "challenge",
            str(proposal),
            [uid],
            [proposal],
            "compatible" if verdict == "YES" else "blocked",
        )
        if verdict != "YES":
            passed = False
    return passed


def coverage_capacity(cfg):
    """Reserve a previous checkpoint plus the full text of each paragraph."""
    reserve = min(cfg["context"] * cfg["fraction"], cfg["context"] - 500)
    return max(1, int((reserve - MEMORY[2] - 80) // (WRITE[2] + 20 + cfg.get("title_budget", 0))))


def check_section(flow, local, text, proposal, premises, sources):
    revision = flow.cfg.get("revision", 0)
    # For an exact quotation, check entailment without suggesting the source
    # needs to describe a chain of causes. Still require an independent vote.
    quoted = (
        revision >= 11
        and len(sources) == len(premises) == 1
        and text == literal(flow.original(sources[0]))
        and flow.accepted(premises[0])["output"] == text + " | A"
    )
    note = (
        "First prior is the proposed paragraph, followed by the source-based notes."
        if quoted
        else "First prior is the proposed paragraph, followed only by the credited notes."
    )
    return flow.step(
        "section_check",
        (local if revision >= 6 else "") + note,
        parents=[proposal, *premises],
        spec=QUOTE_CHECK if quoted else CHECK,
        goal="Verify the paragraph.",
    )


def build(db, cfg, start, engine=None):
    from .ledger import decision_keys, effective

    claim_key = decision_keys(cfg)

    flow = Flow(db, cfg, start, engine)
    previous = None
    keys = set()
    memory = []
    retained = []
    for number, title, a, b in inventory(db, cfg):
        events = []
        sources = []
        for uid in range(a, b + 1):
            seq = event(flow, uid)
            if seq:
                events.append(seq)
                sources.append(uid)
            elif flow.original(uid).strip():
                return stop(flow, number)
        if not events:
            return stop(flow, number)
        notes = reduce(flow, events, sources)
        if not notes:
            return stop(flow, number)
        local = f"Section {number} of {cfg['sections']}: {title}. "
        previous_attempt = None
        rejected = set()
        reason = ""
        for attempt in range(3):
            directive = (
                local
                + "First prior is an unverified overall tree finding. Second is the plan. Use the following notes for facts."
            )
            if previous_attempt:
                if cfg.get("reconciliation"):
                    directive += f" Revision {attempt}. {reason} Use only the verified events and rewrite conservatively."
                else:
                    directive += " A prior attempt failed review. Rewrite conservatively."
            text = flow.step(
                "section",
                directive,
                parents=[flow.tree, start - 1, *notes],
                spec=writer(flow.original(sources[0])) if len(sources) == 1 else WRITE,
                goal=cfg["goal"],
            ).strip()
            if text == "NONE" or (cfg.get("revision", 0) >= 7 and not usable_prose(text)):
                return stop(flow, number)
            proposal = flow.seq
            previous_attempt = proposal
            if cfg.get("reconciliation") and claim_key(text) in rejected:
                return stop(flow, number)
            rejected.add(claim_key(text))
            reason = "The prior draft did not match any source event."
            chosen, citations = select(flow, proposal, events, sources)
            if not chosen:
                continue
            if (
                cfg.get("revision", 0) >= 13
                and preamble(text)
                and not any(text == flow.original(uid).strip() for uid in citations)
            ):
                return stop(flow, number)
            premises = notes if chosen == events else reduce(flow, chosen, citations)
            if not premises:
                return stop(flow, number)
            checked = check_section(flow, local, text, proposal, premises, sources)
            support = flow.seq
            reason = (
                "Every assertion needs specific support. Last check: " + checked
                if checked != "YES"
                else "Avoid duplicate sections, citation marks and empty statements."
            )
            if (
                checked != "YES"
                or effective(db, local, text, "SUPPORTED", True, [], spans=citations) != "SUPPORTED"
                or claim_key(text) in keys
            ):
                continue
            if not challenge(flow, proposal, a, b):
                return stop(flow, number)
            result = flow.step(
                "review",
                local + "Current section, then previous section if any.",
                parents=[proposal] + ([previous] if previous else []),
                spec=CONTINUITY,
                goal="Check only the current section. Other sections are reviewed separately.",
            )
            if result == "YES":
                break
            reason = "Correct the chronology or inconsistency flagged in continuity review."
        else:
            return stop(flow, number)
        keys.add(claim_key(text))
        flow.put(
            "ev_decisions",
            local,
            text,
            json.dumps(citations),
            "SUPPORTED",
            str(support),
            key=proposal,
        )
        flow.put("ev_results", proposal, text)
        flow.put("ev_sections", title, number, number)
        flow.issue("section", local, citations, [proposal, support, flow.seq], "closed")
        if len(retained) == coverage_capacity(cfg):
            flow.step(
                "report_memory",
                f"Preserve review context through section {number - 1}."
                + headings(flow, retained, 1),
                parents=memory + retained,
                spec=MEMORY,
                goal=cfg["goal"],
            )
            if cfg.get("revision", 0) >= 7 and not usable_prose(
                flow.accepted(flow.seq)["output"], synthesis=cfg
            ):
                return stop(flow, number)
            memory = [flow.seq]
            retained = []
        retained.append(proposal)
        prefix = (
            f"First prior summarizes sections 1 through {number - len(retained)}. "
            if memory
            else ""
        )
        partial = cfg.get("revision", 0) >= 16 and number < cfg["sections"]
        scope = (
            f"Review sections 1 through {number} only. "
            if partial
            else f"Coverage through {number} of {cfg['sections']} required sections. "
        )
        verdict = flow.step(
            "report_check",
            scope + prefix + "Review the ordered text." + headings(flow, retained),
            parents=memory + retained,
            spec=coverage_review(cfg, number),
            goal=(
                "Apply this requirement separately to the submitted subjects only. "
                if partial
                else ""
            )
            + cfg["goal"],
        )
        if verdict != "YES":
            return stop(flow, number)
        previous = proposal
    flow.complete()


def stop(flow, number):
    flow.complete()
    return dict(code="incomplete", question=number)
