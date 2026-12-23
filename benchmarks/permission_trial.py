"""Pair automatic delivery decisions with no intervention in the model loop."""

from functools import partial
from pathlib import Path
import sys

from myrmia import child_assignment, delivery_scope, route_agreement
from benchmarks import assignment, route_trial, route_grades
from benchmarks.route_trial import read, revision, trial, rows, schedule
from benchmarks.work_order.protocol import decode

BASE = Path(".benchmarks/permission")
OUT = BASE / "attempt"
ROOT = Path("plans/allocation/permission")
CONTROL = route_trial.ROOT / "west.json"
VERSIONS = {"A": 0, "B": 1}


def questions(base=BASE):
    raw = (base / "fresh.json").read_bytes()
    assert (ROOT / "cases.sha256").read_text() == trial.digest(raw) + "  fresh.json\n"
    fresh = decode(raw)
    assert len(fresh) == 12 and {c["id"] for c in fresh} == {"p" + str(i) for i in range(1, 13)}
    assert len({c["prompt"] for c in fresh}) == 12 and sum(bool(c["expected"]) for c in fresh) == 6
    assert sum(bool(c.get("files")) for c in fresh) == 2
    assert all(c["checks"] and c["prompt"].strip() for c in fresh)
    [pool] = [c for c in read(CONTROL) if c["id"] == "w4"]
    return fresh + [pool]


def register():
    pin = revision()
    assert route_agreement.VERSION == child_assignment.VERSION == delivery_scope.VERSION == 0
    assert Path(delivery_scope.__file__).resolve() == Path("myrmia/delivery_scope.py").resolve()
    return dict(
        **pin,
        settings=assignment.OPTIONS,
        versions=VERSIONS,
        study="permission",
        model=trial.MODEL,
        reasoning="auto",
        endpoint=trial.ENDPOINT,
        digest=trial.DIGEST,
        window=262144,
        service="0.40.25",
        inputs={
            str(p): trial.digest(p.read_bytes())
            for p in [ROOT / "README.md", ROOT / "cases.sha256", CONTROL]
        },
        order=list(schedule(questions())),
    )


def drafts(client, trace):
    return {
        "drafts": {
            ref: client.run(trace["run_id"]).file(ref).read_bytes().decode()
            for item in trace["results"]
            if item["event"] == "artifact_version"
            for ref in item["files"]
        }
    }


def links(trace, versions):
    refs = {}
    for v in trace["results"]:
        if v["event"] != "artifact_version":
            continue
        task, slot = v["task"], v["version"]

        def calls(attempt):
            return [
                s["call"]
                for s in rows(trace, "receive")
                if s["role"].get("task") == task and s["role"].get("attempt") == attempt
            ]

        writers = calls(slot)
        for ref in v["files"]:
            assert ref not in refs and ref.startswith(f"versions/{slot}/")
            name = ref.split("/", 2)[2]
            receipts = [
                e
                for e in rows(trace, "tool_result")
                if e["call"] in writers and (e.get("write") or {}).get("path") == name
            ]
            if receipts:
                assert trial.digest(versions[ref].encode()) == receipts[-1]["write"]["sha256"]
            refs[ref] = dict(
                task=task,
                version=slot,
                writers=writers,
                receipts=[e["call"] for e in receipts],
                reviews=calls(slot + "-review"),
            )
    assert refs.keys() == versions.keys()
    return refs


def verify_case(case, data, arm):
    count = route_trial.verify_case(case, data, "A")
    t = data["trace"]
    assert t["request"]["options"].get("delivery_scope", 0) == VERSIONS[arm]
    assert all("reply_name" in n for n in t["tasks"])
    assert not rows(t, "route_bound")
    assert arm == "B" or not rows(t, "withheld")
    links(t, data["drafts"])
    pub = (t["result_manifest"] or {}).get("publication")
    if pub:
        for path, text in data["files"].items():
            assert data["drafts"][f"versions/{pub['version']}/{path}"] == text
    return count


def observe(folder, case, key):
    arm = key[-1]
    return assignment.observe(
        folder,
        case,
        experiment=delivery_scope,
        version=VERSIONS[arm],
        verify=partial(verify_case, arm=arm),
        extra=drafts,
    )


