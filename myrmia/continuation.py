"""Read-only limit projections and event boundaries for explicit intervention."""

from datetime import datetime
import json
import math
import time

from . import balances, results, submission
from . import store as st


def project(run, calls, seconds, now):
    """The new allowance replaces unused calls. It preserves prior reservations."""
    if calls is not None and (type(calls) is not int or calls < 1):
        raise ValueError("Enter a positive number of additional calls")
    total = None if calls is None else run["calls_reserved"] + calls
    if total is not None and total > 2**63 - 1:
        raise ValueError("Call limit too large")
    expiry = None
    if seconds is not None:
        try:
            if type(seconds) not in (int, float) or seconds <= 0 or not math.isfinite(seconds):
                raise ValueError
            expiry = now + seconds
            if expiry <= now:
                raise ValueError
            datetime.fromtimestamp(expiry).astimezone()
        except (OSError, OverflowError, ValueError):
            raise ValueError("Enter a positive, representable duration") from None
    return dict(
        max_calls=total,
        deadline=expiry,
        previous_max_calls=run["max_calls"],
        previous_deadline=run["deadline"],
        additional_calls=calls,
        seconds=seconds,
    )


def boundary(store, run, item, target):
    """Capture before revision checks. IDs from the two histories are independent."""

    def last(table, key, value):
        return store._conn.execute(
            f"SELECT COALESCE(MAX(id),0) FROM {table} WHERE {key}=?", (value,)
        ).fetchone()[0]

    return dict(
        previous_status=run["status"],
        target=target or run["root_task_id"],
        previous_run_event=last("events", "run_id", run["id"]),
        previous_submission_event=last("submission_events", "submission", item.id)
        if item
        else None,
        pending=[dict(id=q["id"], version=q["version"]) for q in item.pending()] if item else [],
    )


def local_time(when):
    if when is None:
        return None
    try:
        return datetime.fromtimestamp(when).astimezone().isoformat()
    except (OSError, OverflowError, ValueError):
        return "Outside local calendar range"


def preview(store, rid, task, calls, duration, *, controller=None):
    with results.snapshot(store):
        run = store.get_run(rid)
        if not run or run["status"] == st.RUN_ACTIVE:
            raise ValueError("Choose a stopped or completed run")
        if task and task not in {t["id"] for t in store.list_tasks(run_id=rid)}:
            raise ValueError("Choose a task in this run")
        attempts = store.list_attempts(run_id=rid)
        if any(a["status"] in (st.ATTEMPT_DISPATCHED, st.ATTEMPT_RESERVED) for a in attempts):
            raise ValueError("Wait for outstanding calls to settle before continuing.")
        if controller:
            with controller._inflight_lock:
                if any((f := controller._inflight.get(a["id"])) and not f.done() for a in attempts):
                    raise ValueError("Wait for outstanding calls to settle before continuing.")
        if (
            run["calls_made"] != run["calls_reserved"]
            or run["calls_made"] < 0
            or run["budget_reserved"] != 0
            or run["unpriced"] < 0
            or any(
                v is not None and (v < 0 or not math.isfinite(v))
                for v in (run["budget_charged"], run["cloud_budget"])
            )
        ):
            raise ValueError("Cannot project a discrepant run ledger")
        item = submission.load(store, rid)
        history = store.list_events(rid, limit=-1)
        links = [json.loads(e["detail"]).get("id") for e in history if e["type"] == "submission"]
        if links != ([item.id] if item else []):
            raise ValueError("Cannot project a discrepant submission link")
        if item and any(e["data"]["denied"] for e in item.events("response")):
            raise ValueError(
                "The requested action was denied. Submit a new request to change scope."
            )
        mark = boundary(store, run, item, task)
        if item:
            lineage, events = item.history()
            current = balances.reconcile(
                dict(
                    events=events,
                    id=item.id,
                    prior=[old.id for old in lineage[1:]],
                    run=run,
                    run_events=history,
                    transport_turns=store.transport_turns(rid),
                    attempts=attempts,
                )
            )
            current["handoff_ceiling"] = next(
                (e["data"]["calls"] for e in reversed(events) if e["kind"] == "limits"), None
            )
            if current["discrepancies"]:
                raise ValueError("Cannot project a discrepant submission ledger")
        else:
            current = balances.balance(run)
        now = time.time()
        limits = project(run, calls, duration, now)
        cap = limits["max_calls"]
        total = cap + current["planning"] if item and cap is not None else None
        if total is not None and total > 2**63 - 1:
            raise ValueError("Submission call limit too large")
        return dict(
            # Preserve exact integer ceilings through JavaScript's JSON decoder.
            call_labels={
                key: str(value) if value is not None else "unlimited"
                for key, value in dict(
                    allowance=calls,
                    previous=run["max_calls"],
                    updated=cap,
                    current=current["ceiling"],
                    new=total,
                    initial=current.get("initial_ceiling"),
                    handoff=current.get("handoff_ceiling"),
                ).items()
            },
            confirmation=dict(
                **mark,
                run=rid,
                calls=str(calls),
                seconds=duration,
                prior={k: str(v) if type(v) is int else v for k, v in current.items()},
                prior_deadline=run["deadline"],
            ),
            current=current,
            linked=bool(item),
            projected_at=now,
            **limits,
            projected_local=local_time(now),
            previous_expiry=local_time(run["deadline"]),
            estimated_expiry=local_time(limits["deadline"]),
            submission_ceiling=total,
            requires_cloud_consent=run["cloud_budget"] is None,
            requires_note=run["status"] == st.RUN_COMPLETED,
            awaits_response=bool(mark["pending"]),
            cleanup_checked=controller is not None,
            notice="Unused calls and the previous deadline are replaced on confirmation. Existing charges and spending limits remain. Scope and availability are checked again when you continue.",
        )


def segments(trace):
    """Partition sends by their original event, regardless of later settlement."""
    rows = [dict(kind="initial", event=None, calls=[])]
    for e in trace["events"]:
        if e["kind"] == "response" and e["data"].get("decision_kind") == "delivery":
            rows.append(
                dict(
                    kind="delivery",
                    event=None,
                    calls=[],
                    boundary=dict(previous_submission_event=e["id"]),
                )
            )
    for event in trace["run_events"]:
        if event["type"] in ("limits_updated", "intervention"):
            data = json.loads(event["detail"])
            rows.append(
                dict(
                    kind=data.get("kind", "extension"),
                    event=event["id"],
                    boundary=data.get("boundary"),
                    calls=[],
                )
            )
    cancelled = {
        (e["submission"], e["data"].get("call")) for e in trace["events"] if e["kind"] == "not_sent"
    }
    for e in trace["events"]:
        if e["kind"] != "send" or (e["submission"], e["data"].get("call")) in cancelled:
            continue
        # Missing boundaries in old histories cannot be inferred from timestamps.
        row = rows[0]
        for next_row in rows[1:]:
            mark = next_row["boundary"]
            if not mark:
                row = None
            elif e["id"] > mark["previous_submission_event"]:
                row = next_row
            else:
                break
        if row is None:
            if rows[0]["kind"] != "unknown":
                rows[0]["kind"] = "unknown"
            row = rows[0]
        row["calls"].append(e["data"]["call"])
    return rows
