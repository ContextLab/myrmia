"""Corpus-wide candidate ranking, version history and cross-page checks.

Rank is only a scheduling hint. Unranked units still receive a mandatory
search, a counterevidence scan and a fallback pass on an unsupported proposal.
"""

import hashlib
import json
import re

from . import answer_fields
from .delivery import canonical, digest
from .native import require
from .relations import Flow

PAIR = (
    "Compare the two originals for the task. Are they mutually inconsistent about the same entity and attribute? Say CONFLICT, COMPATIBLE, UNRELATED or UNCLEAR.",
    'root ::= "CONFLICT" | "COMPATIBLE" | "UNRELATED" | "UNCLEAR"',
    16,
)
SCOPED_PAIR = (
    "Could both statements be true? Give COMPATIBLE for complementary descriptions, distinct "
    "properties, or different times. Give UNRELATED for different subjects. Give CONFLICT only "
    "when one statement rules out the other for the same subject, property and scope. Otherwise UNCLEAR.",
    PAIR[1],
    16,
)
MATERIAL = (
    "Can this specific disagreement change a necessary link in the task? Return OUTSIDE only "
    "when examining the originals establishes a different subject or unrelated property. "
    "For a possible effect say REQUIRED. For uncertain scope say UNKNOWN.",
    'root ::= "OUTSIDE" | "REQUIRED" | "UNKNOWN"',
    14,
)
RESOLUTION = (
    "Reconsider a specific objection. The first prior is the revised answer, the second the disputed "
    "answer and the third the earlier conflict assessment. Read the original, including dates, "
    "negation and identity. Return AGREES only if it supports the revision, DIFFERENT if "
    "it explicitly concerns a different scope, CONFLICT if it opposes the revision, else UNCLEAR.",
    'root ::= "AGREES" | "DIFFERENT" | "CONFLICT" | "UNCLEAR"',
    16,
)
SPECS = {"pair": PAIR, "resolve": RESOLUTION, "material": MATERIAL}


def resolve(db, cfg, start, question, previous, objections, revised, engine=None):
    """Replay every old ground and objection against a changed, checked candidate.

    A second silent challenge scan, a paraphrase or an unsupported switch cannot
    close a dispute. Each credited challenger must actually join the new proof
    or be independently excluded on scope. Original premises are also rechecked.
    """
    from .ledger import changed_answer

    flow = Flow(db, cfg, start, engine)
    old, new = [
        db.execute("SELECT claim,sources FROM ev_decisions WHERE id=?", (s,)).fetchone()
        for s in (previous, revised)
    ]
    prior, support = (set(json.loads(d["sources"])) for d in (old, new))
    if not cfg.get("reconciliation") or (
        not changed_answer(cfg, old["claim"], new["claim"]) and not prior < support
    ):
        return start, False
    closed = True
    for index, (turn, rivals) in enumerate(objections):
        units = sorted(set(rivals) | (prior if index == 0 else set()))
        for uid in units:
            disposition = flow.step(
                "resolve",
                "In order below: revised answer, disputed answer, objection. "
                "Only the following original is evidence.",
                [uid],
                [revised, previous, turn],
                spec=RESOLUTION,
                goal=question,
            )
            require(
                disposition in ("AGREES", "DIFFERENT", "CONFLICT", "UNCLEAR"),
                "Invalid objection disposition",
            )
            closed &= (disposition == "DIFFERENT" and uid not in support) or (
                disposition == "AGREES" and uid in support
            )
    return flow.seq + 1, closed


TYPES = {
    "composition",
    "is",
    "was",
    "were",
    "has",
    "had",
    "owns",
    "equals",
    "=",
    "wrote",
    "directed",
    "founded",
    "created",
    "married",
    "played",
}
UNSPECIFIC = {"she", "he", "it", "this", "they", "the", "one", "i", "we", "that", "there", "who"}


# Named phrases used as scheduling hints. A repeated adjective alone cannot
# establish a link. Retain internal particles when matching full names.
NAME = re.compile(r"\b[A-ZÀ-Þ][\w'-]+(?:[ \t]+(?:(?:of|at|in|de)[ \t]+)?[A-ZÀ-Þ][\w'-]+)*\b")


def names(text):
    from .frontier import COMMON

    found = set()
    for match in NAME.finditer(text):
        words = match[0].casefold().split()
        if words[0] in COMMON | {"did", "does", "do", "is", "can", "has", "have", "are", "will"}:
            words = words[1:]
        name = " ".join(words)
        if len(name) > 3 and name not in COMMON:
            found.add(name)
    return found


