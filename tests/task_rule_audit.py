"""E3 independent observer for the scripted worker boundary. Public controls only."""

from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json

from benchmarks import task_cases as cases
from myrmia.task_work import verify_handoffs


def check(v):
    if not v:
        raise AssertionError("Incomplete E3 observation")


def inspect_frames(
    q,
    case,
    docs,
    report,
    frames,
    *,
    mutate=True,
    shuffled=False,
    faults=None,
    pending=False,
    slots=1,
    retries=1,
    partial=False,
    stale=None,
):
    faults = {} if faults is None else faults
    graph = q.graph
    check(
        report.status == ("unresolved" if partial else "complete")
        and len(frames) + report.abandoned == report.calls == sum(report.counts.values())
    )
    check(len({f["ticket"] for f in frames}) == len(frames))
    originals = [b"".join(graph.stream(next(graph.sources()))), *(doc for _, doc in docs)]
    spec = json.loads(originals[0])
    check(
        same(
            spec["limits"],
            dict(slots=slots, calls=512, context=4800, reply=640, traffic=8 << 20, retries=retries),
        )
    )
    check(same(graph.get(graph.root).info["partition"], dict(request=320, document=320, fanout=2)))
    audit_charges(graph, report, frames, spec["limits"], faults, stale=stale)
    steps, outputs = expected_program(case, docs, shuffled)
    if pending:
        steps["class"][3] = [0]
    check(
        same(steps, spec["steps"])
        and same(outputs, spec["outputs"])
        and spec["complete"] is (not partial)
    )
    origins = audit_reads(graph, docs, report, frames)
    settled = Counter(f["job"]["name"] for f in frames)
    if stale is not None:
        settled["match6"] -= 1
    if partial:
        check(not report.answers and report.gaps == {key: key for key in faults})
    else:
        check(set(report.results) == set(report.tasks) and not report.gaps)
    accepted = {k: (v, graph.get(v).info["value"]) for k, v in report.results.items()}
    verify_values(case, accepted, report, pending=pending, partial=partial)
    actual = Counter()
    expected = Counter(
        (a, b)
        for choices in cases.routes(case)
        for path, terminal in choices
        for a, b in zip(path, path[1:] + (terminal,))
    )
    calls = {}
    stripped = 0
    alternate = [item for frame in frames for item in frame["inputs"]]
    by_name = sorted(frames, key=lambda f: f["attempt"])
    for f in by_name:
        job = f["job"]
        name = job["name"]
        check(
            set(job) == {"name", "op", "needs", "args", "parent", "source", "scope"}
            and job["scope"] == "run"
        )
        if job["op"] in ("read", "measure", "all", "any", "when", "choices"):
            check(job["args"] is None)
        if job["op"] == "publish":
            check(same(job["args"], sum(map(len, originals))))
        if job["op"] == "read":
            source, pos, _ = origins[name]
            check(name == f"@read:{source}:{pos}")
        if job["op"] == "measure":
            check(name.startswith("@size:"))
        check(same(graph.get(report.tasks[name]).info, job))
        dispatches = graph.page(report.tasks[name], role="attempt").edges
        check(len(dispatches) == report.counts[name])
        successful_turn = 1 + int(name in calls)
        check(same(graph.get(dispatches[f["turn"] - 1].target).info, f))
        inputs = f["inputs"]
        check(len({origins[row["name"]][0] for row in inputs if row["name"] in origins}) <= 1)
        payload = {"text", "hex"}.intersection(f)
        if job["op"] == "read":
            check(len(payload) == 1 and not inputs and job["source"] is not None)
        else:
            check(not payload and job["source"] is None)
            links(graph, report.tasks[name], "uses", [])
        check(
            set(f) - payload == {"job", "turn", "attempt", "state", "updates", "inputs", "ticket"}
        )
        check(not f["updates"])
        keys = list(job["needs"])
        check("class" not in keys)
        if name == "class":
            check(bool({"match5", "match6"}.intersection(calls)))
        if job["op"] == "equal" and name in calls:
            keys.append("class")
            check(same(f["state"], {"left": accepted[keys[0]][1], "awaited": "class"}))
        else:
            check(f["state"] is None)
        check(all(k in calls for k in keys))
        ordered = []
        for k in keys:
            ref, value = accepted[k]
            ordered.append(
                dict(
                    name=k,
                    number=ref.number,
                    scope=ref.scope,
                    revision=ref.revision,
                    digest=ref.digest,
                    value=value,
                )
            )
        check(same(ordered, inputs))
        refs = [accepted[k][0] for k in keys]
        links(graph, dispatches[f["turn"] - 1].target, "uses", refs)
        if name == "match6" and f["turn"] == stale:
            continue
        messages = graph.page(report.tasks[name], role="message").edges
        check(len(messages) == settled[name])
        note = graph.get(messages[successful_turn - 1].target)
        check(note.info["ticket"] == f["ticket"])
        if successful_turn < len(messages):
            check(name in ("match5", "match6") and note.role == "ask")
            check(
                note.info["value"] == "class"
                and same(note.info["state"], {"left": ordered[0]["value"], "awaited": "class"})
            )
            links(graph, note.ref, "requests", [report.tasks["class"]])
        if name in report.gaps:
            check(name not in accepted and note.role == "unsolved")
            links(graph, report.tasks[name], "result", [])
        elif successful_turn == len(messages):
            links(graph, report.tasks[name], "requires", [report.tasks[k] for k in job["needs"]])
            links(graph, report.tasks[name], "result", [accepted[name][0]])
            links(graph, accepted[name][0], "depends", refs)
            result = graph.get(accepted[name][0])
            check(note.role == "accept" and same(note.info, result.info))
            links(graph, result.ref, "justified", [note.ref])
            check(result.info["ticket"] == f["ticket"])
            check(result.info["state"] == {"route": "recomputed" if name in faults else "proposal"})
            if job["op"] == "read":
                check(same(accepted[name][1], {k: f[k] for k in ("text", "hex") if k in f}))
            if job["op"] == "measure":
                count = 0
                for item in inputs:
                    v = item["value"]
                    count += (
                        v
                        if type(v) is int
                        else len(v["text"].encode())
                        if "text" in v
                        else len(bytes.fromhex(v["hex"]))
                    )
                check(same(accepted[name][1], count))
        check(verify_handoffs(keys, accepted, inputs))
        if job["op"] == "hop" and name in accepted:
            old = inputs[0]["value"]["value"]
            new = accepted[name][1]["value"]
            actual[old, new] += 1
        if mutate:
            for pos, key in enumerate(keys):
                for alt in (inputs[:pos] + inputs[pos + 1 :], swap(inputs, pos, alternate)):
                    try:
                        verify_handoffs(keys, accepted, alt)
                    except ValueError:
                        stripped += 1
                    else:
                        raise AssertionError("Damaged handoff accepted")
        calls[name] = f
    if partial:
        for name, task in report.tasks.items():
            job = graph.get(task).info
            check(job["name"] == name)
            links(graph, task, "requires", [report.tasks[k] for k in job["needs"]])
            ready = set(job["needs"]) <= accepted.keys()
            if name == "class":
                ready = ready and bool({"match5", "match6"} & accepted.keys())
            check((name in calls) == ready)
            check((name in accepted) == (ready and name not in faults))
            if not ready:
                links(graph, task, "message", [])
                links(graph, task, "result", [])
                links(graph, task, "attempt", [])
                calls[name] = {"job": job}
        check(actual <= expected)
    else:
        check(actual == expected and sum(actual.values()) == 100)
    verify_structure(graph, report, calls, origins)

    def locate(job, slices):
        found = []
        for i, a, b in slices:
            source, start, size = origins[job["needs"][i]]
            check(0 <= a < b <= size and source >= 0)
            if not found:
                found = [source, start + a, start + b]
            else:
                check(found[0] == source and found[2] == start + a)
                found[2] = start + b
        return found

    def verify_field(key, span):
        job = calls[key]["job"]
        check(job["op"] == "field" and locate(job, job["args"]) == span)
        check([i for i, _, _ in job["args"]] == list(range(len(job["needs"]))))

    for key, expr in steps.items():
        job = calls[key]["job"]
        op, *args = expr
        if op == "path":
            allowed = {tuple(left): right for left, right in args[1]}
            node = key
            ((tokens, terminal),) = cases.routes(case)[int(key[-1]) - 2]
            tokens = (*tokens, terminal)
            for hop_number in range(20, 0, -1):
                hop = calls[node]["job"]
                check(hop["op"] == "hop")
                a, b = hop["args"]
                check(set(i for i, _, _ in a + b) == set(range(1, len(hop["needs"]))))
                check(allowed.get(tuple(locate(hop, a))) == locate(hop, b))
                for part, producer in ((a, hop["needs"][0]), (b, node)):
                    source, start, end = locate(hop, part)
                    raw = docs[source][1][start:end]
                    check(raw == tokens[hop_number - int(producer != node)].encode())
                    if producer in accepted:
                        check(raw == accepted[producer][1]["value"].encode())
                node = hop["needs"][0]
            verify_field(node, args[0])
            continue
        if op == "unique":
            scope, rows, deferred, size = job["args"]
            check(
                {i for row in rows for column in row for i, _, _ in column}
                == set(range(1, len(job["needs"])))
            )
            check(
                job["op"] == "unique"
                and scope == args[0]
                and deferred == args[2]
                and size == sum(map(len, originals))
            )
            check([[locate(job, a), locate(job, b)] for a, b in rows] == args[1])
            continue
        if op == "field":
            verify_field(key, args[0])
            continue
        check(job["op"] == op)
        if op in ("equal", "is"):
            check(job["args"] == args.pop())
        check(job["needs"] == args)
    for key in outputs:
        verify_field("@question:" + key, outputs[key])

        check(calls["@output:" + key]["job"]["needs"][:2] == [key, "@question:" + key])
    if partial and "class" not in accepted:
        check(settled["class"] == 0)
        return stripped
    check(settled["class"] == 1)
    class_task = report.tasks["class"]
    owners = {f["job"]["name"]: f["job"]["parent"] for f in frames}
    for name in ("match5", "match6"):
        check(settled[name] == 2 and calls[name]["attempt"] > calls["class"]["attempt"])
        check(owners[name] and not owners["class"])
        attempts = graph.page(report.tasks[name], role="message").edges
        requests = [e.target for e in attempts if e.target.kind == "request"]
        check(
            len(requests) == 1
            and graph.page(requests[0], role="requests").edges[0].target == class_task
        )
        links(graph, requests[0], "uses", [accepted["path" + name[-1]][0]])
    if partial:
        return stripped
    check(set(report.answers) == {"@output:where", "@output:eligible"})
    for k in ("where", "eligible"):
        support = set()
        stack = ["@output:" + k]
        while stack:
            node = stack.pop()
            if node in support:
                continue
            support.add(node)
            stack.extend(item["name"] for item in calls[node]["inputs"])
        check(
            {"class", "match5", "match6", "ok2", "ok3", "ok4", "path5", "path6", "@question:" + k}
            <= support
        )
        check(origins.keys() <= support)
    for k in ("@output:where", "@output:eligible"):
        out = report.answers[k]
        if pending:
            check(out == {"kind": "open", "at": "class"})
        elif case.reason == "conflict":
            check(
                out["kind"] == "conflict"
                and out["at"] == "class"
                and out["alternatives"] == sorted(x for e, x in case.glossary if e == 1)
            )
        elif case.reason == "missing":
            check(out == {"at": "class", "kind": "missing"})
            check((int(calls[out["at"]]["job"]["args"][0]), "classification") == case.gap)
        else:
            check(out["kind"] == "ok")
            dest, eligible = case.answer
            if k == "@output:where":
                check(out["value"] == ([dest] if dest else []))
            else:
                check(out["value"] is eligible)
            failed = [key for key in out["failed"] if key.startswith("ok")]
            check(failed == ([] if eligible else ["ok" + str(int(case.reason[-1]) - 1)]))
    labels = {key for key, _ in expected}
    for frame in frames:
        text = json.dumps(frame)
        check(not all(key in text for key in labels))
    return stripped


