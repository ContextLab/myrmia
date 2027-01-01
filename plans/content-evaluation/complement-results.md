# Was a better answer available?

Often. If we knew the grades in advance and could choose one of four ordinary answers, we could reach 84.58% on required parts and nine complete answers out of twenty. **Myrmia does not know which to choose.** The four ordinary answers averaged 65.63% and 5.25 complete answers per twenty. This is enough of a difference to test whether Qwen can tell which answers are better.

[Plan](complement.md) · [Code](complement.py) · [Ordinary and expanded votes](keep-votes.csv) · [Earlier whole votes](fresh-votes.csv) · [Recordings](http://127.0.0.1:47882/#summary)

## Two different limits

For each request we chose the single answer with the most correct parts. Ties preferred a complete answer, then a substantively correct one. Separately we credited a part if any answer passed it, even if that involved mixing replies. Both calculations use knowledge of the grades. Neither makes any new model calls.

| Answers available | Single choice, mean parts | Complete | Substantive | Parts anywhere | Mean pooled parts | All parts somewhere |
|---|---:|---:|---:|---:|---:|---:|
| B O · two original readings | 76.25% | 8 | 8 | 46/59 | 76.25% | 10 |
| A C · repeat writers | 79.17% | 6 | 7 | 46/59 | 79.17% | 10 |
| All four ordinary | 84.58% | 9 | 9 | 51/59 | 86.25% | 14 |
| D E · expanded | 80.42% | 9 | 9 | 48/59 | 80.42% | 10 |
| U V W · earlier whole input | 85% | 7 | 7 | 50/59 | 85% | 13 |

The number of attempts, evidence, and grading rounds differ. The earlier whole-input votes are descriptive. Correctly covering each required part somewhere still permits a material extra error, a contradiction or a formatting failure. The pooled percentages give every request equal weight. The counts out of 59 give every requirement equal weight.

The perfect single choice among four ordinary replies improved on their mean by 18.96 points for parts, 18.75 for complete answers and 15 for substance. Relative to the best fixed column on each measure, the improvements were 11.67, 15 and 10 points. Fifteen requests varied in passed part count. Excluding the entire C5 request with a missing repeat, 14 still varied and improvements over the mean were 17.32, 19.74 and 15.79 points. Both comparisons pass the [development criteria](complement.md#how-to-decide). Six earlier answers had credit changes under [fresh grading](keep-writing-results.md#what-changed-on-each-request).

## What no choice could fix

Eight requirements failed on all four ordinary answers. The earlier process reviewers judged the evidence sufficient on both readings for B2 part 2, C2 part 3 and C3 part 2, on one for B4 part 1 and H5 part 3, and neither for B3 part 4 and B4 parts 2 and 3. At least two earlier whole answers passed C2 part 3, B3 part 4 and H5 part 3. Those three still need work even with a perfect choice.

Run `python3 -B complement.py keep-votes.csv` in this directory. It reports the decisions and the missing requirements. The sufficiency judgments stay with the original process reviews on the recording Mac.
