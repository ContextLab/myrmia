"""Offline, independently shuffled support review. Only distribute review packets."""

from benchmarks import study_gate
import hashlib
import json
import random
from collections import Counter

from myrmia.delivery import canonical, digest
from .hotpot_v2_backend import commit_review
from .hotpot_v2_scoring import ARMS, GATED, require

VERDICTS = ("supported", "insufficient", "missing", "invalid", "contradicted", "abstained")
RUBRIC = """Review independently. Each answer and every necessary intermediate link must follow
from the cited passages. Only visible=true cited text can support a factual link.
identity_only can establish the article subject, never a date, relation or disambiguating
premise. A pronoun requiring a separate antecedent needs its own credited supporting passage.
All before/after and prior/next context is outside the citation. Use it to spot omissions
(such as dropped negation), never to fill gaps. A citation of just 'the' is insufficient.
An invisible citation cannot support a claim. A valid alternative source is acceptable.
Flag invalid citations separately, including nonexistent or invisible passages.
Give a reason for each necessary link, including any missing premise, or for no answer.
Choose supported only when every link follows. Use insufficient for weak/incomplete
support, missing for no citation, invalid for unusable references, contradicted for
incompatible evidence, abstained for no answer. Record a method guess or unknown.
Differences in span length can compromise blinding. Do not consult a key or gold answers."""


def ranking(secret, reviewer, key):
    return hashlib.sha256(canonical([secret, reviewer, key])).hexdigest()


def packet(rows, ids, secret, reviewer, selected=None):
    index = {row["id"]: row for row in rows}
    mapping = {}
    items = []
    for qid in ids:
        for mode in ARMS:
            if selected is not None and (qid, mode) not in selected:
                continue
            arm = index[qid]["arms"][mode]
            code = ranking(secret, reviewer, [qid, mode])
            mapping[code] = (qid, mode)
            items.append(
                dict(
                    code=code,
                    question=index[qid]["question"],
                    answer=arm["answer"].strip(),
                    passages=arm["exhibits"],
                    verdict="",
                    invalid=None,
                    links=[],
                    guess="",
                )
            )
    return dict(
        rubric=RUBRIC,
        choices=VERDICTS,
        methods=(*ARMS, "unknown"),
        reviewer="",
        items=sorted(items, key=lambda x: x["code"]),
    ), mapping


def load(path, template, mapping):
    study_gate.legacy_entry("hotpot_v2_audit.load")
    submission = json.loads(path.read_text())
    name = submission["reviewer"].strip().casefold()
    require(name, "Missing independent reviewer identifier")
    index = {x["code"]: x for x in template["items"]}
    ratings = {}
    for item in submission["items"]:
        code = item["code"]
        require(code in index, "Duplicate or unknown review")
        original = index.pop(code)
        require(
            all(item[k] == original[k] for k in ("question", "answer", "passages")),
            "Modified exhibit",
        )
        verdict = item["verdict"]
        require(
            verdict in VERDICTS
            and type(item["invalid"]) is bool
            and item["guess"] in template["methods"]
            and isinstance(item["links"], list)
            and item["links"]
            and all(isinstance(s, str) and s.strip() for s in item["links"]),
            "Each review needs a verdict, invalid flag, guess and link-level reasons",
        )
        require(bool(item["answer"]) == (verdict != "abstained"), "Inconsistent abstention")
        if verdict == "invalid" or any(not p["visible"] for p in item["passages"]):
            require(item["invalid"], "Invisible or invalid citation must be flagged")
        if verdict == "supported":
            require(
                any(p["visible"] and p["cited"].strip() for p in item["passages"]),
                "No credited predicate",
            )
        ratings[mapping[code]] = {k: item[k] for k in ("verdict", "invalid", "links", "guess")}
    require(not index, "Missing reviews")
    return name, ratings


