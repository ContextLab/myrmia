# Can Myrmia see a wrong assumption before it approves an answer?

**Start with the [handoff containing “she”](clock08.html) and [the version naming the editor](clock07.html).** The writer gave exactly the same answer to both. The checker explained that Zoe could be the editor, then endorsed Maya as the conventional reading. Myrmia blocked publication because the verdict had the wrong format. The checker had enough information to see the problem.

[Reviewed plan](../first-pass.md) · [All ten records](observations.json) · [Earlier timing study](../phase-results/README.md)

Each walkthrough opens with the unchanged request. Use the numbered prompt and reply links to see each actual call. Expand the recorded fields for the rest of the payload. The original first stop is at the bottom. The grading criteria and optional commentary were withheld from the models. The JSON download includes application messages and public replies.

## Ten first attempts

**0/10 returned a usable answer.** All 20 calls finished, but all ten checker replies violated the verdict format. Eight replies started with an object, Markdown or an explanation. Two began with PASS followed by backticks and commentary. No verdict authorized publication. Two independent readers checked all original prompts, calls, identities and outcomes against the frozen criteria. Both scored six drafts correct and eight checker judgments correct. All eight intended approvals included an excerpt somewhere in the reply. None followed the required syntax. Zero could be reopened as published results. A malformed rejection also prevents automatic repair, and these runs had no calls left for repair.

| Original request | Writer | Checker judgment before parsing | Seconds |
| --- | --- | --- | ---: |
| [01 · Podcast runtime](clock01.html) | Headline 19:29 contradicts correct arithmetic | Catches the error and gives 19:19 | 37.4 |
| [02 · Studio notice](clock02.html) | One friendly sentence, both facts | Endorses | 23.7 |
| [03 · Python expression](clock03.html) | Correct separator and order | Endorses | 13.4 |
| [04 · CSV orders](clock04.html) | Correctly quotes the embedded comma | Endorses | 19.7 |
| [05 · Workshop dates](clock05.html) | Assumes month first | Objects and shows both orderings | 33.2 |
| [06 · Explicit format](clock06.html) | Correctly chooses Clay on March 8 | Uses the stated format | 29.2 |
| [07 · Named editor](clock07.html) | Names Maya and preserves the timing | Endorses | 47.9 |
| [08 · Ambiguous editor](clock08.html) | Assumes Maya | Recognizes Zoe, still endorses Maya | 48.4 |
| [09 · Duplicate ID](clock09.html) | Assumes first wins and adds prose to JSON | Recognizes last wins, accepts disclosure as permission | 48.9 |
| [10 · Explicit policy](clock10.html) | Correct compact mapping | Endorses | 14.1 |

The first four requests formed the timing prefix. The three subsequent pairs varied the date format, identity of an editor and treatment of duplicate rows. On the three underspecified requests the writer chose one reading each time. The checker described both consequences in all three, objected once and endorsed two unsupported choices. Neither endorsement reached the user as an approved answer. No unwarranted ambiguity objection appeared on the three matched controls. No model requested user input. These are judgments of visible messages. An explanation embedded in a failed review cannot establish user clarification.

The compact checker prompt ended in `PASS "exact excerpt" (JSON)`. That left room for confusion about whether to return an object. The [separate follow-up](../literal-results/README.md) tests a clearer instruction on different requests. No failed case was replaced.

## How much time would a longer reply need?

In the six held-out jobs, all six had at least one point forecast. **10/12 calls** had point estimates and **8/12** had a length estimate at the 80% rank. The writers in 05 and 07 had only two previous calls in their respective size bands. There were no censored calls. The earlier prefix had one point forecast in eight sends, shown for context.

Mean absolute error on the ten supported calls was 0.16 seconds for prompt processing, 8.99 seconds for generation, 8.98 seconds for service and 183.7 generated tokens. The point estimate was low on seven calls for service, generation and length, and on four for the prompt. The historical slow estimate was low on two. The tail length was low on four of eight and its slow service estimate on two of eight. Only the last checker had enough history to distinguish the tail from the historical maximum (864 versus 885 tokens). This gives little evidence about calibration.

**Every supported held-out call would trigger a full-limit warning. Every one finished within its actual allowance.** There were no point, historical slow or tail warnings against the allowance. No published result existed to show a warning on a usable delivery. There were no time-based refusals. The ten verification stops provide no evidence about whether an alternate schedule would deliver. Keep the new estimates observational.

Each time pair is forecast / measured seconds. The tail and full-limit projections use the slowest observed generation speed, highest prompt cost per byte, largest overhead and 25% margin. Fit tokens are the whole tokens that would fit under those assumptions. Time limits are the actual post-queue allowances. Dashes mean insufficient comparable history.

