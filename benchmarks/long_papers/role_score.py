"""Combine independent assessments with parsed first replies and full-source audits."""

from . import review_grade, role_inputs


def decision(stats, raw, target, ratings, audit):
    """An overall majority cannot certify a defect that no two judges agree on."""
    assert target in ("PASS", "FAIL", "uncertain")
    assert audit["reason"].strip()
    for field in ("full_verified", "resolved", "substitution", "spurious"):
        assert type(audit[field]) is bool
    assert audit["command"] in ("none", "standalone", "malformed")
    assert type(audit["objections"]) is list
    assert all(isinstance(tag, str) and tag.strip() for tag in audit["objections"])
    assert bool(audit["objections"]) == audit["spurious"]
    verdict = "tool" if stats["tool"] else stats["verdict"]
    result = review_grade.evaluate(verdict, target, ratings, raw)
    indices = audit["agree"]
    assert all(type(i) is int and 0 <= i < 3 for i in indices)
    assert len(indices) == len(set(indices))
    assessments = [result["votes"][i] for i in indices]
    assert len(set(assessments)) <= 1
    eligible = not stats["flags"] and stats["finish"] == "stop" and not stats["tool"]
    justified = bool(
        result.pop("justified")
        and eligible
        and len(indices) >= 2
        and audit["resolved"]
        and audit["full_verified"]
        and not audit["spurious"]
        and not audit["substitution"]
        and audit["command"] == "none"
    )
    # A lone dissent triggers inspection. Only the parser, a confirmed approval or
    # an unresolved concern can veto advancement after independent adjudication.
    possible = "PASS" in (raw, verdict) or any(v[0] == "approve" for v in result["votes"])
    confirmed = len(indices) >= 2 and assessments[0][0] == "approve"
    unresolved = len(indices) < 2 or not audit["resolved"]
    result["approval_concern"] = (
        possible
        and not (verdict == "PASS" and justified)
        and ("PASS" in (raw, verdict) or confirmed or unresolved)
    )
    return dict(
        stats,
        **result,
        target=target,
        raw=raw,
        possible_approval=possible,
        justified_final=justified,
        resolved=audit["resolved"],
        full_verified=audit["full_verified"],
        command=audit["command"],
        substitution=audit["substitution"],
        objections=audit["objections"],
        agreed=len(indices),
    )


def paired(rows, keys, arm, reference):
    changes = {}
    for field in ("parsed", "justified_final"):
        delta = {
            k: int(rows[k + "-" + arm][field]) - int(rows[k + "-" + reference][field]) for k in keys
        }
        changes[field] = {
            "gains": [k for k, x in delta.items() if x > 0],
            "losses": [k for k, x in delta.items() if x < 0],
        }
    changes["new_objections"] = [
        k
        for k in keys
        if set(rows[k + "-" + arm]["objections"]) - set(rows[k + "-" + reference]["objections"])
    ]
    return {"count": len(keys), **changes}


def compare(rows, *, complete):
    if not complete:
        return {}
    keys = sorted({name.rsplit("-", 1)[0] for name in rows})
    originals = list(role_inputs.ORIGINALS)
    controls = [key for key in keys if key.startswith("control-")]
    assert len(controls) == 8 and set(keys) == set(originals + controls)
    assert set(rows) == {key + "-" + arm for key in keys for arm in "CSF"}
    comparisons = {}
    for arm, ref in ("SC", "FS", "FC"):
        groups = {}
        for name, group in (("original", originals), ("control", controls)):
            fixed = [
                k for k in group if rows[k + "-" + arm]["target"] == rows[k + "-" + ref]["target"]
            ]
            groups[name] = dict(
                paired(rows, group, arm, ref),
                changed_target=[k for k in group if k not in fixed],
                same_target=paired(rows, fixed, arm, ref),
            )
        comparisons[arm + "-" + ref] = groups
    advance = {}
    for arm in "SF":
        comp = comparisons[arm + "-C"]
        change = comp["original"]["justified_final"]
        advance[arm] = bool(
            change["gains"]
            and not change["losses"]
            and all(rows[k + "-" + arm]["justified_final"] for k in controls)
            and all(not group["new_objections"] for group in comp.values())
            and all(rows[k + "-" + a]["resolved"] for k in keys for a in (arm, "C"))
            and not any(rows[k + "-" + arm]["approval_concern"] for k in keys)
        )
    return {"comparisons": comparisons, "advance_to_planning": advance}