def dependencies(question, passages, chosen):
    """Reopen a short path to the question subject for independent support review.

    An edge requires a shared complete multiword name. Never add a line on the
    strength of isolated keywords or names already present in the question.
    """
    from .evidence import topic

    anchors = names(topic(question))
    mentions = {i: names(t) for i, t in passages.items()}

    # Multiple paths may describe different entities. Do not guess which one
    # represents the intended link. Use only a unique shortest chain.
    def linked(i, j):
        return any(" " in n for n in (mentions[i] & mentions[j]) - anchors)

    roots = {i for i in passages if mentions[i] & anchors}
    # Preserve already connected citations. An unrelated mention of a
    # question subject can otherwise act as a spurious shorter path.
    seen = roots & chosen
    while seen:
        adjacent = {i for i in chosen - seen if any(linked(i, j) for j in seen)}
        if not adjacent:
            break
        seen.update(adjacent)
    if chosen <= seen:
        return
    if not seen:
        seen = roots
    pending = {i: [(i,)] for i in seen}
    while pending:
        for i, routes in pending.items():
            if i in chosen and len(routes) == 1:
                chosen.update(routes[0])
        later = {}
        for i, routes in pending.items():
            for j in passages:
                if j in seen or not linked(i, j):
                    continue
                candidates = later.setdefault(j, [])
                candidates.extend(path + (j,) for path in routes[: 2 - len(candidates)])
        seen.update(later)
        pending = later