def swap(inputs, pos, alternate):
    alt = list(inputs)
    if len(inputs) > 1:
        other = (pos + 1) % len(inputs)
        alt[pos], alt[other] = alt[other], alt[pos]
    else:
        alt[pos] = next(v for v in alternate if v["name"] != inputs[pos]["name"])
    return alt


def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def expected_program(case, docs, shuffled):
    """Construct the formal task independently from the frozen text and oracle."""
    domain = int(case.destinations[0] != "East")
    variant = list(cases.dispatch_cases(domain)).index(case)
    order = tuple(range(len(case.parts)))
    if shuffled:
        order = cases.permute(order, "E3", domain * 8 + variant)
    check(docs == [("opaque", case.parts[i].encode()) for i in order])
    starts, _, glossary, destinations = cases.parse_dispatch(case.parts)

    def address(i, first, length):
        return [order.index(i), first, first + length]

    out = {key: address(i, 0, len(case.parts[i])) for i, key in enumerate(("where", "eligible"))}
    expected = {
        "eligible": ["any", "permit5", "permit6"],
        "where": ["choices", "option5", "option6"],
        "requirements": ["all", "ok2", "ok3", "ok4"],
    }
    for i, start in enumerate(starts, 2):
        header, *lines = case.parts[i].splitlines()
        first = address(i, header.index(start), len(start))
        pos = len(header) + 1
        rows = []
        for line in lines:
            left, _, _, right = line[:-1].split()
            rows.append(
                [
                    address(i, pos, len(left)),
                    address(i, pos + len(line) - len(right) - 1, len(right)),
                ]
            )
            pos += len(line) + 1
        path = f"path{i}"
        expected[path] = ["path", first, rows]
        if i < 5:
            expected[f"ok{i}"] = ["is", path, "passed"]
        else:
            expected[f"label{i}"] = ["field", address(i, 0, len(destinations[i - 5]))]
            expected[f"match{i}"] = ["equal", path, "class"]
            expected[f"permit{i}"] = ["all", "requirements", f"match{i}"]
            expected[f"option{i}"] = ["when", f"permit{i}", f"label{i}"]
    rows = []
    pos = 0
    for edition, category in glossary:
        line = case.parts[7]
        left = line.index(str(edition), pos)
        right = line.index(" as ", left) + 4
        rows.append([address(7, left, 1), address(7, right, len(category))])
        pos = right + len(category)
    expected["class"] = ["unique", "1", rows, []]
    return expected, out


