# A reader timed out with more than nine minutes left

**No comparison is possible.** One of 18 assignments closed. The second stopped on an uncertain model call. Sixteen never started, including all Direct calls. No answer reached a user. There is no evidence that the revised prompt helps or hurts. The default stays unchanged.

[Study plan](plan.md) · [Private replay design](reader-plan.md) · [Frozen scores](results.json) · [Record hashes](proof.json)

At revision 1edd83a we tested the same local Qwen4 35B model on the first of six selected long papers from the [QASPER training split](../../published-benchmarks.md#3-qasper--finding-support-in-research-papers). This tests file handling and source support under a fixed JSON contract. A uses the default runtime from e515e3b. B revises the instructions for internal readers and merges in an isolated copy. D is the single-call baseline. The study did not open validation. No answer or evidence annotations entered the model prompts. The 14 evaluator controls passed before measurement and at grading.

## What reached the caller?

A received the question and a 54,163-byte paper from a fresh Python profile. The plan reserved eight mandatory operations after one planning call. The planner got an inventory and no sample. Myrmia created five readers and a merge. All ten calls had the requested model and a 262,144-token window. There were no workspace operations, shared notes or document lookups.

| Calls | What happened | Input tokens | Generated | Service seconds |
| --- | --- | ---: | ---: | ---: |
| 1 | The planner proposed no extra tasks. The document tree still ran. | 538 | 97 | 2.928 |
| 2–6 | Five readers got complete assigned passages with 512-byte overlaps. The last reply contained only punctuation. | 13,414 | 762 | 34.024 |
| 7 | A repair saw the final passage again and supplied text that passed the local check. | 2,413 | 173 | 5.694 |
| 8 | The merge got all five saved replies. Its entire response was a Markdown heading and a file-list command. | 1,282 | 10 | 2.489 |
| 9 | The writer got the saved command and 21 original excerpts separately. It produced a candidate. | 1,284 | 198 | 4.027 |
| 10 | The reviewer saw the candidate and the same source excerpts. It repeated the entire 839-byte draft without giving a verdict. | 1,459 | 198 | 3.150 |

**Six transfers verified, zero clean completions on inspection.** The five accepted reader replies used answer-and-evidence JSON, including a fenced reply. The merge saved 20 bytes and executed nothing. The automatic metric reports clean because the Markdown heading hid the command from the detector. The independent trace audit disqualifies that result under the frozen bare-command rule. The stored scores retain the original classification. Of 21 source excerpts in both writer and checker prompts, 19 mapped uniquely to original bytes. Two had no unique match. We cannot infer reliance on the merge. The checker gave neither approval nor rejection. The caller received a PromptError. There was no publication or download. The root draft and six intermediate publications do not count.

The ten calls used 20,390 input tokens (424 reported cached) and 1,438 generated tokens. Recorded service totaled 52.313 seconds over 52.648 seconds of caller time. The process took 53.079 seconds. Six calls remained and none were held. The only closed assignment had a missing prediction. Answer F1 and both Evidence F1 scores were zero. There were no structurally valid returns for either blind reader to assess. In the raw score file, assigned zeros and paired intervals include missing assignments by construction. They cannot estimate performance. B and D have no closed observations. Independent reviewers inspected the closed trace and the failed attempt separately.

## Why B stopped

A separate fresh profile started B. Its first four section prompts had the revised guidance, access to the correct source ranges and an optional tool offer. The first three reads took 5.947, 5.794 and 5.326 seconds. They passed the local checks. With three completed reads of this size, the estimator switched from byte-based shares to 1.25 times the slowest measured read. The fourth reader received **7.434 seconds**. Its prompt had 12,989 input bytes and a 512-token output limit.

The run still had 581.280 seconds and 12 calls at that decision. Five operations were mandatory. The [allocator](../../../myrmia/allocation.py) set aside one second for saving and 14.868 seconds for both remaining measured reads. The [time calculation](../../../myrmia/resources.py) distributed all 565.412 spare seconds among the three unmeasured operations. Dispatch overhead reduced the active timeout to 7.432 seconds. The local wait expired with 573.843 seconds left. The timeout establishes only a lower bound. We do not know whether more time would have yielded a correct reply.

The observer then stopped because the fifth send lacked a reply. The failed profile, inspected on a temporary copy, showed five dispatches, four receipts, one transport error, 11 uncommitted calls and zero held. The last section, merge, writer and checker did not run. The four known calls account for 8,550 input tokens (1,037 cached) and 567 generated tokens. Final call usage and eventual provider behavior remain unknown. Both arms used local Ollama 0.40.25 with reasoning disabled, no sampling seed, no provider charge and no separate reasoning counts. The study did not retry or continue after uncertainty.

The next allocation test should vary the time available to an active measured reader while protecting the save allowance, outstanding calls, timeout lower bounds and downstream work. A separate correction should prevent heading-wrapped commands from becoming evidence. The writer and checker still need independent tests. [Stage 1C](../../practical-implementation.md#1c-show-the-user-what-happened) and published benchmark evaluation remain open.

## Inspect the original trace privately

On the study machine, open `.benchmarks/long-papers/walkthrough.html` locally. The question and format request appear first. Follow **Next** through all ten recorded calls. The sections show exact prompts, original passages and previous summaries, the model response and changes through the next call. Check **Recorded time allocation** for each allowance. Call 8 shows the merge and call 10 shows the echo. Observer notes are optional. Only A has a closed capture. B and the unattempted rows are labeled on the final screen. The page includes the original paper and must stay private.

On the reporting revision, `python -m benchmarks.long_papers.reader` rebuilds the page from the original private files after checking them against the published hashes. `python -m tests.long_papers_browser` checks it in offline Chromium at both phone and desktop widths. The operator walkthroughs use the same call display code and retain their earlier HTML bytes.

## How to reproduce the comparison

Use a clean Git checkout at the measured revision 1edd83a, Python 3.12, a private working directory and the [pinned training input and evaluator](../spending/papers.json). Put qasper-train-v0.3.json and evaluator.py in .benchmarks/spending. The validation split is unnecessary. Keep the original QASPER terms. The [task renderer](../../../benchmarks/spending/qasper.py) numbers the supplied paragraphs and captions. The model sees the question, a fixed JSON request and the paper. The grader sees separate annotation data after collection.

The [plan](plan.md) lists the local model, service and resource requirements. The commands below use the repository root. The first three checks are offline. Only the series command sends model requests. Allow up to 198 sends and 138 minutes of assignment time plus setup and verification. The first time you use the local model, check its installed digest and context. Close other inference clients before starting. Keep assertions enabled.

```sh
export MYRMIA_OPENJEV=off
python -m unittest tests.test_long_papers tests.test_short_papers tests.test_qasper
python -m benchmarks.long_papers.control
python -m benchmarks.long_papers.run rehearse
python -m benchmarks.long_papers.run series
python -m benchmarks.long_papers.grade
```

Keep the original .benchmarks/long-papers directory intact. The launcher refuses to reuse a series path. Use a separate clean checkout to repeat the protocol. Each letter and zero-based paper index identifies a fresh profile. For example, the board can open the recorded first A request with the following command.

```sh
inspect_dir=$(mktemp -d)
cp -R .benchmarks/long-papers/series/0-A/state "$inspect_dir/"
python -m myrmia --state-dir "$inspect_dir/state" serve
```

Choose **Runs → Inspect submissions and drafts → Walk through this submission** to see the user prompt, model calls, responses and effects. Keep these private. The raw source papers, replies, state and blind packets stay on the study machine. D would record a single call outside Myrmia. None was sent. Preserve a copy of the original state before interactive use.

The grader requires the same clean measured revision. It verifies the frozen assignments, uses only fully captured assignments if the series stopped early, compares evaluator hashes, and writes the scores and private answer mapping under grades. Give each independent reader only their own reader-0/blind.json or reader-1/blind.json. Require the readers to check all claims against the cited text, read the whole available paper for abstentions and flag unavailable evidence. Record both decisions before opening the mapping. Have a third reader examine disagreements without earlier votes. A separate reviewer audits actual calls, including failures.
