# How long should a reader wait after a planner timeout?

[Reviewed plan](../cold-service.md) · [Previous submission](../tree-results/README.md) · [Timing data and comparisons](observations.json) · [Replay](../../../benchmarks/spending/cold_service.py)

**Decision.** Give a first document reader a separate, bounded wait after its own planner times out on a single local slot. Recalculate the remaining work once it acquires the slot. Show how expensive prompt processing may be, but leave planner selection and answer limits alone. We have evidence of delayed slot release and a working recovery path. We have no new evidence of better answers or improved delivery on real tasks. Stage 1 stays open.

## What we actually observed

The previous ordinary submission timed out during planning at about 54.45 seconds. It released an unsent reader reservation after about 45.49 seconds. We do not know when that slot became idle. We kept the run intact.

We measured the local server directly with generated text on revision `2cb0faa`. This was a separate experiment with one process on an Apple M2 Max, CPU only, eight threads, Qwen4-35B-A3B-Q4_K_M, one 32,768-token slot, no warmup and no prompt caching. The [protocol](../cold-service.md) describes the limits. The script, payloads, server and model were hashed before measurement. Times use a monotonic clock. The short output limit isolates input work.

| Probe | Message content | Result |
| --- | ---: | --- |
| Oak, first after load | 5,900 bytes | 29.027 s processing the prompt, 29.529 s total |
| Bay, same process | 5,900 bytes | 28.795 s processing the prompt, 29.460 s total |
| Cedar | 13,390 bytes | Client timeout at 5.001 s. Slot still busy 31.054 s later |
| Elm | 5,900 bytes | Interrupted during the send when work paused. No measured outcome at the planned 54.45 s limit |
| Iris | — | Final short control never started |

Both replies used 1,834 uncached input tokens and exhausted eight generated tokens without a visible answer. Two different inputs on one process cannot establish a cold-start penalty or a time for a complete plan. Cedar gave 62 busy observations before the first idle observation at +31.559 seconds and a second at +32.064. The server logged cancellation followed by release about 31.22 seconds later. Polls bound what we observed. They do not determine the exact end of processing. These measurements cannot explain all of the previous job's wait. No probes were replaced, replayed against a model or imported into service history.

## What changed

* Each eligible loopback send now reports the minimum estimated request bytes per second needed to process input within the timeout, assuming zero time for output. The adapter includes estimated framing, unlike the content sizes above. It separates first recorded sends in a submission from later calls. Actual server cold state remains unknown.
* Three comparable uncached observations support a prompt-only estimate. A valid length stop can supply input timing even with only separate reasoning. It earns no completed answer or generation sample. The trace reports sample count, ranges, median and slow projection. The existing answer estimate is independent.
* Only a fresh, timed, single-slot local Client document run following its own matching draft timeout gets this wait. Earlier competing work, a changed profile, a previous attempt, a resumed run or an intervening call prevent it. The lease still checks an interrupted service marker. Unknown occupancy stops the attempt.
* From remaining seconds subtract saving, supported service estimates and timeout reserves. Call the spare time S and the number of remaining operations N. With unknown costs, start with the larger of the old wait and S/(N+1), capped at SN/(N+1). With full estimates, cap the old wait at S. Also protect the current service reserve on the adapter clock and subtract the time spent calculating the wait. An infeasible graph gets zero wait. No new call, refund or retry follows a failed acquisition.
* Look for `recovery_acquired` or `queue_stop` in the submission trace. Compare the proposed waits and effective limit with observed wait, busy polls and idle confirmation. A fresh lease can have no occupancy observation. A successful acquisition still needs enough time for service, writing, verification and saving.

## Controlled comparison

The [script](../../../benchmarks/spending/cold_service.py) uses production window calculations. Six fixed scenarios each have five calls through writing and verification, a one-second save, 200 or 300 seconds left, and release delays of 0 through 150 whole seconds. A release must precede the wait limit. Each scripted cost must fit its recalculated window, allowing equality. Costs and relative weights stay fixed. The simulation excludes polling overhead, adapter caps, scheduling delays, learning and answer quality. These are stress cases with equal weight, not frequency estimates.

| Outcome | Cases |
| --- | ---: |
| Both finish | 525 |
| Queue stop becomes completion | 110 |
| Completion becomes queue stop | 4 |
| Queue stop becomes service failure | 49 |
| Reserve or service failure becomes queue stop | 36 |
| Both stop in queue or both fail in service | 1,088 |

* A small first reader with 200 seconds left gets 33.17 seconds to wait instead of 13.88. At Cedar's first observed idle time it can finish all five scripted calls. Across the twelve scenarios at that delay, three gain completion and none lose it. Two slow cases acquire the slot and fail in service. A mixed case at 200 seconds still misses the slot by about 0.06 seconds.
* The four losses occur at 33–36 seconds of delay with 200 seconds left. A 60-second timeout reserve and two 50-second estimates leave 39 seconds spare. The wait shrinks from 73 to 32.5 seconds. With unusually quick subsequent work the older rule could finish at costs of 61, 1, 1, 50 and 50 seconds plus saving. The new rule protects an additional share for unknown work. It can stop too early.
* The 49 additional service failures are a real cost in the simulation. Waiting longer can spend time and admit a call that cannot finish. The clock experiment cannot establish how often this happens on user tasks.

## Reproduction and checks

From the checkout, run the following with the package dependencies installed.

```sh
PYTHONPATH=. python3 benchmarks/spending/cold_service.py | cmp - plans/allocation/cold-results/observations.json
python3 -m unittest tests.test_cold_service tests.test_phases tests.test_tree_time tests.test_service_review
```

The default replay reads published measurements and regenerates the comparisons. With `--captures .benchmarks/cold` it also checks the frozen inputs and extracts timings from the original private receipts. The public file omits prompts, replies and raw logs. Neither command calls a model.

Protocol review added a matching-size interruption and a monotonic overall limit. Plan review clarified timing, measurement, adapter limits and mandatory reserves before implementation. Implementation review caught missing traces on infeasible budgets and lost occupancy details on halt or late idle. A subsequent review found that a valid prefixed planner answer could be excluded and that a controller pool refusal after idle could hide the slot checks. The adapter now distinguishes completed drafts from commands, and the controller preserves observations on pre-dispatch failure. The regression tests exercise those paths and a Client workflow with real lease handling and scripted transport. In the successful case five busy polls precede idle, the reader gets a smaller service window, and verification is the seventh and last send including the failed planner. These tests check control flow independently of model ability.

The final two fresh reviews found no remaining issues. Across the split regression run, the 256 focused checks after corrections and separate Chromium and Lean runs, all 1,951 discovered test names had a passing result. The main run had skipped 28 optional checks. Both browser walkthroughs, strict documentation build, lint and formatting checks passed. Clean source and wheel installs reopened a copy of earlier state and reproduced its saved artifact. Both replay paths matched the published JSON byte for byte.
