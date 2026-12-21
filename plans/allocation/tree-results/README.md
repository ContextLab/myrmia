# Can the whole document job finish?

[Plan](../tree-time.md) · [Original first outcomes](../spending/README.md) · [Replay](replay.json) · [Tests](../../../tests/test_tree_time.py)

## What changed on the four old jobs

Before this work Myrmia priced ready sections as a chain at intake. Even on the assigned dependency graph a bounded search missed a feasible two-slot placement. The scheduler now has the ordered dependencies from the preview, confirms them when creating the run and checks the actual unfinished graph after waiting. It tries a placement that prioritizes work that can start earliest, using the longest dependent path to break ties. A shared request also protects measured continuations from the time already spent waiting or using tools.

For each of the four captured graphs, give every send and the save operation one unit. Ten independent sections take five rounds on two slots. Two merges can then run together. The final merge, answer, review and save take four more rounds. The old search found eleven units. The new search matches the exhaustive result of ten. Both need sixteen units on one slot. In a separate Client fixture with ten seconds per send and one second to save, the new intake estimate is 91 seconds on two slots. It admitted the tree under a 100-second deadline and all 15 mocked sends completed. Running the same mocked ask on the previous checkout `0b042c1` gave 151 seconds on either slot count and refused both before sending. The new candidate `790b698` still refused on one slot. These are assumed costs. The mock calls returned immediately.

All four real jobs used **one** slot, had no timing history and already skipped drafting. They each required 15 sends out of 16 available. At about 599 seconds after saving, a serial job would have needed an average under 40 seconds per send. The weighted first-reader budgets were 60.79–60.83 seconds. Reapplying the policy at those recorded times gives the same budgets. Each first reader timed out. No later reader, merge, writer or check ran. Their successful service times are unknown. We cannot attribute the old failures to the two-slot placement or claim the new scheduler would have rescued them.

## What earlier checks actually saw

Independent inspection of the frozen [spending records](../spending/README.md) found all required sources in five relevant checker calls. In the two laundry runs `04-16-base` and `04-16-A`, the first checker inputs were identical. One passed a stale 10 pm closing time. The other caught it. After repair, the recheck passed 9 pm but labeled the valid correction dismissed. In `06-4-B`, the gym repair corrected the hourly calculation and the four- and five-visit totals. Its recheck still accepted a claim extending the winner to every higher visit count. The pass covered only ten hours and the sources gave no price for a sixth two-hour visit. File delivery alone did not ensure use of corrections or support for each claim. This phase leaves the checker unchanged.

## One new ordinary submission

Open `.benchmarks/tree-time/report/01-16-base.html` locally. The walkthrough starts with the literal question and all five files. Expand commentary separately from the actual messages. Private inputs, logs, the answer key and model messages stay outside version control.

**No delivery.** The user asked for a short Saturday listening-kiosk handoff. The Client raised `PromptError` after 100.14 seconds. It returned zero of four clip decisions, neither required credit nor either hold remedy, no website guidance and no citations. There was no substantive answer to grade for added assertions. The checker was never exercised.

| Elapsed time | What actually happened |
| --- | --- |
| 0.03 s | Myrmia planned six document sections, two merges, the final answer and its check. That left six spare calls. It chose to try an optional draft. |
| 0.05 s | With no supported timings, the allowance divided 598.95 seconds across eleven calls including drafting. The planner received the original question, a five-file index, 2,981 bytes of initial excerpts and access instructions. |
| 54.50 s | The only model send timed out. The server logged partial prompt processing and later a cancellation request. There was no model reply, tool action, scratch note or token receipt. The 1,800-token ceiling says nothing about how many tokens ran. |
| 54.53 s | Myrmia discarded the failed draft. It confirmed ten required operations with 15 calls left. Timing remained unknown. The serial average was 54.45 seconds per remaining send after the save reserve. |
| 100.14 s | The first reader could not acquire a slot. Its reservation lasted about 45.49 seconds, then was released. No reader, merge, writer or reviewer was sent. The submission had about 500 seconds and 15 calls left, with zero local charges. |

The error in the original walkthrough says the earlier inference was still active at the queue deadline. The guard had observed a busy slot at least once. The log does not establish continuous activity or the instant the server became idle. The empty earlier-job calendar was not an idle confirmation. The reservation interval is derived from run events. This build did not record the exact failed wait or its effective cap.

The independently authored and checked assignment contained 43,057 bytes of synthetic records, including Friday corrections. No one revised the prompt, supplemented the model context or replaced a failed attempt. We used the existing [first-outcome observer](../../../benchmarks/spending/study.py) with a private single-start launcher. The observer saved the first response before reading the trace. One fresh local process used the previous Qwen4-35B-A3B-Q4_K_M file on CPU, eight threads, one 32,768-token slot, no prompt cache and sole-model mode. The server SHA-256 was `8ce2fe0554b59b5071d72e59d6f91ff28f82011d30e5ab1fa9294e11d2bdbf7b`. The weight hash was `f471cd0986419792f35f7f8459f710490375c91eec7960a3a72bbde8fd50b88b`. The launcher checked loopback ownership, identity, available disk and memory pressure. The start through shutdown took 187 seconds including hashing, with 55 seconds of server startup. The executable differed from the earlier study. This run cannot measure a speed improvement.

## Review and next decision

Three planning rounds kept cold defaults, tightened the one-start protocol and required independent review. Before freezing `790b698`, reviewers found clock and continuation gaps, slow placement with existing reservations and an optional draft failure path. Under concurrent tests a reader could also overtake an earlier sibling when a slot freed mid-scan. Myrmia now defers the remaining work on a saturated linked submission until the next scan.

Independent delivery and process reviewers agreed on the absence of an answer. They verified the original prompt, all five files and the six passages including overlap. The implementation reviewer reproduced the [offline results](../../../benchmarks/spending/README.md#later-document-schedule) and flagged the missing queue information. After the live freeze, the code records failed queue acquisition separately, counts busy observations when available and flags earlier planning timeouts at admission. These changes have offline coverage only. The original outcome remains unchanged.

**Next decision.** Keep the two-slot scheduling improvement. Cold single-slot feasibility is still unresolved. The earliest useful measurement is the time to process a representative prompt and return the slot to idle after cancellation on this service. Measure those separately before spending another batch on complete jobs. A longer first window could simply take time away from merging, writing and checking. No change to planning defaults, no published benchmark claim and no Stage 1 advancement.

The next review reproduced a problem in the new reporting code. A failed slot acquisition after a tool reply could restart the producer. The adapter now returns a nonretryable queue failure. The regression reproduces the interrupted continuation with one charged send, no second send and no leftover reservation. Reviewers also clarified that the draft was optional and no credits or remedies reached the user. The private walkthrough displays these corrections separately from the frozen request and response.
