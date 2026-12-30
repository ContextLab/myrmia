# Did revising a draft improve the answer?

[Read the plan](revision.md) for the methods and decision rules.

**We rejected both versions.** [Open the 666 calls](http://127.0.0.1:47876/#summary) or [inspect the case table](revision-results.csv). No answer improved from a failure to a pass during the second pass. One correct answer became wrong. Ordinary Myrmia matched both whole runs in total substance passes, and matched the repeat on exactly the same four requests. Only the primary whole run solved C1. Neither whole run nor ordinary Myrmia passed a book or conversation task. This is weak performance across the board. It leaves the quality goal open.

| Method | Finished | Complete | Substance | Calls through endpoint |
| --- | ---: | ---: | ---: | ---: |
| Ordinary Myrmia (O) | 11 | 4 | 4 | 129 |
| Neighbors (A) | 9 | 1 | 1 | 180 including recovery |
| All pairs (P) | 7 | 0 | 0 | 500 including A |
| Primary whole (W) | 12 | 2 | 4 | 18 |
| Repeated whole (W2) | 12 | 4 | 4 | 19 |

Each column of votes in the CSV gives one letter per judge. P means complete, T means presentation alone failed and F means failure. A blank first-pass call means the run stopped before that answer was available. Missing and above_1024 identify affected methods. The two allowance analyses agreed. Only C3-W2 and the later part of P3-P asked for more than 1,024 output tokens. Neither passed. The restricted repeat had 11 eligible answers. P2-A split on substance. No other pair of graders disagreed. A separate reviewer noted a timing qualification in C2-A even though both graders accepted it. The graders also accepted the P1 whole answers despite imprecise terminology. We kept the original grades.

All three paper answers passed on substance under O, W and W2. O and W2 also passed C2. W passed C1 instead. The only presentation failures among these successes were P1 and P3 under W. The adjacent answer passed C2 alone, so it gained C2 over W, lost C1 to W and lost all three papers to each comparator. The second pass lost every comparator success including C2 against A.

Reviewers judged eight tasks to require connecting nonadjacent evidence. Four reached both endpoints (C2 and H1 through H3). Only H2 showed a supported correction that survived to the final answer. It still failed.

### Three places to look

- **An answer got worse.** [Call 351](http://127.0.0.1:47876/#call/351) finished a useful explanation of a Python queue. [Call 389](http://127.0.0.1:47876/#call/389) attributed the thread queue's counter and condition variable to the process queue. The last call kept that error. On [C1](http://127.0.0.1:47876/#case/c1) the final 40 drafts were identical, including the same incorrect prediction about a proposed patch.
- **Evidence disappeared.** [Call 444](http://127.0.0.1:47876/#call/444) identified both surrounding sentences and cited E11. [Call 447](http://127.0.0.1:47876/#call/447) dropped them. [Call 448](http://127.0.0.1:47876/#call/448) said “Unanswerable.” The program still had the original text. The draft no longer carried its finding. [Call 476](http://127.0.0.1:47876/#call/476) later returned 1,773 tokens. That complete draft was too large for the next reading.
- **One connection improved.** [Call 422](http://127.0.0.1:47876/#call/422) restored the observation about a green strip separating two marks but still named the old willow photo. [Call 425](http://127.0.0.1:47876/#call/425) paired the observation with the correct hazel photo. The final caption kept the old fold and obsolete page numbers. No supported whole-answer gain qualified.

### Accounting

All three book runs stopped before finishing the neighboring pairs. C3 stopped during distant pairs. These four reached the output limit again after a retry. In [B1](http://127.0.0.1:47876/#call/103) the first five completed drafts took 355, 450, 499, 822 and 883 tokens. The next update exhausted both 512 and 1,024. P3 is the fifth unfinished case described above. The ordinary reader also exhausted both allowances on C3. No clipped reply became a draft.

The two passes used 53 calls to recover instructions and 447 to revise. The latter produced 333 accepted updates. Of these, 12 started a draft, 165 changed it, 129 repeated its text and 27 explicitly kept it. The 108 original pieces covered 288,607 bytes by occurrence. Revision calls received 103 pieces covering 279,513 distinct bytes by occurrence. Five pieces never reached a revision call because the book runs stopped early. Separate instruction recovery also read the pasted book message. Across all requests, 337 of 439 scheduled pairs started. Each attempted pair reopened exact source text. Failed sequences count in the results even when scheduled pairs never ran.

The 12 full inputs measured 5,143 to 7,103 tokens. All 666 physical calls replayed. The provider reported 1,450,746 input tokens and 229,585 output tokens. The largest short input plus requested output was 3,888. All input counts were 23 above local measurements. There were 138 length stops and 133 automatic retries. Model time was about 62 minutes of 3 hours 32 minutes elapsed. About 94 minutes went to capacity waits. The same Qwen files and Ollama 0.40.26 served all methods. Identical whole prompts yielded identical final text only on P2. On 10 of 12 chronologically later whole runs the provider reported using cached input for all but one to four tokens on the first attempt. The repeats are dependent. We cannot attribute the different replies to the cache.

The three QASPER training papers are also scored using the published evaluator with all evidence. Unparseable predictions count as missing. Columns give means across all three. The independent readers also checked answers against the paper itself.

| Method | Answer F1 | Evidence F1 | Missing |
| --- | ---: | ---: | ---: |
| Ordinary | 0.350 | 0.562 | 0 |
| Neighbors | 0.022 | 0 | 2 |
| All pairs | 0 | 0 | 3 |
| Whole | 0.111 | 0.333 | 2 |
| Repeat | 0.298 | 0.750 | 0 |

The local archive keeps private originals, full transcripts, code, simulated tests, replay and judgments separately. The CSV and this account contain no private input bundle. See [launching the local report](README.md#local-recordings).