def links(graph, source, role, expected):
    found = []
    cursor = None
    while True:
        page = graph.page(source, role=role, cursor=cursor, limit=2)
        found.extend((e.position, e.target) for e in page.edges)
        cursor = page.cursor
        if cursor is None:
            break
    check(found == list(enumerate(expected)))


def verify_values(case, accepted, report, *, pending=False, partial=False):
    """Independent component truth table, including inactive branches."""

    def expect(key, value, rejected=()):
        if partial and key not in accepted:
            return
        wanted = {"kind": "ok", "value": value, "failed": list(rejected)}
        check(same(accepted[key][1], wanted))

    expect("@question:where", case.parts[0])
    expect("@question:eligible", case.parts[1])
    missing = {"kind": "missing", "at": "class"}
    valid = sorted({v for e, v in case.glossary if e == 1})
    if len(valid) > 1:
        missing = {"kind": "conflict", "at": "class", "alternatives": valid}
    if pending:
        missing = {"kind": "open", "at": "class"}
    classified = len(valid) == 1 and not pending
    if classified:
        expect("class", valid[0])
    else:
        check(same(accepted["class"][1], missing))
    failed = []
    routes = cases.routes(case)
    for i, ((path, last),) in enumerate(routes, 2):
        for j, token in enumerate(path):
            expect(f"@prefix:{j}:path{i}", token)
        expect(f"path{i}", last)
        if i < 5:
            good = last == "passed"
            expect(f"ok{i}", good, [] if good else [f"ok{i}"])
            if not good:
                failed.append(f"ok{i}")
    expect("requirements", not failed, failed)
    chosen = []
    reasons = list(failed)
    for i, label in enumerate(case.destinations, 5):
        expect(f"label{i}", label)
        if not classified:
            for key in ("match", "permit", "option"):
                check(same(accepted[key + str(i)][1], missing))
            continue
        matches = routes[i - 2][0][1] == valid[0]
        reject = [] if matches else [f"match{i}"]
        reasons.extend(reject)
        expect(f"match{i}", matches, reject)
        allowed = not failed and matches
        expect(f"permit{i}", allowed, failed + reject)
        expect(f"option{i}", label if allowed else None, failed + reject)
        if allowed:
            chosen.append(label)
    for prefix in ("", "@output:"):
        if classified:
            expect(prefix + "where", chosen, reasons)
            expect(prefix + "eligible", bool(chosen), [] if chosen else reasons)
        else:
            for name in ("where", "eligible"):
                check(same(accepted[prefix + name][1], missing))
    for key in report.answers:
        check(same(report.answers[key], accepted[key][1]))


