"""Score the locked seven-answer development comparison in separate-sources.md."""

import csv
import hashlib
import json
from pathlib import Path
from random import Random
import sys

import claim_scores as paired
from claim_scores import CASES, FIELDS, METRICS, average, bits, require, vector

METHODS = "UVBDCSM"
CONTROLS = "BDCM"
COMPARISONS = (*CONTROLS, "whole")
FAMILIES = {f: tuple(t for t in CASES if t[0] == f) for f in "pbch"}
SOURCES = {
    "two_file": ("b1", "c1", "c2", "b3", "c3"),
    "history": FAMILIES["h"],
    "pasted": ("p1", "p2", "b2", "p3"),
}
PREVIOUS = "fdf83ca3fb6d2832e067f67c8e6af737f3dde95d967370abc14d40d204a73f6e"


def parse(rows, counts):
    out = {t: {} for t in CASES}
    for row in rows:
        require(set(row) == set(FIELDS) and all(isinstance(v, str) for v in row.values()))
        t, m = row["case"], row["method"]
        require(t in out and m in set(METHODS) and m not in out[t])
        require(row["fallback"] in ("0", "1"))
        out[t][m] = row
    require(set(counts) == set(CASES))
    for d in out.values():
        require(set(d) == set(METHODS))
        for m, row in d.items():
            if row["fallback"] == "1":
                require(m in "CSM")
                # A missing writer reply still counts as a failure even on fallback.
                if int(row["bytes"]):
                    other = d["B" if m == "C" else "D"]
                    require(all(row[k] == other[k] for k in ("bytes", "parts", "overall", "extra")))

    # Reuse the six-answer vote validator for each candidate. Its own fallback
    # rule assumes a return to B, so validate the actual destinations above.
    for candidate in "SM":
        names = dict(zip("UVBDC" + candidate, paired.METHODS, strict=True))
        _, bad = paired.parse(
            (dict(d[m], method=names[m], fallback="0") for d in out.values() for m in names),
            counts,
        )
    return out, bad


def previous(out):
    """Only the votes may change for the five unchanged attempts."""
    raw = Path(__file__).with_name("decision-votes.csv").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PREVIOUS)
    old = {t: {} for t in CASES}
    for row in csv.DictReader(raw.decode().splitlines()):
        t, m = row["case"], row["method"]
        if m in "UVBDC":
            now = out[t][m]
            require(all(row[k] == now[k] for k in ("bytes", "over", "fallback")))
            require(len(row["parts"].split()) == len(now["parts"].split()))
            old[t][m] = row
    return old


def changes(old, out):
    """Compare vote pairs on unchanged answers, ignoring reviewer order."""
    result = {}
    for t in CASES:
        for m, before in old[t].items():
            after = out[t][m]
            for field in ("parts", "overall", "extra"):
                for i, (a, b) in enumerate(
                    zip(before[field].split(), after[field].split(), strict=True), 1
                ):
                    if sorted(a) != sorted(b):
                        key = "part" + str(i) if field == "parts" else field
                        result[f"{t}-{m}.{key}"] = [a, b]
    return result


def means(data, tags):
    return {m: average([data[t][m] for t in tags]) for m in data[tags[0]]}


def rates(values):
    return {m: dict(zip(METRICS, map(float, v), strict=True)) for m, v in values.items()}


def differences(cases):
    """List every change, including offsetting parts and unsupported claims."""
    result = {}
    for candidate, controls in (("S", CONTROLS), ("M", "BDC")):
        for control in controls:
            gains, losses, added_extra, removed_extra = [], [], [], []
            for t, item in cases.items():
                for key, passing in item["passes"].items():
                    if (candidate in passing) != (control in passing):
                        target = gains if candidate in passing else losses
                        target.append(t + "." + key)
                extra = item["extra"]
                if (candidate in extra) != (control in extra):
                    target = added_extra if candidate in extra else removed_extra
                    target.append(t)
            result[candidate + "-" + control] = dict(
                gains=gains, losses=losses, added_extra=added_extra, removed_extra=removed_extra
            )
    return result


def intervals(data):
    """S minus each control, using the same whole-request draws as claim_scores."""
    rng = Random(7)
    draws = [[4 * rng.randrange(3) + j for j in range(4) for _ in range(3)] for _ in range(20000)]
    result = {}
    for m in COMPARISONS:
        result[m] = {}
        for j, metric in enumerate(METRICS):
            # All parts denominators divide 24, including the two-attempt mean.
            diff = [int(24 * (data[t]["S"][j] - data[t][m][j])) for t in CASES]
            sums = sorted(sum(diff[i] for i in draw) for draw in draws)
            result[m][metric] = [sums[i] / (24 * len(CASES)) for i in (499, 19499)]
    return result


