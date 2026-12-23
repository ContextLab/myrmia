"""Descriptive contrasts on jointly closed papers, in the frozen paper order."""

from collections import Counter
from itertools import product
from math import fsum
from statistics import fmean

from .capacity_trial import ORDER

CONTRASTS = ("PA", "WS", "SA", "WP", "AD", "PD", "SD", "WD")


def interval(values):
    """Nearest ranks for the exact equally likely ordered resamples."""
    n = len(values)
    if n < 4:
        return None
    draws = sorted(fsum(draw) / n for draw in product(values, repeat=n))
    return [draws[(len(draws) * p - 1) // 40] for p in (1, 39)]


def contrast(values):
    return dict(
        differences=values, mean=fmean(values) if values else None, interval95=interval(values)
    )


def paired(papers, plus, minus):
    pairs = {
        i: (a[plus], a[minus])
        for i, paper in enumerate(papers, 1)
        if (a := paper["arms"])[plus]["state"] == a[minus]["state"] == "closed"
    }
    fields = dict(
        supported=lambda r: r["score"]["supported"],
        answer=lambda r: r["score"]["text"]["answer"],
        evidence=lambda r: r["score"]["text"]["evidence"],
        seconds=lambda r: r["seconds"],
    )
    return dict(
        papers=list(pairs),
        n=len(pairs),
        **{k: contrast([fn(a) - fn(b) for a, b in pairs.values()]) for k, fn in fields.items()},
    )


def totals(papers, key):
    assigned = [p["arms"][key] for p in papers]
    closed = [r for r in assigned if r["state"] == "closed"]
    scores = [r["score"] for r in closed]
    supported = sum(s["supported"] for s in scores)
    out = dict(
        assigned=len(assigned),
        closed=len(closed),
        excluded=len(assigned) - len(closed),
        states=dict(Counter(r["state"] for r in assigned)),
        delivered=sum(r["delivered"] for r in closed),
        eligible=sum(r["eligible"] for r in closed),
        malformed=sum(s["malformed"] for s in scores),
        parseable=sum(not s["full"]["missing"] for s in scores),
        supported=supported,
        confirmed_per_assigned=supported / len(assigned),
        confirmed_per_closed=supported / len(closed) if closed else None,
        media=sum(s["media"] for s in scores),
        unmapped=sum(s["unmapped"] for s in scores),
    )
    for mode in ("text", "full"):
        out[mode] = dict(
            missing=sum(s[mode]["missing"] for s in scores),
            **{
                k: fmean(s[mode][k] for s in scores) if scores else None
                for k in ("answer", "evidence")
            },
        )
    for field in (
        "input",
        "generated",
        "cached",
        "reasoning",
        "seconds",
        "usd",
        "calls",
        "continuations",
    ):
        values = [r.get(field) for r in closed]
        out[field] = sum(values) if values and None not in values else None
    return out


def analysis(papers):
    return dict(
        routes={key: totals(papers, key) for key in ORDER},
        pairs={a + "-" + b: paired(papers, a, b) for a, b in CONTRASTS},
    )
