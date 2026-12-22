"""Pure operation costs and bounded schedules. Time is relative to the decision."""

import re
from dataclasses import dataclass
from fractions import Fraction
from graphlib import CycleError, TopologicalSorter
from math import isclose, isfinite
from statistics import median


SINGLE_PAGE = re.compile(
    r"\bsingle[- ](?:(?:self[- ]contained|standalone|offline)[- ])?(?:html(?: page| file)?|page html)\b",
    re.I,
)


def lead(goal):
    goal = re.sub(
        r"(?i)^(?:i|we)(?: (?:want|need|would like)|['’]d like) you to\s+", "", goal.strip()
    )
    goal = re.sub(
        r"(?i)^(?:i|we)(?: (?:want|need|would like)|['’]d like) (?!to\b)", "Provide ", goal
    )
    goal = re.sub(r"(?i)^(?:(?:(?:can|could|will|would) you|please|just)\s+)+", "", goal)
    return re.sub(
        r"(?i)^(?:(?:respond|reply|answer) with\s+|(?:required )?(?:deliverables?|outputs?|response)\s*:\s*)",
        "Provide ",
        goal,
    )


ADVICE = re.compile(
    r"(?i)^(?:explain|describe|review|suggest|advise|is|what|which|how|why|where|when|tell me how|show me how|(?:give|offer|provide) (?:me )?(?:some )?(?:advice|guidance|suggestions)|do not|don't|never|no need (?:to|for)|(?:you )?(?:do not|don't) need to|without|instead of)\b"
)


DEFAULT_ENDPOINT = "http://127.0.0.1:1234/v1"


def endpoint(row):
    default = DEFAULT_ENDPOINT if row.get("kind") == "openai" else ""
    return (row.get("endpoint") or default).replace("://localhost:", "://127.0.0.1:").rstrip("/")


def html_output(name):
    return bool(name and name.lower().endswith((".html", ".htm")))


# A quoted path can include spaces. Keep destination terms out of prose rules.
FILE_TOKEN = (
    r"""(?:(?<=['"`])[^\n'"`]+?\.\w+(?=['"`])|"""
    r"(?:[\w.\u0300-\u036f/\\:-]+\.[a-z]\w*|\.\w+)"
    r"(?::[\w:.-]*\w)?(?![\w/\\-]|[.:]\w))"
)


