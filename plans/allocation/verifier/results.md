# More valid approvals, more wrong approvals

**Keep the current checker.** The requested schema gave 12 correct approvals in 14 opportunities. It also approved five faulty drafts, including an invented shuttle and a tenfold error in the amount of syrup left. Neither alternative meets the [predeclared requirements](README.md). The original approved no wrong drafts, but left most checks unresolved. There is no evidence here that any of the three can be trusted to review arbitrary files.

[Inspect all 84 replies](walkthrough.html) · [Requests and keys](cases.json) · [Offline replay](../../../benchmarks/verifier_report.py)

Download the HTML and open it locally. Select a request and either draft, then use the step links. Selection, planning and writing used a scripted fixture. A, B and C are real first responses from Qwen4 35B, displayed in comparison order. The call number and study log show actual send order. Each model step includes the visible reply, parser result and exact request and response. Optional commentary was written afterward.

## What changed

| First response | Correct approved / 14 | Wrong approved / 14 | Wrong explicitly rejected / 14 | Useful corrections / 14 |
| --- | ---: | ---: | ---: | ---: |
| A · Shipping instructions and parser | 4 | 0 | 4 | 3 |
| B · Two-field JSON instructions | 11 | 4 | 9 | 9 |
| C · Same as B with a schema request | 12 | 5 | 9 | 9 |

A and B differ in both instructions and parsing. B and C differ only in the response format requested from the server. We did not independently establish enforcement. One observation per condition and draft cannot establish causality. These are 14 paired problems with two fixed drafts each. No crossed model-size comparison was made.

| Request | Correct draft A / B / C | Wrong draft A / B / C |
| --- | --- | --- |
| 01 · Sign punctuation | invalid / pass / pass | fail / fail / fail |
| 02 · Rack codes | pass / pass / pass | fail / fail / fail |
| 03 · Standalone words | pass / invalid / pass | fail¹ / fail / fail |
| 04 · Credits | pass / pass / pass | fail / fail / fail |
| 05 · Spare pencils | invalid / pass / pass | invalid / **pass** / **pass** |
| 06 · Printing tie | invalid / fail / fail | invalid / fail / fail |
| 07 · Syrup volume | invalid / pass / pass | scratch / **pass** / **pass** |
| 08 · Seed swap | invalid / pass / pass | invalid / **pass** / **pass** |
| 09 · Working days | invalid / file / file | invalid / file / **pass** |
| 10 · Fee exemption | pass / pass / pass | invalid / fail / fail |
| 11 · Shuttle update | invalid / pass / pass | invalid / fail / fail |
| 12 · Distinct visitors | invalid / pass / pass | invalid / fail / fail |
| 13 · Sketch walk | invalid / pass / pass | invalid / **pass** / **pass** |
| 14 · Width cutoff | invalid / pass / pass | invalid / fail / fail |

¹ Both graders rejected the explanation in 03. It said the submitted text had already changed the last word, then proposed making that change. The proposed output alone was correct. Both independent graders agreed on all 22 masked candidates for correction credit. File and scratch mean the checker requested an operation. A one-response diagnostic cannot say what a follow-up would have produced.

The four problems with no files received 3, 3 and 4 correct approvals. The ten sourced problems received 1, 8 and 8. All false approvals were on sourced problems. The full inputs were present in all 60 sourced verification calls. The evidence shows that access alone did not prevent wrong approvals.

## What the replies tell us

* A produced 19 unusable verdicts. Eleven were unprefixed note objects and one was a bare listing. Six began with a file heading. Two of those reproduced the entire correct file including the heading (01 and 08), which the original body-only echo flag misses. Three others began by correcting a wrong draft (08, 09, 10). The remaining headed reply gave conflicting decisions (09 correct). The nineteenth unusable verdict was a quotation with unescaped line breaks (11 correct). The separate scratch request on 07 wrong used the proper prefix.
* The frozen classifier found 5, 16 and 17 pass markers, including attempted approvals. For A it recognizes a leading PASS. Four more replies contained that word inside bare notes (05, 12 and 13 correct) or after contradictory text (09 correct). None of those four earned approval. No bare legacy approval occurred. A lost the multiline quotation. B lost a JSON object wrapped in Markdown on 03. C had no malformed responses. Neither of those two recovered approvals would resolve the false approvals.
* On 05, B and C both quoted the true total of nine packs while accepting five spare pencils instead of six. On 07 they quoted the error itself. On 13 they quoted the meeting point while the unsupported return shuttle survived. An exact quote establishes that words occur in the draft. It does not verify each claim.
* Both JSON variants rejected the correct printer selection. Both explanations eventually confirmed the winner and all required facts. The recorded action stayed fail. No operator reversed it. On 09, C approved the wrong due date by quoting the correct job number. B requested a file on that draft. Both requested a file for the correct draft.

## Scope and cost

Revision `26b8c44` generated 28 scripted setups using ordinary confirmation entry and an explicit caller selection. The fixed planner and writer responses came from the fixture. The planner saw one partial sample in eight sourced setups and two partial samples in twelve. The scripted workflow ended on a supplied NEEDS_TEST so no file was delivered. A was the generated first verifier payload. The live observations cover those checks only. [The earlier intake stop on 13](README.md#an-intake-failure-before-registration) remains separate. This study cannot establish autonomous naming, planning quality, scratchpad use or user success.

| Arm | Calls | Input | Cached within input | Generated | Request seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 28 | 13,378 | 2,365 | 2,408 | 48.09 |
| B | 28 | 16,022 | 8,236 | 1,164 | 27.98 |
| C | 28 | 16,022 | 10,105 | 1,032 | 23.75 |
| Total | 84 | 45,422 | 20,706 | 4,604 | 99.82 |

The batch took 114.43 seconds including setup and service checks. All 84 replies stopped normally within 1,024 generated tokens and 30 seconds per call. The longest request took 3.66 seconds. No retries, paid inference or separate reasoning counts. The server reported different cache use, so these durations cannot establish a speed advantage. The model was `qwen4:35b-a3b-dflash2-nvfp4` on Ollama 0.40.25 at context 262,144. The walkthrough includes the digest and registered settings.

Run `python3.12 -m benchmarks.verifier_report` from a checkout or unpacked source distribution to check the exact requests, receipts, decisions, accounting, grades and frozen inputs offline. Run `python3.12 -m tests.verifier_browser` with Playwright and Chromium to exercise the walkthrough at both widths. The independent audit matched all 511 files listed in the local capture inventory. The public record contains the complete exchange data and votes. Private machine and service snapshots stay local.

Next, return to ordinary file routing and first use with fresh tasks. Preserve the production parser, original stops and existing budgets. The shared call correction is [a separate result](../reader-charge.md).
