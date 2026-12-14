"""Rank short documents together so links across a reading split survive."""

from collections import Counter
from collections.abc import Mapping
from itertools import combinations
import math
import re

STOP = frozenset(
    """
a an the in on at from of to for with by as and or but that this these those
what where who which when why how whose whom did do does was were has have had
can is are be been it its his her their they he she both two also same
""".split()
)


def words(text):
    return re.findall(r"[^\W_]+", text.casefold())


def select_articles(question: str, articles: Mapping[str, str], *, limit: int = 3) -> list[str]:
    """Select up to limit titles from a mapping of titles to article text.

    Rank pairs using uncommon question words, title matches, and references
    from one article to another. Take distinct titles from successive pairs,
    breaking ties by input order. With limit=1, rank individual articles.
    Return the selected titles in input order.
    This local search makes no model calls. It compares every pair and is
    intended for short lists of candidate articles. It can miss paraphrases.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Provide a nonempty question")
    if type(limit) is not int or limit < 1:
        raise ValueError("Provide a positive article limit")
    if not isinstance(articles, Mapping) or any(
        not isinstance(k, str) or not k.strip() or not isinstance(v, str)
        for k, v in articles.items()
    ):
        raise ValueError("Provide a mapping of article titles to text")
    if len(articles) <= limit:
        return list(articles)
    # A linked article need not include a title’s disambiguating suffix.
    parts = {
        k: (words(re.sub(r"\s*\([^()]*\)$", "", k)), words(body)) for k, body in articles.items()
    }
    terms = words(question)
    query = set(terms) - STOP
    titles = {k: set(t) - STOP for k, (t, _) in parts.items()}
    tokens = {k: set(t + b) for k, (t, b) in parts.items()}
    df = Counter(w for text in tokens.values() for w in text)
    weights = {w: math.log(1 + len(tokens) / (1 + df[w])) for w in query}

    def overlap(text):
        return sum(weights[w] for w in sorted(query & text))

    def contains(container, name):
        return bool(name) and " " + " ".join(name) + " " in " " + " ".join(container) + " "

    title_score = {k: 2 * overlap(titles[k]) + 4 * contains(terms, parts[k][0]) for k in articles}
    if limit == 1:
        return [max(articles, key=lambda k: title_score[k] + overlap(tokens[k]))]

    def pair_score(a, b):
        linked = contains(parts[a][1], parts[b][0]) or contains(parts[b][1], parts[a][0])
        return (
            title_score[a]
            + title_score[b]
            + 6 * linked
            + overlap(tokens[a] | tokens[b])
            + 0.25 * (overlap(tokens[a]) + overlap(tokens[b]))
        )

    pairs = sorted(combinations(articles, 2), key=lambda p: -pair_score(*p))
    kept = set()
    for pair in pairs:
        for key in pair:
            kept.add(key)
            if len(kept) == limit:
                return [k for k in articles if k in kept]
    return list(articles)
