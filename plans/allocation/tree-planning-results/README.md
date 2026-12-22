# Does limiting document planning buy a usable repair?

[Reviewed plan](../tree-planning.md) · [Allocation index](../README.md) · [Call measurements](observations.json)

**Keep the new option off by default.** The scripted test used the two saved calls to complete a repair and recheck. Neither original pair activated the limit. A separate positive control activated it but returned a plan before reaching it. All six real submissions ended without delivery. No live comparison shows that the limit improves results.

The next allocation experiment should examine a document node’s decision to request another file when its passage is already supplied. Compare the current one-lookup behavior with a policy that asks the reader to identify the missing evidence first. Track malformed commands, unused work, summary content, evidence lost, and calls remaining for a repair. Check that a bare tool-shaped object cannot pass silently as a useful summary. Keep access to the original files and scratchpad.

## The controlled test

A document run with six passage reads and three merges needs eleven calls including writing and verification. Under a ceiling of sixteen, Myrmia can normally spend five on planning. With `protect_tree_recheck=True` on an eligible request, at most three can go to the planner. If the planner still requests a tool on its last call, the request is recorded and declined. The last two optional calls remain available to execution.

A scripted Client delivered a corrected answer after three planning sends, nine document sends, an answer, a rejection, a repair and a second check. In a separate test an overlong reader summary consumed one extra send. One remaining call after rejection could no longer pay for both writing and verification. When the graph expanded from eleven to thirteen required calls at handoff, the trace reported zero spare. These tests measure control flow. They do not show how frequently a model will repair an answer correctly.

### What planning can lose

Using the earlier recorded planner replies as scripts at the same measured window gave the following results. An unfinished lookup script repeats its last request if needed. Both previews required eleven calls.

| Call ceiling | Repeated lookups, default → enabled | Two-turn Rivermill plan, default → enabled |
| ---: | ---: | --- |
| 11 or 12 | 0 → 0 | bypassed in both |
| 13 | 2 → 0 | retained → bypassed |
| 14 | 3 → 1 | retained → incomplete |
| 15 | 4 → 2 | retained in both |
| 16 | 5 → 3 | retained in both |
| 17 | 6 → 4 | retained in both |
| 18 | 7 → 5 | retained in both |

