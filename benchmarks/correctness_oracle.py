"""Independent test oracles. No reader imports, worker or study data access."""

import hashlib
import hmac
import json


def key(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def identifier(v):
    return type(v) is str and bool(v) or type(v) is int and v >= 0


def coverage(sizes, observed):
    expected = 0
    pos = 0
    for ordinal, start, end in observed:
        if any(type(n) is not int for n in (ordinal, start, end)):
            return False
        if ordinal != expected or expected >= len(sizes) or start != pos:
            return False
        size = sizes[expected]
        if not (type(size) is int and (pos < end <= size or size == pos == end == 0)):
            return False
        pos = end
        if end == size:
            expected += 1
            pos = 0
    return expected == len(sizes)


def delivery(prerequisites, rivals, requests, *, capacity, pages):
    """Require consumed, previously available predecessors on each proof page."""
    if (
        not all(map(identifier, (*prerequisites, *rivals)))
        or not all(identifier(i) for deps in prerequisites.values() for i in deps)
        or any(type(n) is not int or n < 1 for n in (capacity, pages))
    ):
        return False
    seen = set()
    for page, (tokens, units, consumed) in enumerate(requests, 1):
        if type(tokens) is not int or not 0 < tokens <= capacity or page > pages:
            return False
        if not all(identifier(u) for u in (*units, *consumed)):
            return False
        if not set(consumed) <= seen:
            return False
        for unit in units:
            if not set(prerequisites.get(unit, ())) <= set(consumed):
                return False
        seen.update(units)
    return (set(prerequisites) | set(rivals)) <= seen


def improves(control, proposed, *, all_rivals, controls_passed):
    return (
        all_rivals is True
        and controls_passed is True
        and all(map(identifier, (*control, *proposed)))
        and control.keys() == proposed.keys()
        and all(type(v) is bool for table in (control, proposed) for v in table.values())
        and all(not ok or proposed[k] for k, ok in control.items())
        and any(ok and not control[k] for k, ok in proposed.items())
    )


def witness(edges, requested, selected):
    """A small exact oracle over independently annotated directed facts."""
    if not all(identifier(i) and i in edges for i in selected) or not all(map(identifier, edges)):
        return False
    supplied = {key(edges[i]) for i in selected}
    return len(selected) == len(supplied) and supplied == set(map(key, requested))


def compatible(left, right, aliases=()):
    """Fixture facts are (entity, relation, object, sign, time, quantifier, exclusive)."""
    a, relation, value, positive, when, quantifier, exclusive = left
    b, other, alternative, sign, period, scope, single = right
    if (
        not all(map(identifier, (a, b, relation, other, value, alternative)))
        or not all(type(x) is bool for x in (sign, positive, exclusive, single))
        or not all(identifier(x) for pair in aliases for x in pair)
    ):
        raise ValueError("Invalid typed fact")
    bindings = set(map(key, aliases))
    if (key(a) != key(b) and key((a, b)) not in bindings and key((b, a)) not in bindings) or key(
        relation
    ) != key(other):
        return True
    if not when or not period or not quantifier or not scope:
        return None
    if key(when) != key(period) or key(scope) != key(quantifier):
        return None
    if key(value) == key(alternative):
        return positive == sign
    return not (positive and sign and exclusive and single)


def grounded(required, candidates, roots):
    """Independent least fixed point over alternative conjunctive premise sets."""
    if not all(identifier(v) for v in (*required, *roots, *candidates)) or any(
        not identifier(v)
        for alternatives in candidates.values()
        for group in alternatives
        for v in group
    ):
        return False
    reached = set(roots)
    while True:
        before = len(reached)
        reached.update(
            k for k, options in candidates.items() if any(p and set(p) <= reached for p in options)
        )
        if len(reached) == before:
            return set(required) <= reached


def fields(required, answers, checked):
    if not all(map(identifier, (*required, *answers))) or not all(
        identifier(k) for k, _ in checked
    ):
        raise ValueError("Invalid field")
    supported = {key(pair) for pair, ok in checked.items() if ok is True}
    return (
        set(required) == set(answers),
        all(key(pair) in supported for pair in answers.items()),
    )


def spans(files, intervals):
    for i, start, end in intervals:
        if not all(type(x) is int for x in (i, start, end)) or not 0 <= i < len(files):
            return False
        if not 0 <= start < end <= len(files[i]):
            return False
        try:
            if not files[i][start:end].decode().strip():
                return False
        except UnicodeError:
            return False
    return True


def path(links, expected, aliases=()):
    """Ordered triples use independent occurrence IDs, not display names."""
    if not links or len(links) != len(expected):
        return False
    for i, (subject, relation, obj) in enumerate(links):
        if not all(map(identifier, (subject, obj, relation, expected[i]))) or key(relation) != key(
            expected[i]
        ):
            return False
        if i:
            prior = links[i - 1][2]
            if key(prior) != key(subject) and key((prior, subject)) not in set(map(key, aliases)):
                return False
    return True


def diagnosis(code, observed, expected, *, live, exhausted, alternate):
    return (
        live is True
        and exhausted is True
        and alternate is False
        and code in ("missing_dependency", "disputed")
        and key([code, observed]) == key(expected)
        and bool(observed)
    )


def publication(answer, rendered, expected, citations):
    return (
        key(answer) == key(expected)
        and type(rendered) is bytes
        and rendered == (expected + "\n\nSources\n" + "\n".join(citations)).encode()
    )


def recorded_pages(secret, manifest, signed, *, capacity, pages):
    """Validate a synthetic ordered handoff history before scoring delivery.

    The fixture oracle supplies independently tokenized, packed requests.
    Each consumption includes the exact digest of the producing receipt.
    """
    if len(signed) != len(manifest) or len(signed) > pages:
        raise ValueError("Incomplete page sequence")
    receipts = {}
    for i, (row, tag) in enumerate(signed):
        if not hmac.compare_digest(tag, hmac.digest(secret, key(row), "sha256")):
            raise ValueError("Changed after sealing")
        expected = manifest[i]
        if (
            key(row["tokens"]) != key(expected["tokens"])
            or not 0 < len(row["tokens"]) <= capacity
            or key(row["units"]) != key(expected["units"])
            or key(row["predecessors"]) != key(expected["predecessors"])
        ):
            raise ValueError("Wrong review page")
        if any(type(n) is not int or n not in receipts for n in row["predecessors"]) or (
            row["used"] != [receipts[j] for j in row["predecessors"]]
        ):
            raise ValueError("Wrong predecessor")
        receipts[i] = hashlib.sha256(key([i, row]) + tag).hexdigest()
    return receipts


def verified_delivery(secret, manifest, signed, prerequisites, rivals, *, capacity, pages):
    # Grade only the snapshot whose pages and consumption were authenticated.
    signed = [(json.loads(key(row)), bytes(tag)) for row, tag in signed]
    recorded_pages(secret, manifest, signed, capacity=capacity, pages=pages)
    requests = []
    for page, _ in signed:
        consumed = [u for i in page["predecessors"] for u in signed[i][0]["units"]]
        requests.append((len(page["tokens"]), page["units"], consumed))
    return delivery(prerequisites, rivals, requests, capacity=capacity, pages=pages)
