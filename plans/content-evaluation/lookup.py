"""Look for text that can distinguish competing answers. Never access an answer key."""

from dataclasses import asdict
from itertools import islice, zip_longest
from myrmia.content_window import _join, _rank


def reopen(tree, root, question, alternatives, fits):
    """Return the ordered ranges, together with the decisions that produced them."""
    searches = [question, *(question + " " + option for option in sorted(alternatives))]
    lists = [
        list(islice(_rank(tree, root, query, 32, require_match=True, width=1200), 32))
        for query in searches
    ]
    keep = []
    decisions = []
    for rank, row in enumerate(zip_longest(*lists), 1):
        for index, ref in enumerate(row):
            if ref is None:
                continue
            trial = _join([*keep, ref])
            if trial == keep:
                result = "covered"
            elif fits(trial):
                keep = trial
                result = "added"
            else:
                result = "too long"
            decisions.append(dict(query=index, rank=rank, ref=asdict(ref), result=result))
    return keep, dict(searches=searches, decisions=decisions)


def originals(tree, ranges):
    return "".join(x.label() + tree.read(x.key, x.start, x.end).decode() for x in ranges)
