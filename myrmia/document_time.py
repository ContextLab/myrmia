"""Document dependencies and service forecasts. No source text is retained here."""

from collections import Counter

from . import resources


def dependencies(nodes):
    """Builders emit children before parents, including the digest used by revisits."""
    positions = {}
    required = []
    consumed = set()
    for node in nodes:
        if not node.get("document"):
            continue
        key = node.get("id")
        if not key or key in positions:
            return None
        children = list(node.get("children", node["document"].get("children", ())))
        if node.get("digest"):
            children.append(node["digest"])
        if any(child not in positions for child in children):
            return None
        required.append(tuple(positions[child] for child in children))
        consumed.update(children)
        positions[key] = len(positions)
    # A single final digest must account for every earlier node.
    return tuple(required) if len(consumed) + 1 == len(required) else None


def tree(session, readers):
    deps = session.document_dependencies
    return deps if deps and len(deps) == readers else None


def pace(roles, history, bounds, seconds, delay):
    """Serial break-even pace, not a forecast of unmeasured service."""
    counts = Counter(roles)
    missing = counts.keys() - history.keys()
    unknown = sum(counts[k] for k in missing)
    floors = sum(counts[k] * history[k]["conservative"] for k in counts if k in history)
    reserves = {k: bounds[k] for k in sorted(missing) if k in bounds}
    reserved = sum(counts[k] * v for k, v in reserves.items())
    save = resources.save_allowance(seconds)
    available = None if seconds is None else seconds - delay - save
    spare = None if available is None else available - floors - reserved
    return dict(
        calls=dict(counts),
        unknown_calls=unknown,
        unknown_roles=sorted(missing),
        measured_serial_s=floors,
        timeout_per_call_s=reserves,
        timeout_reserve_s=reserved,
        first_free_s=delay,
        save_s=save,
        available_s=available,
        extra_per_unknown_serial_s=spare / unknown if unknown and spare is not None else None,
    )


def over_limit(roles, history, write, limit):
    """A mandatory output write and its acknowledgement share one adapter clock."""
    durations = {k: history[k]["conservative"] for k in roles if k in history}
    if write:
        durations["write+ack"] = durations.pop("write", 0) + durations.pop("ack", 0)
    return {k: v for k, v in durations.items() if v >= limit}


def request_cost(graph, attempt, history):
    """Only continuations on this request share its clock. Review starts another."""
    due = [graph[attempt][0]]
    while True:
        following = next(
            (
                key
                for key, (_, deps) in graph.items()
                if deps == (attempt,) and key.endswith(("/discovery", "/write"))
            ),
            None,
        )
        if not following:
            break
        due.append(graph[following][0])
        attempt = following
    return sum(history[op]["conservative"] for op in due if op in history)


def recovery_window(seconds, save, floors, lower, previous):
    """Queue a recovery separately from service. Preserve every measured reserve."""
    count = len(floors)
    reserved = sum(floors) + sum(lower)
    spare = max(0, seconds - save - reserved)
    share = spare / (count + 1)
    # Leave at least one share for unmeasured work, then reprice the
    # entire remaining graph on acquisition, even after a quick release.
    if previous is None:
        wait = 0
    else:
        wait = min(spare, previous) if all(floors) else min(spare - share, max(previous, share))
    return dict(
        previous_s=previous,
        recovery_s=wait,
        mandatory=count,
        save_s=save,
        reserved_s=reserved,
        spare_s=spare,
        current_s=floors[0] + lower[0],
    )