def review(rows, ids, secret, directory, samples=20000):
    """Generate forms, then ingest both reviewers before third-party adjudication."""
    study_gate.legacy_entry("hotpot_v2_audit.review")
    require(len(ids) == len(set(ids)) == 64, "Expected 64 paired questions")
    directory.mkdir(parents=True, exist_ok=True)
    names, ratings = set(), []
    disputes = None
    for role in ("first", "second", "third"):
        if role == "third":
            disputes = {
                k
                for k in ratings[0]
                if any(ratings[0][k][f] != ratings[1][k][f] for f in ("verdict", "invalid"))
            }
            if not disputes:
                break
        template, mapping = packet(rows, ids, secret, role, disputes)
        form = directory / (role + ".json")
        form.write_bytes(canonical(template))
        submitted = directory / (role + "-submitted.json")
        receipt = directory / (role + "-accepted.sha256")
        if not submitted.exists():
            require(not receipt.exists(), "Missing accepted review")
            if role == "first":
                second = packet(rows, ids, secret, "second")[0]
                (directory / "second.json").write_bytes(canonical(second))
            return dict(support_gate=False, waiting_for=role)
        name, votes = load(submitted, template, mapping)
        require(name not in names, "Independent reviewers required")
        commit_review(receipt, name, votes)
        names.add(name)
        ratings.append(votes)
    decisions = {k: ratings[-1 if k in disputes else 0][k] for k in ratings[0]}
    records = {r["id"]: r for r in rows}
    resolved = []
    for (qid, mode), rating in decisions.items():
        row = records[qid]
        arm = row["arms"][mode]
        resolved.append(
            dict(
                id=qid,
                mode=mode,
                **rating,
                differs_from_gold=set(map(tuple, arm["sources"])) != set(map(tuple, row["gold"])),
                adjudicated=(qid, mode) in disputes,
            )
        )
    out = directory / "unblinded.json"
    out.write_bytes(canonical(resolved))
    result = summarize(records, ids, decisions, samples)
    result.update(
        n=len(ids),
        disagreements=len(disputes),
        agreement=1 - len(disputes) / len(decisions),
        guesses_correct=[sum(v["guess"] == m for (_, m), v in r.items()) for r in ratings],
        guess_counts=[dict(Counter(v["guess"] for v in r.values())) for r in ratings],
        imperfect_blinding=True,
        decisions_sha256=digest(out.read_bytes()),
    )
    return result


def summarize(records, ids, decisions, samples):
    flags, totals = {}, {}
    for mode in ARMS:
        votes = [decisions[i, mode] for i in ids]
        rows = [records[i]["arms"][mode] for i in ids]
        count = Counter(v["verdict"] for v in votes)
        issued = len(ids) - count["abstained"]
        supported = count["supported"]
        unsupported = issued - supported
        failures = sum(r["status"] not in ("complete", "unresolved") for r in rows)
        flags[mode] = [
            (int(v["verdict"] == "supported"), int(v["verdict"] != "abstained")) for v in votes
        ]
        totals[mode] = dict(
            categories=dict(count),
            issued=issued,
            supported=supported,
            unsupported=unsupported,
            failures=failures,
            failures_per_question=failures / len(ids),
            abstentions=count["abstained"] - failures,
            abstentions_per_question=(count["abstained"] - failures) / len(ids),
            invalid=sum(v["invalid"] for v in votes),
            supported_per_question=supported / len(ids),
            unsupported_per_issued=unsupported / issued if issued else None,
        )
    comparisons = {}
    passed = all(t["issued"] > 0 for t in totals.values())
    for mode in GATED:
        left, right = flags["evidence"], flags[mode]

        def contrast(indices):
            ls, li, rs, ri = map(sum, zip(*(left[i] + right[i] for i in indices)))
            return (ls - rs) / len(ids), rs / ri - ls / li if li and ri else None

        rng = random.Random(1024)
        draws = [contrast(rng.choices(range(len(ids)), k=len(ids))) for _ in range(samples)]
        diff = contrast(range(len(ids)))
        intervals = {}
        for j, label in enumerate(("supported_per_question", "unsupported_per_issued")):
            values = sorted(d[j] for d in draws if d[j] is not None)
            n = len(values)
            intervals[label] = dict(
                difference=diff[j],
                undefined_draws=samples - n,
                low=values[int(n * 0.025)] if n else None,
                high=values[max(0, int(n * 0.975) - 1)] if n else None,
            )
        comparisons[mode] = intervals
        passed &= diff[0] >= 0 and diff[1] is not None and diff[1] <= 0
    return dict(totals=totals, paired_evidence_minus=comparisons, support_gate=bool(passed))