def summary(out, old, stress):
    data, cases = {}, {}
    misses, protected = {}, {}
    for label in ("previous", "current"):
        misses[label] = {m: [] for m in "BDCSM"}
        protected[label] = {m: [] for m in "SM"}
    recoveries, contrasts, opportunities = [], [], {}
    for t in CASES:
        d = out[t]
        values = {m: vector(d[m], stress) for m in METHODS}
        values["whole"] = average([values[m] for m in "UV"])
        data[t] = values
        passed = {m: bits(d[m], stress) for m in METHODS}
        prior = {m: bits(row, stress) for m, row in old[t].items()}
        parts = [f"part{i + 1}" for i in range(len(passed["B"]) - 2)]
        keys = parts + ["complete", "substance"]
        cases[t] = dict(
            passes={key: "".join(m for m in METHODS if passed[m][i]) for i, key in enumerate(keys)},
            failed_both={
                key: "".join(m for m in METHODS if d[m]["parts"].split()[i] == "FF")
                for i, key in enumerate(parts)
            },
            extra="".join(m for m in METHODS if values[m][3]),
            difference={
                m: {key: float(values["S"][i] - values[m][i]) for i, key in enumerate(METRICS)}
                for m in COMPARISONS
            },
        )
        for i, key in enumerate(keys):
            for label, votes in (("previous", prior), ("current", passed)):
                if votes["U"][i] and votes["V"][i]:
                    for m in "BDCSM":
                        if not votes.get(m, passed[m])[i]:
                            misses[label][m].append(t + "." + key)
                            if m in "SM" and votes["B"][i]:
                                protected[label][m].append(t + "." + key)
            if key not in parts:
                continue
            part = f"{t}.{i + 1}"
            failed = cases[t]["failed_both"][key]
            finished = passed["S"][i] and d["S"]["fallback"] == "0"
            # Freeze the opportunity set under the original primary grades,
            # even in the sensitivity analysis.
            if all(bits(old[t][m])[i] for m in "UV") and old[t]["B"]["parts"].split()[i] == "FF":
                confirmed = all(passed[m][i] for m in "UV") and "B" in failed
                opportunities[part] = dict(
                    votes={m: d[m]["parts"].split()[i] for m in METHODS},
                    reconfirmed=confirmed,
                    candidate=bool(finished and confirmed),
                )
                if finished and confirmed:
                    recoveries.append(part)
            if (
                t in SOURCES["two_file"]
                and finished
                and "M" in failed
                and int(d["M"]["bytes"])
                and d["M"]["fallback"] == "0"
                and not (stress and d["M"]["over"] == "1")
            ):
                contrasts.append(part)

    mean = means(data, CASES)
    s = mean["S"]
    gates = dict(
        higher_parts=all(s[0] > mean[m][0] for m in CONTROLS),
        complete=all(s[1] >= mean[m][1] for m in CONTROLS),
        substance=all(s[2] >= mean[m][2] for m in CONTROLS),
        extra=all(s[3] <= mean[m][3] for m in CONTROLS),
        whole=all(s[i] >= mean["whole"][i] for i in range(3)),
        no_protected_losses=not any(row["S"] for row in protected.values()),
        two_recovery_requests=len({k.split(".")[0] for k in recoveries}) >= 2,
        two_file_gain=bool(contrasts),
    )
    return dict(
        rates=rates(mean),
        families={k: rates(means(data, tags)) for k, tags in FAMILIES.items()},
        sources={k: rates(means(data, tags)) for k, tags in SOURCES.items()},
        cases=cases,
        changes=differences(cases),
        whole_losses=misses,
        protected_losses=protected,
        opportunities=opportunities,
        recovery_candidates=recoveries,
        two_file_candidates=contrasts,
        gates=gates,
        numerical=all(gates.values()),
    ), data


