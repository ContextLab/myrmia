"""Audit frozen submissions offline, without inferring a server reply from an intent."""

from pathlib import Path
import hashlib
import json
import random

from myrmia.balances import reconcile
from myrmia import resources


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify(path, case):
    stage = path.parent.name
    num, limit, arm = path.name.split("-")
    limit = int(limit)
    first = read(path / "first.json")
    setup = read(path / "setup.json")
    s = read(path / "trace.json")
    ask = read(path / "ask.json")
    usage = read(path / "usage.json")
    assert ask["prompt"] == s["request"]["goal"] == case["prompt"]
    assert case["files"] == ask.get("files", {})
    assert (
        ask["sole_model"]
        and ask.get("max_calls", 16) == limit
        and ask.get("preserve_recheck", False) == (arm == "B")
    )
    assert setup["models"][0]["meta"]["n_ctx"] == 32768
    events = s["events"]
    balance = reconcile(s)
    assert not balance["discrepancies"], (path, balance)
    assert balance["ceiling"] == limit
    if stage == "paired":
        assert balance == s["balance"]
    events_by_kind = {}
    for e in events:
        events_by_kind.setdefault(e["kind"], []).append(e["data"])
    sends = events_by_kind.get("send", [])
    cancelled = {r["call"] for r in events_by_kind.get("not_sent", [])}
    calls = [r for r in sends if r["call"] not in cancelled]
    assert [r["call"] for r in calls] == [r["call"] for r in usage["calls"]]
    assert len(calls) <= limit
    assert all(r.get("identity") == "match" for r in events_by_kind.get("receive", []))
    assert all(r["payload"]["model"] == setup["models"][0]["id"] for r in calls)
    roles = [r["role"]["kind"] for r in calls]
    choice = events_by_kind.get("draft_choice", [None])[0]
    if choice and choice["skip"]:
        assert choice["eligible"] and arm == "B" and limit == 4 and "draft" not in roles
    if stage == "paired":
        for r in calls:
            b = r["balance"]
            assert b["dispatched"] + b.get("held", 0) + b["uncommitted"] == b["ceiling"]
            assert not b["shortfall"], (path, r["role"], b)
    saved = [p for p in path.glob("opened-*")]
    if first["status"] == "returned":
        assert any(f.read_bytes() == first["text"].encode() for f in saved)
    stamp = read(path / "start.json")
    assert stamp["freeze"] == digest(path.parents[1] / "freeze.json")
    return dict(
        name=path.name,
        case=int(num),
        budget=limit,
        arm=arm,
        load=setup["load"],
        elapsed=first["seconds"],
        status=first["status"],
        roles=roles,
        children=sum(bool(t["parent_id"]) for t in s["tasks"]),
        checks=[
            json.loads(e["detail"])["verdict"] for e in s["run_events"] if e["type"] == "check"
        ],
        decision=choice,
        balance=balance,
        tokens=[usage["input_tokens"], usage["generated_tokens"]],
        hash=digest(path / "trace.json"),
        first_hash=digest(path / "first.json"),
        peak=read(path / "end.json")["child_peak"],
    )


def assignments(root):
    """Keep the complete denominator, even when setup fails before the Client."""
    frozen = read(root / "freeze.json")
    ordered = [(i, 16, "base") for i in range(1, 13)] + frozen["order"]
    for i, cap, arm in ordered:
        name = f"{i:02}-{cap}-{arm}"
        p = root / ("baseline" if arm == "base" else "paired") / name
        status = "unstarted"
        error = None
        if (p / "start.json").exists():
            assert read(p / "start.json")["freeze"] == digest(root / "freeze.json")
        if (p / "blocked.json").exists():
            status = "launch failed"
            if (p / "setup.json").exists() or (
                (p / "server.log").exists() and (p / "server.log").stat().st_size
            ):
                status = "setup failed"
            if (p / "ask.json").exists():
                status = "incomplete after intake"
            error = read(p / "blocked.json")
        elif p.exists():
            required = ("start", "end", "setup", "ask", "first", "trace", "usage", "submissions")
            status = (
                "observed"
                if all((p / (key + ".json")).is_file() for key in required)
                else "incomplete"
            )
        if status != "observed" and (p / "first.json").exists():
            yield dict(
                name=name,
                status="incomplete capture",
                error=error,
                first_hash=digest(p / "first.json"),
            )
            continue
        yield dict(name=name, status=status, error=error)


