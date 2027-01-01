"""After closure, identify which parts used previously unseen original passages."""

from claim_scores import CASES, require


def unseen(ref, previous):
    """Half-open byte spans, splitting around earlier visibility of this occurrence."""
    left = ref["start"]
    end = ref["end"]
    result = []
    for p in sorted(previous, key=lambda r: r["start"]):
        if (ref["ordinal"], ref["key"]) != (p["ordinal"], p["key"]):
            continue
        if left < p["start"]:
            result.append((left, min(p["start"], end)))
        left = max(left, p["end"])
        if left >= end:
            return result
    if left < end:
        result.append((left, end))
    return result


def passages(events):
    """Catalogue literal words that reached the writer, separating the adjacent text."""
    previous = []
    located = {}
    result = {}
    for e in events:
        action = e["action"]
        if action == "ranges" and e["path"] == "answer":
            previous.extend(e["ranges"])
        if action == "task":
            previous.extend(e["slices"])
        if action == "finding" and e["status"] == "located":
            located[e["path"]] = e["result"]["evidence"]
        if action != "pack" or not e["included"]:
            continue
        for j, item in enumerate(located[e["path"]], 1):
            ref = item["ref"]
            require(len(item["quote"].encode()) == ref["end"] - ref["start"])
            ident = e["path"].split()[1] + "." + str(j)
            require(ident not in result)
            expanded = dict(
                ref,
                start=ref["start"] - len(item["before"].encode()),
                end=ref["end"] + len(item["after"].encode()),
            )
            result[ident] = dict(
                **item, new=unseen(ref, previous), including_context=unseen(expanded, previous)
            )
    return result


def eligible(case, scores, answers, events, *, loss=False):
    """Require unanimous votes in opposite directions on G and all three comparators."""
    if "primary" not in scores or not all(answers[m] for m in "BARG"):
        return []
    for method in "GR":
        decisions = [e for e in events[method] if e["action"] == "delivery"]
        if len(decisions) != 1 or decisions[0]["fallback"]:
            return []
    outcome = scores["primary"]["cases"][case]
    better, worse = ("BAR", "G") if loss else ("G", "BAR")
    return [
        int(key[4:])
        for key, failed in outcome["failed_both"].items()
        if set(better) <= set(outcome["passes"][key]) and set(worse) <= set(failed)
    ]


def conclusion(scores, audits, reviews):
    """Both readers must name the same packed quote for the same change."""
    require(set(reviews) == {c + "-" + suffix for c in CASES for suffix in "12"})
    if "primary" not in scores:
        return dict(
            withheld=scores["invalid"], agreed={}, losses={}, families=[], pursue_confirmation=False
        )
    agreed = {}
    losses = {}
    for c in CASES:
        x, y = [reviews[c + "-" + suffix]["parts"] for suffix in "12"]
        require(len(x) == len(y))
        for flag, field, matched in [("eligible", "new", agreed), ("losses", "harm", losses)]:
            for i in audits[c][flag]:
                shared = sorted(set(x[i - 1][field]) & set(y[i - 1][field]))
                for q in shared:
                    require(bool(audits[c]["quotes"]["G"][q]["new"]))
                if shared:
                    matched[f"{c}.{i}"] = shared
    families = sorted({item[0] for item in agreed})
    return dict(
        agreed=agreed,
        losses=losses,
        families=families,
        pursue_confirmation=scores["primary"]["numerical"] and len(families) >= 2,
    )