def linked_page(engine, question):
    """Prioritize new question terms and named links within the actual token budget.

    A name shared with a document title can bind a pronoun in a later sentence.
    The title only influences scheduling. The judge must still see the originals.
    """
    import math
    from .evidence import draft, keywords, topic
    from .ledger import identity_context
    from .frontier import COMMON

    db = engine.db
    budget = (
        min(engine.capacity, engine.context - engine.count(question) - engine.limit - 180)
        - engine.count(draft(engine.cfg, engine.root_turn.text))
        - 24
    )
    q = topic(question)
    terms = keywords(q) - COMMON

    anchors = names(q)

    def phrases(text):
        words = re.findall(r"\w+", text.casefold())
        return {(a, b) for a, b in zip(words, words[1:]) if a in terms and b in terms}

    pairs = phrases(q)
    db.execute("DROP TABLE IF EXISTS temp.qa_phrases")
    db.execute("CREATE TEMP TABLE qa_phrases(unit INTEGER, phrase TEXT, PRIMARY KEY(unit,phrase))")
    db.execute("CREATE INDEX temp.qa_phrase_index ON qa_phrases(phrase,unit)")
    # Article titles guide retrieval. Only original passages count as support.
    db.execute("DROP TABLE IF EXISTS temp.qa_titles")
    db.execute("CREATE TEMP TABLE qa_titles(unit INTEGER PRIMARY KEY, title TEXT, named INTEGER)")
    db.execute("DROP TABLE IF EXISTS temp.mentions")
    db.execute("CREATE TEMP TABLE mentions(name TEXT,unit INTEGER,primary key(name,unit))")
    db.execute("CREATE INDEX temp.by_unit ON mentions(unit)")
    for row in db.execute("SELECT * FROM ev_units ORDER BY id"):
        uid = row["id"]
        engine.permit()
        text = engine.original(uid)
        db.executemany(
            "INSERT INTO qa_phrases VALUES(?,?)",
            ((uid, " ".join(pair)) for pair in sorted(pairs & phrases(text))),
        )
        title = identity_context(db, row).partition(": ")[2]
        if row["start"] == 0:
            heading, sep, rest = text.partition("\n")
            if sep and rest.startswith("["):
                title = re.sub(r"^\w+\s+[A-Za-z0-9]+[.:]\s+", "", heading).strip()
                short = re.sub(r"\s*\([^()]+\)$", "", title).strip()
                if len(short) > 3:
                    direct = bool(re.search(r"(?<!\w)" + re.escape(short) + r"(?!\w)", q))
                    db.execute(
                        "INSERT INTO qa_titles VALUES(?,?,?)", (uid, short.casefold(), direct)
                    )
        db.executemany(
            "INSERT OR IGNORE INTO mentions VALUES(?,?)",
            ((n, uid) for n in sorted(names(text) | names(title))),
        )
    db.commit()
    size = db.execute("SELECT count(*) FROM ev_units").fetchone()[0]
    weights = {
        t: math.log(
            (size + 1)
            / (1 + db.execute("SELECT count(*) FROM ev_terms WHERE term=?", (t,)).fetchone()[0])
        )
        + 0.25
        for t in sorted(terms)
    }
    db.execute("DROP TABLE IF EXISTS temp.score")
    db.execute("CREATE TEMP TABLE score(unit INTEGER PRIMARY KEY,base REAL,extra REAL DEFAULT 0)")
    for term, weight in weights.items():
        db.execute(
            """INSERT INTO score(unit,base) SELECT unit,? FROM ev_terms WHERE term=?
                      ON CONFLICT(unit) DO UPDATE SET base=base+excluded.base""",
            (weight, term),
        )
    db.execute("INSERT OR IGNORE INTO score(unit,base) SELECT unit,0 FROM mentions")
    for a, b in sorted(pairs):
        db.execute(
            "UPDATE score SET base=base+? WHERE unit IN (SELECT unit FROM qa_phrases WHERE phrase=?)",
            ((weights[a] + weights[b]) * 0.4, a + " " + b),
        )
    for name in sorted(anchors):
        db.execute(
            "UPDATE score SET base=base+? WHERE unit IN (SELECT unit FROM mentions WHERE name=?)",
            (2 + len(name.split()), name),
        )
    named = db.execute("SELECT count(*) FROM qa_titles WHERE named=1").fetchone()[0]
    if named:
        db.execute(
            "UPDATE score SET base=base+12 WHERE unit IN (SELECT unit FROM qa_titles WHERE named=1)"
        )
    chosen = []
    used = set()
    covered_phrases = set()
    seen = set()
    floor = 0.0
    while len(chosen) < 32:
        engine.permit()
        for uid, score in db.execute(
            "SELECT unit,base+extra FROM score WHERE base+extra>0 AND base+extra>=? ORDER BY 2 DESC,unit",
            (floor,),
        ):
            engine.permit()
            if engine.count(engine.payload(chosen + [uid])) <= budget:
                break
        else:
            break
        db.execute("DELETE FROM score WHERE unit=?", (uid,))
        if not chosen:
            # A long question can make even a perfect two-term bridge
            # look small compared with the first passage.
            # A one-word question subject can recur with the remaining
            # predicate in a second passage. Discount its scheduling bonus
            # before computing the cutoff for those later passages.
            anchor_bonus = sum(3 for n in names(engine.original(uid)) & anchors if " " not in n)
            floor = min(max(0, score - anchor_bonus) / 3, 2 * math.log1p(size))
        chosen.append(uid)
        for a, b in sorted(phrases(engine.original(uid)) & pairs - covered_phrases):
            covered_phrases.add((a, b))
            db.execute(
                "UPDATE score SET base=base-? WHERE unit IN (SELECT unit FROM qa_phrases WHERE phrase=?)",
                ((weights[a] + weights[b]) * 0.4, a + " " + b),
            )
        # Keep competing statements about the same named object and
        # requested phrase in view together, including different editions.
        db.execute(
            """UPDATE score SET extra=max(extra,?) WHERE unit IN (
            SELECT m.unit FROM mentions a JOIN mentions m ON m.name=a.name
            JOIN qa_phrases b ON b.unit=a.unit
            JOIN qa_phrases p ON p.unit=m.unit AND p.phrase=b.phrase
            WHERE a.unit=? AND instr(a.name,' ')>0 AND a.name<>b.phrase
            AND instr(a.name,b.phrase)=0 AND instr(?,a.name)=0)""",
            (floor, uid, q.casefold()),
        )
        # Reopen the article's introduction for pronouns, place and identity.
        if len(chosen) == 1 or re.match(
            r"^\s*\[[^\]]+\]\s*(?:he|she|they|it|its|their|her|his)\b", engine.original(uid), re.I
        ):
            db.execute(
                """UPDATE score SET extra=max(extra,?) WHERE unit IN
             (SELECT t.unit FROM qa_titles t JOIN ev_units u ON u.id=t.unit WHERE
              u.file=(SELECT file FROM ev_units WHERE id=?))""",
                (floor + 1, uid),
            )
        if (
            named
            and db.execute("SELECT 1 FROM qa_titles WHERE unit=? AND named=1", (uid,)).fetchone()
        ):
            text = engine.original(uid).casefold()
            db.execute(
                """UPDATE score SET extra=max(extra,10) WHERE unit IN
                       (SELECT unit FROM qa_titles WHERE length(title)>4 AND instr(?,title)>0)""",
                (text,),
            )
        for (term,) in db.execute("SELECT term FROM ev_terms WHERE unit=? ORDER BY term", (uid,)):
            if term in weights and term not in used:
                used.add(term)
                db.execute(
                    "UPDATE score SET base=base-? WHERE unit IN (SELECT unit FROM ev_terms WHERE term=?)",
                    (0.8 * weights[term], term),
                )
        for (name,) in db.execute("SELECT name FROM mentions WHERE unit=? ORDER BY name", (uid,)):
            if name in seen:
                continue
            if name in anchors:
                seen.add(name)
                db.execute(
                    "UPDATE score SET base=base-? WHERE unit IN (SELECT unit FROM mentions WHERE name=?)",
                    (2 + len(name.split()), name),
                )
                continue
            seen.add(name)
            freq = db.execute("SELECT count(*) FROM mentions WHERE name=?", (name,)).fetchone()[0]
            bonus = min(3, len(name.split())) * math.log((size + 1) / (freq + 1))
            db.execute(
                """UPDATE score SET extra=max(extra,?) WHERE unit IN
                        (SELECT unit FROM mentions WHERE name=?)""",
                (bonus, name),
            )
    db.commit()
    # The first synthesis page is a retrieval hint, never a coverage
    # filter. Stop repeated names from crowding out the predicates that
    # distinguish the question. Keep new terms, names, numbers and direct
    # subject phrases. All originals still enter the later challenge.
    page = []
    mentioned = set()
    matched = set()
    for uid in chosen:
        text = engine.original(uid)
        entities = names(text)
        relevant = keywords(text) & terms
        initial = re.findall(r"\w+", text.casefold())
        if initial and initial[0] in ("a", "the", "an"):
            initial.pop(0)
        if (
            not page
            or entities - mentioned
            or relevant - matched
            or tuple(initial[:2]) in pairs
            or re.search(r"\d", text)
        ):
            page.append(uid)
            matched.update(relevant)
            mentioned.update(entities)
    return page


