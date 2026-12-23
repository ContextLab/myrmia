# Follow a rejected summary on the board

A model can return a file-list object instead of a summary. The words on screen do not tell you whether Myrmia listed files, kept the text or asked again. In [the stopped study](long-papers/README.md) it actually saved the command. The [revised reader](heading.md) records a rejection. Show the distinction using the recorded decision.

## Display rules

1. On the current board show **Summary rejected** directly after the response and before any attempt-wide artifact list. Require an unambiguous receive event tagged `summary_command`. Keep the public reply and full receipt available. Explain that Myrmia did not execute the command or save the reply as a summary. Leave historical untagged replies, normal operations, withheld messages and ambiguous records alone. Preserve the seven archived reports and the guided reader byte for byte.
2. Use the existing Next control to inspect the next actual prompt. Mention reuse of this reply only when the next recorded request is for the same role, task, attempt and submission, includes the exact assistant text followed by a user message and has no conflicting parent. An overlapping send may occur before the first reply. Still show the rejection on the original call but omit the reuse hint. The hint describes the recorded input. It establishes neither dispatch nor success.
3. Check real controller traces from a scripted worker at 390 and 1280 pixels. Exercise the ordinary and pooled paths with a funded correction, then a refusal with only one shared call to spare. Check every prompt, response, next step and the recorded outcome. Check publication separately. Exercise interleaved sends, a different node, an incompatible parent, absent and duplicate receipts, an untagged lookalike and a cancelled send. Check the original model text, raw receipt, keyboard navigation and phone layout. Review the design and implementation in separate fresh rounds and repeat the package checks.

## What the check shows

Run `python -m tests.walkthrough_browser` with Playwright and Chromium available. The scripted examples cover 25 model calls at each width. Two submissions finish after a correction. One stops after the first call and has no publication. The negative controls use synthetic display records. These are checks of replay fidelity and controller behavior. They add no new live score.
