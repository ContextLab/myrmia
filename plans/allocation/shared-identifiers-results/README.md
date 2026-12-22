# Two fresh list requests

**Both versions delivered one complete answer in two attempts. Neither version 8 request used the new parallel hint.** Do not credit version 8 with the successful vehicle schedule, the lower call count or any improvement. The [trial](../shared-identifiers-trial.md) missed both decision criteria. Keep the shared pool opt-in. The [implementation](../shared-identifiers.md) has scripted positive controls only.

| First outcome | Correct items delivered | Planner / all calls | Calls left | Input / cached subset | Generated | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vehicles A · complete | 3/3 | 7 / 13 | 3 | 47,034 / 23,399 | 875 | 43.77 |
| Vehicles B · complete | 3/3 | 1 / 7 | 9 | 19,034 / 2,408 | 942 | 33.92 |
| Tickets B · protocol error | 0/3 | 1 / 8 | 8 | 24,365 / 5,498 | 848 | 38.64 |
| Tickets A · resource error | 0/3 | 1 / 16 | 0 | 60,227 / 45,210 | 1,574 | 39.03 |

Two independent authors specified the sources, questions and separate keys. Both knew the desired file shape and opening phrase. A used version 7 at `a21eae6`, B version 8 at `44b07be`. Each started from a new Client with automatic planning, shared pool, a single local Qwen4-35B model, 16 calls and ten minutes. The [observations](observations.json) give the exact revisions, input and key hashes, model digest, trace hashes and measurements. No retries by an operator, paid requests or missing cases. Separate reasoning counts are unavailable. Cached input totals differed. The first replies differed despite identical initial requests at temperature zero. The traces do not explain why. These timings cannot establish a speed advantage.

## Vehicles

Both users received the same three lines, which also matched the two reopened files. Independent blind grading confirmed all distances and the inclusive threshold.

```text
HT-346 | 216 | 184 | CLEAR
CN-814 | 138 | 205 | BOOK
RB-529 | 247 | 247 | BOOK
```

The initial payloads were identical. The first replies differed. A searched both tables for each ID, then drafted. All six exact rows accompanied the writer and checker via planner receipts. B drafted immediately. Both sets of table readers received the older row hints based on the planner's IDs. B's merge supplied all six values but its writer and checker had no full six-row handoff. The request continued after the list with “should I book”, outside the new selector's accepted action forms.

## Tickets

The initial payloads again matched. Draft wording differed from the first reply. Both table readers in each arm received existing row hints. Both merges retained the requested facts. The question continued after the list with “which replacement devices”, outside the supported wording. Both anonymous public outcomes were exceptions. The grader independently confirmed the three expected decisions. No ticket decision reached the user.

* **B** tried an invalid workspace command at call 6, retrieved the first intake row by a literal search at call 7 and used a filename as a lookup scope at call 8. Eight calls remained. The checker never ran.
* **A** wrote the correct TRANSFER, READY and WAIT rows at call 6. The checker rejected the evidence at 7. The repair writer attempted one invalid workspace command, then six valid searches. It recovered the three intake rows and searched by ticket and unit tag for the three fulfillment rows. At **call 15** all six original records were visible and it repeated the correct answer. At **call 16** the checker received none of those full original rows and objected again. No calls remained for a retry and check. No answer was substituted for the failure.

All 44 sends reconcile to responses, service records and usage. Every input byte reached a section reader. All 16 section and merge results were saved. No subtasks or scratchpad notes were produced. The private walkthrough was checked on 390 and 1,300 pixel layouts, including the question, attachments, every message, first result and trace downloads.

**Next decision.** Stop tuning wording on these examples. Measure the gap between records already read and records available for independent verification. Focus on bounded, source-backed evidence shared across a repair and its checker. Keep the failed attempts intact and require new tasks for any improvement claim. Stage 1 and the published benchmark remain open.