def verify_structure(graph, report, calls, origins):
    from collections import deque

    jobs = {key: f["job"] for key, f in calls.items()}
    check(jobs.keys() == report.tasks.keys())
    grouped = {}
    for k in sorted(origins, key=origins.get):
        grouped.setdefault(origins[k][0], []).append(k)
    inventory = {}
    for i, parts in grouped.items():
        for n in range(0, len(parts), 2):
            inventory[f"@size:0:{i}:{n}"] = parts[n : n + 2]
    layer = list(inventory)
    level = 1
    while len(layer) > 1:
        groups = {f"@size:{level}:{i}": layer[i : i + 4] for i in range(0, len(layer), 4)}
        inventory.update(groups)
        layer = list(groups)
        level += 1
    check({key: j["needs"] for key, j in jobs.items() if j["op"] == "measure"} == inventory)
    coverage = jobs["class"]["needs"][0]
    check(coverage == layer[0])
    leaves = []
    visited = set()
    stack = [coverage]
    while stack:
        node = stack.pop()
        check(node not in visited)
        visited.add(node)
        if jobs[node]["op"] == "read":
            leaves.append(node)
        else:
            check(jobs[node]["op"] == "measure")
            stack.extend(reversed(jobs[node]["needs"]))
    check(leaves == sorted(origins, key=origins.get))
    check(all(k in visited for k, j in jobs.items() if j["op"] == "measure"))
    for key in ("@output:where", "@output:eligible"):
        check(jobs[key]["op"] == "publish" and jobs[key]["needs"][2:] == [coverage])
    parents = {}
    pending = deque((key, None, 1) for key in ("@output:eligible", "@output:where"))
    depth = 0
    while pending:
        key, parent, level = pending.popleft()
        if key in parents:
            continue
        parents[key] = parent
        depth = max(depth, level)
        check(jobs[key]["parent"] == parent)
        pending.extend((child, key, level + 1) for child in jobs[key]["needs"])
        if key in ("match5", "match6"):
            pending.append(("class", None, 1))
    check(depth >= 3 and jobs.keys() == parents.keys() and jobs["class"]["parent"] is None)
    for name, parent in parents.items():
        child = report.tasks[name]
        target = graph.root if parent is None else report.tasks[parent]
        edges = graph.page(child, role="subtask", reverse=True).edges
        check(len(edges) == 1 and edges[0].source == target)


