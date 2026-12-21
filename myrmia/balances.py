"""Read-only submission reconciliation. Run.calls_reserved includes dispatched turns."""

from decimal import Decimal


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
        elif kind == "receive":
            replies.add(key)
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
    if current["dispatched"] != len(active):
        problems.append("dispatch count differs from transport record")
    if any(
        current.get(k) is not None and current[k] < 0 for k in ("held", "uncommitted", "remaining")
    ):
        problems.append("negative balance")
    if (
        run
        and limits
        and limits[-1] != current["ceiling"]
        and not any(e["type"] == "limits_updated" for e in trace["run_events"])
    ):
        problems.append("run and submission ceilings differ")
    return dict(
        **current,
        planning=planning,
        initial_ceiling=limits[0] if limits else None,
        recorded=len(active),
        without_reply=len(active - replies),
        cancelled=len(cancelled),
        discrepancies=problems,
    )
