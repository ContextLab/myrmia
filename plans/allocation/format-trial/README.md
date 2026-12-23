# One writer repaired its JSON. What reached the caller?

**None of the twelve Myrmia requests returned an answer.** Nine reached model review and got no usable decision. Two stopped during the merge. One lacked the two calls needed to revise and review. All twelve callers saw `PromptError`. That one error label hides three different failures. Direct Qwen returned text six times, including four valid answers by format. Independent readers found gaps in all four.

These are six new QASPER **training** questions, each tried three ways. This is a diagnostic on a published dataset. It does not establish general performance or a validation score. We changed no defaults. The [previous stopped series](../live-planning/README.md) remains separate.

## Walk through the sixth paper

On the collection machine open `.benchmarks/format-trial/walkthrough.html#5-A/0` or choose **Paper 6 · Default Myrmia · 5-A**. The menu numbers papers from one. The records use indices 0–5. Start with the exact user request and attached paper. **Next** follows each actual model call, then shows the caller outcome. Choose any call to jump back.

* **Model** and **Node** identify the worker and assignment. **Exact prompt** shows every message in order. **Locate in prompt** selects the displayed excerpt. Open **Files, text commands and request details** to see how much of the source was present, commands available through text and the raw payload. A file being listed does not imply that the entire file was sent.
* **Model response** shows what came back. Expand the recorded response for usage and finish information. **What changed** separates shared storage, nodes, artifacts and records. It covers activity until the next send or end of run. Use the receipts to tell an actual operation from a request the model wrote in its reply.
* At **call 6** a reader found the relevant paragraph ID. The later merge at **12** saved a clarification request and lost that ID. The writer could see the method names on line 185, without the paragraph label E78. Line numbers and paragraph IDs are different.
* At **13** the writer wrapped JSON in Markdown. Myrmia rejected that shape locally and released an unused review reservation. At **14** the writer received both the feedback and the failed draft. It removed the fences. Its replacement still cited nonexistent E185. At **15** the reviewer received that exact replacement and supplied an answer instead of a verdict. Choose **Next** to see the failure returned to the caller.
* Compare **5-P**. Its merge dropped the ID at call 11. By call 15 the writer had no optional workspace or lookup instructions. The same format error left just one call after release. No revision or review followed. **5-D** shows the single full-paper comparison.

Those observations were made after collection. No one supplied a plan, chose excerpts, rewrote an answer or answered a clarification during measurement. The walkthrough is private because it includes original papers and requests. The [public examples](../../../docs/_static/walkthrough.html) cover other saved tasks.

## Outcomes and costs

A uses ordinary `Client.ask` with the attached file. P sets only `protect_tree_recheck=True`. D sends the original goal and paper inline in one direct call. All 18 assignments closed. All 149 sends used local `qwen4:35b-a3b-dflash2-nvfp4` with a 262,144-token context. The service reported no separate reasoning counts. Cached tokens are included in input. Seconds sum caller time across assignments. The API charge was $0. Local execution consumed time and compute.

| Route | Returned | Gradeable | Strictly supported | Calls | Input | Cached | Generated | Seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 0/6 | 0 | 0 | 73 | 155,544 | 78,270 | 10,244 | 254.02 |
| P | 0/6 | 0 | 0 | 70 | 153,016 | 79,371 | 10,692 | 239.86 |
| D | 6/6 | 4 | 0 | 6 | 82,392 | 80 | 1,095 | 138.57 |

Each route tried the same six questions. No returned answer was flagged for exclusion. Direct responses 4 and 5 were malformed. On 0–3 respectively, the readers found insufficient evidence for database access, confusion between an existing method and the new contribution, an uncited software name and incomplete support for a comparison. Two independently shuffled readings agreed on every support decision. They differed on whether 2-D lacked visual evidence. A blind third reader found no missing visual and agreed support was insufficient. Strict support requires both initial readers.

| Mean native F1 across all six | Answer | Text evidence | Full evidence |
|---|---:|---:|---:|
| A and P, each | 0 | 0 | 0 |
| D | 0.01454 | 0.05556 | 0.05556 |

The paired A minus D and P minus D answer differences were both −0.01454 [−0.02676, −0.00324]. Both evidence differences were −0.05556 [−0.16667, 0] for each comparison. A minus P on all three scores and every strict support difference were 0 [0, 0]. Intervals use 10,000 paired bootstrap samples of six papers, seed 37. All-zero samples give zero-width intervals even with very little evidence. They do not establish equivalence.

## Where the budget went

Each Myrmia assignment had 16 calls and 600 seconds. **Minimum** covers the selected tree, writing and review after planning. **Extra** counts optional sends, including tools and revisions. Both local rejections released one held call. On paper 2 both merges stopped at the generation limit of 512 tokens on call 8. The two planned final sends never occurred. That explains eight calls left from six originally spare.

| Paper and route | Planner calls | Minimum | Spare | Extra | Released | Sent | Left | Last obstacle |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 0-A | 1 | 9 | 6 | 3 | 0 | 13 | 3 | No verdict |
| 0-P | 1 | 9 | 6 | 2 | 0 | 12 | 4 | No verdict |
| 1-A | 2 | 9 | 5 | 4 | 0 | 15 | 1 | No verdict |
| 1-P | 2 | 9 | 5 | 0 | 0 | 11 | 5 | No verdict |
| 2-A and 2-P each | 1 | 9 | 6 | 0 | 0 | 8 | 8 | Merge cut short |
| 3-A | 1 | 9 | 6 | 0 | 0 | 10 | 6 | No verdict |
| 3-P | 1 | 9 | 6 | 2 | 0 | 12 | 4 | No verdict |
| 4-A | 1 | 8 | 7 | 3 | 0 | 12 | 4 | No verdict |
| 4-P | 1 | 8 | 7 | 3 | 0 | 12 | 4 | No verdict |
| 5-A | 1 | 11 | 4 | 4 | 1 | 15 | 1 | No verdict after revision |
| 5-P | 1 | 11 | 4 | 4 | 1 | 15 | 1 | Local rejection |

