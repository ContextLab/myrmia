# Follow one recorded call

The operator reader opens long transcripts while the main guide uses two columns. In a 390 × 810 offline Chromium window at A5/5, the response heading was at y=3455 and the changes heading at y=3899. At 1280 × 810 even the three-call choir example put the first change heading at y=809 behind navigation. The layout separates the pieces a reader needs to connect.

Update the two primary standalone walkthroughs linked from the README. Keep all 45 guided and 12 operator submissions, original entry points and links. Retain the board and archived study reports as independent evidence. No new model calls or edits to the recordings.

* Start with the user's actual request and input files. Identify Myrmia intake, any early error and the final delivery as separate from model turns. Skip directly to the recorded outcome if no model ran.
* Use the same vertical sequence for each call. Identify model, role, node and position. Summarize prompt messages by role in order with the verbatim transcript one click away. Keep the original request distinct. Show files, full text versus observed byte ranges, earlier draft or feedback, scratchpad context and function tools separately from commands described in messages. Show availability separately from actual operations. Preserve tool arguments, raw settings, payloads and results.
* Show the exact public response or tool requests by default, followed by labeled changes to shared storage, other nodes, artifacts, records and other activity. Distinguish read, write, staging, checking, publication and failure. Identify events in the interval until next send or settlement without inferring causation. Collapse long technical details and observer commentary independently. Preserve access to all evidence.
* Make navigation visible with a step index, a named Next target, Back, history and keyboard controls. Name the actual next role without revealing its reply early. Keep the last step for caller results, independent assessments and real downloads.
* Verify both generated pages against the original data, then drive every Next and compare all prompts, replies, operations and downloads offline on desktop and mobile. Check a long call, a split, two writes, a question, a rejection, a publication and an early stop. Check for overflow, keyboard access and reachability of content, repeat the position measurements, inspect screenshots, run strict docs and source distribution checks. Review plan and implementation with fresh agents until clean.

Keep Exact prompt open across steps when selected. Show compact sender and origin labels in order even when closed. Identify the assistant's earlier tool requests in theater/3 and the user-role workspace results in A5/5. Test both. Keep future menu entries, timeline and Next neutral. Move any retrospective explanation behind a labeled disclosure or to the outcome, including the A5 planner note. Test for early disclosures. Show what changed for the active task separately from changes to other nodes. Compare draft text with earlier staged versions before identifying it in a prompt.

## Checks on the reader

At 390 × 810 the A5/5 response heading moved to y=1089 and the changes heading to y=1525 with the transcript closed. Both are reachable directly from the buttons above the prompt. At 1280 × 810 the A4/1 changes heading is at y=899. The single column uses more vertical room in this example, so the section buttons are available on desktop too. These are layout measurements, not a test of reader comprehension.

Offline Chromium followed every step at both widths. The main guide had 139 calls and 19 file downloads per width. The operator reader had 26 calls and four downloads per width. All filenames and bytes matched. The tests also cover the sidebar at 1280 × 650, the step menu, keyboard navigation, earlier tool requests, user-role workspace results, draft contents and observer disclosures. The recorded runs are unchanged. The main reader now includes the two existing grades from the source studies for each introductory example.

Run the [main guide checks](README.md#exploring-the-writer-study) and the [operator checks](../operator-return/live.md) from a checkout. Both use the same controls in `benchmarks/guided.html`. After changing that template, regenerate the guide with `python -m benchmarks.guided`. To regenerate the operator HTML from the embedded, digest-checked observations use the following command.

```sh
python - <<'PY'
from benchmarks.field_return.report import PAGE, record, render, verify_study

data = record(PAGE.read_text())
verify_study(data)
PAGE.write_text(render(data))
PY
```
