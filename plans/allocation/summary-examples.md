# Keep an abbreviated command example out of a document summary

## Evidence

Call 3 of [0-S](paper-series/README.md) received the whole paper. The prompt explained how to request more data, including an example with a note field. Qwen replied with three dots, a space and the note object. The local check counted 19 bytes and passed it. The owner received this file and 19 original excerpts. There is no evidence the missing summary alone caused the failed submission.

In the ordinary Client document fixture the first reader replied with the same example. With both local and shared allowances, Myrmia saved it verbatim, forwarded it to one other call and recorded zero notes. Each fixed script finished in 11 calls. The parser also missed ellipses followed by a read or lookup object. A prose sentence mentioning a list command and an answer object were left alone. This tests the harness without claiming live model performance.

## Proposed change and checks

Treat a reply consisting solely of a leading ellipsis (three ASCII dots or the ellipsis character) and one structurally recognized workspace or lookup object as an incomplete internal section or merge summary. Reuse the existing [headed command](heading.md) field constraints where applicable. Test both forms of ellipsis, spacing and a fenced object, and reject ambiguous structures for this new match (arrays, duplicate or extra keys, nonfinite values, missing operands and prose). Keep a meaningful quoted source command with context, and all ordinary writer, reviewer and user answers unchanged. Never execute a stripped command. Keep explicit tool calls, properly prefixed operations and raw messages intact.

Use the existing summary correction logic and its actual accounting. Exercise the first reader and last merge through Client, with both settings, enough room and no room for another call. Verify prompt, raw reply, incomplete service classification, same attempt for a funded correction, no invented budget, no workspace operation or note, and no publication on unfunded or repeated failure. On success confirm only the replacement enters the next task. Reopen saved state. Verify installed packages, documentation, existing trace walkthroughs and both QASPER result replays. Review plan and implementation with successive fresh subagents until clean. No new prompts to Qwen, no benchmark retries or rewritten outcomes.

First review. Keep this new case inside the bare_summary gate, since the planning path also calls command_summary. Test planning and ordinary response boundaries. Require nonempty text or nonnegative integral IDs for primary operands as appropriate. Parse finite JSON numbers strictly, including numeric overflow such as 1e309 that parse_constant alone misses. Do not change existing headed matches.

## Results

The first implementation review found that a valid primary operand could mask an invalid optional field. The new check now validates both. A second fresh review found no outstanding issues. The plan also passed a second fresh review.

| First reply containing the example | Local call limit | Shared call limit | What reached the next task |
| --- | ---: | ---: | --- |
| First reader, no correction available | 11 | 12 | Nothing. The run stopped at call 1. |
| Last merge, no correction available | 11 | 12 | Nothing. The run stopped at call 9. |
| First reader, one correction available | 12 | 13 | Only the replacement. The run finished in 12 calls. |
| Last merge, one correction available | 12 | 13 | Only the replacement. The run finished in 12 calls. |

All eight scripted runs retained the raw reply as incomplete. None created a note, executed a workspace operation or left a call held. Myrmia can reserve room for later work when deciding whether to offer another call. A second consecutive example stopped the task after two calls. A writer could still deliver this exact string for review.

Reproduce with `python -m unittest tests.test_summary_command`. The wider local suite passed 75 tests. Both installed distributions passed 79 tests each. The project board showed the rejection after restart at 390 and 1280 pixels, and the strict documentation build passed. Both saved QASPER comparisons reproduced their original scores byte for byte. The correction has yet to be evaluated with fresh model replies. It cannot establish the quality of a replacement or detect every unhelpful summary.