A and P planners saw matching source ranges of 3,349–3,350 bytes per pair. Protection applied on 0, 2, 3 and 5 with limits of 5, 5, 5 and 3 planner calls. The explicit workflow filter excluded 1 and 4. No planner reached its limit or refused a call. Differences in spending cannot be attributed to that cap. Keep it opt-in.

Initial timing forecasts were unknown. Fifteen section calls across twelve tasks received a combined 37.76 additional seconds of allowance. Thirteen gave complete samples. Only 2-P call 6 exceeded the original 10.744-second floor, taking 11.113 seconds with a 13.430-second timeout. No call timed out. Added allowance is distinct from elapsed time.

## What failed inside Myrmia

**Transfer.** The audit matched the automatic structural count, 1/6 A (3-A) and 2/6 P (1-P and 4-P). A minus P was −0.167 [−0.667, 0.333]. Every published summary reached its parent intact. A clarification request passed as the entire summary on 3-A call 8. The other seven completed trees contained reader or merge commands. No shared notes were added. The 84 section calls and 21 merge calls consumed 254,720 input tokens and 17,543 generated tokens.

**Format.** Each route recognized three of six requests. Two reached the check per route. Paper 4 passed locally on each. On each route Myrmia correctly rejected one of the two initial drafts it checked. It checked a third draft on A, the revision on paper 5, which passed. Neither rejected draft consumed model review. Only A had two calls available after release (three versus one). Both requests were within the repair count limit. Timing feasibility was unknown. A actually made both calls, with 541.87 seconds left at revision. One of two rejected drafts was corrected, zero approved, zero delivered and zero supported. Both Myrmia routes used the check, so this comparison cannot measure its causal effect.

**Review.** Ten reviewer calls on nine requests received the exact draft, one summary and the same ranked excerpts as their writers. On 0-A Myrmia rejected a combined list, read and notes command. The reviewer got a second turn with no new source material. Final replies included four bare lists, a note command and four answers. No parsed approval or rejection occurred. Three independent judges examined every turn. They agreed on nine. On 4-P call 12 one counted a rejection and two found neither verdict. The proposed change concerned a broad statement in the first paragraph. Full source inspection showed that paragraph also contained the relevant comparison. The label and comparison appeared separately on source line 3. The reviewer also lacked enough visible evidence to endorse the other citations. The note never ran and earned no credit.

**Next experiment.** Isolate review instructions from the original answer-writing instructions. Check whether a reviewer can give a justified decision when the exact cited paragraphs are present and acknowledge when evidence is missing. Use the same drafts for comparison before spending more on new runs. Keep testing evidence loss through merges and the cost of a reserved correction. This series shows one actual format correction and no successful end-to-end recovery.

[Native scores and per-assignment costs](results.json) · [Calls, role totals, spending and independent assessments](analysis.json) · [Audit decisions](inspection.json) · [Source digests](proof.json)

## Reproduce the checks

The [collection protocol](plan.md) and [assessment](assessment.md) describe eligibility, stopping and scoring. The measured Git revision is d0d44a5. It uses the unchanged Myrmia runtime from 9ee3178. Rehearse and collect only from that revision on a clean checkout with the verified QASPER training file, evaluator and the specified local service. No paid calls. An independent repetition can take up to 198 calls and 138 minutes of assignment time plus setup. Never reuse a started series or replace a stopped assignment.

```sh
python -m benchmarks.long_papers.control
python -m unittest tests.test_format_trial tests.test_live_planning tests.test_document_format
python -m benchmarks.long_papers.run rehearse --format-trial
```

For a new study only, run `python -m benchmarks.long_papers.run series --format-trial` once, then `python -m benchmarks.long_papers.grade --format-trial` once after terminal status on the same revision. The collector writes a private series, grade keys and blind answer packets under `.benchmarks/format-trial/`. The reporting checkout adds the offline scripts. Its one-time `python -m benchmarks.long_papers.format_reader prepare` step pins original files and grading instructions and creates the independent review packets. It requires the private series and fresh output paths for the public proof and results. The reading and audit decisions are separate human or agent inputs. No model output is repaired by the observer.

On the reporting machine with the archived originals and readings, the following commands verify and rebuild the private page and public analysis. Use a Python environment with Playwright and Chromium for the browser test.

```sh
python -m benchmarks.long_papers.format_reader
python -m benchmarks.long_papers.format_analysis > /tmp/myrmia-format-analysis.json
cmp /tmp/myrmia-format-analysis.json plans/allocation/format-trial/analysis.json
python -m tests.format_trial_browser
```

The public repository contains scores and summary records. Papers, full messages, downloads, state directories and individual review packets stay local. Downloads in the reader preserve the response text exactly. The reader supplies a filename for convenience. It never makes a new model call.

### Inspect a saved run on the board

On the collection machine use a temporary copy of a closed A or P state. Substitute the case you want to inspect. Direct has no Myrmia board state.

```sh
inspect_dir=$(mktemp -d)
cp -R .benchmarks/format-trial/series/5-A/state "$inspect_dir/"
python -m myrmia --state-dir "$inspect_dir/state" serve
```

Choose **Runs → Inspect submissions and drafts → Walk through this submission**. See the [earlier board instructions](../paper-followup/README.md#reproducing-the-experiment) and [evaluator setup](../long-papers/README.md#how-to-reproduce-the-comparison) for details.