def instructions(goal, *, shared=None, location=None, writing=None):
    """Keep coordinated infinitives under a how-to question in the same scope."""
    # Retain the scope of a how-to question over a sequence of steps.
    goal = re.sub(
        r"(?im)(?:^|(?<=[.!?;]))[ \t]*(?:please )?(?:write|give|provide) "
        r"(?:me )?(?:instructions|a guide|advice) (?:on |about )?how to\b",
        " Explain how to",
        goal,
    )
    goal = re.sub(
        r"(?im)(?:^|(?<=[.!?;]))[ \t]*(?:please )?(?:explain |describe |show me |tell me )?"
        r"how (?:to|(?:do|can|would|should|could) (?:i|we|one))\b.*?(?=[.!?;](?:\s|$)|$)",
        lambda m: re.sub(r"(?i),?\s+then\s+|,\s+", " and ", m[0]),
        goal,
    )
    for sentence in re.split(r"(?i)(?:[.!?;]+(?=\s|$)|\n|,\s+|(?<!\S)then(?=\s))\s*", goal):
        sentence = lead(sentence)
        how_to = ADVICE.match(sentence) and re.search(
            r"(?i)\bhow (?:to|(?:do|can|would|should|could) (?:i|we|one))\b", sentence
        )
        verb = None
        input_list = False
        location_list = False
        source_location = False
        description = ""
        comparison_inputs = 0
        for index, clause in enumerate(re.split(r"(?i)(?<!\S)and(?=\s)", sentence)):
            request = re.sub(r"(?i)^(?:(?:also|separately|finally)\s+)+", "", clause.strip())
            if how_to:
                # Keep instructions to the respondent distinct from the
                # actions the user is asking how to carry out.
                if not index or not (
                    re.match(r"(?i)^(?:please|(?:can|could|will|would) you)\b", request)
                    or re.search(r"(?i)\b(?:me|us|your (?:answer|response|reply))\b", request)
                    or (
                        not sentence.lower().startswith("how ")
                        and re.match(
                            r"(?i)^(?:include|provide|give|return|deliver|send)\b", request
                        )
                    )
                ):
                    continue
                how_to = False
            part = lead(request)
            if writing:
                part = writing.normalize(part)
            if (
                location_list
                and verb
                and not input_list
                and re.match(rf"""(?i)^in\s+['"`]?{FILE_TOKEN}""", part)
            ):
                part = part.split(None, 1)[1]
            filename = shared and re.match(rf"""(?i)['"`]?{FILE_TOKEN}""", part)
            if not part or (ADVICE.match(part) and not filename):
                verb = None
                continue
            if shared:
                # A shared verb governs coordinated destinations. The last
                # preposition determines whether another path is an input.
                action = re.match(rf"(?i)^({shared})(?=\s)", part)
                if action:
                    verb = action[1]
                    location_list = False
                elif verb:
                    location_noun = location and location.match(verb + " " + part)
                    # A new object ends the preceding list of sources.
                    if (
                        location_list
                        and input_list
                        and re.match(
                            r"(?i)(?:(?:an?|the)\s+)?(?:separate|new|additional|companion)\s+", part
                        )
                    ):
                        input_list = False
                    # Repeated source clauses pair each destination with its
                    # own input, as in "X from A and Y from B".
                    if (
                        filename
                        and location_list
                        and input_list
                        and re.match(r"(?i)\s+(?:from|using|based on)\s+", description)
                        and re.match(
                            rf"(?i)\s+(?:from|using|based on)\s+{FILE_TOKEN}",
                            part[filename.end() :],
                        )
                    ):
                        input_list = False
                    if (
                        location_list
                        and input_list
                        and (
                            filename
                            or (
                                re.search(
                                    r"(?i)\b(?:links?|linking|references?)\s+to\b", description
                                )
                                and re.search(rf"(?i)\b(?:named|called|in)\s+{FILE_TOKEN}", part)
                            )
                            or re.match(
                                r"(?i)(?:(?:an?|the)\s+)?"
                                r"(?:(?!(?:new|second|additional|another|companion|separate)\b)[\w-]+\s+){0,3}?"
                                r"(?:files?|inputs?|sources?|datasets?|csv|tsv|json|pdf|txt|xlsx|xml)\s+(?:named|called)\s+",
                                part,
                            )
                            or (
                                comparison_inputs == 1
                                and re.search(FILE_TOKEN, part, re.I)
                                and not re.search(r"(?i)\b(?:as|saved|written|exported)\s+", part)
                            )
                        )
                    ):
                        # A filename qualified by "from" is still an input when
                        # the object of the writing verb already has a path.
                        if comparison_inputs == 1:
                            comparison_inputs = 2
                        yield part
                        # A transfer can follow the last source in a list.
                        if writing and (
                            transfer := writing.transfer_after_sources(description, part)
                        ):
                            yield "Write a file in " + transfer
                            input_list = False
                            continue
                        # Keep an explicit format after the last source.
                        if fmt := re.search(r"(?i)\s+(?:as|in the form of)\s+(.+)$", part):
                            if not re.match(FILE_TOKEN, fmt[1], re.I):
                                yield "Return " + fmt[1]
                        continue
                    noun = re.match(
                        r"(?i)^(?:(?:a|an|the)\s+|(?:patch|pdf|diff|zip|workbook|spreadsheet)\b)",
                        part,
                    )
                    source_noun = input_list and (
                        part.lower().startswith("the ") or (location_noun and source_location)
                    )
                    if (
                        noun
                        and not filename
                        and (not source_noun or (comparison_inputs == 2 and location_noun))
                    ) or (
                        filename
                        and (
                            not input_list
                            or re.match(
                                r"(?i)\s+(?:from|using|based on)\s+", part[filename.end() :]
                            )
                        )
                    ):
                        if location_list and filename and not input_list:
                            # Every subsequent destination is subject to the same alias checks.
                            part = "Write a file in " + part
                        else:
                            part = verb + " " + part
                        if writing:
                            part = writing.normalize(part)
                    elif (
                        input_list
                        and (dest := re.search(r"(?i)\s+(as|to)\s+(.+)$", part))
                        and (
                            dest[1].lower() == "as"
                            or verb.lower() in {"write", "save", "output", "send"}
                        )
                    ):
                        part = verb + " " + dest[2]
                    else:
                        yield part
                        continue
                if verb:
                    input_list = False
                    destination = location.match(part) if location else None
                    # "using the report in A and the summary in B" continues
                    # the same list of sources, even with a shared verb.
                    description = part[destination.end() :] if destination else ""
                    source_location = re.search(
                        rf"(?i)\bin\s+(?:from\s+)?{FILE_TOKEN}", description
                    )
                    # A comparison can contain both operands in one clause
                    # ("comparing A with B") or continue across "and".
                    comparison_inputs = 0
                    if pair := re.search(r"(?i)\b(?:comparing|between)\s+", description):
                        comparison_inputs = min(
                            2, len(re.findall(FILE_TOKEN, description[pair.end() :], re.I))
                        )
                    location_list = bool(destination) or (location_list and bool(filename))
                    for marker in re.finditer(
                        r"(?i)(?<!\S)(of|from|using|between|about|compare|based on|with|as|to|named|called|in)(?=\s)",
                        part,
                    ):
                        if marker[1].lower() == "in":
                            if location and re.match(
                                rf"""(?i)\s+['"`]?{FILE_TOKEN}""", part[marker.end() :]
                            ):
                                input_list = not (
                                    destination and marker.start() < destination.end()
                                )
                            continue
                        if marker[1].lower() in {"named", "called"} and input_list:
                            continue
                        if marker[1].lower() == "to" and (
                            verb.lower() not in {"write", "save", "output", "send"}
                            or re.search(
                                r"(?i)(?:according|references|referring) $", part[: marker.start()]
                            )
                        ):
                            continue
                        if marker[1].lower() == "with" and not re.search(
                            FILE_TOKEN, part[marker.end() :], re.I
                        ):
                            # A description of the first file need not end the list.
                            continue
                        input_list = marker[1].lower() not in {"as", "to", "named", "called"}
                    if re.search(
                        r"(?i)(?<!\S)(buttons?|export|download|click|controls?|users? can|lets? users?|allows? users?)(?=\s)",
                        part,
                    ):
                        input_list = True
            yield part


