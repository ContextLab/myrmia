# Can a model put a command in a delivered file?

**Yes, before this change.** Four scripted submissions at 12891c9 published the wrong bytes. With the new check all four stop after the writer and release the review call. The model's reply remains visible. This fixes a reproducible delivery error. We found no affected archived download and have no evidence of an increase in live task accuracy.

## What changed

The [plan](README.md) covers the consultation channel used by submission writers, revisers and integrators. Myrmia still interprets a standalone question or workspace command first. If a reply otherwise qualifies as final text, Myrmia checks for a reserved command embedded in it. The original user request can enable quoted examples. A file supplied through a native tool is a distinct input to review. A command in the acknowledgment cannot replace the tool's output if capture discards the write. Interrupted partial captures keep only real files. The failure requires no extra model call or prompt space.

On the board, open the submission walkthrough. **File delivery** shows the restriction on the call that returned the mixed text. The corresponding `reply_command` event links to the send and receive by call ID. With `files_only` true the reply text is ineligible for delivery and retained files may still proceed. With it false, the attempt stops. A separate parser can reject a malformed or typed decision earlier. Inspect the attempt error in that case.

## Scripted experiments

We used the publicly submitted lantern request h1 in both writer settings. Each baseline had a scripted planner, a writer returning one of these two replies and a reviewer answering `PASS "Hello"`.

```text
Hello
MYRMIA {"question":"When does pickup start?"}
```

```text
Hello
MYRMIA {"note":"tentative"}
```

| Outcome across four submissions | Before | After |
| --- | ---: | ---: |
| Downloads containing a command | 4 | 0 |
| Standalone questions or notes saved | 0 | 0 |
| Review calls | 4 | 0 |
| Correct lantern reminders | 0 | 0 |

The regression re-creates the previous behavior with the new check disabled in a local test double only. The independent scorer still rejects all four earlier failures. A separate tool-capable job originally published the acknowledgment as response.txt with no write or a write to .scratch or child-scratch.txt. All three now stop. A retained sample.txt still goes to review and can be delivered. A failed repair leaves the earlier draft intact. Tests also interrupt the process immediately before and after saving a receipt, reopen it, check spend and verify no draft or publication appears. All responses in these experiments are scripted.

## Archived Qwen calls

The offline audit verifies the six report archives for child assignment, route agreement, permission, reopened submissions, line review and writer handoff. It scans the original replies and saved text, without asking a model to answer again.

| Observation | Count |
| --- | ---: |
| Submissions | 153 |
| Recorded replies | 489 |
| Writing, integration or repair replies | 207 |
| Replies in those roles starting with MYRMIA and a parseable JSON object | 60 |
| Replies starting that way with malformed JSON or extra text | 15 |
| Other matches | 1 |
| Available draft snapshots checked | 89 |
| Recovered file bodies checked | 78 |
| Matches in those drafts or downloads | 0 |

The one other match was [p4A](../permission/walkthrough.html#p4A/0). Its typed change request after prose already failed the standalone rule. The 75 leading forms are a syntax count. Parsing an object does not prove execution. The early reports lack some intermediate draft bodies. The audit checks only the text available. The independent writer study also rejects array markers, while the runtime protocol reserves object commands. The study rules and recordings are unchanged.

## Reproduce offline

From the source tree run the following. The last command requires Playwright and Chromium.

```sh
python -m benchmarks.reply_boundary
python -m unittest tests.test_reply_boundary tests.test_handoff tests.test_decisions
python -m tests.walkthrough_browser
```

## Verification

The final focused suite passed all 418 tests. An earlier overlapping test run hit a queue timeout in the two-second cold multislot case. That case passed on its own and again in the full focused rerun with no concurrent packaging tests. This does not establish that scheduling is reliable under load. The fence regression checks 1,944 combinations of line endings, delimiter lengths, indentation, language labels and command positions. Chromium verified the call-linked notice at 390 and 1280 pixels. Strict documentation built, both package formats installed and recovered a recorded run, and 99 tests passed in the extracted source distribution before the fence matrix was added. Three fresh plan reviews and three fresh implementation reviews ended with clean reviews.
