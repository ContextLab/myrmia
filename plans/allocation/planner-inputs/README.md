# Let planners see the document and finish a plan

## Findings

The [festival attempt](../festival/README.md) had no opening sample. Eleven page requests used every optional call and left the assignment undecided. The final user-role message said to finish. Its system message still permitted another operation.

I checked 32 archived first drafts, one per captured Myrmia assignment in long-papers, paper-followup, format-trial, reader-capacity, paper-series and festival. The interrupted P captures from the paper studies were excluded. Festival contributes its one excluded diagnostic, never an answer score. Each original 3,500-byte inventory reconstructed exactly. Four carried no file text. Fitting the last overflowing sample raised total source coverage in those 32 messages from 93,798 bytes to 107,094, leaving no empty sample. These assignments share sources.

One could send every paper in full. At 96,000 bytes of inventory space every attachment here fits. Even the largest recorded draft plus the extra bytes and reply reserve fits in the reported 262,144 context. But under unchanged follow-up choices those inputs would add over five million bytes across the planning calls. More context can consume more time and repeated attention. A 24,000-byte limit covers the festival packet and leaves long papers with a sample and normal hierarchical processing. The festival worker would have received an extra 16,904 bytes up front, or 185,944 if repeated on all eleven calls. These are replay estimates with no inference or token savings claim.

## Plan

1. For ordinary automatic planning with attached text and a measured large local window, retain an escaped prefix in the current preview allowance when a sample would otherwise disappear. In a document tree also allow a **complete** inventory up to 24,000 encoded bytes (two default sections) when all authorized files fit. Check actual UTF-8 JSON size, every file ID, zero start and null continuation. Never trade a sample for a different file or send a partial enlarged preview. Use only the already authorized set. Preserve checksum checks. Retain the usual list, notes, further reads and hierarchical processing. Skip enlarged inputs for project directories, selected subsets, derived, unreadable, paged, metered, paid, unknown or remote routes. Do not change reader, writer, review or file validation behavior. Avoid increasing small-window pressure. Require measured local zero-cost service, enough spare room after preserving base prompt, scratch notes, reply, framing and follow-ups. Test threshold boundaries. Check the supported local endpoints rather than inferring local cost from a model label.
2. Give the automatic attachment planner a clear handoff to the execution tree. Use a concise instruction that the reader tasks will inspect source sections and that a plan may identify unanswered checks. Do not imply any task has run. On the final funded draft following a workspace operation, replace only the generated system operation instruction with the existing final-call instruction. Preserve task text, command results and the original transcript in earlier sends. Respect both pooled and local balances including the protected review margin. Keep the change within the original system byte allowance. No new calls or forced plans. An unresolved assignment still stops if the model refuses to hand off.
3. Test through Client with the festival fixture and separate controls. Examine opening and continuation messages, exact bytes, final instruction, earlier archived messages, verification and handoff, task count and call ledger. Include both pools, explicit final refusal, unrelated routes, literal instructions in data, multi-file and Unicode samples, other lookups, budget and context limits, checksum failure and changed windows. Measure how much context is available after repeated operations. Repeat archived report checks and installed-package tests. Use successive fresh reviews until clean.
4. Keep any new live test separate, with independently prepared work, automatic planning and the original input delivered to the harness. Never retry the festival or paper assignments. An observed new answer is required to establish delivery. Scripted results alone only show what the harness passes and accepts.

## Review refinements

The adapter can stop after 16 operations even when the call ceiling is unlimited. Switch to the final planning system instruction when the next draft is the last under either limit, including a protected planning margin. Check a high ceiling with 15 distinct requests then one final plan. Use actual section counts from the preview for reader advice. Construct a complete compact JSON inventory directly for the enlarged option, since equal per-file quotas can truncate a file even if the set fits.

Keep both changes within the ordinary automatic local attachment route. Require a recent measured worker window (Ollama, loaded LM Studio or llama.cpp props), loopback endpoint, no provider or paid or credentialed route, and a real preview with sections. Use the smaller of the measured and requested windows. Reserve at least 128 KiB after the 24,000-byte inventory in addition to existing response and system allowances, enough for sixteen 8 KiB exchanges in a byte estimate. This is a conservative eligibility bound, not a guarantee against arbitrary replies. Keep the usual live send checks. Test the threshold and long histories. Keep selected subsets, nontext, project folders, pages, explicitly metered routes and earlier communication versions unchanged. Avoid growing an ordinary sample into a different partial preview. Use the existing prefix fitter on overflow at 3,500 bytes. Compare against both the previous sample and a larger complete candidate in cost checks.

A second issue with the final continuation is conflicting language. The system still permits another operation while the most recent message tells the planner to finish. The final system wording takes priority and fits inside the original operation block. Keep the original role and all previously sent command / data messages intact. No reinterpretation of a tool response as a draft and no bypass for unresolved output types.

## Implementation checks

The test sends the archived festival request and text through the public client with a simulated large local worker. It scripts the replies so we can check what happens at the limits. The first file inventory occupies 16,979 bytes with all 16,530 source bytes, including the signed changes. The old recording has a 75-byte inventory with no sample. The following figures use the adapter's input byte estimate. The last column includes the reply allowance and framing reserve.

| Call ceiling | Shared pool | First input | Last planner call | Peak estimate with reserve |
|---:|:---:|---:|---:|---:|
| 16 | off | 19,361 | 11 | 34,301 |
| 16 | on | 19,432 | 11 | 34,564 |
| 30 | off | 19,361 | 16 | 40,837 |
| 30 | on | 19,432 | 16 | 40,980 |

In each case the last system message requires a plan. When the simulated model returns one, five more calls take the request through review. When it asks to read again on call 11, Myrmia stops before assigning a task, with five calls still available. A separate protected example with a text question leaves two additional calls in reserve by ending planning on call 9. A model window shrinking to 8,192 after the initial note prevents a second send.

Reproduce the scripted checks with `python -m unittest tests.test_planner_inputs tests.test_festival`. The stock report and test answers only stand in for model replies. No itinerary was graded here. Four archived reports (paper series, reader capacity, festival status and festival diagnostic) replayed byte for byte. The [actual planner walkthrough](../festival/README.md) still shows the original failure. A fresh task is needed to measure whether Qwen uses the extra text, returns a plan and delivers a supported answer in time.

## Checking the last message

The [paper planning tests](../../../tests/test_paper_planning.py) build a synthetic baseline with the current planner. When a protected review shortens planning, the last system message changes from the section guidance to the final planning instruction. The last user message also gains the finish reminder. The [comparison](../../../benchmarks/long_papers/planning.py) checks both changes and rejects any other payload difference. This check does not reproduce older paper runs whose opening messages differ. Use the original revision for those runs.
