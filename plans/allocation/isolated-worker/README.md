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
