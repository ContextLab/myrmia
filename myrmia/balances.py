"""Read-only submission reconciliation. Run.calls_reserved includes dispatched turns."""

import json
from decimal import Decimal

# Even suppressed or unusable responses prove the attempt reached transport.
TERMINAL = ("receive", "transport_error", "malformed", "omitted")


def balance(run):
    """Never subtract calls_made twice. Cost holds persist through outstanding sends."""
    reserved = run["calls_reserved"]
    made = run["calls_made"]
    cap = run["max_calls"]
    budget = run["cloud_budget"]
    return dict(
        ceiling=cap,
        dispatched=made,
        held=reserved - made,
        uncommitted=cap - reserved if cap is not None else None,
        budget=budget,
        unpriced_attempts=run.get("unpriced"),
        charged=None if run.get("unpriced") else run["budget_charged"],
        committed=None if run.get("unpriced") else run["budget_reserved"],
        remaining=None
        if budget is None
        else float(
            Decimal(str(budget))
            - Decimal(str(run["budget_reserved"]))
            - Decimal(str(run["budget_charged"]))
        ),
    )


def _links(trace, sends, cancelled, replies, problems):
    """Compare the observer, durable transport rows and the attempt ledger."""
    attempts = {a["id"]: a for a in trace["attempts"]}
    rows = trace["transport_turns"]
    durable = {row["call"]: row for row in rows}
    if len(durable) != len(rows):
        problems.append("duplicate transport row")
    charges = {}
    for event in trace["run_events"]:
        if event["type"] == "charge":
            info = json.loads(event["detail"])
            charges.setdefault(info["attempt"], []).append(info["actual_cost"])
    linked = set()
    legacy = 0
    seen = set()
    for key, send in sends.items():
        aid = send.get("role", {}).get("attempt")
        if not aid and "turn" not in send:
            continue
        if "turn" not in send:
            legacy += 1
            continue
        turn = durable.get(key[1])
        attempt = attempts.get(aid)
        if not turn or not attempt or turn["attempt"] != aid or turn["ordinal"] != send["turn"]:
            problems.append("invalid transport link")
            continue
        linked.add(key[1])
        if (turn["state"] == "cancelled") != (key in cancelled) or (
            key in replies and turn["state"] != "spent"
        ):
            problems.append("inconsistent transport state")
        if (
            aid not in seen
            and attempt["actual_cost"] is not None
            and charges.get(aid) != [attempt["actual_cost"]]
        ):
            problems.append("missing or inconsistent settlement")
        seen.add(aid)
    if linked != durable.keys():
        problems.append("unmatched durable turn")
    return dict(linked_turns=len(linked), legacy_unlinked=legacy)


def reconcile(trace):
    """Join captured calls to the entire drafting lineage and the final run.

    Admission consumes a call. A missing receipt never establishes that it was
    unsent. Report discrepancies, including pre-transport and legacy gaps.
    """
    events = trace["events"]
    run = trace["run"]
    planning = 0
    limits = []
    sends = {}
    cancelled = set()
    replies = set()
    terminal = set()
    problems = []
    prices = {}
    for event in events:
        data = event["data"]
        kind = event["kind"]
        key = (event["submission"], data.get("call"))
        if kind == "selected":
            prices[event["submission"]] = data.get("est_cost_per_call")
        elif kind == "limits":
            limits.append(data["calls"])
        elif kind == "planning_call":
            planning += 1
        elif kind == "send":
            if key in sends:
                problems.append("duplicate send ID")
            sends[key] = data
        elif kind == "not_sent":
            if key not in cancelled and data.get("planning"):
                planning -= 1
            cancelled.add(key)
        elif kind in TERMINAL and (kind == "receive" or key in sends):
            if key in terminal:
                problems.append("duplicate receipt")
            terminal.add(key)
            if kind == "receive":
                replies.add(key)
            if kind in {"receive", "omitted", "malformed"} and key in cancelled:
                problems.append("cancelled dispatch received a response")
    if cancelled - sends.keys() or replies - sends.keys() or cancelled & replies:
        problems.append("unmatched or conflicting transport events")
    active = sends.keys() - cancelled
    if run:
        current = balance(run)
        if current["ceiling"] is not None:
            current["ceiling"] += planning
        current["dispatched"] += planning
    else:
        cap = limits[-1] if limits else None
        current = dict(
            ceiling=cap,
            dispatched=planning,
            held=0,
            uncommitted=cap - planning if cap is not None else None,
        )
    if any(
        not sends[key].get("role", {}).get("attempt") and prices.get(key[0]) is None
        for key in active
    ):
        current.update(charged=None, committed=None, planning_price_unknown=True)
    if any(prices.get(key[0]) is None for key in active):
        # Old runs sometimes stored zero for an unpriced execution. The
        # original selection is the evidence available across upgrades.
        current.update(charged=None, committed=None, remaining=None, price_unknown=True)
    if "transport_turns" in trace:
        current.update(_links(trace, sends, cancelled, terminal - cancelled, problems))
    if current["dispatched"] != len(active):
        problems.append("dispatch count differs from transport record")
    if any(
        current.get(k) is not None and current[k] < 0 for k in ("held", "uncommitted", "remaining")
    ):
        problems.append("negative balance")
    expected = {*trace.get("prior", [])}
    if trace.get("id"):
        expected.add(trace["id"])
    observed = {e["submission"] for e in events if e["kind"] == "limits"}
    if run and (not limits or not expected.issubset(observed)):
        problems.append("missing submission limits")
    elif run:
        _check_renewals(trace, limits[-1], planning, problems)
    return dict(
        **current,
        planning=planning,
        initial_ceiling=limits[0] if limits else None,
        recorded=len(active),
        without_reply=len(active - replies),
        cancelled=len(cancelled),
        discrepancies=problems,
    )


def _check_renewals(trace, initial, planning, problems):
    """A reduction at draft acceptance precedes the run and its later extensions."""
    cap = None if initial is None else initial - planning
    previous = None
    for event in trace["run_events"]:
        if event["type"] == "run_created":
            if json.loads(event["detail"]).get("max_calls") != cap:
                problems.append("initial run and submission ceilings differ")
        if event["type"] != "limits_updated":
            continue
        change = json.loads(event["detail"])
        if change.get("previous_max_calls") != cap or (
            previous and change.get("previous_deadline") != previous.get("deadline")
        ):
            problems.append("renewal does not follow previous limits")
        cap = change.get("max_calls")
        if observed := change.get("balance"):
            requested = change["additional_calls"]
            if (
                cap != observed["ceiling"]
                or (
                    requested is not None
                    and cap != observed["dispatched"] + observed["held"] + requested
                )
                or (requested is None and cap is not None)
            ):
                problems.append("renewal differs from recorded allowance")
        previous = change
    run = trace["run"]
    if cap != run["max_calls"]:
        problems.append("run and submission ceilings differ")
    if previous and run["deadline"] != previous["deadline"]:
        problems.append("run and renewed deadline differ")
