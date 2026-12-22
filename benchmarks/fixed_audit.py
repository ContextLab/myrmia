"""Check public observations against the pinned first-stop protocol."""

from myrmia.balances import reconcile
from myrmia.usage import summarize

from . import queued_trial as trial
from .paired_recovery import rows
from .spending.paper_transport import require


def operations(data, worker, *, rejected=False):
    attempts = {a["id"]: a for a in data["attempts"]}
    tasks = {t["id"] for t in data["tasks"]}
    progress = {}
    cancelled = {row["call"] for row in rows(data, "not_sent")}
    for event in data["events"]:
        k = event["kind"]
        if k not in ("send", "not_sent", "service", "receive") and not (
            rejected and k == "malformed"
        ):
            continue
        e = event["data"]
        cid = e["call"]
        if k == "send":
            require(cid and cid not in progress, "Repeated send")
            if cid not in cancelled:
                require(event["ts"] <= data["created"] + 600, "Late dispatch")
            role = e["role"]
            name = role["kind"]
            payload = e["payload"]
            require(
                role["worker"] == worker
                and role["model"] == payload["model"] == trial.MODEL
                and e["provider"] == role["provider"] == "local"
                and not payload.get("omitted")
                and any(
                    m["role"] == "user" and m.get("content") for m in payload.get("messages", [])
                ),
                "Missing or inconsistent payload",
            )
            if name == "draft":
                require("attempt" not in role and "task" not in role, "Unexpected draft")
            else:
                require(
                    name in ("plan", "solve", "repair", "verify", "integrate"), "Unexpected role"
                )
                a = attempts[role["attempt"]]
                require(
                    a["kind"] == name
                    and a["task_id"] == role["task"] in tasks
                    and a["worker_id"] == worker
                    and a["run_id"] == data["run_id"],
                    "Attempt link",
                )
            progress[cid] = (k, role)
        else:
            previous, role = progress.get(cid, (None, None))
            # A rejected review records the error inside the try block. Its
            # service timer runs in finally, before a normal receive would run.
            closed_error = previous == "malformed" and k == "service"
            require(
                closed_error or previous == ("service" if k == "receive" else "send"), "Call order"
            )
            if k == "service":
                name = role["kind"]
                expected = "solve" if name == "integrate" else name
                require(
                    e["slots"] == 1
                    and (
                        e["operation"] == expected or (name != "draft" and e["operation"] == "read")
                    ),
                    "Unexpected operation",
                )
            else:
                require(e["role"] == role, "Role change")
            progress[cid] = ("rejected" if closed_error else k, role)
    require(
        all(state in ("receive", "not_sent", "rejected") for state, _ in progress.values()),
        "Incomplete call",
    )


def audit(data, usage, worker, goal, case):
    request = data["request"]
    options = request["options"]
    require(
        request["goal"] == goal
        and request["origin"] == "ask"
        and options
        == dict(
            worker=worker,
            sole_model=True,
            check=None,
            format="auto",
            max_calls=16,
            deadline="10m",
            allow_cloud=False,
            documents=None,
            plan=True,
            preserve_recheck=False,
            protect_tree_recheck=False,
            shared_pool=False,
            has_project=case == "figure",
            decision_version=1,
        ),
        "Request mismatch",
    )
    return audit_receipts(data, usage, worker)


