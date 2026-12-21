# Can Myrmia preserve matching records and recheck a misquoted approval?

[Reviewed plan](../evidence-recovery.md) · [Previous GPU outcomes](../gpu-results/README.md) · [Allocation work](../README.md)

## What reached the user

**Neither new request produced a fully correct delivery.** The first returned a message with an incorrect comparison. The second stopped after the checker identified a real error. Both runs used local Qwen4 35B A3B DFlash2 NVFP4 on Ollama. The [call measurements](observations.json) are from revision `dcc604a`. The questions differ from the previous GPU trials. These results do not measure an accuracy change.

| First request | Public outcome | Calls | Seconds | Input tokens | Generated tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| Plant swap | Returned, incorrect | 3 of 16 | 13.37 | 3,650 | 210 |
| Tote sale | PromptError, no delivery | 16 of 16 | 75.64 | 41,487 | 2,729 |

The [plan](../evidence-recovery.md) carried forward the [GPU protocol](../gpu-delivery.md) with two fresh independent assignments. Each ran once in fresh Client state, with automatic planning, sole-model mode, a ten-minute deadline and no operator repair. The launcher froze the revision, questions, sources, grading keys and checksums. Keys were withheld. It saved the public outcome before reading the trace. Independent reviewers assessed delivery and internal work separately. All 19 calls have matching model receipts and usage, with normal stops, no timeout, no remaining reservations and zero estimated external charges. Separate reasoning counts were unavailable. The original requests, attachments, visible messages and outcomes are in the local walkthrough at `.benchmarks/evidence-recovery/report/index.html`.

### Plant swap

The planner responded with a list object without the required tool prefix. No list operation followed. Myrmia used the original request with all three files in the writer and checker prompts. The message correctly reported 130 pots, eight tables and one to borrow. It also claimed the correction left demand unchanged. Two tables hold 36 pots. Going from 38 herbs to 35 reduced total demand from nine tables to eight, and borrowing from two to one. The checker approved a literal quote about duplicated pots without catching the wrong comparison. Thirteen spare calls could not help once the checker approved.

### Tote sale

Five planning calls requested individual row lookups. No usable draft followed. Six readers covered all 36,659 bytes. Three merges preserved the positive matches from both split tables and produced a correct intermediate table. The writer and checker both saw that table, all twelve requested source rows, the headers and the late correction. The original sentence explaining how to deduct rejects was missing from both final prompts, although the desk note reader had summarized it. The writer used subtraction but changed the correct 15 to 16, explicitly writing that 16 minus one equals 16. It invented a surplus. The checker correctly rejected both errors. The user received only an error about insufficient calls for repair with all required checks.

Neither run triggered the new quote path. A substantive rejection requires another writing call and another check. With this same eleven-call document route and a ceiling of sixteen, **at most three planning calls** would have left two for that pair. The existing allocator protected the required eleven and spent the other five on planning. This calculation concerns capacity only. It cannot predict a successful repair or guarantee the same route with fewer planning calls. The next allocation experiment should compare a protected repair pair against the current policy on fresh matched requests, measuring lost planning information as well as delivered correctness.

### Follow-up after capture

The selection fix after `dcc604a` uses the selected column names to rank rules in prose and avoids joining adjacent table rows into unrelated snippets. A quoted multiline cell cannot enter the fallback as a fragment. Offline replay now includes the deduction sentence, the correction, hold and release instructions and all twelve rows in 3,161 bytes. Rivermill keeps its rows, correction and thresholds in 3,170 bytes. In separate scripted Client tests with planning disabled and intentionally uninformative summaries, both the first writer and first checker received the required rows and rules on both inputs. This checked the prompt contents only. Neither user trial was repeated or regraded.

## What the controlled tests establish

A merge now asks for positive matches from all children when space permits. Independently, the writer and checker can receive original matching rows, headers and updates. If a plain first local approval supplies the required number of quotes but one does not occur verbatim in the answer, Myrmia can request one more review on the same attempt. A bare approval or too few quotes do not trigger it. The model must check the original answer independently. The ledger still protects required work. No approval is repaired by editing model text.

| Excerpt allowance | Test inputs | Complete table rows before → after | Whole updates before → after | Complete cases before → after |
| --- | --- | ---: | ---: | ---: |
| 3,200 bytes | Rivermill | 5 → 15 of 15 | 0 → 1 of 1 | 0 → 1 of 1 |
| 3,200 bytes | 24 generated | 145 → 240 of 240 | 1 → 120 of 120 | 0 → 24 of 24 |
| 960 bytes | Rivermill | 4 → 5 of 15 | 0 → 1 of 1 | 0 → 0 of 1 |
| 960 bytes | 24 generated | 130 → 96 of 240 | 1 → 120 of 120 | 0 → 0 of 24 |

The [offline experiment](../../../benchmarks/spending/record_coverage.py) counts intact target lines in selected text, independently of how a model uses them. Each generated case names five IDs. Two shuffled tables contain 120 rows each and 120 notes supply updates. Run `PYTHONPATH=. python3 benchmarks/spending/record_coverage.py` in the checkout. For the baseline, point `PYTHONPATH` at an isolated export of the package from `84dfa3f`. Rivermill uses the private original. At 960 bytes the preference for corrections displaced 34 previously counted rows in aggregate. No small-budget case fit every requested line.

The six diagnostic calls described in the plan tested prompt sensitivity on earlier inputs. The implemented review request also removes the earlier verdict and asks for body evidence. The diagnostics used different review wording. They cannot validate the final retry. Scripted Client tests verify a charged recheck with 13 spare calls, a blocked approval without spare calls, a context too small for the full reply allowance, a heading-only approval, a timeout and restart on either side of the receipt. A deliberately lossy merge tests whether original evidence still reaches the writer and checker.

The Rivermill selection at 3,200 bytes also retained the Print and PDF requirement and both pixel thresholds. Review found two further ways to lose material at selection time. Removing all ID-like rows could hide an unrelated rule dated Jan-2025. The table filter now targets related IDs and a test checks the rule survives. When only the column heading said “Corrected width”, a crowded example retained six of sixteen corrections. Giving that header weight kept all sixteen under the same 960-byte limit.

These are heuristics. An unlabeled amendment can still look like a normal row. A short plain title can resemble an answer, and a correct quotation can appear in an incorrect answer. The retry checks for common heading formats and Markdown table headers. It cannot certify factual correctness.

## Regression checks

All 1,973 discovered test methods had passing results across split runs, optional environments and targeted reruns. The initial split run failed three subcases of the same archived replay. Each archive stops at a nonliteral quote. The new code requested a fourth call for which there is no historical response. The revised test checks both the original three-call sequence with no spare and a separate simulated timeout on the extra call at the default budget. It preserves every recorded response. No simulated response counts as a live success. The final focused run passed 89 tests. Lint, formatting, strict documentation, browser checks, wheel and source installation checks passed.
