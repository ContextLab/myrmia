# Did the extra words help?

**No measurable net improvement on the messages we changed.** On 30 pairs Qwen met 60% of the requirements either way. Complete answers fell from seven to six. The small overall improvement came entirely from the ten pairs with identical inputs. We kept the ordinary writer. This leaves the goal of matching the same model with the whole input open.

[Step through all 100 calls on the recording Mac](http://127.0.0.1:47882/#summary) · [Plan](keep-writing.md) · [Call log](keep-calls.csv) · [Both votes](keep-votes.csv) · [Earlier grades](fresh-votes.csv) · [What the other answers knew](complement-results.md)

## Start with the Blue Pearl

[Call 46](http://127.0.0.1:47882/#call/46) received the missing scene and correctly explained that Inga could row thanks to the Blue Pearl. Both reviewers gave it all four required points. They still rejected the answer. It used an explanation about an earlier piglet trick as evidence about the burning oil. The [other reading](http://127.0.0.1:47882/#call/48) received just the short clause naming the Blue Pearl. It ignored it. The readings also differ elsewhere, so this cannot isolate the effect of the length of that passage.

Both expanded answers now explained that oil burns regardless of the quality of advice. Both ordinary prompts already had the oil. Even the discarded [first](http://127.0.0.1:47882/#call/43) and [second](http://127.0.0.1:47882/#call/49) ordinary fragments made that point before hitting the output limit. Each writer restarted from scratch. That repeated improvement cannot be attributed to essential new evidence.

[Call 83](http://127.0.0.1:47882/#call/83) shows a repeated loss. The answer used a test score in a development comparison. The earlier material distinguished the two. In [another paper](http://127.0.0.1:47882/#call/64) Qwen recovered the counts it needed from added words, then cited a byte offset as if it were the paper's paragraph number. The excerpt omitted the original paragraph label.

## What was measured

Two separate readings per request came from the [longer study](fresh-results.md). We reused the reader's work before its first draft. Qwen wrote four new answers per request in a fixed, balanced order. A and C repeated the original prompts of B and O. D and E used the corresponding messages after [restoring excerpts](keep-clues-results.md). Each call had only its own message. There were no outside interventions. All 100 exchanges verified against the original messages and replayed after closure. The calls used 284,983 input and 38,464 output tokens.

Twenty of 80 attempts stopped at 512 tokens and restarted at 1,024. [Call 92](http://127.0.0.1:47882/#call/92) on Python Counter addition hit the second limit. Its ordinary answer C5-C counts as a failure. All other attempts finished. The comparison is ineligible for advancement even before looking at gains. Across the previous 40 short answers and these 80, only this one attempt failed to finish. Raising the output limit alone would leave most errors untouched.

Twenty fresh reviewers each took one to three requests. Two different reviewers per request read the complete original material and up to six anonymous answers including B and O. They evaluated identical replies once. Both had to pass each point. All 40 reviews were locked before decoding. Every request was gradable. Six fresh reviewers examined all 23 changed pairs that gained or lost credit. Three gains used essential new evidence. They were the [Blue Pearl](http://127.0.0.1:47882/#call/46), the [paper counts](http://127.0.0.1:47882/#call/64) and [Inez’s print](http://127.0.0.1:47882/#call/99). In the last example Qwen applied the new vote reserving one copy for Inez, then skipped two neighbors. The [other expanded reading](http://127.0.0.1:47882/#call/98) lost the same point despite seeing that vote. No newly supported gain repeated on both readings. Open **Why the scores changed** for each inspection.

| Pairs | Required parts | Complete | Substantively correct |
|---|---:|---:|---:|
| All 40 | 67.50% → 68.75% | 11 → 12 | 13 → 13 |
| 30 changed | 60% → 60% | 7 → 6 | 7 → 6 |
| 10 identical | 90% → 95% | 4 → 6 | 6 → 7 |
| 15 changed with missing selections restored | 70.56% → 60.56% | 5 → 4 | 5 → 4 |
| 15 other changes | 49.44% → 59.44% | 2 → 2 | 2 → 2 |

The first column of results averages the fraction passed per answer. Each request has two pairs. For subsets, every included pair has equal weight. The last two rows divide the changed pairs. These groups differ in difficulty. The identical messages measure how much repeated writing can vary with the same seed and settings.

| 95% paired difference intervals in percentage points | Parts | Complete | Substantive |
|---|---:|---:|---:|
| All | −6.67 to +8.75 | −12.50 to +17.50 | −15 to +15 |
| Changed | −9.44 to +10.34 | −21.21 to +16.67 | −21.21 to +16.67 |
| Identical | 0 to +14.29 | 0 to +41.67 | 0 to +28.57 |

We resampled whole requests within each family 20,000 times. Fifteen draws had no identical pair and were omitted only from that interval. The overall and changed intervals leave room for harm or benefit.

## What changed on each request

Ordinary to expanded. Numbers denote individual requirements. C is complete and S is substantive. A dot means no change. B and O identify the two underlying readings. A plus or minus indicates credit gained or lost.

| Request | B | O |
|---|---|---|
| B1 | · | · |
| B2 | −1 | +2 |
| B3 | +2 −1 −3 | +1 +2 +4 |
| B4 | +1 | · |
| B5 | +2 | · |
| C1 | +3 +C +S | · |
| C2 | −1 | +2 |
| C3 | · | −1 |
| C4 | −C −S | · |
| C5 | −2 | +1 +3 |
| H1 | −2 | +3 |
| H2 | +C +S | +C +S |
| H3 | +2 | +4 +C +S |
| H4 | · | · |
| H5 | +2 | −2 |
| P1 | −1 −2 −C −S | · |
| P2 | +C | · |
| P3 | · | · |
| P4 | · | +1 |
| P5 | −1 −C −S | −1 −C −S |

Three pairs with identical messages differed, all with gains, on H3-B, H3-O and P2-B. H2 gained both complete answers without adding any required points. P5 lost the answer on both readings. Among the two non-paper requirements that received newly marked text twice, B3 part 4 was the only one missed by both finished controls. C5 part 3 had a missing control and the other passed. The repeated B3 gain was on part 2.

The fresh reviewers gave the original B and O answers 63.75% of parts, 10 complete and 11 substantive, compared with the earlier 66.25%, 12 and 13. Credit changed on P1-B (part 2 and both overall grades), P1-O (part 2), B1-B (part 1), B1-O (part 2), B2-B (part 2) and H3-O (both overall grades). B4-B and P3-B also changed individual votes without a change in credit. Both sets of votes stand. In the earlier whole-input comparison, 14 of 60 passed completely, 16 on substance and 69.44% of parts passed. At least two whole attempts passed H1 part 2, C2 part 3, H5 part 3 and P5 part 1 that both expanded attempts missed. On P5 they also passed both overall measures. These earlier judgments were separate.

The five published QASPER training questions give another view. Native mean answer F1 was 0.0592 ordinary and 0.1768 expanded. Evidence F1 including all reference types was 0.1400 and 0.2133. Text-only evidence F1 was 0.1833 and 0.2400. Two ordinary and one expanded answer had malformed presentation. A small training subset cannot establish benchmark performance.

## Reproduce

From this directory run `python3 -B keep_scores.py keep-votes.csv` and `python3 -B compare_keep.py keep-votes.csv`. The first uses [the frozen coverage](keep-clues.csv) and reproduces all intervals, missing answers, gains and losses. The second checks the earlier grades and opportunity counts. [Tests](test_keep_scores.py) include extra requirements, missing controls and changes to pair assignments.

Large recordings stay on the original Mac. Use `Open Writing Pairs.command` in `.benchmarks/content-lab/relationships` for the local viewer. The [viewer](report/retained.py) verifies the seals, reads the actual exchanges and checks the earlier sources. Its [browser test](report/check_retained.py) compares all calls, 1,018 excerpt ranges, 101 additions and 40 pairs of answers and reviews. It uses a separate temporary store and a simulated response to a visitor question. Notes and actual later questions in the viewer stay separate from the study.
