# Explain a missing review in the walkthrough

## Evidence and question

In the [board regression](../stage-1/board-walkthrough.md#what-shipped-and-what-the-checks-establish) one shared-pool control recorded just Alpha and Bravo. Those labels cannot identify the roles, stop reasons or cause. Six new runs of the original scripted two-job test (three per pool setting) all passed. Each job used both calls and finished with zero held. We cannot attribute that historical miss to contention or the pool.

We then changed only the scripted handoff sleep, keeping Alpha's 1.05 s and Bravo's 4 s deadlines, three 300 ms training samples per role, 260 ms service and two calls per job. One trial per setting at each delay, sequential in an isolated profile. This simulates slow review preparation, not CPU load. With 300 ms both jobs completed. At 400 and 500 ms Alpha stopped with “Mandatory work cannot fit the deadline”. At 1 s it hit the deadline. All six affected runs spent one call and ended with zero held. Bravo completed in all eight trials. These are small development observations, not estimates of failure rates. In the 400 ms shared trace the last submission events are a writer reply, a pool decision and reviewer context. Run events show a failed check. **What did the scheduler estimate when it refused the next turn?** The successful allowance event never happens. A reader cannot answer this from the stored trace.

## Decision and design

1. Keep the original test and every allocation limit and decision unchanged. Add a private submission event `time_stop` only where allocation.cutoff rejects on forecast grounds. Record role, attempt where present, queue calculation versus service calculation, service class, remaining time and call balance as used by cutoff, mandatory count, save allowance, slot count, first-free delay and unknown commitment count. Never add prompt text, new call IDs, inferred charges or a fictional send. This is one refused calculation, not necessarily a final error. Do not change the exception text, reprice, rerun the search or change the success path. Do not relabel unrelated exceptions, expired-clock checks, recovery paths or transport cancellations.
2. Capture the actual branch. Earlier work can exhaust time including the saving margin. Serial windows have measured estimates, censored lower bounds and possibly unknown roles needing positive time. A planner can price its own operation plus a parallel hold. For the parallel graph show the proposed finish and distinguish forecast_miss from search_exhausted. Never sum parallel durations or count the queue wait twice. Store only bounded numeric summaries, not whole graphs. Preserve the record under the existing failed-intake restoration mechanism where applicable. No new data in public reports. No backfill.
3. Show a concise controller decision inside the appropriate event interval, including before any send. Show the same evidence on Outcome for the current submission with source event, affected role, timing and stage. Label estimates as estimates and distinguish service time from calls and a search limit from proven infeasibility. Show timing in seconds, preserve precise raw values in disclosure. Keep old traces, overlapping nodes, earlier submissions and later successful turns accurate. Never attribute a sibling decision to a model reply. Retain the existing next/back navigation, original prompt, tools, model and response. No extra model step.
4. Exercise the actual failed and successful paths in isolated storage with scripted transport, both pool modes, queue and service calculations, deadline versus forecast, parallel and serial, unknown and measured prices, exact boundaries, unchanged charges and restart. Keep the real-time assertion intact. Repeat the delay comparison after implementation, keeping first results. Verify browser rendering at 390 and 1280, including no-send, stale and interleaved records, old archives, plain text and keyboard navigation. Run focused tests, offline regression checks, strict docs and package checks. Record reproduction and limitations. Review this plan and implementation separately in multiple fresh rounds until clean.

This improves inspection for timing decisions only. The [independent shopping failure](ordinary-return/results.md) concerns review evidence with ample remaining calls. Neither these scripted results nor the board can establish successful independent delivery.

### Review checks

* For expired runs the existing exception may mention earlier work even with no busy service. Emit no forecast decision for zero or negative remaining time at either stage. The 1 s shared trial showed exactly this ambiguous underlying attempt error alongside a deadline failure. Preserve both original records. Limit new events to positive-time forecast refusals. Do not log other validation failures. Explicitly test equality allowed for fully measured prices and refused for unknown service after lower bounds. For the planning hold, use the two actual operands (current and hold), with saving separate. The hold includes contention.
* Label remaining calls as including holds. This is cap minus calls made, never a free pool count. Verify against a sibling reservation. Exercise both a rolled-back event and a committed event followed by intake failure. Reopen and require exactly one durable decision each.
* In the chronological section name the controller, stage, intended model, role, task and attempt where present, submission and event ID. State that this turn stopped before sending. Test an earlier draft with no send of its own and two overlapping siblings with the same role. No refusal belongs under the previous model's effects. Verify a later successful send keeps its place and final success is preserved.
* Replay a real scripted 400 ms snapshot through the board. Compare the request, writer model, messages, tool information, response, shared storage, other nodes, artifacts and resources with the trace. Next goes directly from writer to Outcome with no reviewer send. Use deterministic timing substitutes for the automated refusal checks. Keep elapsed-time results as separate observations. Never alter old captures.

## Observed results

The same 14 two-job controls ran before and after the change. The table counts Alpha outcomes per build. Bravo completed with two calls in all 28 pairs. All 56 jobs finished with zero outstanding holds and no balance discrepancies. The failed jobs had one dispatch, no publication and one unused call each. The longer delays deliberately violate the original success assertion. They are diagnostic observations, not successful completions.

| Handoff sleep | Default / shared trials per build | Alpha before | Alpha after | New queue refusals after |
| --- | --- | --- | --- | ---: |
| 80 ms, unchanged | 3 / 3 | 6 completed | 6 completed | 0 |
| 300 ms | 1 / 1 | 2 completed | 2 completed | 0 |
| 400 ms | 1 / 1 | 2 forecast misses | 2 forecast misses | 2 |
| 500 ms | 1 / 1 | 2 forecast misses | 2 forecast misses | 2 |
| 1,000 ms | 1 / 1 | 2 expired | 2 expired | 0 |

At 400 ms the remaining times were 365.2 ms (default) and 358.2 ms (shared). At 500 ms they were 256.8 ms and 264.1 ms. Each refusal priced the check at 375 ms plus 2% of the remaining time to save. All four reported zero predicted wait for the slot. This distinguishes a forecast refusal from an expired deadline in these examples. It cannot diagnose the historical failure. The recorded estimates do not tell us whether a faster response would have arrived in time.

The [walkthrough](../../docs/board.md#walk-through-a-submission) now shows these decisions in chronological order and on Outcome. The event records a specific forecast refusal. It cannot establish how long another node actually waited or whether a lock stayed held. Both 400 ms traces replayed through the private board at 390 and 1280 pixels. We compared the exact writer payload and reply, labels for tools and effects, review outcome, timing record and Next navigation. Both went straight to Outcome. The 24 older submissions and their 47 recorded calls also replayed at both widths. These were local copies of existing snapshots. No new inference or edits to saved attempts.

### Repeat the controls

Use an isolated home and state directory. Supply an absolute Python path and set CHROMIUM to the installed browser executable before changing HOME.

```sh
export MYRMIA_OPENJEV=off HOME="$(mktemp -d)" MYRMIA_STATE="$(mktemp -d)"
python -m unittest tests.test_time_stop tests.test_dispatch_room tests.test_project_inputs.ProjectTests.test_reserved_review_keeps_its_slot
python -m tests.walkthrough_browser
```

The deterministic controller tests substitute the remaining time and review forecast only during one calculation, at either the queue or service stage. The arithmetic controls use a synthetic sibling balance, a real parallel forecast and a substituted search-limit result. The browser test also includes synthetic overlapping turns and a later recovery. These controls test interpretation independently of host timing.

For the elapsed-time comparison, use disposable copies of the checkout. Run the original test above six times, alternating the default with `shared_pool=True` on both submissions. In separate copies change just the 0.08 second sleep in that test's prepare function to each delay in the table and repeat once per pool setting. Keep the deadline, training data, service time and assertions intact. Capture both `submission_trace()` values at teardown even on assertion failure. The local probe wrapped the test to make those substitutions without editing the fixture. Record every observation and compare the send roles, run status, error, balance and time_stop events. Expect wall-clock variation. This is scripted transport and a delayed handoff, not a live model benchmark.

The offline run covered 2,561 tests, including 28 optional tests rerun with Chromium or Lean. All passed, as did the separate 12 shared-pool controls, strict documentation build, wheel and source installation checks. We clarified the parallel estimate wording during that run and replayed the revised board in Chromium at both widths. The search-limit example is synthetic.
