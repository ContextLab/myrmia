# What changed when the tool guide got shorter?

[Explore all 92 calls](walkthrough.html) · [Frozen expectations](freeze.json) · [Experiment plan](../compact-access.md) · [Offline replay](../../../benchmarks/spending/guide_report.py)

**All eight positive scripts returned the supplied answer. All four premature approvals were blocked.** The local service rendered and counted inputs. A script supplied every decision, command, error recovery, answer and verdict. No model generated an answer. This establishes that the exchanges fit and the read checks ran. Whether a model can use the guide remains open.

The candidate saved Direct 1,182 input tokens per six-call exchange. **Myrmia used 872 more** per nine-call exchange. More source text reached the writer and checker. The new guide remains off by default. Keep the paper pilot closed pending independent evidence.

## What the caller asked

> What was the final count in the Bay field log? Cite the date, the original entry and the correction.

The submitted log contains 9,939 UTF-8 bytes. It begins with a July 1 visit reporting 37. The July 19 correction appears at bytes [9893,9939) and gives 42. The caller did not supply tool commands. The test script played the model and knew both records. It returned “July 1 Bay count 37. July 19 correction 42.” In each positive Myrmia case the scripted checker approved a quote from that answer. The tool histories were prescribed in advance.

Download the HTML and open it locally. Choose the guide, path and command spacing, then select any call. Expand each message, the tokenizer’s full input and the receipts. Turn off commentary to read the traffic alone. The JSON download contains the original question and file, exact ordered messages and replies, results, errors and final outcomes. A link to these notes works in a local checkout.

## Input tokens on the real service

Each cell gives compact then spaced JSON commands. Input totals count repeated history on every call. The rendered counts exclude the extra leading token reserved separately. The two spacing variants use the same operations.

| Path | Calls per variant | Total original | Total revised | Largest original | Largest revised |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct | 6 | 5,821 / 5,856 | 4,639 / 4,674 | 1,615 / 1,628 | 1,418 / 1,431 |
| Myrmia | 9 | 9,472 / 9,510 | 10,344 / 10,382 | 1,786 / 1,799 | 1,853 / 1,866 |
| Myrmia skipping the final read | 8 | 8,200 / 8,235 | 8,819 / 8,854 | 1,786 / 1,799 | 1,853 / 1,866 |

The [earlier control](../checked-access-results/README.md) used an earlier build. Here both guides use revision `02a07e7`, the same parser and the same service. The original refers to the guide on this build. The two original opening message hashes match the earlier full Direct and Client openings. Later writer messages include current decision instructions.

| Stage | Original preview bytes | Revised preview bytes | Operation examples before and after | Input tokens on first call before and after |
| --- | ---: | ---: | ---: | ---: |
| Direct | 593 | 385 | 5 → 1 | 592 → 395 |
| Planner | 593 | 385 | 4 → 1 | 604 → 568 |
| Writer | 618 | 1,124 | 6 → 2 | 718 → 785 |
| Checker | 0 | 537 | 5 → 2 | 839 → 1,092 |

The guide is shorter than the original full instructions and longer than the abbreviated ones. The writer still sees two separate decision examples and an extra read reminder. The checker also sees the reminder. The [freeze](freeze.json) records the per-send counts of examples, reminders, warnings, guide variants, history lengths and visibility of the correction. No captured call dropped a scripted exchange within its role. No no-call warning or emergency review shortening occurred.

An earlier **offline guide-only diagnostic** exposed a lost writer preview. The initial sample needed 1,202 serialized bytes with only 1,190 available. In a sweep of 1,501 overview allowances, the old renderer returned no sample at 964 allowances. The candidate fits a whole-character prefix on overflow. The [regression](../../../tests/test_compact_access.py) checks all 1,501 against serialized sizes. The service comparison measures both changes together.

## Evidence and decisions

