"""External observer of the one-leaf worker experiments. No production planner imports."""

from dataclasses import asdict
from hashlib import sha256
import json


def check(ok):
    if not ok:
        raise ValueError("Missing, changed or premature inference")


def packed(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def key(x):
    return sha256(packed(x).encode()).hexdigest()


def snapshot(g):
    with g._snapshot():
        return [dict(r) for r in g._db.execute("SELECT * FROM graph.entries ORDER BY seq")]


def audit(
    rows,
    version,
    profile,
    text,
    labels,
    observed,
    *,
    complete,
    checker=False,
    report=None,
    run,
    parent=None,
    intent,
    alternatives,
    answer,
    mode="correct",
    price=lambda s: len(s.encode()) + 24,
    evidence=0,
    schedule="ordinary",
    size=lambda s: len(s.encode()),
):
    """Fixed single-slot protocol. Compare against the script, not its derived grades."""
    expected = {
        "root": ("decide", ["root:route"]),
        "root?0": ("probe", []),
        "root?1": ("probe", []),
        "root?2": ("probe", []),
        "root:assess": ("assess", ["root?0", "root?1", "root?2"]),
        "root:route": ("route", ["root:assess"]),
        "root:target": ("target", ["root:route"]),
    }
    sequence = ["root?0", "root?1", "root?2", "root:assess", "root:route", "root"]
    if mode in ("lucky", "correct"):
        sequence += ["root:target", "root"]

    def predicted(prompt, gold):
        if mode in ("error", "overconfident"):
            return dict(status="error" if mode == "error" else "malformed", text=None, tokens=None)
        label = {
            "wrong": "wrong",
            "echo": prompt,
            "abstain": "ABSTAIN",
            "lucky": "wrong" if prompt == text[0] else gold,
            "correct": gold,
        }[mode]
        return dict(status="prediction", text=label, tokens=size(label))

    target, *probes = text
    # Whole expected chain, including every private link and handoff.
    digest = key(["myrmia.graph.1", "test", run])
    n = 0

    def expect(kind, role, data=None, src=0, dst=0, pos=0, raw=b""):
        nonlocal n, digest
        check(n < len(rows))
        row = rows[n]
        n += 1
        fields = dict(
            seq=n,
            kind=kind,
            number=n,
            revision=1,
            scope="run",
            role=role,
            source=src,
            target=dst,
            pos=pos,
            meta=packed({} if data is None else data),
        )
        digest = sha256(
            bytes.fromhex(digest) + packed(list(fields.values())).encode() + bytes(1) + raw
        ).hexdigest()
        check(row == dict(**fields, raw=raw, digest=digest))
        return n

    def link(role, a, b, offset=0):
        expect("link", role, None, a, b, offset)

    check((version == 1) == (parent is None))
    limits = dict(calls=1024, context=16384, reply=1024, retries=1, slots=1, traffic=8 << 20)
    policy = dict(
        adapter="synthetic-sums.1" if evidence else "fixed-test-operator.1",
        adaptive="myrmia.dispatch.1",
        limits=limits,
        max_nodes=4096,
        parent=parent,
        records=[],
        schedule=schedule,
        version=version,
    )
    expect(
        "task",
        "request",
        dict(format=1, partition=dict(document=4096, fanout=32, request=4096), policy=policy),
    )
    root = digest
    expect("object", "collection")
    link("input", 1, 2)
    originals = (
        [(str(version - 1), "request"), ("10 20", "r")]
        if evidence
        else [(intent, "request"), (target, "table")]
    )
    hashes = []
    for i, (s, label) in enumerate(originals, -1):
        raw = s.encode()
        part = expect("object", "fragment", dict(index=i, start=0, end=len(raw)), raw=raw)
        src = expect(
            "object",
            "source",
            dict(index=i, label=label, size=len(raw), sha256=sha256(raw).hexdigest()),
        )
        hashes.append(digest)
        link("part", src, part)
    link("part", 2, 5)
    link("part", 2, 8, 1)
    expect("proof", "originals")
    source = key(hashes)
    card = dict(
        profile=asdict(profile),
        specification=intent,
        alternatives=alternatives,
        prompt=target,
        probes=list(zip(probes, labels, strict=True)),
        difficulty=1,
        covered=True,
        evidence=evidence,
    )
    costs = list(map(price, probes))
    identity = key([root, source, "root", card, price(target), costs])
    declaration = dict(
        version=version,
        target_hash=key(target),
        controls=list(map(key, probes)),
        demand=dict(
            target=identity,
            difficulty=1,
            prompt=price(target),
            profile=key(["profile-1", asdict(profile)]),
        ),
        specification=intent,
        alternatives=alternatives,
        axes=[],
        control_tokens=costs,
        operator=profile.operator,
        evidence=evidence,
        reserve=profile.reserve,
        context=profile.context,
    )
    jobs = {}
    for name, (op, needs) in expected.items():
        args = declaration if name == "root" else int(name[-1]) if op == "probe" else None
        jobs[name] = dict(
            name=name,
            op=op,
            needs=needs,
            args=args,
            scope="run",
            parent=None if name == "root" else "root",
            source=None,
        )
    expect(
        "execution",
        "program",
        dict(
            format=1,
            jobs=list(jobs.values()),
            limits=limits,
            judge="adaptive.1." + key([root, policy]),
            roots=["root"],
        ),
        1,
    )
    ids = {}
    for name, job in jobs.items():
        ids[name] = expect("task", "job", job)
        link("subtask", ids.get(job["parent"], 1), ids[name])
    for name, job in jobs.items():
        for index, dep in enumerate(job["needs"]):
            link("requires", ids[name], ids[dep], index)

    calls = []
    values = {}
    raw = []
    routed = mode in ("correct", "lucky")
    assessment = dict(passed=routed, revoked=False, upper=None, receipt=None, probes=raw)
    traffic = 0
    for step, name in enumerate(sequence):
        job = jobs[name]
        op = job["op"]
        owner = ids[name]
        resumed = name == "root" and routed and step == 7
        needs = job["needs"] + (["root:target"] if resumed else [])
        inputs = [values[d] for d in needs]
        frame = dict(
            job=job,
            turn=2 if resumed else 1,
            attempt=step + 1,
            updates=[],
            state=dict(target=identity) if resumed else None,
            inputs=inputs,
        )
        ticket = key([run, 2 * step, frame])
        expect("execution", "reserve", None, 1)
        traffic += (
            len(packed(dict(**frame, ticket=ticket)).encode()) + limits["reply"] + limits["context"]
        )
        dispatch = expect("execution", "dispatch", dict(**frame, ticket=ticket), owner)
        link("attempt", owner, dispatch)
        for index, item in enumerate(inputs):
            link("uses", dispatch, item["number"], index)
        if checker and step == len(sequence) - 1:
            check(not complete and calls == observed and n == len(rows))
            return
        reply = state = None
        if op in ("probe", "target"):
            prompt, gold = (
                (probes[job["args"]], labels[job["args"]]) if op == "probe" else (target, answer)
            )
            calls.append(prompt)
            if not complete and not checker and n == len(rows):
                check(calls == observed)
                return
            reply = predicted(prompt, gold)
            state = dict(status=reply["status"], tokens=reply["tokens"])
            if op == "probe":
                value = reply["text"]
                raw.append(value)
            else:
                value = [reply["text"]]
        elif op == "assess":
            check((raw == list(labels)) == routed)
            value = assessment
        elif op == "route":
            value = dict(route="worker" if routed else "tool", assessment=assessment)
        elif routed and not resumed:
            value = "root:target"
            state = dict(target=identity)
        else:
            first = values["root:target"]["value"] if routed else []
            value = dict(
                value=answer,
                upper=None,
                raw=first,
                origin="checked-worker" if mode == "correct" else "tool",
            )
        expect("execution", "finish", dict(replies=[dict(ticket=ticket, value=reply)]), 1)
        note = dict(ticket=ticket, value=value, state=state)
        if name == "root" and routed and not resumed:
            ask = expect("request", "ask", note, owner)
            link("message", owner, ask)
            link("requests", ask, ids["root:target"])
            link("uses", ask, inputs[0]["number"])
            continue
        accepted = expect("note", "accept", note, owner)
        link("message", owner, accepted)
        result = expect("result", "checked", note, owner)
        values[name] = dict(
            name=name, scope="run", number=result, revision=1, digest=digest, value=value
        )
        link("result", owner, result)
        link("justified", result, accepted)
        for index, item in enumerate(inputs):
            link("depends", result, item["number"], index)
    check(complete and n == len(rows) and calls == observed)

    if report is not None:

        def ref(index):
            row = rows[index - 1]
            return dict(
                project="test",
                run=run,
                kind=row["kind"],
                number=index,
                revision=1,
                scope="run",
                digest=row["digest"],
            )

        expected_report = dict(
            status="complete",
            answers=dict(root=values["root"]["value"]),
            gaps={},
            calls=len(sequence),
            traffic=traffic,
            counts={k: sequence.count(k) for k in sequence},
            reserved=0,
            abandoned=0,
            events=2 * len(sequence),
            tasks={k: ref(v) for k, v in ids.items()},
            results={k: ref(v["number"]) for k, v in values.items()},
        )
        check(packed(asdict(report)) == packed(expected_report))