def rank(engine, question):
    """Schedule a minimum-length, diverse first page of linked original units."""
    from .evidence import keywords, precise

    if precise(engine.cfg):
        proposed = linked_page(engine, question)
        if proposed:
            return proposed

    db = engine.db
    db.execute("DROP TABLE IF EXISTS temp.rank")
    db.execute("CREATE TEMP TABLE rank(unit INTEGER PRIMARY KEY,score REAL)")
    for term in sorted(keywords(question)):
        db.execute(
            """INSERT INTO rank
          SELECT unit,1.0/(SELECT COUNT(*) FROM ev_terms WHERE term=?) FROM ev_terms
          WHERE term=? ON CONFLICT(unit) DO UPDATE SET score=score+excluded.score""",
            (term, term),
        )
    db.execute("""UPDATE rank SET score=score*1.1 WHERE unit IN
        (SELECT unit FROM pool WHERE reason IN ('search','read'))""")
    # A cross-document bridge is more useful when it binds a rare term
    # from a high-scoring passage than when it shares a common stop word.
    db.execute("""WITH seen AS MATERIALIZED (
        SELECT t.term,MAX(rank.score) strength FROM rank JOIN ev_terms t USING(unit)
        WHERE score >= (SELECT MAX(score) FROM rank)*0.35 AND length(term)>=3
        GROUP BY term
        ), linked AS (
          SELECT t.term, strength/COUNT(*) weight FROM seen JOIN ev_terms t USING(term)
          GROUP BY t.term HAVING COUNT(*)>1
        )
        INSERT INTO rank SELECT unit,SUM(weight) FROM ev_terms JOIN linked USING(term)
        GROUP BY unit ON CONFLICT(unit) DO UPDATE SET score=score+excluded.score""")
    db.commit()
    budget = (
        min(engine.capacity, engine.context - engine.count(question) - engine.limit - 180)
        - engine.count(engine.root_turn.text)
        - 24
    )
    chosen = []
    for row in db.execute("""SELECT unit,score FROM rank WHERE score >=
             (SELECT MAX(score)*0.18 FROM rank) ORDER BY score DESC,unit"""):
        if len(chosen) == 32:
            break
        trial = [*chosen, row["unit"]]
        if engine.count(engine.payload(trial)) > budget:
            if precise(engine.cfg):
                continue
            break
        chosen = trial
    return chosen


def exclusive_values(subject, left, right):
    """Require an explicit whole and competing named values of the same type."""
    if not re.search(r"\b(?:entire|sole|only|whole)\b", subject):
        return False

    # Lists and qualified values need a scope check. The first item
    # alone cannot make two descriptions mutually exclusive.
    def value(text):
        first = text.strip()
        m = re.fullmatch(r"([A-ZÀ-Þ][\w'-]+(?: [A-ZÀ-Þ][\w'-]+)+) ([a-z]+(?: [a-z]+)?)", first)
        return m.groups() if m else ("", "")

    a, unit = value(left)
    b, other = value(right)
    return bool(unit and unit == other and a != b)


def comparable_subject(original, name):
    """Limit automatic objections to explicit names and definite subjects.

    Repeated existential descriptions can pick different witnesses. Keep
    those pairs for assessment without forcing agreement on identity.
    """
    if re.match(
        r"^(?:(?:at (?:least|most)|more than|less than|exactly|nearly|about|roughly|only) )?"
        r"(?:a|an|some|any|another|one|several|many|few|most|part|parts|either|neither|"
        r"someone|something|somebody|others?|various|certain|two|three|four|five|\d+)\b",
        name,
    ):
        return False
    if re.match(r"^(?:the|this|that|all|every|each)\s+", name):
        return True
    return bool(NAME.fullmatch(re.sub(r"^\[[\w.-]+\]\s*", "", original)))


def comparable_values(predicate, a, b):
    """Keep equality arithmetic exact within the plain decimal grammar."""
    from decimal import Decimal

    left, right = (" ".join(value.split()) for value in (a, b))
    if predicate in ("equals", "=") and all(
        re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", v) for v in (left, right)
    ):
        return Decimal(left) == Decimal(right), True
    return left == right, False


PERIOD = re.compile(
    r"^(?:(?:early|mid|late|the)\s+)*(?:"
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
    r"spring|summer|autumn|fall|winter|morning|afternoon|evening|night|noon|midnight|"
    r"today|yesterday|tomorrow|\d+(?:st|nd|rd|th|s|am|pm)?)\b",
    re.I,
)


def complement(value, *, query=False):
    """A narrow literal attribute hint, never a positive identity verdict."""
    pieces = re.split(r"\b(in|at|on) ", " ".join(value.split()))
    event = pieces[0].strip().casefold()
    if (not query and len(pieces) < 3) or " " in event:
        return None
    attributes = {}
    for prep, part in zip(pieces[1::2], pieces[2::2]):
        argument = part.strip(" ,")
        if PERIOD.match(argument):
            fields = calendar_fields(argument)
            if not fields:
                return None
        elif prep in ("in", "at") and (NAME.fullmatch(argument) or (query and argument)):
            fields = {"location": argument.casefold()}
        else:
            return None
        if any(k in attributes and attributes[k] != v for k, v in fields.items()):
            return None
        attributes.update(fields)
    return event, attributes