def report(rows, counts):
    out, bad = parse(rows, counts)
    if bad:
        return dict(invalid=bad, comparison=None)
    old = previous(out)
    primary, data = summary(out, old, False)
    return dict(
        primary=primary,
        intervals=intervals(data),
        stress=summary(out, old, True)[0],
        regraded=changes(old, out),
        missing=[t + "-" + m for t in CASES for m in METHODS if not int(out[t][m]["bytes"])],
        fallbacks=[t + "-" + m for t in CASES for m in METHODS if out[t][m]["fallback"] == "1"],
        over=[t + "-" + m for t in CASES for m in METHODS if out[t][m]["over"] == "1"],
        split_extra=[
            t + "-" + m for t in CASES for m in METHODS if len(set(out[t][m]["extra"])) > 1
        ],
    )


def evidence(mark, quotes):
    """Match exact words inside a single packed quotation, including overlapping repeats."""
    used = set()
    for item in mark["used"]:
        key, words = item["id"], item["words"]
        require(key in quotes and words.strip() and (key, words) not in used)
        quote = quotes[key]["quote"]
        require(0 <= quote.find(words) == quote.rfind(words))
        used.add((key, words))
    return sorted(used)


def conclusion(scores, audits, votes):
    """Apply the process tests after independent verification against the recordings."""
    if "invalid" in scores:
        return dict(withheld=scores["invalid"], advance=None)
    require(set(audits) == set(CASES))
    require(set(votes) == {t + "-" + i for t in CASES for i in "12"})
    primary = scores["primary"]
    fields = ("sufficient", "reader", "packed", "writer", "new_misattribution")
    splits, uncertain, errors = {}, {}, []
    recoveries, contrasts, vetoes, examine = {}, {}, {}, {}
    for t in CASES:
        audit = audits[t]
        reviews = [votes[t + "-" + i]["parts"] for i in "12"]
        require(all(len(r) == len(primary["cases"][t]["failed_both"]) for r in reviews))
        if t in SOURCES["two_file"] and all(
            any(row["S"]["new_misattribution"] == "yes" for row in r) for r in reviews
        ):
            errors.append(t)
        for i, pair in enumerate(zip(*reviews, strict=True), 1):
            part = f"{t}.{i}"
            used = {}
            for m in "SM":
                marks = [row[m] for row in pair]
                used[m] = [evidence(mark, audit["quotes"][m]) for mark in marks]
                a, b = marks
                differences = [k for k in fields if a[k] != b[k]]
                if used[m][0] != used[m][1]:
                    differences.append("used")
                if set(a["improved_vs"]) != set(b["improved_vs"]):
                    differences.append("improved_vs")
                if differences:
                    splits[part + "-" + m] = differences
                unclear = [k for k in fields if "uncertain" in (a[k], b[k])]
                if unclear:
                    uncertain[part + "-" + m] = unclear

            both = [row["S"] for row in pair]
            # Keep even split and vetoed candidates available for reading in
            # context. A matching string alone cannot establish its relevance.
            if part in primary["recovery_candidates"] or part in primary["two_file_candidates"]:
                examine[part] = [mark["used"] for mark in both]
            if not used["S"][0] or used["S"][0] != used["S"][1]:
                continue
            if not all(
                mark["sufficient"] == "yes"
                and mark["reader"] == mark["packed"] == mark["writer"] == "correct"
                for mark in both
            ):
                continue
            records = [
                dict(id=key, words=words, ref=audit["quotes"]["S"][key]["ref"])
                for key, words in used["S"][0]
            ]
            if part in primary["recovery_candidates"] and all(
                "B" in r["improved_vs"] for r in both
            ):
                recoveries[part] = records
            if (
                part in primary["two_file_candidates"]
                and audit["different_groups"] is True
                and audit["different_prompts"] is True
                and all("M" in r["improved_vs"] for r in both)
                and all(row["M"]["reader"] in ("missed", "wrong") for row in pair)
            ):
                contrasts[part] = records
    for part in list(contrasts):
        other = [t for t in errors if t != part.split(".")[0]]
        if other:
            vetoes[part] = other
            del contrasts[part]
    requests = sorted({part.split(".")[0] for part in recoveries})
    return dict(
        numerical=primary["numerical"],
        recoveries=recoveries,
        recovery_requests=requests,
        two_file_gains=contrasts,
        new_misattributions=errors,
        vetoes=vetoes,
        splits=splits,
        uncertain=uncertain,
        examine=examine,
        advance="S" if primary["numerical"] and len(requests) >= 2 and contrasts else None,
    )


if __name__ == "__main__":
    with Path(sys.argv[1]).open(newline="") as f:
        reader = csv.DictReader(f)
        require(tuple(reader.fieldnames or ()) == FIELDS)
        print(json.dumps(report(reader, json.loads(Path(sys.argv[2]).read_bytes())), indent=2))
