"""Scoring-only HotpotQA sidecar. No annotations or sentence map enter a worker."""

from collections import Counter
from statistics import fmean

from . import complete_hotpot as pilot, hotpot
from .score_complete_hotpot import METRICS, pairs, require

ARMS = ("reader", "matched", "prefix", "full", "evidence")
ABLATIONS = ("no_retrieval", "no_challenge")
GATED = ("matched", "reader", "prefix")


def sidecar(context):
    """Derive byte offsets while labeling. Never locate a span by searching for its text."""
    docs = list(pilot.documents(context))
    result = []
    for i, (_, lines) in enumerate(docs):
        key = chr(65 + i)
        title = context["title"][i]
        entries = []
        cursor = 0
        for j, (text, line) in enumerate(
            zip([title, *context["sentences"][i]], lines, strict=True), -1
        ):
            prefix = f"Article {key}. " if j < 0 else f"[{key}{j}] "
            require(line == prefix + text + "\n", "Pilot labeling changed")
            start = cursor + len(prefix.encode())
            end = start + len(text.encode())
            entries.append(dict(id=key if j < 0 else key + str(j), start=start, end=end, text=text))
            cursor = end + 1
        result.append(dict(file=i, size=cursor, title=entries[0], sentences=entries[1:]))
    return result


def visible(mapping, byte_count):
    """Leading whole lines delivered by a direct arm, measured across files."""
    ends = []
    for article in mapping:
        n = min(byte_count, article["size"])
        require(
            n == 0 or n in [x["end"] + 1 for x in [article["title"], *article["sentences"]]],
            "Bad prefix cutoff",
        )
        ends.append(n)
        byte_count -= n
    require(byte_count == 0, "Missing input file")
    return ends


def intersect(entry, start, end):
    left = max(entry["start"], start) - entry["start"]
    right = min(entry["end"], end) - entry["start"]
    if left < right:
        raw = entry["text"].encode()
        before, cited, after = raw[:left].decode(), raw[left:right].decode(), raw[right:].decode()
        if cited.strip():
            return before, cited, after


def covered(ends, ranges, file, a, b):
    if ranges is None:
        return b <= ends[file]
    return any(x <= a and b <= y for x, y in ranges[file])


def convert(mapping, spans, ends, ranges=None):
    """Official pairs and separate blind exhibits, including partial and invalid citations."""
    require(
        len(ends) == len(mapping) and all(0 <= n <= a["size"] for n, a in zip(ends, mapping)),
        "Visibility requires one measured cutoff per file",
    )
    if ranges is not None:
        require(len(ranges) == len(mapping), "Missing range inventory")
        for parts, article, n in zip(ranges, mapping, ends, strict=True):
            prior = -1
            for a, b in parts:
                require(prior < a <= b <= article["size"], "Invalid read interval")
                prior = b
            require(sum(b - a for a, b in parts) == n, "Unaccounted read interval")
    pairs_seen, grounded, exhibits = {}, set(), []
    invalid = unseen = 0
    for index, span in enumerate(spans):
        touches = []
        title_span = None
        try:
            file, start, end = (span[key] for key in ("file", "start", "end"))
            if (
                all(type(k) is int for k in (file, start, end))
                and 0 <= file < len(mapping)
                and 0 <= start < end <= mapping[file]["size"]
            ):
                article = mapping[file]
                title = article["title"]
                title_span = intersect(title, start, end)
                for j, sentence in enumerate(article["sentences"]):
                    if part := intersect(sentence, start, end):
                        touches.append((j, sentence, part))
        except (KeyError, TypeError, UnicodeDecodeError):
            touches = []
            title_span = None
        if not touches:
            pairs_seen[(f"invalid-{index}", -1)] = None
            invalid += 1
            if title_span:
                seen = covered(
                    ends, ranges, file, max(start, title["start"]), min(end, title["end"])
                )
                unseen += int(not seen)
                exhibits.append(
                    dict(
                        identity_only=title_span[1] if seen else None,
                        before=title_span[0],
                        cited="",
                        after=title_span[2],
                        visible=seen,
                    )
                )
            else:
                exhibits.append(
                    dict(identity_only=None, before="", cited="", after="", visible=False)
                )
            continue
        for j, sentence, (before, cited, after) in touches:
            pair = (title["text"], j)
            seen = covered(
                ends, ranges, file, max(start, sentence["start"]), min(end, sentence["end"])
            )
            pairs_seen[pair] = None
            if seen:
                grounded.add(pair)
            else:
                unseen += 1
            sentences = article["sentences"]
            exhibits.append(
                dict(
                    identity_only=title["text"]
                    if covered(ends, ranges, file, title["start"], title["end"])
                    else None,
                    prior_context=sentences[j - 1]["text"] if j else "",
                    before=before,
                    cited=cited,
                    after=after,
                    visible=seen,
                    next_context=sentences[j + 1]["text"] if j + 1 < len(sentences) else "",
                )
            )
    return dict(
        sources=list(map(list, pairs_seen)),
        visible_pairs=list(map(list, sorted(grounded))),
        exhibits=exhibits,
        invalid=invalid,
        unseen=unseen,
    )


def lookup(mapping):
    return {
        s["id"]: dict(file=a["file"], start=s["start"], end=s["end"])
        for a in mapping
        for s in a["sentences"]
    }