def subject_pattern(subject):
    """Match the whole subject or a direct title followed by its name.

    A prepositional reference to a person never identifies the person as
    the subject. This small apposition grammar can keep an objection open
    but cannot authorize merging two people or publishing a claim.
    """
    words = " ".join(subject.split())
    if words.startswith(("The ", "the ")):
        return r"[Tt]he " + re.escape(words[4:])
    if not NAME.fullmatch(words):
        return re.escape(words)
    role = r"(?:owner|holder|author|writer|director|editor|artist|manager|president|teacher|researcher)"
    modifier = r"(?!(?:of|for|with|and|or|from|by|in|to|at|on) )[a-z-]+"
    return rf"(?:the (?:{modifier} )?{role} )?" + re.escape(words)


def calendar_fields(argument):
    """Recognize literal calendar components without inferring a date."""
    import datetime

    text = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", argument.casefold()).replace(",", "")
    text = " ".join(text.split())
    month_names = "january february march april may june july august september october november december".split()
    months = {name: i for i, month in enumerate(month_names, 1) for name in (month, month[:3])}
    months["sept"] = 9
    fields = {}
    if re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", text):
        fields = dict(zip(("year", "month", "day"), map(int, text.split("-"))))
    elif clock := re.fullmatch(r"(\d{1,2})(?::(\d\d))? ?(am|pm)?", text):
        hour, minute, half = clock.groups()
        if not minute and not half:
            return {"day": int(hour)} if 1 <= int(hour) <= 31 else {}
        h, m = int(hour), int(minute or 0)
        if (half and not 1 <= h <= 12) or h >= 24 or m >= 60:
            return {}
        fields["time"] = (h % 12 + (12 if half == "pm" else 0) if half else h) * 60 + m
    elif match := re.fullmatch(r"(?:(\d{1,2}) )?([a-z]+)(?: (\d{1,2}))?(?: (\d{4}))?", text):
        before, word, after, year = match.groups()
        if word in months and not (before and after):
            fields["month"] = months[word]
            if before or after:
                fields["day"] = int(before or after)
            if year:
                fields["year"] = int(year)
        elif re.fullmatch(
            r"mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?",
            text,
        ):
            fields["weekday"] = word[:3]
        elif text in ("noon", "midnight"):
            fields["time"] = 720 if text == "noon" else 0
    if "month" in fields:
        try:
            date = datetime.date(fields.get("year", 2000), fields["month"], fields.get("day", 1))
        except ValueError:
            return {}
        if "year" in fields and "day" in fields:
            fields["date"] = date
            fields["weekday"] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")[date.weekday()]
    return fields


def covers(observation, required):
    """Check directional containment, including event and all qualifiers."""
    return bool(
        observation
        and required
        and observation[0] == required[0]
        and required[1].items() <= observation[1].items()
    )


def material_component(left, right, kind, opposing):
    """For a denial, left is the positive observation inside the denied set.
    Otherwise compare only shared components. A refinement can coexist.
    """
    fields = left.keys() & right.keys()
    if kind == "when":
        fields -= {"location"}
    elif kind == "date":
        fields &= {"year", "month", "day", "weekday", "date"}
    elif kind == "day":
        fields &= {"day", "weekday"}
    else:
        fields &= {kind}
    return bool(fields) if opposing else any(left[k] != right[k] for k in fields)


