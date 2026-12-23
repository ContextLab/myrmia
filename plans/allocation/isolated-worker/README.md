# A separate local Ollama worker

The [comparison on the shared service](../passage-trial/README.md) stopped after the first direct request. Its logs showed an additional loaded model. The [design](plan.md) asks whether an explicitly registered Ollama service on its own port can preserve what Myrmia sends to Qwen. See [registration and limits](../../../docs/workers.md#use-a-separate-local-ollama-service).

## What the scripted check established

Four offline submissions used the same public Python request, attached text and scripted model replies. We tested the ordinary port and the dedicated route, each with paragraph labels off and on. Each submission made 11 calls within a 16-call limit. They exercised planning, section reads, merging, the writer's file command, a deliberately malformed response, correction and review.

For each label setting, the two routes sent the same 11 payloads after replacing generated run IDs. The checks also compared role order, labels, command results, replies, call budgets, timing floors, service classifications, token use and final balance. The final answer and delivered file matched. Every dedicated send had a separate metadata check after admission. Reopening the state preserved the service selection and the trace. Wall-clock times can differ.

The first review caught two ways an old selection could pick up a changed protocol. The scheduler now reconstructs the original service type for earlier bookings. Delivery confirmation checks the selection again on continuation. Tests cover both changes.

Reproduce the offline experiment from the repository root.

```sh
python -m unittest tests.test_local_ollama tests.test_paragraph_delivery
```

No model performed these tests. They establish request and accounting behavior with controlled responses. They provide no live accuracy score or evidence of exclusive GPU access. The stopped comparisons remain closed.

Further reviews exercised registrations that changed while a worker test or trusted task tree was in flight. The connection test checks the current registration before sending and before recording its result. Trusted tasks check again at admission. A worker named by a queued task or holding a reserved or dispatched attempt cannot switch into or out of the dedicated route or replace the dedicated model or endpoint. A two-call test tries to swap protocols between writing and review, then verifies that both calls reached the same service with the expected reasoning setting.

The final implementation review passed. The separate [live test design](smoke.md) covers service startup, cleanup and the single new request. No change to the limit of 16 calls or the ten-minute clock.

## Cold startup

The first lifecycle review found that a runner could outlive the service if its parent exited first. The launcher now checks the private session and process group, handles a termination request and checks for surviving runners. The second review passed. Six offline checks cover resource thresholds, PID and model identity, connection and lease conflicts, startup and shutdown failures and group membership.

The no-prompt run on macOS created private copy-on-write clones of 1,564 blobs representing 36,682,465,740 bytes. The separate listener reported Ollama 0.40.25 and the expected Qwen manifest digest with an empty active list. The process group and listener closed, and the temporary model store was removed. The original store passed the manifest and size checks again. This step ran no inference.

```sh
python -m unittest tests.test_isolated_service
python -m benchmarks.long_papers.isolated_service .benchmarks/isolated-worker/cold-check
```

Use a fresh directory on the same APFS volume as the installed model. The launcher requires the pinned local manifests and the Mac app's Ollama executable. A TCP-only lsof query on this machine also warns about filesystem statistics on the Time Machine SMB mount. The check accepts only that specific mount warning, requires the selected port to belong to the new child, and rejects unexpected listeners or connections. Socket snapshots cannot exclude clients connecting between checks.

## One document request

The [live test design](smoke.md) fixes a 59,249-byte attachment containing 336 reports. Only R163 matches the requested branch and date. It records 37 large-print books. The client receives the question and file alone. The observation code keeps the expected passage out of the instructions and checks each saved request, public reply and usage count against the transport.

To exercise the recorder and browser without inference, use the following commands with the [browser environment](../guided/README.md#exploring-the-writer-study).

```sh
python -m unittest tests.test_isolated_service tests.test_isolated_trial
python -m tests.isolated_trial_browser scripted
```

Both browser widths showed the ten scripted calls and downloaded the exact delivered bytes. The first review led to stricter checks on cancellations, token counts, passage references and caller errors. The recorder also keeps a failure in a new attempt separate from existing evidence. The second review passed.

On the collection machine, `python -m benchmarks.long_papers.isolated_trial run` reserves a fresh private directory under `.benchmarks/isolated-worker/attempt`. This command starts an actual service and may submit the question once. Keep that directory intact even after an interruption. For a completed capture, use `python -m tests.isolated_trial_browser` to check the saved observation and rebuild the walkthrough offline. Open `walkthrough.html` in the attempt directory. Each **Next** button advances from inputs to reply to changes and then the next call.

## What the caller got

**PromptError.** No answer reached the caller. [Counts and recording digests](smoke-results.json) cover the single live attempt on commit `deb20c9`. The private walkthrough opens at `.benchmarks/isolated-worker/attempt/walkthrough.html#0-A/0/start`. Use **Next** or jump to the fourth call.

> How many large-print books did the Birch Street branch receive on October 14? Cite the report ID.

| Call | What the model did | What Myrmia recorded |
| --- | --- | --- |
| 1 | Proposed finding the count and ID without subtasks. | Scheduled six section readers, a merge, writing and verification. |
| 2 | Said the first section lacked October 14. | Saved this as a summary. The check confirms storage, not the quality of the summary. |
| 3 | Reported no October 14 entries and described 12 named branches as 10. | Saved a second summary. |
| 4 | Saw R163 in the third section. Mixed a request for notes with a summary that included the ID but omitted the count. | Rejected the extra text after the command. Sent the error and asked the reader to finish without another request. |
| 5 | Returned a note request containing the correct pair, R163 and 37. | No note write or third summary was recorded. The attempt failed and downstream tasks were blocked. |

The message “No spare project calls” is misleading here. The ceiling was 16 calls, with five dispatched and eleven uncommitted at the end. Some of those calls would have been needed for other tasks. The [ordinary section reader](../../../myrmia/submission.py) had one follow-up. The rejected command used that opportunity and the [adapter](../../../myrmia/workers/openai_compat.py) declined the next command. The shared pool was off. The instructions to preserve commands and the menu of available commands merit testing alongside allocation. This observation cannot tell us whether a different prompt or enabling the pool would have fixed delivery. The writer and reviewer never ran, so there was no test of paragraph labels at either role.

The service preloaded in 12.715 seconds. The request took 30.373 seconds, including five Qwen calls and eleven metadata queries. Reported usage was 14,273 input tokens (3,563 cached) and 725 generated tokens. Reasoning tokens were unreported. The local provider charge was zero. Each observed payload and reply matched the reopened record, with no unsettled reservations. The private listener and process group closed. Chromium followed all five calls at 390 and 1280 pixels and confirmed the error without a download.

This is evidence for routing and accounting on one synthetic example. It is a delivery failure. It provides no published benchmark score, reliability estimate or basis to change defaults.