def gold(row):
    facts = row["supporting_facts"]
    return set(zip(facts["title"], facts["sent_id"], strict=True))


def evaluate(row, item, mapping):
    require(sidecar(row["context"]) == mapping, "Scoring sidecar changed")
    targets = gold(row)
    table = lookup(mapping)
    available = {(a["title"]["text"], j) for a in mapping for j, _ in enumerate(a["sentences"])}
    missing = targets - available
    ok = item["status"] == "complete"
    ends = item["ends"]
    if ok and item["mode"] != "prefix":
        require(ends == [a["size"] for a in mapping], "Incomplete delivery")
    answer = item.get("response", "") if ok else ""
    if item["mode"] in (*ABLATIONS, "evidence"):
        spans = item["spans"] if ok else []
    else:
        raw, _, refs = answer.partition("|")
        answer = raw.strip()
        spans = [table.get(ref) for ref in hotpot.refs(refs)]
    ranges = item.get("ranges")
    citations = convert(mapping, spans, ends, ranges)
    if ok and item["mode"] not in (*ABLATIONS, "evidence"):
        original = hotpot.parse_answer(hotpot.passages(row["context"]), item["response"])
        # Preserve even the spelling of the pilot's impossible labels.
        citations["sources"] = original["sources"]
    scores = hotpot.score(row, answer, citations["sources"]) if ok else dict.fromkeys(METRICS, 0)

    def recall(pairs):
        return (
            len(set(map(tuple, pairs)) & targets) / len(targets)
            if targets and not missing
            else None
        )

    delivered = [
        (a["title"]["text"], j)
        for a in mapping
        for j, s in enumerate(a["sentences"])
        if covered(ends, ranges, a["file"], s["start"], s["end"])
    ]
    stage = {}
    for role, ranges in item.get("retrieval", {}).items():
        hits = convert(
            mapping,
            [table.get(r) if isinstance(r, str) else r for r in ranges],
            ends,
            item.get("ranges"),
        )
        stage[role] = recall(hits["visible_pairs"])
    return dict(
        **item,
        **citations,
        answer=answer,
        scores=scores,
        unavailable=list(map(list, sorted(missing))),
        delivery_recall=recall(delivered),
        retrieval_recall=stage,
        citation_recall=recall(citations["sources"]),
        visible_citation_recall=recall(citations["visible_pairs"]),
    )


def aggregate(rows, modes=ARMS, samples=20000):
    """One row per paired question. Never drop an incomplete arm."""
    require(
        rows
        and len({r["id"] for r in rows}) == len(rows)
        and all(set(row["arms"]) == set(modes) for row in rows),
        "Incomplete panel",
    )
    totals = {}
    for mode in modes:
        records = [row["arms"][mode] for row in rows]
        stages = sorted({key for r in records for key in r["retrieval_recall"]})
        valid = [r for r in records if not r["unavailable"]]
        totals[mode] = dict(
            **{metric: fmean(r["scores"][metric] for r in records) for metric in METRICS},
            **{
                name: sum(r[name] for r in records)
                for name in (
                    "calls",
                    "probes",
                    "unknown_usage",
                    "input_tokens",
                    "output_tokens",
                    "seconds",
                    "usd",
                    "scratchpad",
                    "served_requests",
                    "shared_requests",
                    "inquiries",
                    "invalid",
                    "unseen",
                )
            },
            peak_rss_bytes=max(r["peak_rss_bytes"] for r in records),
            status=dict(Counter(r["status"] for r in records)),
            recall_n=len(valid),
            **{
                key: fmean(r[key] for r in valid) if valid else None
                for key in ("delivery_recall", "citation_recall", "visible_citation_recall")
            },
            retrieval_recall={
                key: fmean(r["retrieval_recall"].get(key, 0) for r in valid) if valid else None
                for key in stages
            },
        )
    contrasts = {}
    for left, right in [
        ("evidence", mode) for mode in modes if mode != "evidence" and "evidence" in modes
    ] + [("matched", "reader")]:
        diff = [
            r["arms"][left]["scores"]["joint_f1"] - r["arms"][right]["scores"]["joint_f1"]
            for r in rows
        ]
        contrasts[f"{left}_minus_{right}"] = pairs(diff, samples)
    gate = "evidence" in modes and all(
        contrasts["evidence_minus_" + m]["difference"] >= 0.05
        and contrasts["evidence_minus_" + m]["low"] > 0
        and totals["evidence"]["em"] >= totals[m]["em"]
        for m in GATED
    )
    return dict(
        n=len(rows),
        totals=totals,
        paired_joint_f1=contrasts,
        primary="evidence_minus_matched" if "evidence" in modes else "matched_minus_reader",
        qa_metric_gate=gate,
    )


def report(rows, modes=ARMS, samples=20000):
    summary = aggregate(rows, modes, samples)
    clean = [r for r in rows if not r["arms"]["reader"]["unavailable"]]
    summary.update(
        annotation_defects=len(rows) - len(clean),
        unmappable_facts=sum(len(r["arms"]["reader"]["unavailable"]) for r in rows),
        sensitivity=aggregate(clean, modes, samples) if 0 < len(clean) < len(rows) else None,
        exploratory=True,
        support_gate=False,
        default_change=False,
    )
    return summary