def requested_attribute(question, subject, values):
    if not values:
        return False
    predicate, a, b, opposite, scope = values
    query = " ".join(question.split()).rstrip("?.")
    subject_re = subject_pattern(subject)
    if predicate in ("equals", "="):
        return bool(re.fullmatch(r"(?i:what (?:is |does ))" + subject_re + r"(?i: equal)?", query))
    if predicate == "composition":
        _, wording = json.loads(scope)
        if wording == "consist of":
            wording = "does consist of"
        verb, _, attribute = wording.partition(" ")
        return bool(
            re.fullmatch(
                r"(?i:what "
                + re.escape(verb)
                + r" )"
                + subject_re
                + r" (?i:"
                + re.escape(attribute)
                + r")(?: now)?",
                query,
            )
        )
    # Only an anchored, complete question can override a scope verdict.
    # Compare original subjects verbatim, retaining bracketed identifiers.
    match = re.fullmatch(
        r"(?i:(?:(when|(?:what|which) (?:month|year|day|weekday|date|time)) |"
        r"(where|(?:what|which) (?:location|city|place|country|town)) )?"
        + re.escape(predicate)
        + r" )"
        + subject_re
        + r"(?: (.+))?",
        query,
    )
    if not match:
        return False
    time, location, rest = match.groups()
    tail = (rest or "").strip()
    left, right = complement(a), complement(b)
    # A date is an exclusive value only for a single occurrence.
    # In repeatable observations it is a scope condition. A new visit
    # supplies no automatic counterevidence about a different visit.
    if not opposite and (not left or left[0] != "born"):
        return False
    if not time and not location:
        asked = tail.removeprefix("not ")
        if a == b and asked == " ".join(a.split()):
            return True
        target = complement(asked)
        if opposite:
            return covers(left, target) and covers(target, right)
        if not target or not left or not right or not (left[0] == target[0] == right[0]):
            return False
        # One positive statement may directly supply the specified value
        # while a competing positive excludes one of its named components.
        return any(
            covers(support, target)
            and any(key in rival[1] and rival[1][key] != value for key, value in target[1].items())
            for support, rival in ((left, right), (right, left))
        )
    # A bare location differs from the location of an event. Qualifiers
    # restrict the event but do not change which attribute was requested.
    tail = re.sub(r"\b(?:now|currently|then)$", "", tail).strip()
    target = complement(tail, query=True)
    if not covers(left, target) or not (covers(left, right) if opposite else covers(right, target)):
        return False
    kind = time.casefold().split()[-1] if time else "location"
    x, y = left[1], right[1]
    if opposite:
        # A broader denial can exclude the premise named by the question,
        # even when it omits the requested result (e.g. an arrival time).
        implied = target[1].copy()
        if kind == "date" and "date" in x:
            # A full date supplies its calendar components even if the
            # question did not explicitly constrain any of them.
            implied.update(calendar_fields(x["date"].isoformat()))
        if covers((target[0], implied), right):
            return material_component(x, x, kind, True)
    else:
        if time and "location" in x and "location" in y and x["location"] != y["location"]:
            return False
        if location and material_component(x, y, "when", False):
            return False
    return material_component(x, y, kind, opposite)


def candidates(db, cfg):
    """Enumerate competing scoped originals regardless of the original page."""
    from . import frontier

    for (
        x,
        y,
        left,
        right,
        name,
        predicate,
        a,
        b,
        sa,
        sb,
        scope_a,
        scope_b,
        other,
        other_predicate,
        original_subject,
        other_subject,
    ) in frontier.rivals(db):
        if predicate not in TYPES or name.casefold() in UNSPECIFIC:
            continue
        legacy = cfg.get("revision", 0) < 21
        same_object, numeric = comparable_values(predicate, a, b)
        if legacy:
            same_object = a.casefold() == b.casefold()
        # Put the positive observation first. A denial at lower
        # precision excludes every refinement, never conversely.
        if not legacy and sa < sb:
            a, b, sa, sb = b, a, sb, sa
        equivalent = excluded = False
        if not legacy and predicate in ("is", "was", "were"):
            first, second = complement(a), complement(b)
            equivalent = bool(first and first == second)
            excluded = sa != sb and covers(first, second)
        same_object |= equivalent
        if same_object and sa == sb:
            continue
        birth = all(re.match(r"born (?:in|on|at) ", v, re.I) for v in (a, b))
        same_property = (
            original_subject == other_subject
            and predicate == other_predicate
            and comparable_subject(original_subject, name)
        )
        same_scope = (
            (name == other and not (scope_a or scope_b))
            if legacy
            else (same_property and (equivalent or excluded or scope_a == scope_b))
        )
        # When the task itself names a common attribute, an OUTSIDE
        # vote alone cannot erase a previous objection about that target.
        descriptor = (
            (predicate, a, b, sa != sb, scope_a)
            if same_property
            # The wording carries tense and extent. Neither original alone
            # can establish the common property of a composition pair.
            and (predicate != "composition" or scope_a == scope_b)
            and (same_object or excluded or sa == sb == 1)
            and predicate in ("is", "was", "were", "composition", "equals", "=")
            else None
        )
        exact = same_scope and (
            ((same_object or excluded) and sa != sb)
            or (predicate in ("equals", "=") and (legacy or (numeric and sa == sb == 1)))
            or (predicate == "composition" and sa == sb == 1 and exclusive_values(name, a, b))
            or (legacy and birth)
        )
        yield x, y, left, right, exact, descriptor, original_subject


def known_checks(engine, before, challenge):
    """Reserve comparisons and intermediate checks for the known focus.

    Unseen search results may add more pairs, but cannot remove these.
    The original question anchors every section of an unsectioned report.
    """
    from . import frontier, ledger

    db = engine.db
    db.execute("SAVEPOINT pair_cost")
    try:
        if ledger.numbered_dependencies(db, engine.question, 1):
            return 0
        frontier.expand(db, engine.cfg, 1, engine.question, before, engine, preview=True)
        count = 0
        for _, _, _, _, exact, _, _ in candidates(db, engine.cfg):
            engine.permit()
            count += 1 + int(bool(exact and engine.cfg.get("scoped_pairs")))
        from .evidence import expand_focus

        # Reserve the full focused pass even if a shorter ranked proposal
        # might later succeed. Unknown claims can create further levels.
        db.execute("CREATE TEMP TABLE focus(unit INTEGER PRIMARY KEY)")
        expand_focus(db, engine.question, "focus", preview=True)
        db.execute("INSERT OR IGNORE INTO focus SELECT uid FROM reachable")
        if not db.execute("SELECT 1 FROM focus").fetchone():
            db.execute("INSERT INTO focus SELECT unit FROM ground")
        if not db.execute("SELECT 1 FROM focus").fetchone():
            # solve() must still attempt every original when neither the
            # task nor the known proposals identify a candidate.
            db.execute("INSERT INTO focus SELECT id FROM ev_units")
        ids = engine.ids("SELECT unit FROM focus ORDER BY unit")
        budget = engine.proposal_budget(engine.question)
        pages = 0
        oversized = False
        for part in engine.pages(ids, engine.payload, budget):
            engine.permit()
            pages += 1
            if pages == 1:
                oversized = engine.count(engine.payload(part)) > budget
        if pages > 1 or oversized:
            count += pages * (2 + challenge)
        return count
    finally:
        db.execute("ROLLBACK TO pair_cost")
        db.execute("RELEASE pair_cost")


