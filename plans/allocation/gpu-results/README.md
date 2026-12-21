# What reached the user on Qwen4 through Ollama?

[Protocol](../gpu-delivery.md) · [Call measurements](observations.json) · [Earlier CPU diagnostics](../cold-results/README.md)

**One of three requests delivered a correct answer.** The Python function passed its tests. The memo and press handoff each raised a `PromptError` after the verifier approved the candidate with a quotation that did not match. The handoff also contained substantive errors. Relaxing the quotation rule alone could allow a wrong answer through.

| First public outcome | Calls of 16 | Seconds of 600 | Input tokens | Generated tokens |
| --- | ---: | ---: | ---: | ---: |
| Rehearsal room function returned | 3 | 16.47 | 3,745 | 1,056 |
| Museum evidence memo failed | 3 | 14.09 | 5,379 | 292 |
| Rivermill press handoff failed | 16 | 88.73 | 39,815 | 3,736 |

Open `.benchmarks/gpu-delivery/report/index.html` in the original checkout to follow each prompt, file, model call, receipt, result and assessment. The private walkthrough includes downloads. Commentary was added after capture. Original records, grading keys, model messages and rejected candidates remain outside version control.

## Where each request succeeded or failed

**Rehearsal room usage.** The planner and writer saw the attached CSV. The checker approved with a quote of the function signature. Myrmia did not execute the code. I inspected the returned function and removed only the permitted Markdown fence. Under Python 3.11.18 it passed all six frozen examples, including quoted fields, overlapping bookings, reordered columns and time limits. It also passed 500 additional generated CSV cases using a minute-by-minute reference. An independent grader tested another 2,025 combinations. This validates the returned function on these inputs. Quoting a signature cannot provide that evidence.

**Museum guide evidence.** The planner returned a list-shaped object. Myrmia recorded no plan fields and no tool action. The writer and reviewer each received the three full notes. The internal memo computed the changes correctly at Alder (+6 percentage points) and Harbor (−3). It omitted what Juniper's volunteers preferred and overstated how far Alder could support an every-museum claim. The reviewer inserted bold markers into a quote from the proposed slide sentence. The [literal match](../../../myrmia/documents.py#L644) failed. This class of error [blocks the task](../../../myrmia/controller.py#L2285) with no further repair. The user received an exception with 13 calls left.

**Rivermill press handoff.** The document route required six section summaries, three merges, a writer and a check. The planner made two calls including one file read. The allocator declined its proposed four subtasks because that route required 19 further calls with 14 left. Two directory listings and a repair used the remaining three discretionary calls. All 39,262 original bytes reached section readers. There were no scratchpad writes.

| Call | What happened |
| --- | --- |
| 4 | The production reader correctly reported the 18 May change for RM-079. |
| 6–7 | The first catalog summary was 1,262 bytes against a 1,152-byte limit. The repair retained all five titles in 496 bytes. |
| 8–9 | The later passage had none of the shortlisted IDs. The merge received both summaries, described only the later passage and lost every title. |
| 11–14 | The permissions table retained the older Gallery entry. The combined summary mentioned the new Print and PDF clearance but still flagged RM-079. |
| 15 | One title reappeared via a selected excerpt. The writer called the other four missing and incorrectly held RM-079. |
| 16 | The reviewer approved with two nonliteral quotes that omitted formatting. The user received an exception and no decisions. |

Both final prompts gave original excerpts precedence over summaries. The excerpts included the outdated row and omitted the sentence that explicitly replaced it. The correction had survived in a summary. The writer and checker needed the original correction alongside the original row.

## What the timing data can establish

The three first attempts ran serially on revision `84dfa3f`, using fresh Client state per case and the same local Ollama 0.40.25 service. Each used only `qwen4:35b-a3b-dflash2-nvfp4` on MLX. The reported window was 262,144 tokens. Myrmia still used a 12,000-byte section budget for the long case. Two preflight reviews checked the protocol and launcher. Independent delivery and process reviewers checked the public results and internal calls.

All 22 calls had matching model receipts, normal stops, reconciled balances and zero reported local charges. The slowest call relative to its allowance used 10.5%. The largest generated fraction of a token cap was 66.4%. Myrmia sent `reasoning_effort=none`. Separate reasoning counts and compatible prompt-phase timings were unavailable. No timeout occurred. The post-timeout recovery path and learned prompt forecasts remain untested here. Ollama's slot-status endpoint returned 404 during preflight. These observations cannot establish a speedup or a causal effect of allocation.

## What to test next

1. Verify that merges retain positive matches from every child even when a later passage has none. Check the original records again before treating a missing summary entry as absent from the files.
2. Retrieve amendments with the rows they replace for both the writer and reviewer. Check that corrections govern the resulting decisions.
3. Test a bounded correction of an invalid review when spare calls remain. Keep the substantive checks. An offline comparison stripping bold markers from both sides removed the quote errors in both failed cases, including the wrong handoff. No original answer or verdict was changed.

Use new assignments to measure delivery after any changes. Keep the same-model baseline and distinguish blocked errors from wrong releases. Stage 1 remains open.