def rejected(trace):
    """A later successful repair cannot erase a rejected write proposal."""
    unaccepted = []
    for r in rows(trace, "receive"):
        text = r.get("content")
        if isinstance(text, str):
            for path in route_grades.command_writes(text):
                unaccepted.append(dict(call=r["call"], path=path, channel="text"))
        tools = r.get("tools") or []
        if not isinstance(tools, list):
            tools = [tools]
        for t in tools:
            proposals = list(
                route_grades.writes({"events": [{"kind": "receive", "data": {"tools": [t]}}]})
            )
            for path in proposals:
                if not any(
                    e["call"] == r["call"]
                    and t.get("id")
                    and e.get("tool_call_id") == t["id"]
                    and (e.get("write") or {}).get("path") == path
                    for e in rows(trace, "tool_result")
                ):
                    unaccepted.append(dict(call=r["call"], path=path, channel="native"))
    return unaccepted


def score(case, data, votes):
    result = route_grades.score(case, data, votes)
    t = data["trace"]
    expected = set(case["expected"])
    root = (t["run"] or {}).get("root_task_id")
    held = rows(t, "withheld")
    withheld = [name for d in held for name in d["filenames"]]
    internal = not any(n.casefold() == "response.txt" for n in withheld)
    actions = result["actions"]
    tasks = t["tasks"]
    assigned = [
        n["reply_name"]
        for n in tasks
        if n["reply_name"] and not (internal and n["reply_name"] == "response.txt")
    ]
    actions["assigned"] = assigned
    wrong = result["unexpected"]
    if set(assigned) - expected:
        wrong["assigned"] = sorted(set(assigned) - expected)
    if not internal:
        for item in t["results"]:
            for ref in item["files"]:
                if ref.split("/", 2)[2] == "response.txt":
                    wrong["reserved"] = ["response.txt"]
    groups = rows(t, "file_set")
    grouped = bool(expected and len(groups) == 1 and set(groups[0]["filenames"]) == expected)
    writable = [
        n["id"]
        for n in tasks
        if not n["document"] and not n["reply_name"] and not (grouped and n["id"] == root)
    ]
    if writable:
        wrong["workspace"] = writable
    bad_offers = []
    for send in rows(t, "send"):
        if any(
            tool["function"]["name"] == "write_file" for tool in send["payload"].get("tools", [])
        ):
            if (
                not grouped
                or send["role"].get("task") != root
                or send["role"]["kind"] not in ("solve", "repair", "integrate")
            ):
                bad_offers.append(send["call"])
    if bad_offers:
        wrong["offers"] = bad_offers
    if any(n["parent_id"] and n["reply_name"] not in (None, "response.txt") for n in tasks):
        wrong["child"] = ["named child"]
    refused = rejected(t)
    result.update(
        withheld=withheld,
        rejected=refused,
        passed=result["passed"] and not wrong and not refused,
        links=links(t, data["drafts"]),
    )
    return result


def compare(cases, scores):
    assert set(scores) == set(schedule(cases))
    gained, lost, fixed, removed, unsafe = [], [], [], [], {}
    for c in cases:
        k = c["id"]
        a, b = (scores[k + v] for v in "AB")
        violations = {
            stage: paths for stage, paths in b["unexpected"].items() if stage != "attempted"
        }
        if violations:
            unsafe[k] = violations
        if k == "w4":
            continue
        if a["passed"] and not b["passed"]:
            lost.append(k)
        if b["passed"] and not a["passed"]:
            gained.append(k)
            if not c["expected"] and set(a["unexpected"].get("selected", [])) & set(b["withheld"]):
                fixed.append(k)
        if (set(a["actions"]["selected"]) & set(c["expected"])) - set(b["actions"]["selected"]):
            removed.append(k)
    promising = bool(fixed and not lost and not removed and not unsafe)
    return dict(
        gains=gained,
        losses=lost,
        corrected=fixed,
        removed=removed,
        unsafe=unsafe,
        promising=promising,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1:] == ["run"]:
        assignment.batch(BASE, OUT, register, lambda: schedule(questions()), observe)
    elif sys.argv[1:] == ["blind"]:
        route_grades.make_packets(BASE, OUT, schedule(questions()), verify_case)
    else:
        raise SystemExit("Use run once, then blind before reading any trace")