def pairs(flow, question):
    for x, y, left, right, exact, descriptor, name in candidates(flow.db, flow.cfg):
        note = "Check identity, dates, polarity and units."
        scoped = flow.cfg.get("scoped_pairs")
        if scoped:
            from .ledger import identity_context

            for position, uid in enumerate((left, right), 1):
                unit = flow.db.execute("SELECT * FROM ev_units WHERE id=?", (uid,)).fetchone()
                note += f"\nOriginal {position} in document {unit['file'] + 1}" + identity_context(
                    flow.db, unit
                )
        decision = flow.step(
            "pair",
            note,
            [left, right],
            spec=SCOPED_PAIR if scoped else PAIR,
            goal=question,
        )
        if flow.cfg.get("revision", 0) >= 21:
            # Incompatibility alone says nothing about whether a pair can
            # change the answer. Assess scope even on a forced objection.
            if exact and decision != "CONFLICT":
                decision = "UNCLEAR"
            if scoped and decision in ("CONFLICT", "UNCLEAR"):
                scope = flow.step("material", note, [left, right], spec=MATERIAL, goal=question)
                if scope == "OUTSIDE" and not requested_attribute(question, name, descriptor):
                    decision = "UNRELATED"
        else:
            if scoped and not exact and decision in ("CONFLICT", "UNCLEAR"):
                scope = flow.step("material", note, [left, right], spec=MATERIAL, goal=question)
                if scope == "OUTSIDE":
                    decision = "UNRELATED"
            if exact and decision != "CONFLICT":
                decision = "UNCLEAR"
        yield x, y, left, right, decision, flow.seq


def reconcile(db, cfg, start, question, order, engine=None):
    from . import adjudication, frontier

    flow = Flow(db, cfg, start, engine)
    frontier.expand(db, cfg, order, question, start, engine)
    conflict = []
    spans = []
    for a, b, left, right, state, i in pairs(flow, question):
        if engine:
            with engine.change():
                db.execute(
                    "INSERT INTO ev_links(src,dst,kind,turn) VALUES(?,?,?,?)", (a, b, state, i)
                )
        else:
            require(
                db.execute(
                    "SELECT 1 FROM ev_links WHERE src=? AND dst=? AND kind=? AND turn=?",
                    (a, b, state, i),
                ).fetchone(),
                "Dropped rival",
            )
        if state in ("CONFLICT", "UNCLEAR"):
            conflict.append(i)
            spans.extend([left, right])
    diagnostic = (
        # Lexical agreement and a pair vote do not prove identity, scope
        # or exclusivity. Keep the witnesses, withhold the certificate.
        dict(
            code=adjudication.objection_code(cfg),
            question=order,
            spans=list(dict.fromkeys(spans)),
            challenges=conflict,
        )
        if conflict
        else None
    )
    return flow.seq + 1, diagnostic


def writer_record(db, seq):
    """Include both judgments in a correction, including any abstention."""
    writer = db.execute(
        "SELECT node,role,request,output FROM ev_turns WHERE seq=? AND role='answer' AND state='accepted'",
        (seq,),
    ).fetchone()
    row = db.execute(
        """SELECT d.*,t.seq,t.node,t.role,t.request,t.output FROM ev_decisions d
        JOIN ev_turns t ON t.seq=d.reason AND t.state='accepted' WHERE d.id=?""",
        (seq,),
    ).fetchone()
    require(writer and (row is not None) == (writer[3] != "NONE"), "Missing repair judgment")
    return digest(canonical([seq, list(writer), list(row) if row else None]))


