# Nine more development matches, no change on independent requests

**Keep the original reader.** The [plan](../named-directions.md) required a strict improvement on new requests unless the baseline was perfect. Both readers gave the same answers on all 24. The fifth delivery experiment remains unopened. No model ran in the comparison. This result measures intake only.

## What happened

| Requests | Original exact | Candidate exact | Wins / losses | Missing names | Extra names | Difference in points [95% interval] | Total milliseconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 19/36 | 28/36 | 9 / 0 | 22 → 13 | 0 → 0 | +25.0 [+11.1, +38.9] | 5.38 → 7.03 |
| Replays | 1/2 | 2/2 | 1 / 0 | 2 → 0 | 0 → 0 | +50.0 [0.0, +100.0] | 0.92 → 1.14 |
| Controls | 8/10 | 10/10 | 2 / 0 | 2 → 0 | 0 → 0 | +20.0 [0.0, +50.0] | 0.55 → 0.74 |
| Fresh | 14/24 | 14/24 | 0 / 0 | 13 → 13 | 0 → 0 | 0.0 [0.0, 0.0] | 2.06 → 2.57 |

Each pair of counts or timings runs from original to candidate. Exact requires the entire list in order. Each interval resamples paired requests 10,000 times with replacement using seed 37. All observed differences on the fresh set are zero, so every resample also gives zero. This says little about unseen wordings. Timing is one pass through each archive's reader, including Python overhead with imports excluded. There were zero model calls, zero generated tokens and no model charges.

## Where both readers failed

An independent scoring review reproduced all 144 predictions and verified the recorded hashes, timing sums, paired counts and decision. A separate author supplied the [new requests and expected outputs](cases.json). A reviewer checked every request against its label without seeing predictions and found no ambiguity or disagreement. Among the eight requests in each group, both readers matched 8/8 with no outputs, 4/8 with one and 2/8 with two. Thus only 6/16 actual delivery requests had their complete lists recognized. Three matched in part and seven lost every output. No remaining error was due to ordering.

| Row | Requested but missed | What the user said |
| ---: | --- | --- |
| 1 | gaps.md | “put any gaps in coverage in a short note called gaps.md” after a recognized shifts.csv |
| 3 | Saturday shopping.txt | A quoted name separated from the list by “grouped by aisle” |
| 5 | welcome.md, dates.csv | Both destinations in parentheses |
| 8 | results.json, winner.txt | Two noun phrases after an informal request for two things |
| 11 | tour/script.md | “I'd also like” introduces a second output after tour/stops.csv |
| 13 | onboarding/first-day.md | “save it under” follows a request for a checklist |
| 15 | sweets.md, savory.md | A split by category with each file called by name |
| 17 | restock.tsv | A filter and a quantity come before the destination |
| 19 | awards.csv | The first result has a grouping phrase. The second output, Race day/names.txt, survives |
| 24 | friday.txt | “call the new file” follows an instruction to use timings |

## How to verify it

The [first observation](results.json) includes all per-row predictions, scores, omissions, timing and paired counts. The [freeze](freeze.json) identifies both archives, the policy, interpreter, scoring code, inputs and original predictions. The development rows are in [fixture order](../intent/development.json), followed by the [print order](../third-queued-results/case/request.txt), [aprons](../fourth-queued-results/case/request.txt), [controls](../intent/controls.json) and fresh requests. For a reproduction use a full clone with both Git objects and Python 3.12. From the repository root run

```sh
root=$(pwd)
work=$(mktemp -d)
git worktree add --detach "$work/candidate" 714ccd8d93784511f1fc79fcd2f089fba4a37701
(
  cd "$work/candidate" || exit 1
  python3 -m benchmarks.directions "$work/repeat" "$root/plans/allocation/directions-results/cases.json"
)
git worktree remove "$work/candidate"
```

Compare predictions and counts. Clock readings and timestamps will vary. This is a replay of public data. The earlier classifier’s reserved data were never used.

## Decision and follow-up

The scored revision and its regression cases remain in Git. The production files and user guide match 5c39906 byte for byte. The comparison, score checks, board fixture repair and independent observer gate remain. The [regression test](../../../tests/test_directions.py) checks the original result against the decision rule and verifies that the tie fails. Reproduce the candidate tests at the archived revision, since they exercise deliberately unshipped behavior.

A larger vocabulary of special cases improved the examples used to develop it. Here it did nothing for a different author's phrasing. Any later proposal should test how an ordinary planning call can identify intended deliverables and point back to explicit words in the request, with independent path and source checks before granting tools. It would need a new independent set. The next diagnostic asks a separate question about answering from published papers.
