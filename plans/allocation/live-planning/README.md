# Protecting two calls for correction

[Protocol and decision rule](../paper-planning/live.md) · [Earlier playback](../paper-planning/README.md)

The question is whether protecting two calls during planning leads to a corrected, supported answer. A uses the default client. P sets only `protect_tree_recheck=True`. D gives the same local model the full request and paper in one message. We assigned each of six new training questions to all three routes. Every run starts without examples, hints or manual corrections.

## What happened

**Six of 18 assignments closed.** During 2-P a service metadata check failed after five calls. The observer recorded a ValueError. The earlier snapshot had one matching model and no connections. The later snapshot had no active model and two established connections. The records cannot establish why the model disappeared or who owned those connections. The assignment remains quarantined. The other eleven were never started. The series ended there, without retries or replacements. There is no paired estimate, promotion decision or validation score.

All four closed Myrmia requests reached the writer and reviewer. The reviewer gave no usable verdict on any of them. Each caller got PromptError with no answer. Each had three to five calls left. Both protected planners were eligible and subject to a six-call limit, but finished before reaching it. Neither refused a command. The two extra calls were never put to the intended test. Keep the option disabled by default.

| Paper and route | Calls | Optional calls after planning | Calls left | Caller outcome |
|---|---:|---|---:|---|
| 0-A | 12 | 8, 9, 12 | 4 | No verdict |
| 0-P | 11 | 8, 9 | 5 | No verdict |
| 0-D | 1 | — | — | Returned fenced text, malformed |
| 1-A | 13 | 6, 10, 12 | 3 | No verdict |
| 1-P | 12 | 6, 8 | 4 | No verdict |
| 1-D | 1 | — | — | Returned valid JSON, unsupported |

Case numbers start at zero. The menu calls 0-A “Paper 1”. The two direct calls returned unflagged text. Only 1-D was scorable. Native answer F1 was 0.154, text and full evidence F1 were both 0.364. Two independently shuffled blind readings by fresh Codex agents found the same unsupported generalization from overall performance to every metric. Neither required a missing visual. There was no disagreement to adjudicate. No output was reformatted. The other five closed predictions are marked missing with zero F1. No scores were assigned to the other twelve assignments.

## Follow the calls

* **0-A and 0-P.** Both planners saw a file listing without a verified passage and finished in one call. Each had seven spare calls at handoff. Calls 2–6 read five sections. At call 7 the local length check rejected both merges, at 1,390 and 1,172 bytes respectively against 1,152 allowed. Call 8 returned a command in each repair. Neither command ran. Call 9 produced usable summaries, though P dropped evidence IDs. Both writers sent command objects at call 10. Those became drafts. In A, call 11 listed files and call 12 answered the question instead of issuing a verdict. P answered at call 11. The reader links both A reviewer turns to the same call 10 draft.
* **1-A and 1-P.** Each planner had the same first 3,350 bytes, listed files, then returned an unusable proposal on call 2. Myrmia retained the goal and had six spare calls. Both had to correct a command at call 5. A saved a section without substantive results at call 7. Overlap recovered part of the evidence at call 8. Call 9 exceeded the merge limit by eight bytes and call 10 corrected it. The writer’s call 11 lookup found no match. Call 12 confused a correlation with cosine similarity and a window size with a score. The reviewer wrapped criticism in a note object on call 13. No shared note was saved. P rejected another command at call 7 and retained numerical comparisons on call 8. Its writer produced a list object and its reviewer a placeholder note object at calls 11 and 12.
* **Independent review.** A separate agent checked prompts, commands, caller results and source transfers. Five verified sections covered each paper. All five summaries reached each merge, and the merged summary and 13 or 18 excerpts reached writing and review. The planner ranges and prompts matched within each pair. No unique planner access was lost. Content was lost later during summarization. No scratchpad operation completed. All four transfers failed the automatic and audited clean criterion because of bare commands. A completed transfer alone carries no claim of accuracy.
* **What counts as a rejection.** The three merge failures were automatic length checks. None of the four final checks produced a parsed FAIL. Three additional fresh agents independently inspected all five blind reviewer replies with their actual inputs. They agreed four were nondecisions. On 1-A call 13 one read an intended rejection and two read a note request. All found a specific fix. Two also found overstatement. The original excerpts did not justify the two metric labels. The summary contained both numbers, so missing excerpt support alone did not prove both factual allegations. Independent source inspection confirmed the two misinterpretations. No complete assessment tuple won a majority on that reply. No rejection earned credit, and there was no corresponding final revision, time-feasibility decision or supported recovery.