def verify_reservation(graph, report, frame, requested, amended):
    """Replay the worker contract before a reply, fault, or abandonment."""
    name = frame["job"]["name"]
    task = report.tasks[name]
    job = graph.get(task).info
    check(same(frame["job"], job))
    deps = list(job["needs"])
    state = None
    if name in requested:
        check(job["op"] == "equal" and job["args"] == "class")
        deps.append("class")
        state = {"left": graph.get(report.results[deps[0]]).info["value"], "awaited": "class"}
    inputs = []
    for key in deps:
        ref = report.results[key]
        inputs.append(
            dict(
                name=key,
                scope=ref.scope,
                number=ref.number,
                revision=ref.revision,
                digest=ref.digest,
                value=graph.get(ref).info["value"],
            )
        )
    expected = dict(
        job=job,
        inputs=inputs,
        state=state,
        updates=[0] if amended and name == "class" else [],
        turn=frame["turn"],
        attempt=frame["attempt"],
        ticket=frame["ticket"],
    )
    if job["op"] == "read":
        # E3 originals are ASCII and have no partial scalars.
        source = graph.page(task, role="uses").edges
        check(len(source) == 1 and same(job["source"], asdict(source[0].target)))
        expected["text"] = graph.get(source[0].target).data.decode()
    check(same(expected, frame))
    prior = (2 if name in ("match5", "match6") else 1) if amended else 0
    dispatches = graph.page(task, role="attempt").edges
    check(0 <= frame["turn"] - prior - 1 < len(dispatches))
    dispatch = dispatches[frame["turn"] - prior - 1].target
    check(same(graph.get(dispatch).info, frame))
    links(graph, dispatch, "uses", [report.results[k] for k in deps])


