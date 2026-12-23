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