def audit_receipts(data, usage, worker, *, reasoning="auto"):
    """Check first-stop local service evidence after entry-specific defaults are verified."""
    require(
        not data["prior"]
        and not rows(data, "response")
        and [s["kind"] for s in data["segments"]] == ["initial"]
        and not any(e["type"] in ("limits_updated", "intervention") for e in data["run_events"]),
        "Intervention",
    )
    require(
        rows(data, "limits") == [dict(calls=16, deadline=data["created"] + 600)]
        or not rows(data, "limits")
        and data["status"] == "stopped"
        and not data["run_id"]
        and not rows(data, "send"),
        "Limit mismatch",
    )
    rejected = rows(data, "malformed")
    require(
        not rejected
        or (
            reasoning == "medium-files"
            and all(
                r.get("review_error")
                and r.get("identity") == "match"
                and r["role"]["kind"] == "verify"
                and any(
                    send["call"] == r["call"]
                    and send["payload"].get("reasoning_effort") == "medium"
                    for send in rows(data, "send")
                )
                for r in rejected
            )
        ),
        "Unresolved service",
    )
    require(
        not any(rows(data, k) for k in ["transport_error", "omitted", "external_router"])
        and all(
            e.get("error") in ("ValueError", "OccupancyError", "TimeoutError")
            and not e.get("unknown_occupancy")
            and (not e.get("busy_observations") or e.get("idle_confirmed"))
            and e.get("reason") == "Stopped while queued for inference"
            for e in rows(data, "queue_stop")
        ),
        "Incomplete service",
    )
    for s in rows(data, "selected"):
        require(
            s["worker"] == worker
            and s["model"] == trial.MODEL
            and s["endpoint"] == trial.ENDPOINT
            and s["adapter"] == "openai"
            and not s["allow_cloud"]
            and s["reasoning"] == reasoning
            and s["sole_model"]
            and not s["provider"]
            and s["est_cost_per_call"] == 0,
            "Selection",
        )
    windows = rows(data, "window")
    require(
        (windows or not rows(data, "send"))
        and all(
            w["window"] == 262144 or w == dict(source="fallback", window=4096) for w in windows
        ),
        "Active context",
    )
    operations(data, worker, rejected=bool(rejected))
    cancelled = {e["call"] for e in rows(data, "not_sent")}
    sends = [e for e in rows(data, "send") if e["call"] not in cancelled]
    ids = [e["call"] for e in sends]
    ledger = data["balance"]
    require(
        len(ids) == len(set(ids)) == ledger["dispatched"] == ledger["recorded"] <= 16
        and not ledger["held"]
        and ledger["without_reply"] == len(rejected)
        and not ledger["discrepancies"],
        "Ledger",
    )
    require(not rows(data, "send") or rows(data, "selected"), "No worker selection")
    require(
        reconcile(data) == ledger
        and not ledger["legacy_unlinked"]
        and ledger["initial_ceiling"] == ledger["ceiling"] == (16 if rows(data, "limits") else None)
        and ledger["planning"] == sum(s["role"]["kind"] == "draft" for s in sends)
        and all(t["price"] == 0 for t in data["transport_turns"]),
        "Turn accounting",
    )
    if run := data["run"]:
        require(
            run["max_calls"] == 16 - ledger["planning"]
            and abs(run["deadline"] - data["created"] - 600) < 1
            and ledger["budget"]
            == ledger["charged"]
            == ledger["committed"]
            == ledger["unpriced_attempts"]
            == 0,
            "Run limits or cost",
        )
    else:
        require(
            not data["transport_turns"] and ledger["planning"] == len(ids), "Unexpected run work"
        )
    receipts = rows(data, "receive") + rejected
    for entries in (
        receipts,
        usage["calls"],
        [e for e in rows(data, "service") if e["call"] not in cancelled],
    ):
        require(sorted(ids) == sorted(e["call"] for e in entries), "Unmatched calls")
    for sent in sends:
        role = sent["role"]
        u = next(e for e in usage["calls"] if e["call"] == sent["call"])
        r = next(e for e in receipts if e["call"] == sent["call"])
        require(
            role == r["role"]
            and role["worker"] == worker
            and role["kind"] == u["role"]
            and role["model"] == u["model"] == sent["payload"]["model"] == trial.MODEL
            and (r in rejected or r["model"] == trial.MODEL)
            and r["identity"] == u["identity"] == "match"
            and sent["provider"] == role["provider"] == u["provider"] == "local",
            "Identity",
        )
        raw = r["usage"]
        require(
            raw["prompt_tokens"] == u["input_tokens"]
            and raw["completion_tokens"] == u["generated_tokens"]
            and raw["total_tokens"] == u["input_tokens"] + u["generated_tokens"]
            and (raw.get("prompt_tokens_details") or {}).get("cached_tokens") == u["cached_input"]
            and (raw.get("completion_tokens_details") or {}).get("reasoning_tokens")
            == u["reasoning_tokens"]
            and u["estimated_usd"] == 0,
            "Usage",
        )
    for k in ("input_tokens", "generated_tokens"):
        require(usage[k] == sum(call[k] for call in usage["calls"]), "Totals")
    require(not usage["unpriced_calls"] and not usage["estimated_usd"], "Cost")
    require(usage == summarize(data["events"]), "Usage mismatch")
    return len(ids)


def views(trace, read, files):
    """Check contemporaneous outputs separately, including an unfinished initial ledger."""
    [row] = read("submissions")
    require(row["id"] == trace["id"] and row["run_id"] == trace["run_id"], "Submission link")
    require(read("usage") == summarize(trace["events"]), "Saved usage")
    if not trace["run_id"]:
        require(not files and not trace["results"], "Unexpected output")
        return
    state = read("snapshot")
    require(not state["guidance"], "Operator guidance")
    require(
        state["run"] == trace["run"]
        and state["attempts"] == trace["attempts"]
        and state["events"] == trace["run_events"]
        and [{k: t[k] for k in trace["tasks"][0]} for t in state["tasks"]] == trace["tasks"],
        "Snapshot",
    )
    require(read("manifest") == trace["result_manifest"], "Manifest")
    require(files == read("files"), "Missing version")
    candidates = []
    publications = {}
    for record in trace["results"]:
        require(set(record["files"]) <= files.keys(), "Missing result")
        if record["event"] == "artifact_version":
            candidates.extend(record["files"])
        if record["event"] == "artifact_published":
            publications[record["task"]] = record["files"]
    require(read("candidates") == candidates, "Candidates")
    current = {
        t["id"]: publications.get(t["id"], []) if t["status"] == "done" else []
        for t in trace["tasks"]
    }
    require(
        read("publications") == current
        and read("current") == current[state["run"]["root_task_id"]],
        "Publications",
    )
