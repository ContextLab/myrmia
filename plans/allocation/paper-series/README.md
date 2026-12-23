# Six additional paper questions

[Protocol and reporting criteria](plan.md) · [Prior one-paper result](../reader-capacity/results.md)

The experiment compares four Myrmia configurations and direct Qwen on the same six QASPER training questions. Each submission starts from the original question and its required answer format. Myrmia receives the paper as a file. Direct Qwen receives it inline. No operator answers or repairs any call.

## Collection and checks

Use `python -m unittest tests.test_paper_series tests.test_capacity_trial` for an offline rehearsal with scripted replies. It exercises all 30 assignments, checks refusals to overwrite existing records, and tests interruptions before setup, during later papers and while publishing completion records. The earlier comparison still uses its original order. Its four verified observations replayed unchanged.

The collector `benchmarks.long_papers.paper_series` reserves training positions 32–37. The collection command is single-use on the collection machine. Never retry or remove its series folder. After a terminal record exists, `python -m benchmarks.long_papers.paper_series replay` checks captures offline and prints measurements for verified assignments. An unstarted paper has no observation. A preflight or transport failure ends the series. A verified Myrmia PromptError counts as a caller failure.

Four implementation reviews covered collection. The collector now handles a failed setup after earlier papers, verifies reasoning and cached token totals against service observations and distinguishes an ordinary caller failure from an unexpected error. Dispatch and completion markers become visible only after a complete write. A stop while closing the series can preserve six verified papers. The last review reported no outstanding issues.

The rehearsal tests collector behavior. The live results below use two independent readers and the pinned evaluator.

## What reached the user

**No supported delivery in four verified runs.** Three Myrmia callers got an error. Direct Qwen returned a parseable answer that both independent readers judged unsupported. The fourth Myrmia attempt failed service verification. The study stopped on the first question (QASPER v0.3 training paper 1902.07285). The other 25 assignments never started. All six positions remain reserved. The one observed paper cannot establish a better route, a general success rate or an official benchmark score.

[Measurements and receipt digests](results.json) · [Assessment and walkthrough checks](assessment.md)

The experiment used `qwen4:35b-a3b-dflash2-nvfp4` throughout, context 262,144, effective reasoning none. We used the original benchmark question and format instruction, with no operator intervention. Each Myrmia run had 16 calls and 600 seconds. Direct had one call and 180 seconds with the full paper inline. Direct and the two larger configurations could fit the paper in a single request. The five routes ran in the order below.

| Configuration | Calls | Seconds | Input | Cached input | Generated | Calls left | Caller result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A · 12 KB local | 15 | 77.23 | 29,782 | 4,588 | 2,559 | 1 | No verdict |
| W · 96 KB shared | 6 | 84.58 | 29,627 | 156 | 1,517 | 10 | Invalid decision command |
| D · Direct Qwen | 1 | 33.14 | 12,122 | 16 | 493 | — | Unsupported |
| S · 96 KB local | 10 | 40.17 | 24,518 | 6,863 | 506 | 6 | Repair limit |
| P · 12 KB shared | — | — | — | — | — | — | Interrupted and excluded |

Confirmed deliveries per six assigned cases were 0/6 for every route. This is a lower bound. A, W, D and S each had 0/1 confirmed deliveries among closed runs and five exclusions. P had six exclusions and no closed denominator. The three missing Myrmia returns each scored zero on Answer F1 and Evidence F1. D scored 0.198 and 0.074 respectively. Text-only and full scores matched. No reference media were missing. No closed return was malformed or flagged. Both readers found that the direct reply extended findings to text that the cited survey said had yet to be tested on text. All cited IDs existed.

The S minus A contrast had one pair, zero difference in delivery and both text-only F1 scores, and −37.06 seconds elapsed. Each closed Myrmia route versus D had one pair with zero difference in confirmed delivery, −0.198 Answer F1 and −0.074 Evidence F1. P had no pairs. No contrast reached four pairs for an interval. See the JSON for all signed differences, denominators and exact times.

## Walk through the three failures

On the collection machine, open `.benchmarks/paper-series/review/0/walkthrough.html`. The **Same question** buttons select one of four verified runs. Start with **Original request** and follow **Next**. The private page contains the full paper, exact messages, model replies, effects and user outcomes. The only available download belongs to D.

* **A** passed all five section summaries into a merge. Two length failures preceded an accepted summary. The writer received it and 19 source excerpts. Call 14 returned an unanswerable prediction. The reviewer answered with a note questioning that claim. Myrmia could not parse a verdict. The controller blocks this failure even with a call left.
* **W** accepted a 901-byte section summary on call 3. The child writer on call 4 received it and returned exactly the same text. The child reviewer passed that answer. On call 6 under **Inputs → Files and prior results**, expand **Section summary** and **Child answer**. Follow **Go to call 3** and **Go to call 4**. The root writer saw two identical files, described them as independent analyses and combined a decision command with prose. Myrmia rejected the command and released the review reservation. No user decision or final answer was saved.
* **S** accepted a 19-byte command example as its only section summary. The root writer also received 19 excerpts. After a format failure and a reviewer rejection of an unanswerable prediction, the final revision returned a list command object instead of the required fields. The local format check failed and the two repairs were spent.

The closed runs used 235.13 caller seconds, 96,049 input tokens including 11,623 cached, and 5,075 generated tokens. The local provider charge was zero. Separate reasoning counts were unreported. Caller time excludes setup and the interrupted attempt. The Myrmia service recorded 17 ordinary answers, seven cached turns, six tool turns and one cached tool turn. No incomplete or timed-out generation was recorded in these closed runs. These timing categories do not establish that a requested operation actually ran.

Only A call 6 received extra reader time. It took 8.10 seconds. The old rule would have allowed 12.06 seconds after the observed dispatch loss, the new one 14.47. This provides no live evidence that the change recovered a response. All six W estimates matched the optional balances at send (12, 10, 9, 9, 9, 9). No shared continuation was used on a closed run. W minus S at 96 KB gave one pair, zero difference in the three quality measures and +44.41 seconds. The 12 KB pooling contrast had no pairs.

## Why the study stopped

The P trace contains two calls before the second section reader failed its dedicated-service check. Its reservation was released after about 3.01 seconds. The last metadata observation contains the request kind and URL but neither the model nor an error. The offline check inside the collector tried to read the missing model field and raised `KeyError`. This is distinct from a model timeout or a verified wrong model. The worker log shows no completed metadata GET between the first reader reply and the failure. The after-check succeeded, the private worker shut down and the listener closed. The partial attempt remains ungraded.

The metadata wait is at most three seconds. The observer checks socket ownership before sending a GET and can wait up to five seconds on that check. An incomplete observation could outlive the caller. The available record does not isolate the slow operation. A [delayed local fixture](observer.md) reproduced both variants. The updated observer retains the failure stage without accepting a late result. Keep the previous attempts intact. Separately investigate why placeholder text can pass a reader check and why a note in place of a verdict ends a run with calls left.

## Reproduction

Use `python -m unittest tests.test_series_report tests.test_capacity_report tests.test_paper_series` for offline fixtures. The actual data and reviews stay private. On the collection machine, `python -m benchmarks.long_papers.series_report prepare` checks the saved packet against the replay. The two blinded readers saved separate decisions before scoring. Run `python -m benchmarks.long_papers.series_report score` to rebuild the walkthrough and emit the public JSON. Compare it byte for byte with results.json. Use `python -m tests.capacity_browser series` with Playwright and Chromium for the 390 and 1280 pixel checks. The previous reader remains available with no argument.
