# Did the correct drafts reach the user?

**Two of four requests were solved**, up from one on the [same inputs](../verdict-fresh/README.md). The invoice now satisfies the table-only request. The rehearsal update is still correct. The volunteer budget is still lost at review, and the workshop request never reached a writer.

[Explore the 10 sends](index.html) · [Inspect the one-line exception](index.html#1/3) · [See the earlier repeats](../result-repeat/README.md) · [See the new requests](../result-new/README.md)

| Unchanged request | Previous outcome | First outcome here | Seconds |
| --- | --- | --- | ---: |
| [Print shop](index.html#1/1) | Extra paragraph | Correct table | 152.33 |
| [Workshop](index.html#2/1) | Lost correct draft | Planner timeout | 90.02 |
| [Volunteer lunches](index.html#3/1) | Invalid approval | Unlabeled evidence | 153.67 |
| [Rehearsal](index.html#4/1) | Correct update | Correct update | 56.95 |

## Where delivery succeeded and failed

* **Invoice.** The [writer](index.html#1/2) received the note and table-only reminder and gave just the table. The [reviewer](index.html#1/3) saw the discrepancy and cited the line-specific credit. Its single PASS EXCEPTION record explained why 12 × 425 = 5,100 before the 600-cent credit and 4,500 after. It quoted the discounted row exactly. No code trimmed the answer or repaired it. The live run did not exercise rejection of extra prose. The prior response exercises it in [offline replay](../result-repeat/README.md#replay-and-live-evidence).
* **Workshop.** The [planner](index.html#2/1) received the full prompt and timed out after 90 seconds with about 510 seconds still on the request clock. Myrmia raised a ValueError before creating a run. The [output classifier](../../../myrmia/allocation.py) marked the request as needing inspection. The [fallback](../../../myrmia/prompt.py) requires a qualified text request. This explains the difference from the [flyer timeout](../result-repeat/index.html#1/1), where Myrmia discarded the plan and continued. The user still needs both balances. The effect of the new review on this case is unknown.
* **Catering.** The [writer](index.html#3/2) gave $432 combined and $540 separate without favoring either. The [reviewer](index.html#3/3) now returned one PASS CASES line. Its two excerpts were just the dollar amounts. Neither identified a scenario. In each summary row another number occurs between the label and the outcome. Quoting the whole row would also fail the single-value test. Myrmia rejected the evidence and the user received neither figure.
* **Rehearsal.** Both notes reached the [writer](index.html#4/2) and [reviewer](index.html#4/3). The two sentences preserved all agreed details and both possible room names. The reviewer quoted the shared facts. Both deliverables in this set matched the reopened files.

Both independent graders agreed on all four first outcomes, three drafts and three substantively supported approvals. One correct draft was withheld. No clarification, child task, repair, recheck or dismissal occurred. The invoice triggered the only arithmetic observation. No warning was omitted for lack of room.

## Measurements

There were 10 sends and 14 application messages. Nine replies confirmed the model and ended normally. Those replies account for 5,615 input tokens and 2,740 generated tokens. The public reply estimate is 1,110 tokens. Full usage is unknown because the workshop call supplied neither a response nor usage. First outcomes took 452.96 seconds total plus 48.34 seconds of startup. Inference fees were $0.

[Records](observations.json) · [Inputs and keys](cases.json) · [Settings](freeze.json) · [Protocol](protocol.txt) · [Shared method and checks](../result-repeat/README.md#shared-method)
