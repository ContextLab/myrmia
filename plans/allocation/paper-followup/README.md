# Where did the answers stop?

**Neither Myrmia route delivered an answer on any of six new long papers.** Direct Qwen returned six replies. Four met the requested format. Independent readers found two supported by the supplied material. All twelve Myrmia requests completed their handoffs. Six of six did so without a bare command under the revised instructions, compared with four of six under the default. Keep the default unchanged.

[Study plan](plan.md) · [Assessment](assessment.md) · [Reader design](reader-plan.md) · [All scores](results.json) · [Call audit](audit.json) · [Independent judgments](judgments.json) · [Archive hashes](proof.json)

These are six selected [QASPER v0.3 training questions](../../published-benchmarks.md#3-qasper--finding-support-in-research-papers), one per paper. They are disjoint from the [stopped study](../long-papers/README.md). We left validation untouched. All 18 assignments closed with receipts. We used the frozen question and JSON contract, no intervention, replacement or operator retries. Each Myrmia call to Client.ask supplied paper.txt as an attachment. Direct received one user message with the full text inline. Inputs were text and captions. The model saw no answer key.

## Walk through a request on the study machine

Open `.benchmarks/paper-followup/walkthrough.html`. Choose an example. The first screen shows the request and file, with buttons for the other routes on that question. **Next** names the next role. **Exact prompt** reveals every message in order. **Response** and **Changes** jump to the reply and its effects. Expand the records to see timestamps, usage and raw events. The final screen distinguishes a returned answer from a saved draft. Browser history and the step selector work throughout.

Try these addresses after the filename. Paper numbers in the selector start at 1. Case IDs start at 0. Call numbers start at 1.

| Start | Follow the evidence |
|---|---|
| `#3-A/0` | Read the question, then see what the planner received. |
| `#3-A/4` | A section reader returned a command. Next shows the correction request including the reply. |
| `#3-B/6` | A local check rejected punctuation. Call 7 links back to the failed check. |
| `#3-A/11` | Compare the writer's answer with the reviewer's exact echo on call 12, then check the caller error. |
| `#5-B/8` | A planner request stopped before execution to protect the remaining eight calls. |
| `#4-D/0` | See the entire inline request, one reply and the actual return. |

## What reached the user?

| Route | Returned | Scorable | Supported | Answer F1 | Text evidence F1 | Full evidence F1 |
|---|---:|---:|---:|---:|---:|---:|
| A · default | 0/6 | 0 | 0 | 0 | 0 | 0 |
| B · revised reader and merge instructions | 0/6 | 0 | 0 | 0 | 0 | 0 |
| D · Direct | 6/6 | 4 | 2 | .2915 | .2889 | .3175 |

All scores use six assignments per route. Each missing prediction earns zero. All 12 Myrmia requests ended in PromptError with no publication. All six Direct replies were unflagged candidates. Two wrapped JSON in Markdown fences and failed the strict parser. We left the text unchanged. No returned reply was excluded for a service flag. No reference was unmapped.

| Paper ID in reader | A final event | B final event | D support review |
|---|---|---|---|
| 0 | Command object | Mixed writer reply | Malformed |
| 1 | Answer before verdict | Answer before verdict | Measures unsupported by captions |
| 2 | Rejected | Rejected | Two methods unsupported by text |
| 3 | Echo | Echo | Malformed |
| 4 | Command object | Command object | Supported answer |
| 5 | Command object | Rejected | Justified Unanswerable |

Two fresh Codex agents independently read each scorable reply, citations and supplied paper, blind to route and scores. Both agreed on all four support decisions. A third blind agent resolved a disagreement over missing visual evidence in 5-D. The diagram was unavailable. The text gave no cluster total. This was the sole reference marked unanswerable, and the sole perfect answer score. Cases 1 and 2 had media references. The two readers found missing table material in both. Case 4 had adequate support even though native answer F1 was only .3934. These judgments measure support in the supplied material. They are separate from the authors' automatic scores and from Myrmia's own checks.

For either Myrmia route minus Direct, paired 95% percentile intervals were [−.604, −.059] for answer F1, [−.611, −.056] for text evidence and [−.635, −.056] for full evidence. A minus B was zero throughout. The 10,000 paired resamples with seed 37 describe variability within these six selected papers only.

## What did the models actually receive?

A separate agent inspected all 166 calls. Each planner got the file inventory. On paper 3 neither planner got a sample. The other ten received the first 3,350 bytes. Across 39 planner operations, 35 returned pages and four found no match. Three further commands from B's readers were rejected (0-B calls 5 and 7, 4-B call 8). All 42 workspace receipts appeared in following prompts. No shared note was written. Two writer lookups, 0-A call 8 and 0-B call 10, came back empty. On 0-B call 11 Myrmia rejected a mixed command and answer before review.

All 62 sections reached readers. All 74 published intermediate replies matched the saved text, including 12 merges. Every writer received its merge and ranked original passages, 220 excerpts across the 12 first writer requests. This verifies access. For example, five identical replies on 5-B calls 9–13 were faithfully repeated in the merge input. Repetition can give a writer little useful information.

A had four clean transfers and B had six by both automatic and independent checks. A bare command disqualified 3-A (calls 4, 7, 9) and 4-A (7, 9, 12) even though the next prompts requested corrections. These six replies were recorded but excluded as complete timing samples. No extra downgrade was needed. A rejected prefixed operation and a local punctuation repair count separately under the [original rule](../long-papers/plan.md). B minus A was +.333 [0, .667]. B qualifies only for fresh confirmation. The revised guidance appeared in 19 attempts (22 calls including follow-ups) across 0-B, 3-B and 4-B. Planning left no spare calls for the revised guidance on the other three. This comparison cannot isolate an effect of the heading guard, timing change or any single instruction.

Eleven reviewers received the actual writer draft and source context. Eight gave **NO VERDICT**. Four returned command objects, two repeated the draft and two gave JSON before a rejection. All six shown the short optional workspace guide gave no verdict, compared with two of five without it. Remaining budget and task difficulty also varied. Three returned **FAIL** with no calls left. The trace reviewer found substantive concerns even there. On paper 2 one reviewer counted five methods and another claimed all twelve where seven were visible in their context. On 5-B the reviewer demanded evidence IDs for an abstention despite the empty-list rule.

## Where did the budget go?

| Route | Calls | Input | Cached input | Generated | Elapsed seconds | Service seconds |
|---|---:|---:|---:|---:|---:|---:|
| A | 78 | 160,193 | 64,709 | 8,386 | 255.47 | 253.24 |
| B | 82 | 167,895 | 77,028 | 8,118 | 237.55 | 235.27 |
| D | 6 | 68,322 | 81 | 1,013 | 120.24 | Unmeasured |

Sums across assignments. Cached input is part of input. Reasoning was disabled and separate counts were unavailable. Local provider charges were $0. That excludes machine time and independent review. Direct had one call and 180 seconds. Myrmia had up to 16 calls and 600 seconds per assignment. This is a comparison of ordinary routes with different compute budgets.

Five Myrmia assignments used all calls (1-A/B, 2-A/B, 5-B). Seven stopped with one to seven uncommitted, 18 total on A and 14 on B. None remained held. Myrmia added a combined 30.071 seconds to 15 calls across 11 distinct reader tasks. Fourteen counted as complete timing samples. Call 7 on 3-A returned a bare command. None exceeded its original floor. The [audit](audit.json) lists each floor, nominal allocation, time left at send and observed service. These runs give no evidence that extending time was necessary.

**Next experiment.** Test whether ending the review prompt with the required verdict helps while retaining every evidence check and available tool. Measure correct approvals and rejections as well as parse failures. Separately test protecting a repair and recheck before optional planning reads. Track lost evidence as well as deliveries. More total calls alone would leave the seven early stops unexplained. General resource allocation, Stage 1C and validation remain open.

## Verify the records offline

The measured revision was 928511a, Python 3.12.11. A used da74e8b. B used that runtime plus the [guidance patch](../../../benchmarks/long_papers/guidance.patch) in a disposable copy. One local Ollama 0.40.25 worker served qwen4:35b-a3b-dflash2-nvfp4 (digest 43527c09f44f…, context 262,144, no inference seed). The [plan](plan.md) fixes order, selection and limits.

Use the reporting checkout with the original private series, grades and packets in place. The audit also requires the original ratings.json (two lists in each reader's packet order, each entry a pair of support and missing-visual booleans) and adjudication.json (the disputed packet). The keys stay private. The following commands send no requests. The browser test requires Playwright and Chromium.

```sh
export MYRMIA_OPENJEV=off
python -m benchmarks.long_papers.audit > /tmp/myrmia-paper-audit.json
cmp /tmp/myrmia-paper-audit.json plans/allocation/paper-followup/audit.json
python -m benchmarks.long_papers.followup
python -m tests.paper_followup_browser
```

## Reproducing the experiment

Use the measured revision in a clean checkout on the study machine. Follow the [original input and evaluator instructions](../long-papers/README.md#how-to-reproduce-the-comparison). Keep the verified training file and evaluator in .benchmarks/spending. Do not copy any other private observation into the new series. Use Python 3.12, the pinned local worker, an idle service and the disk, memory and version checks in the [original protocol](../long-papers/plan.md). The training set is sufficient.

These commands only rehearse. They should pass before collection.

```sh
export MYRMIA_OPENJEV=off
python -m unittest tests.test_paper_followup tests.test_long_papers tests.test_short_papers tests.test_qasper
python -m benchmarks.long_papers.control
python -m benchmarks.long_papers.run rehearse --followup
```

Only the series command below contacts the model. It can make up to 198 calls and take up to 138 minutes of assignment time plus setup. It uses no paid provider. Never resume a stopped series. Grade once after a terminal record on the measured revision.

```sh
python -m benchmarks.long_papers.run series --followup
python -m benchmarks.long_papers.grade --followup
```

The original series is separate. The follow-up uses .benchmarks/paper-followup. A case such as 0-A means the first paper on the default route. Each closed case has an input, resource observations, a capture and its digest. Only closed answers with a valid prediction appear in the two independent reader packets. Give each reader just their own blind.json. Inspect all evidence and the full supplied paper as specified in the plan. Keep the mapping private until both have finished. Report all disagreements.

For an individual closed A or B case, inspect a copy. Substitute the actual case name in this example.

```sh
inspect_dir=$(mktemp -d)
cp -R .benchmarks/paper-followup/series/0-A/state "$inspect_dir/"
python -m myrmia --state-dir "$inspect_dir/state" serve
```

Select **Runs → Inspect submissions and drafts → Walk through this submission**. D has no board state. Its private capture records the actual single request, response, service-reported model and token counts. Keep all full inputs, captures, states, packets and walkthroughs on the study machine.
