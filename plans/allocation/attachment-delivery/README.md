# The attachment route opened, but the same file did not reach both operators

**Five of ten requested files reached users.** Both operators got the caption from inline text and the choir reminder from a directory. Only the maintainer got the choir reminder from attachments. Neither got the driver note. Both missing-input controls returned a durable error. The paired delivery and live hierarchy requirements remain open.

[Follow the successful attachment](walkthrough.html#A2/0) · [Compare the failed review](walkthrough.html#B2/5) · [Trace the last orchard section](walkthrough.html#B3/11) · [Inspect all 12 requests](walkthrough.html)

Start with the user's words. **Next** follows actual model calls. **Inputs** identifies the prompt, tools, direct evidence, and any child results. **Response** shows the exact public reply. **Changes** separates storage, task activity, versions, checks, and other records. Open a summary to jump to its producer. Observer comments are separate and can reveal later events. A local check that a summary was saved says nothing about its accuracy.

## What changed since the first trial?

The [earlier operators](../operator-return/live.md) received four of ten files. All four individual attachment attempts stopped before a model call. The retained [wording check](../attachment-intent/README.md) admitted those requests in a script. This trial tested the actual installation at 30b843f, with the same runtime as 76ab35c. **All four reached Qwen. Only one delivered.** These are repeated development examples. Changes in operators, code, cache and sampling prevent attributing the difference in deliveries to one cause. In particular, the independent wording tests still found ten misses in each of two sets.

A is the maintainer using the earlier public commands. B is a fresh agent using the supplied guides, help and public interfaces. A knew the criteria. Only B measures independent discovery. A separate author supplied the original [requests and keys](../operator-return/cases.json). Neither operator answered a question, rewrote a request, added checks, retried an intake or edited a result. Myrmia wrote the worker prompts. Two further agents independently graded the actual publications and missing-input messages in different randomized orders without operator, route, drafts or previous scores. They agreed on all 12. Both accepted reminders that explicitly identified the obsolete slot as superseded.

| Initial request | A calls used / left | B calls used / left | A / B caller seconds | Received |
| --- | ---: | ---: | ---: | --- |
| [Caption](walkthrough.html#A1/0), CLI | 4 / 12 | 4 / 12 | 10.856 / 11.215 | Both |
| [Choir](walkthrough.html#A2/0), attachments | 3 / 13 | 6 / 10 | 7.067 / 13.837 | A only |
| [Orchard](walkthrough.html#A3/0), attachment | 15 / 1 | 13 / 3 | 53.812 / 48.895 | Neither |
| [Choir](walkthrough.html#B4/0), directory | 3 / 13 | 4 / 12 | 5.342 / 7.579 | Both |
| [Orchard](walkthrough.html#B5/0), directory | 4 / 12 | 5 / 11 | 8.337 / 8.455 | Neither |
| [Missing minutes](walkthrough.html#B6/0), CLI | 0 / unset | 0 / unset | 0.108 / 0.103 | Both explicit errors |

## Where delivery broke

**Checking the choir reminder.** Both verifiers saw both files. A's prompt showed the director's note first. B's showed the schedule first. We did not isolate the effect of source order. The writer supplied Thursday, May 14 at 6 p.m. in the Garden Room. It wrote a schedule line rather than the requested sentence. The [first review](walkthrough.html#B2/3) started with FAIL and ended with PASS. Myrmia sent the draft for revision and got identical text back. The [second verifier call](walkthrough.html#B2/5) called Thursday a factual error and proposed Thursday as the fix. A later reviser asked whether the caller meant Wednesday. Neither source supports that alternative. Ten calls remained. Neither saved version was a current publication. In [B4](walkthrough.html#B4/3), the same model as verifier wrote a real shared note, then approved the directory result.

**Reading the 88,901-byte log.** Both attachment planners got an inventory and zero sample passages. The active window was 262,144. Both plans priced eight readers, three merges, one writer and one verifier at 13 calls. Selecting zero additional parts still leaves the document tree. One planner call left two optional calls above that floor. Both runs spent one on listing files from the first section. Both then accepted command-shaped text as intermediate results. A had seven of eleven, B eight of nine. Some contained useful facts in a note field. Others consisted entirely of a list request. None of these bare objects executed as a workspace action.

* [A3](walkthrough.html#A3/11) spent the other optional call after an invalid compound list request in the final section. The next answer preserved the correction. The original fruit and corrected load and gate survived their respective branches and the final merge. The [writer](walkthrough.html#A3/15) received the combined summary plus separately selected excerpts. The excerpts included pears and the corrected 14 crates. Only the merged summary mentioned the east gate. The writer repeated the east gate when asking permission to use the correction. The reserved verifier call was released. There was no review. Excerpts can combine or split lines. For example the prompt labels the 14-crate fragment 965, while its unique occurrence is on physical line 967. The walkthrough keeps both labels. Byte ranges use zero-based offsets with the end excluded. The exact evidence path used by the model is unknown.
* [B3](walkthrough.html#B3/11) received the final passage, bytes [79932, 88901), including the correction. It returned only a list object. The merge received two list objects in place of meaningful summaries. It combined a command with prose, got an error and spent the last optional call. [Call 13](walkthrough.html#B3/13) requested another operation. The balance showed three calls required for the remaining merge, writer and verifier, zero optional and zero held. The request was denied. No note was saved. The run ended with three unspent calls and over nine minutes left at the final allowance check. The summary path lost the correction. We did not test whether a larger budget would have let a later lookup or the writer recover it.

**Searching the directory.** [A5](walkthrough.html#A5/4) and [B5](walkthrough.html#B5/5) saw the original booking for RS-482 and an excerpt beginning at byte 88641. That excerpt contains the corrected load and east gate and the dispatch for RB-482. It omits the competing orchard's booking at 88540 and the opening of the correction at 88627. Both writers asked the caller which reference to use. Neither exhausted its budget. No directory run establishes hierarchical reading.

## Cost and recovery

The [frozen design](plan.md) used two clean wheel installations, separate profiles, automatic planning, default allocation, no shared pool and the sole local model qwen4:35b-a3b-dflash2-nvfp4. Both caption runs recorded a fallback window of 4096 at intake. Other positive requests recorded 262144. Ollama 0.40.25 served the pinned digest when loaded. The [machine-readable results](summary.json) account for 61 calls, 90,879 input and 4,193 generated tokens, 172.701 recorded service seconds and zero provider dollars. Separate reasoning counts were unavailable. No calls remained held. Caller intervals include the original wait or exception and CLI process costs. B logged Python times inside the process. They exclude registration, installation, exploration, recovery and grading. Service time and caller time overlap. We did not measure total operator labor. No compute or speed claim follows.

Two fresh audits matched settlement, source evidence and recovery. All 60 planned trace downloads and ten publication downloads passed the checks at 1280 and 390 pixels. A also reconnected a stream. B used new browser contexts. B preserved an intake script naming conflict before registration, a correction to the zero-call accounting script, and two additional desktop inspections following automation errors. Extra traces matched. B's peer checks returned no sockets and warned about an inaccessible backup mount. These snapshots cannot rule out every concurrent client. B retained the public first records but no separate copy of the closed state at first settlement. We retrieved B's draft bytes afterwards via public candidate reads on offline copies and matched them to the original replies. The board can offer candidate downloads separately. Only current root files count. Private state, machine paths and setup logs stay local. B's Python entry shows the intake function and logged returns. Its interpreter path is normalized. No raw network capture was made.

## What the correction proves

After freezing these results we changed the ordinary worker to detect bare workspace objects from internal readers and merges. It can spend an existing lookup offer to ask for a summary. It never executes that object. See the [budget plan](summary-check.md) and [scripted regressions](../../../tests/test_summary_command.py). Across three insertion points and three ceilings, the ordinary baseline accepted nine command objects. After the fix it accepted zero. The task needed at least eleven calls. With that ceiling, the worker stopped on the invalid command after one, seven or nine sends, depending on its position. All six runs with ceilings of twelve or sixteen finished. The opt-in pool required two spare calls to admit a correction, so only the three at sixteen completed in this matrix. The matrix uses scripted replies. A timeout stopped after two sends. A retryable transport error led to a separate attempt under existing policy. Oversized or empty-of-words prose still received ordinary repairs. A literal command-shaped internal summary can be rejected even if the model intended it as data. User-requested final JSON is unchanged.

This correction can stop work earlier. Neither operator used it. The next experiment should test whether a clearer distinction between summaries and optional commands reduces the need to spend a call on correction. Preserve access to sources and notes. Test the checker independently on equivalent evidence. Use fresh material before claiming a delivery gain. The [published benchmark program](../../published-benchmarks.md) remains open.

## Offline verification

Use a checkout or unpacked source distribution with assertions enabled. The browser test requires Playwright and Chromium.

```sh
python -m benchmarks.field_return.delivery
python -m unittest tests.test_attachment_delivery tests.test_field_return_report tests.test_summary_command
python -m tests.attachment_delivery_browser
```

The [replay](replay.md) verifies the pinned public record, recomputes links, balances, scores and the summary and compares the generated walkthrough with the stored file. Append `build` to regenerate presentation and totals from the embedded record. The checks cannot independently authenticate the original server or repeat private operator sessions.