## Costs and evidence

The preview and admitted work each required eight calls on all four trees, including one writer and one review. The writer held the review call during 0-A and 0-P call 10, 1-A calls 11–12 and 1-P call 11. Each hold was used. None was released unused. The table counts extra attempts and tool turns separately from those holds. No ledger discrepancy was recorded. No route had a reliable initial time estimate. Two section allowances grew by 2.216 s and 1.893 s on 0-A call 5 and 1-A call 8. Their measured 5.467 s and 4.942 s remained within the original 8.863 s and 7.571 s floors.

The 50 closed local calls used 108,456 input tokens including 42,694 cached and 6,592 generated tokens. The stopped assignment separately recorded 11,588 input including 1,438 cached and 463 generated. Reasoning was disabled and separate reasoning counts were unreported. No paid calls. Cached input counts tokens. The compute savings are unknown. See [individual scores, elapsed time and usage by role](results.json), [call accounting and blind votes](analysis.json), [file digests](proof.json) and [reader checks](reader.md).

## Open the recorded requests

On the study machine, open `.benchmarks/live-planning/walkthrough.html#0-A/0` in a browser. Start at the user prompt including the benchmark’s required format. Choose **Next** to see each actual model call, or use the step list. **Locate in prompt** opens the exact message at the preview. **Files, text commands and request details** shows the verified ranges, instructions and payload. **What changed** separates workspace activity, node changes, artifacts and records. See **Caller outcome** for the actual error or download. Incomplete assignments have status only. No operator intervention was used. The grades were added afterwards.

The private archive is required for these offline checks on the reporting checkout. They make no model calls.

```sh
python -m benchmarks.long_papers.live_reader
python -m benchmarks.long_papers.live_audit > /tmp/myrmia-planning-audit.json
cmp /tmp/myrmia-planning-audit.json plans/allocation/live-planning/analysis.json
python -m tests.live_planning_browser
```

To use the ordinary board, copy the state of a closed A or P assignment first. Then choose **Runs → Inspect submissions and drafts → Walk through this submission**. Direct requests have no Myrmia state.

```sh
inspect_dir=$(mktemp -d)
cp -R .benchmarks/live-planning/series/0-A/state "$inspect_dir/"
python -m myrmia --state-dir "$inspect_dir/state" serve
```

## Collection at measured commit 30ab6f7

Use the [follow-up environment](../paper-followup/README.md) and a clean checkout of the measured commit. The QASPER training input and native evaluation files must already match the frozen hashes. Keep the validation set closed. Run offline controls first.

```sh
python -m benchmarks.long_papers.control
python -m benchmarks.long_papers.run rehearse --allocation
python -m unittest tests.test_live_planning tests.test_tree_planning tests.test_paper_planning
```

Only for a new collection on the configured idle Mac, run `python -m benchmarks.long_papers.run series --allocation` once. Budget up to 198 calls and 138 minutes of assignment time, plus setup. No paid service. Then run `python -m benchmarks.long_papers.grade --allocation` once on that same checkout. Keep the raw files, keys and independent readings private in `.benchmarks/live-planning/`. A stopped series is final. Grade its closed prefix for coverage only. Never retry it or delete an earlier archive.

The parent reserves all existing service lanes for this endpoint. The child takes its ordinary lease in a fresh profile. Before and after checks can detect new lanes and active connections at those times. They cannot exclude an unrelated short-lived client between checks. A failed context probe or transport error stops further sends. The observer keeps the first fault and available usage even if a later consistency check also fails. A timeout can leave the final usage unknown.