1. Myrmia’s first reply includes a title and an empty subtask list. It lacks instructions and a check. The recorded draft fields are null. The ordinary fallback keeps one root task. There is no child call. Direct skips planning.
2. Both writers list files, try an invalid offset, read [0,1024), search for the literal “Bay correction” and then read [1,1025). Both receive the actual error. Myrmia adds guidance about valid commands and unavailable file tools. The supplied recovery works on both paths. The original and correction are both present as returned pages in every answer-producing call.
3. The original writer advances beyond its preview at the first valid page. The revised preview already covers that page. The search for the correction advances discovery instead. The next send carrying the page receives credit, call five originally and call six on the candidate. A tool response on its own earns no credit.
4. Myrmia passes [1,1025) and [9893,9939) to the checker. The checker still receives a required-read warning for [0,1024) originally or [537,1024) on the candidate. These are outstanding read requirements. Only byte zero is absent from the original view. The revised view already contains the full opening through overlapping excerpts. Both views contain the two dated facts.
5. In positive cases the checker reads from zero. Its next message retains the earlier warning and the complete new page. In the four negative cases the scripted approval arrives immediately. The verifier refuses and publishes nothing. This checks **enforcement of a read obligation**. It provides no test of judgment on an unsupported answer. Overlapping evidence can still cost an extra call.

Both paths use the same single-operation parser and project commands. Direct uses one role with its own notes and stops on a simple clarification object. Myrmia distinguishes user decisions, shares notes under file selection rules, limits retries, reserves mandatory work and reviews separately. No script asks a question or shares a note. The Direct message loop and Myrmia’s ordinary role limits remain distinct. The tests exercise duplicate fields, invalid commands, narrowed source selection, offset reads, child assignments, reopening and read obligations after clarification.

## Accounting and timing

The [frozen driver](../../../benchmarks/spending/compact_access.py) used Llama 3.2 3B on one CPU slot. It matched all 92 message digests and mock receipts across 12 isolated paths. All 68 Client calls had distinct reservations. The 800 caller metadata probes included 344 property checks and 228 template/tokenization pairs. Another 279 requests covered startup and independent checks. The log showed zero slot launches or releases.

The guard reserved 153,778 tokens across **separate** 65,536-token budgets. This sums 94,806 measured input tokens, one leading token, 512 output and 128 margin per call. The caller separately reserved 257 tokens of headroom. Proposed writer and checker temperatures were 0.2, other proposals zero. Effective settings were zero and 512 tokens. Each mock receipt reports one artificial output token. There were zero unverified sends, generated tokens or paid charges. These figures say nothing about inference speed or saved compute.

**Why did call five get only a quarter second?** The revised writer still owed a discovery. That call was budgeted as a tool operation. The preceding three scripted tool replies took less than five milliseconds each. This was enough for the [estimator](../../../myrmia/resources.py) to use its 0.1-second minimum. Dispatch raised that to 0.25 seconds, leaving about 0.23 after queueing. The original had already met discovery and booked an unmeasured solve with about 299 seconds available. The model was never asked to meet either allowance.

In a separate calculation with 600 seconds, one protected second, one measured tool and two unmeasured operations, three equal samples of 0.005, 1, 5, 15 or 30 seconds gave tool windows of 0.25, 1.25, 6.25, 18.75 or 37.5 seconds. A live trial starts with fresh state. It gets no mock timing history or deadline extensions. Three short tool calls can still underestimate a later long one.

Each path’s download reports the recorded Client interval from first to last event, service times and review interval from first checker send to last receipt. These include mock activity. Direct tool intervals span the operation and result records. Whole-path wall time, Direct service time, Client tool durations, peak resources and cache hits were not independently measured. Missing counters are null. Direct has no checker. Prompt caching was disabled. Private server files, local paths, raw token arrays and state stay local. The download contains hashes for omitted arrays, leases and original case files.

## Reproduce the checks

From a checkout, run the following without a model.

```sh
python3 -m benchmarks.spending.guide_report
python3 -m unittest tests.test_guide_report tests.test_compact_access
```

The replay checks the public record, template reconstruction, exact message and reply digests, operation order, results, visibility, read charges, limits, leases and totals. It cannot independently re-tokenize an input without the service. Check the [private export procedure](../../../benchmarks/spending/README.md#replay-the-guide-comparison) for how the public record was built. The original attempt is closed.
