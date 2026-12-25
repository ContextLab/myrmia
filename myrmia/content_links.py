"""Follow literal identifiers across records. A shared string is a lead, not a fact."""

from collections import defaultdict, deque
import re

from .content_access import Range


def _terms(text):
    return re.findall(r"\w+(?:[./-]\w+)*", text.casefold())


def _identifier(word):
    return len(word) >= 3 and (any(c.isdigit() for c in word) or any(c in word for c in "./-_"))


def _rows(tree, key):
    for i, src in enumerate(tree.sources(key), 1):
        if src.kind == "binary":
            continue
        start = 0
        carry = b""
        for chunk in tree.chunks(src.key):
            parts = (carry + chunk).split(b"\n")
            carry = parts.pop()
            for line in parts:
                end = start + len(line) + 1
                yield Range(i, src.key, start, end, src.kind, src.name[:96]), line.decode()
                start = end
        if carry:
            yield Range(i, src.key, start, src.size, src.kind, src.name[:96]), carry.decode()


def linked(tree, key, goal):
    """Yield candidate originals and headers with the phrase or row that led to each."""
    tokens = _terms(goal)
    phrases = defaultdict(set)
    for i, word in enumerate(tokens):
        for n in range(1 if _identifier(word) else 2, min(6, len(tokens) - i) + 1):
            phrases[word].add(tuple(tokens[i : i + n]))
    for quoted in tree.quoted_spans(goal):
        term = tuple(_terms(quoted))
        if term:
            phrases[term[0]].add(term)
    heads, edges, hits, rows = {}, defaultdict(list), defaultdict(list), {}
    for ref, text in _rows(tree, key):
        heads.setdefault(ref.ordinal, ref)
        terms = _terms(text)
        matches = set()
        for j, term in enumerate(terms):
            for phrase in phrases.get(term, ()):
                if tuple(terms[j : j + len(phrase)]) == phrase:
                    matches.add(phrase)
        for p in matches:
            if len(hits[p]) <= 4:
                hits[p].append(ref)
        ids = list(dict.fromkeys(w for w in terms if _identifier(w)))
        if ids:
            rows[ref] = ids
        for word in ids:
            if len(edges[word]) <= 8:
                edges[word].append(ref)

    seeds = [(r, p) for p, refs in hits.items() if len(refs) <= 4 for r in refs]
    seeds.sort(key=lambda x: (-len(x[1]), x[0].ordinal, x[0].start, x[1]))
    seen = set()
    for seed, phrase in seeds:
        todo = deque([(seed, " ".join(phrase), None)])
        while todo:
            ref, via, parent = todo.popleft()
            if ref in seen:
                continue
            seen.add(ref)
            yield ref, via, parent
            head = heads[ref.ordinal]
            if head != ref:
                yield head, "first line", ref
            for word in rows.get(ref, ()):
                group = edges[word]
                if 2 <= len(group) <= 8 and len({r.ordinal for r in group}) > 1:
                    todo.extend((r, word, ref) for r in group if r not in seen)
