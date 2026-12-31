# Did searching for repeated phrases recover the missing connection?

**No. Keep the ordinary reader.** The search exposed more recurring words in distant places, but complete reference passages fell from 82 to 80 in the earlier reading and from 83 to 78 in the later one. It displaced useful conversation history on both attempts. There was no new passage missing in both controls that it delivered in full on both attempts.

[Selection plan](recurrence.md) · [Implementation](recurrence.py) · [Counts by request](recurrence-results.csv) · [Each source location](recurrence-locations.csv)

## What reached the final message

These are offline reconstructions using the two completed ordinary readings B and O from the [review by part](retention-results.md). We checked the actual earlier requests to the model and used the saved replies, without asking it any new questions. All 24 original writer messages and ranges matched. We changed how Myrmia selected excerpts under the same input ceiling of 2,816 tokens. No writer saw either experimental message.

| Complete passages | B ordinary | B word search | B recurring | O ordinary | O word search | O recurring |
|---|---:|---:|---:|---:|---:|---:|
| Books, 34 | 26 | 24 | 26 | 26 | 25 | 26 |
| Code, 48 | 29 | 30 | 30 | 28 | 26 | 27 |
| History, 30 | 27 | 24 | 24 | 29 | 24 | 25 |
| All, 112 | 82 | 78 | 80 | 83 | 75 | 78 |
| Partial | 3 | 4 | 3 | 4 | 3 | 3 |
| Missing | 27 | 30 | 29 | 25 | 34 | 31 |

The recurring search added six full passages and lost eight in B. It added six and lost eleven in O. Word search added three and lost seven in B, then added four and lost twelve in O. The three pasted papers kept all three labeled evidence paragraphs in every method. These counts protect particular passages. A different passage could supply the same information.

The [Magic Picture example on the recording Mac](http://127.0.0.1:47878/#parts/b3) prompted the test. Both ordinary selections missed the passages starting at bytes 20,340 and 20,572. The repeated-term search reserved the same three windows on both attempts, starting at 15,119, 720 and 22,679. It still missed both passages. It also dropped the passage at 8,839 that says the Picture was gone in the other story. A selection can contain more repeated words while giving the writer less of the comparison it needs.

## How to check

In the case table, repeated counts words and word pairs shown in at least two different regions after the exclusions in the plan. A term counts once per request. In the nine non-paper requests that count rose from 269 to 292 for B and 269 to 290 for O. Added counts selected windows, changed compares the actual message with ordinary, allowed and spent use the marginal token cost of labeled ranges. Gains and losses compare each alternative to ordinary selection.

In the location table, start and end are zero-based UTF-8 byte positions with the end excluded. Full requires one uninterrupted original excerpt, recovered slice or intact request that contains the target. Reserve measures coverage by the recurring search's added windows alone. Link types identify overlapping links, including ordinary selections, whether or not they were necessary. The request and edges can also supply words. A label alone cannot count as paper evidence.

Run `PYTHONPATH=. python3 plans/content-evaluation/test_recurrence.py` to check overlapping windows, duplicate documents, input order, UTF-8 offsets, limited room and range merging. The sealed replays, original sources and separate scoring program remain on the recording Mac under `.benchmarks/content-lab/relationships/recurrence`. Keep the unassisted answer question separate from this coverage test.