def page_request(goal):
    """A mention in a question about design does not request a build."""
    return any(SINGLE_PAGE.search(part) for part in instructions(goal))


@dataclass(frozen=True)
class Step:
    name: str
    seconds: float
    after: tuple[str, ...] = ()
    continuation: bool = False


@dataclass(frozen=True)
class Schedule:
    status: str
    finish: float
    latest: dict
    intervals: dict


def planned_page():
    """Page policy holds a plan, three function pairs, browser work and a repair pair."""
    return 1 + minimum(parts=3, browser=True) + 2


def cash_calls(cap, price, charged=0, reserved=0):
    """Number of further calls at a pinned worker's registered price."""
    if cap is None:
        return None
    if not isfinite(cap) or cap < 0:
        raise ValueError("Invalid cloud budget")
    if price is None or not isfinite(price) or price < 0:
        return 0
    if not price:
        return None
    left = Fraction(str(cap)) - Fraction(str(charged)) - Fraction(str(reserved))
    return max(0, left // Fraction(str(price)))


def minimum(*, readers=0, parts=0, exact=False, browser=False, write=False):
    """A read/merge is one producer. A reviewed child needs two sends."""
    return readers + int(write) + 2 * parts + (1 if exact else 2) + int(bool(browser))


ATTACHED_DRAFT_LIMIT = 300


def worker_limit(deadline):
    return 600.0 if deadline else 300.0


def save_allowance(seconds):
    return 1 if seconds is None else min(1, max(0, seconds) * 0.02)


MANDATORY_MISS = "Mandatory work cannot fit the deadline"


def allocate(seconds, floors, *, protected=0):
    """Conservative serial cutoffs when no comparable service times exist."""
    if any(not isfinite(v) or v < 0 for v in (seconds, protected, *floors)):
        raise ValueError("Invalid duration")
    spare = seconds - protected - sum(floors)
    if spare < 0:
        raise ValueError(MANDATORY_MISS)
    return [floor + spare / len(floors) for floor in floors]


DISPATCH_TARGET = 0.25


def service_windows(seconds, estimates, *, protected, weights=None, lower=None, dispatch=False):
    """Price mandatory service. Only an isolated acquired slot may borrow for dispatch."""
    n = len(estimates)
    if not n or any(not isfinite(v) or v < 0 for v in (seconds, protected, *estimates)):
        raise ValueError("Invalid duration")
    if weights is not None and (
        len(weights) != n or any(not isfinite(w) or w <= 0 for w in weights)
    ):
        raise ValueError("Invalid service weights")
    if lower is not None:
        if len(lower) != n or any(
            not isfinite(bound) or bound < 0 or (bound and estimate)
            for bound, estimate in zip(lower, estimates)
        ):
            raise ValueError("Invalid service bounds")
        if any(lower):
            windows = service_windows(
                seconds,
                estimates,
                protected=protected + sum(lower),
                weights=weights,
                dispatch=dispatch,
            )
            result = [window + bound for window, bound in zip(windows, lower)]
            if any(
                not isfinite(w) or not isclose(w - b, share, rel_tol=1e-8)
                for w, b, share in zip(result, lower, windows)
            ):
                raise ValueError("No representable service above lower bound")
            return result
    if all(estimates):
        return allocate(seconds, estimates, protected=protected)

    unknown = estimates.count(0)
    spare = seconds - (protected + sum(estimates))
    share = spare / unknown
    if share <= 0:
        raise ValueError(MANDATORY_MISS)
    # Only the first operation executes now. Pay for dispatch from the
    # unknown shares in proportion to their size, never from a reservation.
    extra = 0
    if dispatch and 0 < estimates[0] < DISPATCH_TARGET:
        extra = min(DISPATCH_TARGET - estimates[0], spare / 100)
        if not isclose(estimates[0] + extra - estimates[0], extra, rel_tol=1e-8):
            extra = 0
        share = (spare - extra) / unknown
    if weights is not None:
        # Dividing very small weights by their rounded mean can allocate
        # more than the entire pool. Normalize against the total instead.
        total = sum(w for w, floor in zip(weights, estimates) if not floor)
        if not isfinite(total) or total <= 0:
            raise ValueError("Invalid service weights")
        windows = []
        for floor, weight in zip(estimates, weights):
            if floor:
                windows.append(floor)
                continue
            fraction = weight / total
            window = (spare - extra) * fraction
            if (
                not fraction
                or not isclose(fraction * total, weight)
                or not isclose(window / fraction, spare - extra)
            ):
                raise ValueError("Unrepresentable weighted service share")
            windows.append(window)
    else:
        windows = [estimate or share for estimate in estimates]
    if not isclose(sum(w for w, cost in zip(windows, estimates) if not cost), spare - extra):
        raise ValueError("Invalid service shares")
    windows[0] += extra
    if any(not isfinite(v) or v <= 0 for v in windows):
        raise ValueError("Invalid service window")
    return windows


def document_service(document):
    """Estimate input bytes and pool comparable section, merge and revisit timings."""
    limit = document.get("limit", 0)
    children = document.get("children", ())
    stage = document.get("stage") or ("merge" if children else "section")
    if document.get("spans"):
        size = sum(s["end"] - s["start"] for s in document["spans"])
        if stage == "Revisit":
            size += limit
    elif "start" in document and "end" in document:
        size = document["end"] - document["start"]
    else:
        size = len(children) * limit
    return f"read:{stage}:{size.bit_length()}", size


def workload(
    *,
    parts=0,
    readers=0,
    profile,
    exact=False,
    browser=False,
    write=False,
    reader_roles=None,
    reader_dependencies=None,
):
    """Use the assigned digest dependencies or fall back to a serial reader chain."""
    steps = []
    prior = ()
    for index in range(readers):
        label = f"read-{index}"
        role = reader_roles[index] if reader_roles else "read"
        if reader_dependencies:
            prior = tuple(f"read-{child}" for child in reader_dependencies[index])
        steps.append(Step(label, profile[role], prior))
        prior = (label,)
    for index in range(parts):
        label = f"part-{index}"
        steps.append(Step(label, profile["solve"], prior))
        steps.append(
            Step(
                label + "-check",
                profile.get("child_verify", profile["verify"]),
                (label,),
                continuation=True,
            )
        )
    ready = tuple(f"part-{i}-check" for i in range(parts)) or prior
    owner = profile["write" if write else "solve"]
    steps.append(Step("owner", owner, ready))
    if write:
        steps.append(Step("after-write", profile["ack"], ("owner",), continuation=True))
    if not exact:
        steps.append(Step("check", profile["verify"], (steps[-1].name,), continuation=True))
    if browser:
        steps.append(Step("browser", profile["verify"], (steps[-1].name,), continuation=True))
    steps.append(Step("save", profile["save"], (steps[-1].name,)))
    return steps


def occupancy(bookings, endpoint, slots, threads):
    """Service slots unavailable because of endpoint or shared executor load."""
    if not bookings:
        return []
    changes = {}
    for server, start, end in bookings:
        for t, delta in ((start, 1), (end, -1)):
            change = changes.setdefault(t, [0, 0])
            change[0] += delta
            if server == endpoint:
                change[1] += delta
    busy = []
    starts = []
    total = local = 0
    for t, (all_delta, local_delta) in sorted(changes.items()):
        total += all_delta
        local += local_delta
        blocked = min(slots, max(local, slots - (threads - total)))
        while len(starts) > blocked:
            start = starts.pop()
            busy.append((len(starts), start, t))
        while len(starts) < blocked:
            starts.append(t)
    return sorted(busy)


def first_free(slots, busy):
    """Earliest opportunity to start on a lane given existing commitments."""
    until = [0.0] * slots
    for lane, start, end in sorted(busy):
        if start <= until[lane]:
            until[lane] = max(until[lane], end)
    return min(until)


def _service_blocks(ops, order, successors, slots, seconds, busy, search):
    """A running producer keeps its service lane through its synchronous checks."""
    groups = {}
    owners = {}
    for name in order:
        step = ops[name]
        if step.continuation:
            if len(step.after) != 1 or len(successors[step.after[0]]) != 1:
                raise ValueError("A continuation requires an exclusive predecessor")
            owners[name] = owners[step.after[0]]
        else:
            owners[name] = name
        groups.setdefault(owners[name], []).append(step)
    blocks = [
        Step(key, sum(s.seconds for s in chain), tuple(owners[d] for d in chain[0].after))
        for key, chain in groups.items()
    ]
    plan = schedule(blocks, slots, seconds, busy=busy, search=search)
    latest = {}
    intervals = {}
    for key, chain in groups.items():
        lane, start, end = plan.intervals[key]
        offset = 0
        for step in chain:
            latest[step.name] = plan.latest[key] + offset
            begin = start + offset
            offset += step.seconds
            intervals[step.name] = (lane, begin, min(end, start + offset))
    return Schedule(plan.status, plan.finish, latest, intervals)


def schedule(steps, slots=1, seconds=None, *, busy=(), search=64):
    """Backtrack over ready orders and placements. A miss is about this forecast."""
    steps = list(steps)
    ops = {s.name: s for s in steps}
    if (
        not ops
        or len(ops) != len(steps)
        or type(slots) is not int
        or slots < 1
        or search < 1
        or any(not isfinite(s.seconds) or s.seconds < 0 for s in steps)
    ):
        raise ValueError("Invalid operation or capacity")
    if any(set(s.after) - ops.keys() for s in steps):
        raise ValueError("Unknown operation dependency")
    try:
        order = list(TopologicalSorter({k: s.after for k, s in ops.items()}).static_order())
    except CycleError as exc:
        raise ValueError("Unresolved dependency cycle") from exc
    successors = {k: set() for k in ops}
    for name in order:
        for dep in ops[name].after:
            successors[dep].add(name)
    if any(step.continuation for step in steps):
        return _service_blocks(ops, order, successors, slots, seconds, busy, search)
    tail = {}
    for name in reversed(order):
        tail[name] = ops[name].seconds + max((tail[d] for d in successors[name]), default=0)
    calendar = [[] for _ in range(slots)]
    for lane, start, end in sorted(busy):
        if not (0 <= lane < slots and 0 <= start <= end and isfinite(end)) or (
            calendar[lane] and calendar[lane][-1][1] > start
        ):
            raise ValueError("Conflicting capacity commitments")
        calendar[lane].append((start, end, None))
    limit = float("inf") if seconds is None else seconds
    reserved = sum(max(0, min(limit, b) - a) for _, a, b in busy)
    lower = max(max(tail.values()), (sum(s.seconds for s in steps) + reserved) / slots)
    if len(order) > 32:
        # Append only. Do not revisit all previous reader placements on
        # every step of a wide tree, even with an earlier job on the service.
        placed = {}
        lanes = [[] for _ in calendar]
        cursor = [0] * slots

        def opening(i, release, duration):
            line = lanes[i]
            t = max(release, line[-1][1] if line else 0)
            j = cursor[i]
            while j < len(calendar[i]):
                start, end, _ = calendar[i][j]
                if t + duration <= start:
                    break
                t = max(t, end)
                j += 1
            return t, i, j

        for name in order:
            step = ops[name]
            release = max((placed[d][2] for d in step.after), default=0)
            start, lane, j = min(opening(i, release, step.seconds) for i in range(slots))
            end = start + step.seconds
            placed[name] = (lane, start, end)
            lanes[lane].extend(calendar[lane][cursor[lane] : j])
            cursor[lane] = j
            lanes[lane].append((start, end, name))
        for i in range(slots):
            lanes[i].extend(calendar[i][cursor[i] :])
        return _result(
            max(x[2] for x in placed.values()),
            placed,
            lanes,
            successors,
            ops,
            seconds,
            limit,
            lower,
        )
    if slots == 1:
        search = 1
    best = None
    pending = [()]
    # On trees the release-based order can run a merge ahead of leaves
    # still needed for a parallel merge. Try a work-conserving placement
    # as one candidate, using the same search budget and calendar.
    try_early = search > 1 and any(len(step.after) > 1 for step in steps)
    while pending and search:
        early = try_early
        try_early = False
        choices = () if early else pending.pop()
        search -= 1
        lanes = [line.copy() for line in calendar]
        placed = {}
        waiting = set(ops)
        path = ()
        while waiting:
            ready = [k for k in waiting if all(d in placed for d in ops[k].after)]
            options = []
            for k in ready:
                release = max((placed[d][2] for d in ops[k].after), default=0)
                for lane, line in enumerate(lanes):
                    t = release
                    for start, end, _ in line:
                        if t + ops[k].seconds <= start:
                            break
                        t = max(t, end)
                    options.append((-(release + tail[k]), release, k, t, lane))
            if early:
                options.sort(key=lambda x: (x[3], -tail[x[2]], x[2], x[4]))
            else:
                options.sort()
            idx = len(placed)
            if idx < len(choices):
                pick = choices[idx]
            else:
                pick = 0
                if search and not early:
                    for i in reversed(range(1, min(len(options), search + 1))):
                        pending.append(path + (i,))
            path += (pick,)
            _, _, k, t, lane = options[pick]
            end = t + ops[k].seconds
            placed[k] = (lane, t, end)
            lanes[lane].append((t, end, k))
            lanes[lane].sort(key=lambda v: (v[0], v[1]))
            waiting.remove(k)
        finish = max(x[2] for x in placed.values())
        if best is None or finish < best[0]:
            best = finish, placed, lanes
        if not early and (best[0] <= limit or lower > limit):
            break
    return _result(*best, successors, ops, seconds, limit, lower)


def _result(finish, placed, lanes, successors, ops, seconds, limit, lower):
    latest = {}
    follows = {}
    for line in lanes:
        for (_, _, k), nxt in zip(line, line[1:]):
            if k is not None:
                follows[k] = nxt
    for k in sorted(reversed(placed), key=lambda k: placed[k][2], reverse=True):
        stop = min((latest[d] for d in successors[k]), default=finish if seconds is None else limit)
        if k in follows:
            start, _, other = follows[k]
            stop = min(stop, latest.get(other, start))
        latest[k] = stop - ops[k].seconds
    status = (
        "fits" if finish <= limit else ("forecast_miss" if lower > limit else "search_exhausted")
    )
    return Schedule(status, finish, latest, placed)


SERVICE_MARGIN = 1.25


def profile(samples):
    """Time bounds for independent role samples. Never treat censored data as fast."""
    result = {}
    for role, observations in samples.items():
        complete = [n for n, ok in observations if ok]
        if len(complete) < 3:
            continue
        # An interrupted observation only gives a lower bound. It can
        # increase the forecast but cannot make supported service cheaper.
        elapsed = [n for n, _ in observations]
        result[role] = dict(
            expected=max(median(complete), median(elapsed)),
            # A cached response can be faster than recording admission and
            # starting the transport thread. Include a local dispatch floor.
            conservative=max(0.1, max(elapsed) * SERVICE_MARGIN),
            count=len(complete),
            incomplete=len(elapsed) - len(complete),
            minimum=min(complete),
            maximum=max(complete),
            longest_elapsed=max(elapsed),
        )
    return result