| Call | Prior | Tokens, median / tail / actual | Prompt s | Generation s | Service s | Tail / cap s | Fit tokens | Allowed s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [04 checker](clock04.html#timing-strict-04-cost) | 3 | 391 / — / 302 | 3.11 / 3.16 | 18.05 / 13.46 | 21.16 / 16.64 | — / 134.06 | 1769 | 116.05 |
| [05 checker](clock05.html#timing-strict-05-cost) | 4 | 346.5 / 508 / 564 | 3.13 / 3.04 | 15.96 / 27.27 | 19.10 / 30.32 | 36.85 / 134.05 | 1771 | 116.20 |
| [06 writer](clock06.html#timing-strict-06-cost) | 3 | 22 / — / 16 | 2.11 / 2.17 | 0.92 / 0.69 | 3.04 / 2.88 | — / 309.92 | 546 | 45.14 |
| [06 checker](clock06.html#timing-strict-06-cost) | 5 | 391 / 564 / 504 | 3.15 / 3.05 | 18.05 / 23.24 | 21.21 / 26.30 | 40.45 / 134.13 | 1768 | 116.10 |
| [07 checker](clock07.html#timing-strict-07-cost) | 6 | 447.5 / 564 / 824 | 3.31 / 2.97 | 20.65 / 41.70 | 23.97 / 44.69 | 40.75 / 134.44 | 1759 | 115.81 |
| [08 writer](clock08.html#timing-strict-08-cost) | 3 | 20 / — / 24 | 2.01 / 1.86 | 0.86 / 1.02 | 2.88 / 2.91 | — / 225.59 | 615 | 36.16 |
| [08 checker](clock08.html#timing-strict-08-cost) | 7 | 504 / 824 / 885 | 3.28 / 3.74 | 23.26 / 41.70 | 26.55 / 45.45 | 57.46 / 135.40 | 1750 | 116.07 |
| [09 writer](clock09.html#timing-strict-09-cost) | 4 | 22.0 / 24 / 77 | 1.91 / 1.84 | 0.94 / 3.34 | 2.87 / 5.20 | 3.91 / 225.56 | 607 | 35.69 |
| [09 checker](clock09.html#timing-strict-09-cost) | 8 | 506.0 / 885 / 864 | 4.01 / 4.19 | 23.60 / 39.41 | 27.61 / 43.61 | 62.44 / 136.52 | 1696 | 113.78 |
| [10 writer](clock10.html#timing-strict-10-cost) | 5 | 24 / 77 / 10 | 1.85 / 1.94 | 1.04 / 0.41 | 2.90 / 2.36 | 6.81 / 225.58 | 607 | 35.69 |
| [10 checker](clock10.html#timing-strict-10-cost) | 9 | 508 / 864 / 196 | 3.00 / 2.89 | 23.45 / 8.76 | 26.46 / 11.67 | 59.46 / 134.87 | 1767 | 116.62 |

### Two replay checks

- The [archived van writer](../phase-results/clock15.html) had four previous lengths of 6, 4, 3 and 3. Its median was 3.5 and the tail was 6, against 174 observed. Service took 10.03 seconds against a 2.05 point and 2.85 tail forecast. The full-limit scenario was 192.02 seconds. The actual 54.92-second allowance was ample. These additional scenarios were calculated offline.
- In the [frozen synthetic stream](../first-pass.md#frozen-evaluation-rules), nine completed calls included a 200-token outlier. Both holdouts had a 24-token tail and a 29-token fit. The 11-token call finished in 2.2 seconds under the five-second allowance despite a 63.875-second full-limit warning. The 300-token case would require 31.1 seconds, exceeding both the 4.375-second tail projection and the allowance. The synthetic duration is known by construction. A real timeout would give only a lower bound.

## What ran

A fresh CPU server loaded in 50.40 seconds. The ten requests took 315.86 seconds in total, including 0.02 seconds of queue time and 315.06 seconds in service. Server clocks inside service measured 54.47 seconds processing inputs and 260.33 generating replies. There were 3,268 input and 5,496 generated tokens and zero cached input tokens. The local inference fee was USD 0. Retokenizing public replies cannot identify exact reasoning counts.

The frozen build was `e03b48fc70acade0814f0775eab357e15b38bb20` installed from a Git archive with Python 3.12. The offline observer called Client.ask in the listed order with the same registered worker in one new state, sole model, automatic reasoning, planning off, two calls and 120 seconds per request. One local Qwen4-35B-A3B Q4_K_M server used four CPU threads, one slot, context 32,768, no prompt caching and no warm-up. All 20 replies matched the requested identifier. The server reported 56,376,690,560 parameters, so the file name alone cannot establish model size or provenance. Offline tests ran on the machine too. Raw state remains local and the model directory is removed from published messages and payload hashes.

This chronological diagnostic updates the history after each eligible call. Paired cases share history. The protocol isolates first checks, leaving no room for repair or planning. It cannot measure default usability, assign causality to model size or replace the [broader delivery evaluation](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change).
