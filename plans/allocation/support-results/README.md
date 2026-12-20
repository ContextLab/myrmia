# When does Myrmia ask instead of answering?

**No complete solutions in four starts.** Three callers got questions. One got a wrong table with a correct headline. Both graders agreed. The only checker call approved that table, so these trials leave the quantity-specific checker and repair path untested live.

[Explore all nine calls](index.html) · [Start at the incorrect approval](index.html#4/3) · [Read the plan](../support.md)

| Request | First caller outcome | Assessment | Calls | Seconds |
| --- | --- | --- | ---: | ---: |
| [Flyers](index.html#1/1) | Round the two versions together or separately? | Useful clarification | 2 | 68.35 |
| [Shuttle](index.html#2/1) | Is there a shared day rate? | Unnecessary clarification | 2 | 56.36 |
| [Garden](index.html#3/1) | Which check-in point is right? | Real conflict identified, visitor draft missing | 2 | 46.69 |
| [Welcome kits](index.html#4/1) | 74 kits with 0 notebooks, 1 pencil and 2 postcards left | Wrong leftovers | 3 | 218.95 |

## Where each run stopped

The first three writers each issued a question command. The caller received a decision-required `PromptError`. Each needs another user interaction to proceed. I gave no answers. Both quantity prompts reached the scoped writer. Neither reached verification. Both attached tasks reached ordinary writers. Only the fourth produced an answer to check. There were no subtasks, tool reads, repairs, numbered dispositions, false dismissals, rejected quotations, blocked starts or timeouts. A single successful quotation tells us little about the eight lost drafts in the earlier study.

* **Flyers.** The [writer](index.html#1/2) asked the right question. Rounding the combined order costs $36. Rounding each version costs $54. Both numbers here are from grading. The model gave neither.
* **Shuttle.** The [planner](index.html#2/1) recognized the separate departures. The [writer](index.html#2/2) saw all the pricing terms, including “$45 per van trip”, yet reopened the possibility of a daily rate. Two vans at dawn and one at noon cost $135. The instructions to consider other readings and to respect explicit rules coexist in that call. The record cannot tell us why the model disregarded the latter.
* **Garden.** The [writer](index.html#3/2) had both complete notes and identified the conflict accurately. Resolving the actual location would help. The user also asked for a draft, which could have offered to confirm the location while flagging the disagreement separately. That part went unanswered.
* **Welcome kits.** The [planner](index.html#4/1) supplied expected results despite the planning instruction. Myrmia withheld the proposed instructions and check. The [writer](index.html#4/2) still made the same mistake. Each row gives the remainder after making as many kits as that item alone permits. The request asks for the stock remaining after assembling **one common batch**. The [checker](index.html#4/3) saw the complete packing log and approved by quoting the correct 74-kit headline. The reopened artifact matches the writer's text.

| Item | Usable | Used in 74 kits | Actual remainder | Returned |
| --- | ---: | ---: | ---: | ---: |
| Notebooks | 82 | 74 | 8 | 0 |
| Pencils | 167 | 148 | 19 | 1 |
| Postcards | 224 | 222 | 2 | 2 |

**Keep the verification checkpoint open.** Before changing allocation, test when a user decision is actually necessary and whether the checker reconciles dependent values across a whole answer. The two missed opportunities are different. A correct decision to ask takes place before any reviewer is involved. A perfectly quoted sentence can coexist with a wrong table. There was no tuning on these outcomes.

## Usage and constraints

All nine sends with 13 application messages confirmed the same model and ended normally. The server reported 56,376,690,560 parameters despite the filename. It counted 4,442 input and 2,055 generated tokens. Retokenizing public replies yielded 1,021 tokens. The remaining 1,034 can include framing and are an estimate of non-visible output, with no exact reasoning count. The sole review used 1,038 of 2,056 combined generation tokens and stopped normally. The other calls also stayed within their allowances. The evidence points to judgment errors here, with no observed file omission or truncation. First outcomes took 390.34 seconds total, including application overhead. Server startup added about 142 seconds. External inference fees were $0.

## What the tests establish

[The reviewed plan](../support.md) addresses two separate decisions. Does the recommendation follow from the supplied information? Can the checker quote the right words? Myrmia asks the final writer to label assumptions, check all alternatives and avoid selecting a rule by custom. It asks reviewers to check for competing readings even when the answer lists alternatives. Inline sources precede the current answer. The reviewer should copy a continuous excerpt from that answer for approval. A scoped BASIS still has to come from an eligible original source. The parser, budgets, model and number of review opportunities are unchanged. The model can still choose the wrong premise or copy an excerpt incorrectly.

In [offline replay](../../../tests/test_final_text_records.py), holding replies fixed retained the previous decisions across the [40 Myrmia runs](../twenty-results/README.md) and [four earlier pilot requests](../verification-pilot/README.md), including all eight quotation or verdict losses, the unsupported approvals and the six mistaken dismissals. Both task 19 approvals still failed at the existing word limit. The replay ends there without inventing a correction. The old pilot prompts have a separate historical payload check. [Tests with scripted replies](../../../tests/test_support.py) inspect the new messages, numbered repairs, room for evidence and refusal to publish malformed quotes. Replaying old outputs against changed prompts cannot tell us what the model would write.

## How the live run worked

A fresh author supplied [four requests and keys](cases.json). I checked the arithmetic, scope cues and grading criteria before freezing. [The frozen record](freeze.json) identifies build `90d4e0c`, the [protocol](protocol.txt), settings and scripts. The [launcher](../../../benchmarks/twenty/pilot.py) used a clean installation and empty initial client state. The [observer](../../../benchmarks/twenty/observe.py) called `Client.ask` in order 1–4 with only the original user prompt and any files, one registered worker, `sole_model=True`, automatic planning and reasoning, 16 calls and 600 seconds per request. No manual splits, supplied node instructions, responses to questions, corrections or replacement attempts. Only a correct normal return counts as solved. Two independent graders saved their assessments of the first outcomes against the keys before inspecting the calls, review evidence and reopened files. Commentary was added afterward.

The server used one CPU slot, eight threads, a 32,768 context, no warmup and no prompt caching. The local file is named `Qwen4-35B-A3B-Q4_K_M.gguf`. File metadata and reported call identities cannot establish the provenance of the weights. Offline checks ran concurrently. The timing includes variable host load and cannot measure a speed change. This is one build on four new requests. It has no paired baseline and cannot establish an improvement, isolate prompt quality from model ability or justify a change to resource allocation.

## Inspect or verify

The [interactive report](index.html) starts with the original prompt. Use the numbered calls to see the messages and replies. Expand the optional notes for interpretation. First outcomes, grades, assignments, events and a downloadable record follow. The [public data](observations.json) shows application messages and public replies. Local model paths are shortened to filenames. Provider template expansion and private reasoning are absent.

From the repository root with Python 3.12, the first command checks the frozen inputs, scripts, settings, public records and rendered pages. The second checks keyboard navigation, message text and downloads with Playwright and Chromium. The last two replay saved responses without inference. Local checks additionally compared captured traces with the client database and file hashes. The public audit cannot authenticate the original machine.

```sh
python3.12 benchmarks/twenty/pilot_report.py --study support-results
python3.12 benchmarks/twenty/pilot_browser.py --study support-results
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_support tests.test_final_text_records
MYRMIA_OPENJEV=off python3.12 benchmarks/twenty/replay.py
```
