# Did the writer use the user's decision?

**It asked before merging, then asked again after approval. No table reached the user.** [Step through the original request and all three calls](walkthrough.html). Download the HTML file and open it locally. The first two calls ran unattended. The third followed one simulated response. Commentary is optional.

## One live request

A fresh reviewer wrote the request and conditional reply. We [froze the protocol](../decisions.md) at `0cc4f31` before running [the implementation](https://github.com/ContextLab/myrmia/commit/0e98ab4be7d56b137992f06b4dfec8851cf194a6). We used an empty local profile, one registered Qwen4 35B worker, Ollama 0.40.25 and ordinary `Client.ask` with `sole_model=True`. Planning was automatic. No alternate model, retries by the operator or extensions were used.

> I’m putting together our weekly support report. We had 12 tickets tagged “Sign in,” 9 tagged “Login,” 7 tagged “Password reset,” and 3 tagged “Billing.” Make a table showing ticket counts by issue, largest first, with a total. I’m considering combining “Sign in” and “Login.” Check with me before merging them.

Keeping all four rows and reporting 31 would have satisfied the request. A merger needed consent. The planner suggested four rows and a question afterward. Myrmia kept the planner’s title and used the original request as its acceptance check. It left instructions empty and created no children. Neither writer prompt included the planner suggestion.

The writer requested permission to combine just those two labels. The blocking call raised `PromptError`. We saved that stop, closed the client, reopened the same run and supplied exactly one simulated approval for that question ID under the frozen rule. The reason remained in the local trace and is reproduced in this synthetic example. The writer received the quoted proposal, scoped approval and original request. It asked again, adding the proposed label and count of 21. We left version 2 unanswered as specified. No verifier ran and no file was published.

| Segment | Calls | Input tokens | Generated tokens | Time in API | Calls left |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial plan and writer | 2 | 596 | 232 | 16.09 s | 14 |
| Assisted writer | 1 | 382 | 48 | 1.27 s | 13 |

The 600-second deadline stayed fixed. The last stop occurred 23.69 seconds after submission, including the pause. Cached input accounted for 14 of 978 input tokens. No separate reasoning total was reported. Recorded spend was $0. All three replies ended normally. An independent reviewer checked all sends and public receipts against the transport observations, the conditional approval, the unchanged first attempt, the ledger and the score. The trace alone cannot establish profile freshness or exclude unrelated runs.

**Interpretation.** The resumed instructions still tell the writer to consult the user when asked. They do not explicitly say that consultation for the approved step is complete. This could encourage repetition. One case cannot distinguish that explanation from model behavior or sensitivity to the proposed label. We should test a clearer instruction on new tasks without automatically approving follow-up questions.

## What the scripted checks establish

Before implementation, adding permission or change to a question spent two of four calls and produced no pending item. The same [public submission probe](../decisions.md) now stops after one call for all three kinds. Scripted completions show that the harness can pass a response to a writer and checker and reopen a published result. They do not establish that a model will use it.

* [18 decision tests](../../../tests/test_decisions.py) cover explicit dispositions, renewal, scoped prompts, source and edit limits, mixed turns and a two-worker race. The first question survives, the late dispatch costs a call and neither review stays reserved. Multiple pending items are a separate seeded fixture.
* [Eight Chromium scenarios](../../../tests/decision_browser.py) used a disposable HTTP chat service at 390 and 1280 pixels. Keyboard actions, whitespace in proposals, restart, simulated expiry, extensions and denial passed. Separate CLI processes used three calls each for approval and revision, one for denial. The recorded counts matched the server.
* The [offline file-access control](../../../benchmarks/spending/README.md#compare-scripted-access-without-a-server) preserved the initial 618-byte writer excerpt. The guarded synthetic Client sent eight calls with current instructions and four under the earlier grammar. Neither returned an answer. The current writer finished the five operations, but the checker lacked required evidence. The earlier simulated transport refused a generation. The measured synthetic token control passed on the same inputs. These simulations do not show a live improvement.

Run the checks with `python3 -m unittest tests.test_decisions tests.test_scripted_access tests.test_checked_access tests.test_project_fit tests.test_project_tokens`. With Playwright and Chromium installed, use `python3 -m tests.decision_browser`. See the [Python](../../../docs/python.md#answer-a-pending-question), [CLI](../../../docs/cli.md#answer-a-stopped-run) and [board](../../../docs/board.md) instructions.