def history(db, cfg, verify=False):
    """Replay immutable candidate revisions. A rival invalidates the old
    proposal and all dependent inferences before another proposal can close.
    """
    ids = {"ev_revisions": 0, "ev_obligations": 0, "ev_barriers": 0}

    def put(table, *values):
        ids[table] += 1
        key = ids[table]
        if verify:
            r = db.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone()
            require(r and tuple(r) == (key, *values), "Stale inquiry history")
        else:
            db.execute(
                f"INSERT INTO {table} VALUES("
                + ",".join("?" for _ in range(1 + len(values)))
                + ")",
                (key, *values),
            )
        return key

    def revision(issue, revision, state, parents, seq):
        put("ev_revisions", issue, revision, state, json.dumps(parents), seq)

    task = cfg["goal"]
    head = digest(canonical([cfg["submission"], task]))
    root = put("ev_obligations", task, "goal", head, "required", 0)
    revision(root, head, "open", [], 0)
    first_writer = True
    repair = None
    # The primary source pass and all model discoveries are distinct origins.
    current = hashlib.sha256(head.encode())
    for s, request, reply, role in db.execute("""SELECT seq,request,output,role FROM ev_turns
        WHERE seq>0 AND state='accepted' ORDER BY seq"""):
        q = json.loads(request)
        if role in {"read", "merge", "write", "respond", "continue", "plan", "search", "outline"}:
            current.update(canonical([role, q["question"], q["sources"], reply]))
        elif role in {"answer", "derive"}:
            state = db.execute("SELECT state FROM ev_decisions WHERE id=?", (s,)).fetchone()
            version = digest(canonical([current.hexdigest(), q["question"], reply, q["sources"]]))
            disposition = state[0] if state else "no proposal"
            if role == "answer" and answer_fields.constrained(cfg):
                if repair:
                    prior, packet = repair
                    require(
                        s == prior + 2
                        and q["sources"] == packet["sources"]
                        and q["parents"] == packet["parents"]
                        and q["question"] == packet["question"] + answer_fields.REPAIR,
                        "Changed repair history",
                    )
                    version = digest(
                        canonical(
                            ["repair-v1", version, writer_record(db, prior), writer_record(db, s)]
                        )
                    )
                    current.update(version.encode())
                    repair = None
                elif first_writer and q["sources"] and disposition in answer_fields.REPAIRABLE:
                    repair = (s, q)
                first_writer = False
            issue = put("ev_obligations", q["question"], role, version, disposition, s)
            revision(issue, version, disposition, q["parents"], s)
            if role == "answer" and state and cfg.get("revision", 0) >= 24:
                from .measurements import audit

                decision = db.execute(
                    "SELECT claim,sources,reason FROM ev_decisions WHERE id=?", (s,)
                ).fetchone()
                for index, binding in audit(db, cfg, decision[0], json.loads(decision[1])).items():
                    key = digest(canonical([version, index, binding]))
                    check = int(decision[2])
                    obligation = put(
                        "ev_obligations",
                        f"Field {index + 1}",
                        "measurement",
                        key,
                        binding["status"],
                        check,
                    )
                    revision(obligation, key, binding["status"], [s], check)
                    current.update(key.encode())
        elif role in {"pair", "compare"}:
            current.update(canonical([q["sources"], reply]))
            if reply not in ("COMPATIBLE", "UNRELATED", "NO"):
                revision(root, current.hexdigest(), "reopened", q["parents"], s)
                for parent in q["parents"]:
                    for old, old_id in db.execute(
                        """WITH RECURSIVE affected(k) AS (
                        SELECT ? UNION SELECT consumer FROM ev_edges JOIN affected ON producer=k
                        WHERE kind='input' AND consumer<?)
                        SELECT o.id,o.turn FROM affected JOIN ev_obligations o ON k=o.turn
                        WHERE o.kind IN ('answer','derive') ORDER BY o.turn""",
                        (parent, s),
                    ):
                        revision(old, current.hexdigest(), "invalidated", [old_id], s)
        elif role == "coverage":
            current.update(canonical([role, q["question"], reply]))
            if answer_fields.enabled(cfg):
                claim = db.execute("SELECT body FROM ev_results").fetchone()[0]
                for index, (field, value, state) in enumerate(
                    answer_fields.evaluate(cfg, claim, reply), 1
                ):
                    version = digest(
                        canonical(
                            [
                                current.hexdigest(),
                                index,
                                field,
                                value,
                                state,
                                q["parents"],
                                q["sources"],
                            ]
                        )
                    )
                    issue = put("ev_obligations", field, "field", version, state, s)
                    revision(issue, version, state, q["parents"], s)
                    current.update(version.encode())
        if role in ("plan", "answer", "coverage", "compare", "pair"):
            barrier = digest(
                canonical([current.hexdigest(), role, q["question"], q["sources"], reply])
            )
            if not db.execute(
                "SELECT 1 FROM ev_barriers WHERE head=? AND id<=?", (barrier, ids["ev_barriers"])
            ).fetchone():
                put("ev_barriers", barrier, s)
    require(repair is None, "Missing repair history")
    end = db.execute("SELECT MAX(seq) FROM ev_turns WHERE state='accepted'").fetchone()[0]
    verdict = db.execute(
        "SELECT output FROM ev_turns WHERE seq=? AND role='coverage' AND state='accepted'",
        (end,),
    ).fetchone()
    approved = verdict and answer_fields.approved(db, cfg, verdict[0])
    from .ledger import repeats

    revision(
        root, current.hexdigest(), "closed" if approved and not repeats(db) else "blocked", [], end
    )
    for table, count in ids.items():
        require(
            count == db.execute(f"SELECT count(*) FROM {table}").fetchone()[0],
            "Surplus inquiry history",
        )
