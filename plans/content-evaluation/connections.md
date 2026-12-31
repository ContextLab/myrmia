# Can a note point to another original?

**Yes for lookup. Putting all the extra matches into one answer window lost information.** Open [call 46](http://127.0.0.1:47877/#call/46) and choose **After the run** below the observations. The second finding names a file that did not appear in its quotation. The new lookup shows the original wording in message 5. The recorded writer received the name in a note. This lookup happened later.

## The test

In a closed reading, look for words from each located observation's interpretation that its own quote did not include as a phrase. Stay within the ranges that reader actually saw. At each word in the note, find the longest consecutive match. Keep a phrase of two words or more, or a single word with a digit or underscore. Reject multiple distinct locations. Use Unicode word boundaries, ignore case, spacing and punctuation and discard possible word fragments at internal edges. Do not join across gaps. Preserve the exact bytes and all alternatives for the original quote. A unique location need not support the idea.

In [44 recordings](findings.md) this found 1,387 possible links including 153 into a different entry from the original quote. Some overlap. Only 59 of the 162 located observations from the nine recent non-paper tasks had a different entry available to search. The others could only point to a different passage in the same entry.

Prepare two possible writer messages using the same ceiling as each earlier wide-excerpt message. Preserve all located quotes. In one message add every new link as well. Use the same instructions, add no model remarks and expand by equal distances on either side. Try 0 through 2,816 bytes in 16-byte increments and maximize input tokens without exceeding the ceiling, breaking ties by larger radius. If the initial set itself exceeds the ceiling, record a failure. No new model calls.

Separately, take all 112 verbatim quotes supplied by independent task authors before the study. Compare their locations with the prepared messages. An entire span must be visible in one original excerpt or a literal slice of the recovered request. Partial means positive overlap without full visibility. Two lines have second matches in another Python module. Use only the locations identified in the original reference. The three paper requests are included in fit checks only.

| View | Complete spans | Partial | Absent |
|---|---:|---:|---:|
| Ordinary excerpts O | 82 | 3 | 27 |
| Union of matching quote locations alone Q | 6 | 47 | 59 |
| [All matches with surrounding text I](handoff.md) | 64 | 15 | 33 |
| Earlier wider excerpts X | 80 | 8 | 24 |
| Repacked at the same ceiling R | 80 | 8 | 24 |
| With extra links L | 63 | 23 | 26 |

Q counts only the quoted bytes. Adding the recovered request would raise it by one complete span. R and X covered the same set. L gained one complete span over R and lost 18. Compared with O it gained four and lost 23. Nothing new became fully visible beyond the 90 seen in either O or X. The predeclared goal required a gain via newly linked bytes without losing any previously complete span. The combined message failed this test.

On H2 the new links led to both filenames. The expansion radius fell from 2,816 bytes to 64. The correct filename became visible, but its description ended nine bytes early and a later instruction to exchange two spreads disappeared. A later check found that a radius of 75, outside our planned grid, would have completed the description at the same ceiling. It still missed the instruction. O had a higher budget on this case. These comparisons measure literal coverage. A writer might use other support or make mistakes even with a complete passage.

All 12 recent inputs fit. Before expansion, one of the 32 earlier cases was too large for R and four were too large for L. All four were code requests. [Inspect token costs, link counts and coverage](connections.csv). The older 32 were tested at zero radius only, with an input ceiling of 2,816 tokens. Column names ending in `_min` give zero-radius costs. Elsewhere counts individual links to another entry. The final columns count newly complete locations beyond O, X and R, those intersecting a truly new linked byte, and those doing so via a different source entry.

## Repeat on the recording Mac

Construction uses no answer keys. Scoring is a separate command. Keep the temporary output local as it refers to the saved inputs.

```sh
export PYTHONPATH="$PWD"
s=.benchmarks/content-lab/relationships
d=$(mktemp -d)
python plans/content-evaluation/connections.py "$s" "$d/views"
python plans/content-evaluation/score_connections.py "$s" "$d/views" "$d/scores.json" > "$d/results.csv"
diff -u plans/content-evaluation/connections.csv "$d/results.csv"
```