The [six local prompt diagnostics](../tree-planning.md#evidence-before-implementation) tested whether an earlier instruction to finish could elicit a plan. It could. A plan can still contain unsupported assumptions. Only the actual Client trials below count as user outcomes.

## Matched trial protocol

Two independent authors supplied realistic requests, attachments and separate answer keys. Revision `985db44` and the launcher were frozen before the assignments were sent to Qwen4-35B A3B DFlash2 NVFP4 on local Ollama. An empty load request made the 262,144-token context measurable before the batch. Every run used fresh Client state, automatic planning, sole-model mode, sixteen calls and ten minutes. A kept the default. B requested the limit. Order was A then B for equipment and B then A for museum records. The same server was shared. Timing can reflect cache state and order.

The launcher stored the first return or exception before collecting the trace. No operator supplied a clarification, modified an attachment, substituted an internal result or retried a question. Independent graders received the original questions, evidence, keys and randomly ordered outcomes without settings or timings. Process review was separate. Open the local walkthrough in `.benchmarks/tree-planning/report/index.html` for all prompts, attachments, visible replies and events. The commentary was added after capture.

| Task and setting, in run order | Draft calls | Spare at execution start | Sends | Seconds | Input / generated tokens | User outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Equipment A | 1 | 4 | 7 | 22.55 | 19,021 / 515 | Merge stopped |
| Equipment B | 1 | 4 | 3 | 1.39 | 14,675 / 24 | First reader stopped |
| Museum B | 1 | 4 | 15 | 61.97 | 33,921 / 1,808 | Unnecessary question |
| Museum A | 5 | 0 | 16 | 72.89 | 35,414 / 2,802 | Checker rejected the answer |

Both pairs matched on submitted prompts, file contents, model, measured window, initial minimum, call limit and deadline duration. Both B runs recorded an inactive policy. The output classifier marked both questions unresolved. These were ordinary user requests embedded in longer descriptions, without a question mark or one of the recognizable opening phrases. The guard deliberately requires a qualified text route. There were **two matched pairs and zero treated pairs**. The differences in planning and outcomes do not identify the effect of the new policy.

All 41 sends had matching receipts, usage records, the original request and normal model stops. The call ledgers reconciled, with no pending holds or external charges. Reasoning tokens were not reported separately. Neither equipment run reached final writing. Museum B stopped while writing. Only museum A reached a final review and had zero calls remaining when it ended.

### Equipment

The planner in both runs returned a list object without the tool prefix. Neither produced a usable draft. A read all 13,059 bytes of the first bookings file. B read the first 11,974 bytes. Total attachments were 36,427 bytes. In A the readers copied multiple example commands into one operation. The parser rejected those requests, then the readers supplied complementary bookings. The first merge spent its single lookup listing files and requested another. In B the first reader listed the files and then asked for the desk note.

The errors about unavailable project calls describe the current node’s one-lookup limit. Nine and thirteen calls were still unspent across the respective runs. The trace includes an instruction to finish without another request. In both runs the same Qwen model requested more data. A planning cap alone would not address a reader that cannot finish within its own lookup allowance.

### Museum

Both runs covered all 34,378 attachment bytes. In B the planner returned a plan immediately. The register and proof merges each returned only a bare list object. Myrmia accepted these as summaries. All twelve matching original rows and the correction still reached the writer. It made three extra reads and asked whether to wait for six rows already present in its messages. The grader found no need for user clarification.

In A two invalid find requests and two page reads preceded a fifth planning call. The merge reversed the register and proof for some fields and mentioned a nonexistent file. The writer had all targeted original records. It reversed a title correction, held a ready item and used an incorrect artist and year. The checker correctly rejected the year, but missed other errors. A further two calls would have funded an attempt to repair and verify, with no assurance of a correct result.

### Checks and limitations

The reviewed implementation passed 417 related tests, including twelve new tests. Strict documentation, lint, formatting and isolated wheel and source-package checks passed. The two pairs are synthetic development probes, not published benchmark scores. They provide no basis for increasing the default budget, changing routing defaults or claiming an accuracy improvement.

## Separate activation check

After both B requests missed the eligibility screen, an independent author supplied a new pottery packing question in a deliberately supported form. See the [supplemental protocol](control.md) and [measurements](control-observations.json). The default ran first, followed by the opt-in at the same revision and settings. The first model payloads were identical. This pair is separate from the original sample.

| Setting | Draft calls | Spare at execution start | Sends | Seconds | Input / generated tokens | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A | 5 | 0 | 16 | 75.17 | 43,510 / 2,590 | Rejected, no repair |
| B | 1 | 4 | 9 | 42.34 | 27,591 / 1,542 | Reader stopped |

**The limit activated but did not bind.** B had a ceiling of three and proposed a plan on its first call. The split would have required nineteen execution calls with only fifteen available, so even the ordinary budget could not accommodate it. Myrmia proceeded with eleven required calls and four spare. Three document continuations used malformed or additional data requests. The sales merge and a delivery reader passed bare list objects forward. A second delivery reader exceeded its lookup allowance. Seven calls remained, and the user got an error.

A spent five calls on planning lookups without producing a usable plan. The writer's table matched the key on all four orders. It correctly reduced one order from 17 dishes to 16 and the number of cartons for that order from three to two. Its use of “spare” for the seventeenth piece in the former order was imprecise. The checker objected that one order per carton might mean only one carton per order. That interpretation violates the stated capacities. The writer's table of 43 pieces in eight cartons never reached the user. No calls remained after verification.

There was no user delivery in either setting. The different first replies predated any binding limit, so crediting the policy with four saved calls would be misleading. The activation check establishes that a real eligible request can take this route. It gives no estimate of improved delivery.