def audit(root):
    freeze = read(root / "freeze.json")
    for file, key in freeze["hashes"].items():
        assert digest(root / file) == key
    cases = read(root / "text.json") + read(root / "project.json")
    rows = []
    slots = {r["name"]: r for r in assignments(root)}
    for workspace in ["baseline", "paired"]:
        for path in sorted((root / workspace).glob("??-*")):
            if slots[path.name]["status"] != "observed":
                continue
            rows.append(verify(path, cases[int(path.name[:2]) - 1]))
    return rows


def blind(root, rows, output):
    """Keep keys, condition, elapsed time, ordering and paths away from the graders."""
    cases = read(root / "text.json") + read(root / "project.json")
    shuffled = rows[:]
    random.SystemRandom().shuffle(shuffled)
    mapping = {}
    output.mkdir()
    for i, row in enumerate(shuffled):
        name = f"sample-{i + 1:03}"
        mapping[name] = row["name"]
        p = root / ("baseline" if row["arm"] == "base" else "paired") / row["name"]
        first = read(p / "first.json")
        submission = {k: v for k, v in first.items() if k != "seconds"}
        record = dict(**cases[row["case"] - 1], result=submission)
        (output / (name + ".json")).write_text(json.dumps(record, ensure_ascii=False, indent=2))
    (root / (output.name + "-key.json")).write_text(json.dumps(mapping, indent=2))


def graph(tasks):
    """Initial ordinary text graph at assignment, excluding all later status/timing."""
    children = {t["id"]: [] for t in tasks}
    for task in tasks:
        if task["parent_id"]:
            # Document nodes have one send. A reasoning child includes a check.
            done = task["id"] if task["document"] else task["id"] + "/verify"
            children[task["parent_id"]].append(done)
    steps = []
    for task in tasks:
        name = task["id"]
        steps.append(resources.Step(name, 1, tuple(children[name])))
        if not task["document"]:
            steps.append(resources.Step(name + "/verify", 1, (name,), continuation=True))
        if task["parent_id"] is None:
            steps.append(resources.Step("save", 1, (name + "/verify",)))
    return steps


def price(steps, event, phase):
    n = len(steps) - 1
    for slots in (1, 2):
        estimate = resources.schedule(steps, slots).finish
        for seconds in (estimate - 1, estimate + 1):
            sim = resources.schedule(steps, slots, seconds)
            yield dict(
                event=event,
                phase=phase,
                minimum=n,
                slots=slots,
                deadline_units=seconds,
                finish=sim.finish,
                status=sim.status,
                affordable={str(b): b >= n for b in (n - 1, n, n + 1)},
            )


def replay(trace):
    """Use only what was known at each allocation. Never borrow actual future timings."""
    rows = []
    for e in trace["events"]:
        if e["kind"] == "allowance" and e["data"]["role"]["kind"] == "draft":
            n = e["data"]["mandatory"]
            steps = resources.workload(
                readers=n - 2, profile=dict(solve=1, verify=1, read=1, save=1)
            )
            rows.extend(price(steps, e["id"], "before plan, including draft"))
        if e["kind"] != "allocation":
            continue
        for opt in e["data"]["options"]:
            parts = opt["parts"]
            readers = opt["minimum"] - resources.minimum(parts=parts)
            if readers < 0:
                continue
            steps = resources.workload(
                parts=parts, readers=readers, profile=dict(solve=1, verify=1, read=1, save=1)
            )
            rows.extend(price(steps, e["id"], "proposed route, serial reader bound"))
    if trace["tasks"] and not any(t["id"].endswith("-repair") for t in trace["tasks"]):
        rows.extend(price(graph(trace["tasks"]), None, "assigned text tree"))
    return rows


if __name__ == "__main__":
    for row in audit(Path.cwd()):
        print(row["name"], row["status"], len(row["roles"]), row["checks"])