def audit_charges(graph, report, frames, limits, faults, *, dirty=(), stale=None):
    """Count physical dispatches, including reservations lost before a reply."""

    def size(obj):
        return len(
            json.dumps(
                obj, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
        )

    with graph._snapshot():
        rows = graph._db.execute(
            "SELECT role,meta FROM graph.entries WHERE kind='execution' ORDER BY seq"
        ).fetchall()
    check(rows[0][0] == "program" and same(json.loads(rows[0][1])["limits"], limits))
    scratch, retired = scratch_history(graph, limits)
    check(bool(retired) == bool(dirty))
    logged = set()
    current = None
    counts = Counter()
    events = traffic = abandoned = n = 0
    tickets = set()
    done = set()
    requested = set()
    owed = set()
    settled = []
    amended = False
    rejected = 0
    failed = set()
    width = 0
    for role, raw in rows[1:]:
        data = json.loads(raw)
        if role == "dispatch":
            check(current is not None and len(current) < limits["slots"])
            key = data["job"]["name"]
            check(key not in done | failed and all(f["job"]["name"] != key for f in current))
            check(all(row["name"] in done for row in data["inputs"]))
            if key == "class":
                check(requested)
            if key in ("match5", "match6"):
                owed.add(key)
            if key in ("permit5", "permit6"):
                # A finish commits the entire wave, never a single member.
                # Include stale initial requests and prior subscriptions being renewed.
                check(owed <= done)
            if not dirty or amended:
                # The retired prefix was checked while that revision was active.
                verify_reservation(graph, report, data, requested, amended)
            current.append(data)
            counts[data["job"]["name"]] += 1
            n += 1
            check(data["attempt"] == n and counts[data["job"]["name"]] == data["turn"])
            check(data["ticket"] not in tickets)
            content = {k: v for k, v in data.items() if k != "ticket"}
            signed = json.dumps(
                [graph.id, events - 1, content],
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
            check(data["ticket"] == sha256(signed).hexdigest())
            tickets.add(data["ticket"])
            check(size(data) + limits["reply"] <= limits["context"])
            traffic += size(data) + limits["reply"] + limits["context"]
            continue
        events += 1
        if role == "revise":
            check(dirty and not amended and current is None and done == set(report.results))
            check(same(data, {"key": "class", "change": 0}) and requested == {"match5", "match6"})
            amended = True
            traffic += size(data["change"])
            done.difference_update(dirty)
            owed.update(requested)
            requested.clear()
            continue
        if role == "reserve":
            check(current is None and data == {})
            current = []
        else:
            check(current)
            if role == "abandon":
                check(not data)
                abandoned += len(current)
            else:
                check(role == "finish" and len(current) == len(data["replies"]))
                width = max(width, len(current))
                for frame, item in zip(current, data["replies"]):
                    name = frame["job"]["name"]
                    if name == "match6" and frame["turn"] == stale:
                        check(item == {"ticket": frame["ticket"], "fault": "stale"})
                        rejected += 1
                        continue
                    check(
                        set(item) == {"ticket", "value"}
                        and item["ticket"] == frame["ticket"]
                        and size(item["value"]) <= limits["reply"]
                    )
                    logged.add(frame["ticket"])
                    if name in report.gaps:
                        check(name in faults and same(item["value"], faults[name]))
                        task = report.tasks[name]
                        messages = graph.page(task, role="message").edges
                        check(len(messages) == 1)
                        note = graph.get(messages[0].target)
                        check(
                            note.role == "unsolved"
                            and same(note.info, dict(ticket=item["ticket"], value=name, state=None))
                        )
                        check(not graph.page(task, role="result").edges)
                        failed.add(name)
                        continue
                    expected = graph.get(report.results[name]).info["value"]
                    if not amended and name in dirty:
                        expected = {"kind": "open", "at": "class"}
                    if frame["job"]["op"] == "equal" and len(frame["inputs"]) == 1:
                        check(name not in requested)
                        requested.add(name)
                        expected = {"ask": "class"}
                    else:
                        done.add(name)
                    if name in faults:
                        check(not same(expected, faults[name]))
                    check(same(item["value"], faults.get(name, expected)))
                settled.extend(current)
            current = None
    check(current is None and not report.reserved and abandoned == report.abandoned)
    check(width == limits["slots"] and logged == set(scratch))
    check(amended == bool(dirty) and rejected == int(stale is not None))
    check(done == set(report.results) and failed == set(report.gaps))
    check(requested == {"match5", "match6"}.intersection(done))
    check(traffic == report.traffic <= limits["traffic"] and n == report.calls <= limits["calls"])
    check(report.counts == dict(counts) and report.events == events)
    check(same(settled, sorted(frames, key=lambda f: f["attempt"])))


def audit_reads(graph, docs, report, frames):
    originals = [b"".join(graph.stream(next(graph.sources()))), *(doc for _, doc in docs)]
    sources = list(graph.sources())
    amounts = []
    indices = {}
    for i, source in enumerate(sources):
        for ref in graph.leaves(source):
            indices[ref.number] = (i, ref)
    reads = [f for f in frames if f["job"]["op"] == "read"]
    origins = {}
    for f in reads:
        ref = f["job"]["source"]
        index, r = indices[ref["number"]]
        check(asdict(r) == ref)
        links(graph, report.tasks[f["job"]["name"]], "uses", [r])
        fragment = graph.get(r)
        raw = f["text"].encode() if "text" in f else bytes.fromhex(f["hex"])
        check(fragment.data == raw)
        amounts.append((index, fragment.info["start"], raw))
        origins[f["job"]["name"]] = (index - 1, fragment.info["start"], len(raw))
    check(len(reads) == len(indices) and cases.exact(originals, sorted(amounts)))
    links(graph, graph.root, "input", [graph.objects])
    visited = set()
    source_order = []
    leaf_order = []
    stack = [(graph.objects, 0, None)]
    while stack:
        ref, depth, owner = stack.pop()
        check(ref not in visited and ref.kind == "object")
        visited.add(ref)
        node = graph.get(ref)
        children = []
        cursor = None
        while True:
            page = graph.page(ref, role="part", limit=2, cursor=cursor)
            for edge in page.edges:
                check(edge.position == len(children))
                children.append(edge.target)
            cursor = page.cursor
            if not cursor:
                break
        if node.role == "source":
            check(owner is None)
            owner = len(source_order)
            source_order.append(ref)
            check(
                node.info["index"] == owner - 1
                and node.info["label"] == ("request" if not owner else docs[owner - 1][0])
            )
            check(b"".join(graph.stream(ref)) == originals[owner])
        if node.role == "fragment":
            check(depth >= 3 and not children and owner is not None)
            leaf_order.append((owner, ref))
        else:
            check(children and node.role in ("group", "source", "collection"))
            stack.extend((x, depth + 1, owner) for x in reversed(children))
    check(source_order == sources and leaf_order == list(indices.values()))
    check(len(visited) == graph.audit()["objects"])
    return origins


def audit_amendment(q, case, initial, final, frames, original_frames, stale=None):
    graph = q.graph
    dirty = {
        "class",
        "match5",
        "match6",
        "permit5",
        "permit6",
        "option5",
        "option6",
        "where",
        "eligible",
        "@output:where",
        "@output:eligible",
    }
    accepted = {k: (v, graph.get(v).info["value"]) for k, v in final.results.items()}
    check(
        final.status == "complete"
        and final.tasks == initial.tasks
        and accepted.keys() == initial.results.keys()
    )
    check(set(final.answers) == {"@output:where", "@output:eligible"})
    verify_values(case, accepted, final)
    requests = {"match5", "match6"}
    attempts = Counter(dirty) + Counter(requests)
    if stale is not None:
        attempts["match6"] += 1
    check(Counter(f["job"]["name"] for f in frames) == attempts)
    check(Counter(initial.counts) + attempts == Counter(final.counts))
    check(final.calls == initial.calls + len(frames))
    check(
        set(initial.results) - {k for k in accepted if accepted[k][0] == initial.results[k]}
        == dirty
    )
    counted = Counter()
    done = set(accepted) - dirty
    limits = json.loads(b"".join(graph.stream(next(graph.sources()))))["limits"]
    audit_charges(graph, final, original_frames + frames, limits, {}, dirty=dirty, stale=stale)
    cost = initial.traffic + 1
    for index, f in enumerate(sorted(frames, key=lambda r: r["attempt"]), initial.calls + 1):
        name = f["job"]["name"]
        task = final.tasks[name]
        job = graph.get(task).info
        check(set(f) == {"job", "turn", "attempt", "state", "updates", "inputs", "ticket"})
        check(job["source"] is None and job["scope"] == "run")
        links(graph, task, "uses", [])
        links(graph, task, "requires", [final.tasks[k] for k in job["needs"]])
        check(same(job, f["job"]) and f["attempt"] == index)
        check(f["updates"] == ([0] if name == "class" else []))
        dispatches = graph.page(task, role="attempt").edges
        check(len(dispatches) == attempts[name])
        dispatch = dispatches[counted[name]].target
        counted[name] += 1
        check(
            f["turn"] == initial.counts[name] + counted[name] and same(graph.get(dispatch).info, f)
        )
        cost += (
            limits["reply"]
            + limits["context"]
            + len(json.dumps(f, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())
        )
        deps = list(job["needs"])
        if name in requests and name not in done and f["state"] is not None:
            check(same(f["state"], {"left": accepted[deps[0]][1], "awaited": "class"}))
            deps.append("class")
        else:
            check(f["state"] is None)
        check(set(deps) <= done)
        verify_handoffs(deps, accepted, f["inputs"])
        links(graph, dispatch, "uses", [accepted[k][0] for k in deps])
        if name == "match6" and f["turn"] == stale:
            continue
        messages = graph.page(task, role="message").edges
        check(len(messages) == 1 + int(name in requests))
        if name in requests and f["state"] is None:
            msg = graph.get(messages[0].target)
            check(
                msg.role == "ask"
                and same(
                    msg.info,
                    dict(
                        ticket=f["ticket"],
                        value="class",
                        state={"left": accepted[deps[0]][1], "awaited": "class"},
                    ),
                )
            )
            links(graph, msg.ref, "uses", [accepted[deps[0]][0]])
            links(graph, msg.ref, "requests", [final.tasks["class"]])
            continue
        check(name not in done)
        done.add(name)
        ref = accepted[name][0]
        old = initial.results[name]
        check(ref.number == old.number and ref.revision == old.revision + 1)
        info = graph.get(ref).info
        check(set(info) == {"ticket", "value", "state"})
        check(info["ticket"] == f["ticket"] and info["state"] == {"route": "proposal"})
        note = graph.get(messages[-1].target)
        check(note.role == "accept" and same(info, note.info))
        links(graph, task, "result", [ref])
        links(graph, ref, "justified", [messages[-1].target])
        links(graph, ref, "depends", [accepted[k][0] for k in deps])
    check(done == set(accepted) and cost == final.traffic)


def audit_unsolved(q, case, docs, report, frames, faults, slots, shuffled):
    inspect_frames(
        q, case, docs, report, frames, faults=faults, slots=slots, shuffled=shuffled, partial=True
    )


def scratch_history(graph, limits):
    """Closed envelope checks apply even to hidden and retired messages."""
    with graph._snapshot():
        rows = graph._db.execute("SELECT * FROM graph.entries ORDER BY seq").fetchall()
    scratch = {}
    results = {}
    attempts = {}
    retired = {}
    jobs = {}
    for r in rows:
        kind, role = r["kind"], r["role"]
        check(r["scope"] == "run")
        if kind == "object" and role == "fragment":
            continue
        check(r["raw"] == b"")
        data = json.loads(r["meta"])
        if kind in ("link", "retire"):
            check(data == {})
        if kind == "task" and role == "job":
            jobs[r["seq"]] = data
        if kind == "execution" and role == "dispatch":
            check(same(jobs[r["source"]], data["job"]))
            attempts[data["ticket"]] = r["source"]
        if kind in ("request", "note", "result"):
            check(set(data) == {"ticket", "value", "state"})
            ticket = data["ticket"]
            check(attempts[ticket] == r["source"] and not r["target"] and not r["pos"])
            body = json.dumps(
                [data["value"], data["state"]],
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            check(len(body.encode()) <= limits["context"])
            if kind == "result":
                check(role == "checked" and ticket not in results)
                check(scratch[ticket] == ("accept", r["meta"]))
                results[ticket] = r["seq"]
            else:
                check(
                    ticket not in scratch
                    and (kind, role)
                    in {("note", "accept"), ("note", "unsolved"), ("request", "ask")}
                )
                scratch[ticket] = (role, r["meta"])
        if kind == "retire":
            check(role == "obsolete" and r["source"] not in retired)
            retired[r["source"]] = r["target"]
            check(jobs[r["target"]]["name"] == "class")
    check(set(results) == {t for t, (role, _) in scratch.items() if role == "accept"})
    return scratch, retired


def amendment_history(graph, initial, dirty):
    saved = {}
    for name, task in initial.tasks.items():
        entries = []
        for role in ("attempt", "message", "result"):
            for edge in graph.page(task, role=role).edges:
                target = edge.target
                entries.append((edge, target, graph.get(target), graph.page(target).edges))
        saved[name] = tuple(entries)

    def check_history(renewed):
        expected = set()
        for name, entries in saved.items():
            task = initial.tasks[name]
            active = tuple(
                e
                for role in ("attempt", "message", "result")
                for e in graph.page(task, role=role).edges
            )
            if name in dirty:
                if not renewed:
                    check(not active)
                for edge, ref, _, _ in entries:
                    expected.add(ref.number)
                    check(edge not in active)
                    try:
                        graph.get(ref)
                    except ValueError:
                        continue
                    raise AssertionError("Obsolete support remains available")
            else:
                check(tuple(row[0] for row in entries) == active)
                for _, ref, node, edges in entries:
                    check(node == graph.get(ref) and graph.page(ref).edges == edges)
        with graph._snapshot():
            obsolete = graph._db.execute(
                "SELECT source,target FROM graph.entries WHERE kind='retire'"
            ).fetchall()
        check(len(obsolete) == len(expected))
        check(
            {tuple(row) for row in obsolete}
            == {(ref, initial.tasks["class"].number) for ref in expected}
        )

    return check_history
