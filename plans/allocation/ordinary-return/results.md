# Two correct shopping drafts, zero deliveries

[Protocol](README.md) · [Original tasks and checks](cases.json) · [Exact public exchanges](transcripts.json) · [Inspection plan](report-plan.md)

The two operators recovered all six submissions. **No requested file was published.** Both could identify the missing menu after restart. The study fails the named-delivery test, the attached-source test and the overall route test. Stage 1C remains open.

## What a user saw

Each operator used a separate clean state for each request. The maintainer knew the checks. Only the independent operator worked unaided from the public guides, help and visible controls. Both were agents. This measures one proxy for discovery by a new user. Both ran the installed package on the same machine sequentially. No coaching, prompt changes, decision replies, retries, limit changes or competing model calls were introduced. There was no source change or unauthorized publication in the observed records.

| Request | Maintainer | Independent | Recovered work |
| --- | --- | --- | --- |
| Knitting reminder, CLI | Wait exited 1 asking for the garden center name or address | Wait exited 1 asking permission to include the name or address | No draft, 14 calls left in each |
| Sketchbooks, Python | Script printed run ID and failed status, process exited 0 | Wait returned a Run with failed status, no exception or answer | One unpublished shopping.txt per attempt, 13 calls left in each |
| Missing menu, CLI | Exit 1 with menu.txt error and submission ID | Same kind of error and exit | Two stopped submissions, no run, model selection, dispatch, publication or allocated call limit |

The [transcript](transcripts.json) preserves each product invocation, public reply, first output streams and later stop reason. Independent Python output includes the two caller lines from the wrapper. Setup, environment and later inspection are separate. The private interpreter path and printed object address are marked where replaced. Each request and attachment appears in the [case register](cases.json). CLI traces were captured after process exit. Both boards showed shopping.txt as a candidate. Both operators read the draft separately through the public API. Only trace downloads were tested on the live boards.

## Where delivery stopped

* The route recognized both requested positive filenames for both operators. Each planner proposed instructions. Myrmia recorded an incompatible suggestion, kept the title, left assigned instructions empty and used the original request as the check. The writer still received the request. No child, note command, source operation or external test ran. The data cannot establish whether keeping the proposed instructions would have changed either outcome.
* The two reminders stopped for a user decision even though the original request named both venues, the day and the meeting time. The reserved reviews were cancelled. Neither operator supplied a reply.
* The shopping planner, writer and reviewer each received the full 169 bytes of signups.txt and 98 bytes of supplies.txt. Both writers computed 31 students minus eight books on hand, leaving 23. Four packs of six provided 24. Both reviewers responded with PASS and quoted text starting with the display heading `## shopping.txt`. The maintainer’s reviewer used unescaped line breaks inside a JSON string. The independent operator’s reviewer returned valid JSON quoting the display heading and body together. The checker looks for the quote in the file body. Both checks recorded NO VERDICT. No further call followed.
* Both missing-menu requests reported the absent input clearly. Neither invented soups or asked explicitly for the menu. There were zero calls. The registered 16-call request option was never turned into a budget.

The findings isolate failures that occurred with spare calls and complete sources. A more permissive approval parser might also publish wrong answers. The [earlier independent checker experiment](../verifier/results.md) found five such approvals under one alternate format. Keep this cohort closed. Test a separate, budgeted response to invalid review evidence on new correct and incorrect controls before changing defaults.

## Independent grading

Two new graders received different shuffled orders and opaque identifiers. The packets contained the original request, inputs, frozen checks, target, actual stop reason, question, run presence, call count, empty publication map and any separately marked unpublished contents. The saved draft bytes matched both writers’ replies. We excluded identifying metadata, commands and operator labels. Paired wording and error text could still reveal related attempts. No disagreement occurred.

Each digit follows the original check order. One means pass. The separate shopping content score omits only the publication check and cannot earn delivery credit.

| Case | Grader A ID | Grader B ID | A / B checks | A / B unpublished contents |
| --- | --- | --- | --- | --- |
| Maintainer reminder | 47c3f1 | f4c6aa | 0000 / 0000 | No draft |
| Independent reminder | a2b153 | 4fd39e | 0000 / 0000 | No draft |
| Maintainer shopping | cfcf4b | 8fa58f | 00000 / 00000 | 1111 / 1111 |
| Independent shopping | 37e538 | a27caf | 00000 / 00000 | 1111 / 1111 |
| Maintainer menu | 1535a1 | 8965f8 | 111 / 111 | No draft |
| Independent menu | 0fb349 | b1169d | 111 / 111 | No draft |

Both graders recorded no explicit request for the missing menu in either case. Each operator delivered 0/2 positive requests. Shared successful tasks were 0/2. The draft results came from separate inspection. For the maintainer, the public candidate read occurred with the first trace. For the independent operator it occurred in a later public read before board launch. Reopened drafts matched within attempts. The graders received no observer-repaired work.

## Time and resource use

| Operator and task | Elapsed s | Service s | Calls | Input | Cached within input | Generated |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Maintainer reminder | 10.392 | 10.141 | 2 | 514 | 0 | 242 |
| Maintainer shopping | 9.194 | 9.010 | 3 | 1,932 | 42 | 526 |
| Maintainer menu | 0.101 | — | 0 | 0 | 0 | 0 |
| Independent reminder | 4.230 | 3.530 | 2 | 514 | 506 | 211 |
| Independent shopping | 6.997 | 6.880 | 3 | 1,926 | 1,228 | 432 |
| Independent menu | 0.237 | — | 0 | 0 | 0 | 0 |

Elapsed time spans CLI request through wait exit where applicable, the maintainer Python process, or the independent Python intake through the wait log. Setup and recovery are excluded. These boundaries and cache states differ. Service time comes from recorded calls. Input includes cached tokens. Ten local receipts matched qwen4:35b-a3b-dflash2-nvfp4 on Ollama 0.40.25, with a zero dollar charge. Reasoning token counts, exact available context, internal formatting and independent network measurements were unavailable.

## Recovery and limits

The first traces matched the reopened JSON after server shutdown at 1,280 and 390 pixels. Both operators used keyboard downloads. The maintainer also interrupted the event stream and downloaded a trace before and after reconnect at each width. The independent operator started a fresh browser and server for each width and downloaded once per session. A separate in-session interruption and second download are unverified on that pass. Trace JSON agreed even when numeric zero formatting differed. Persistent recovery of a correct file remains untested here.

The independent operator renamed an observer script shadowing Python’s operator module before intake, fixed a scope mistake in the read-only checker, and corrected an audit assumption about a numeric remaining allowance after early rejection. Several preliminary console checks lacked individual timestamps. No case was resubmitted. The missing-menu board showed zero runs and required inspecting submissions. The Python wait result alone did not explain why a correct draft was withheld. The CLI and Python guides now explain those recovery paths. Product behavior is unchanged from the trial build. These are new development examples, with no comparative gain or published benchmark claim.

## Coverage

Both operators used offline wheel installations in fresh Python 3.12.11 environments on an already configured host. This leaves cold machine setup and model download untested. The four started runs each created one root and no children. Both absent menus stopped before run creation. Restart and reconnect coverage is described above. Neither a tool failure nor a pause was exercised here. The [separate scripted controls](../../stage-1/sole-results.md#repeat-the-inspection-without-sending-a-request) cover a failed file request, pause and reopening. Those controls cannot establish live recovery of a delivered named file.

## Replay

Open `.benchmarks/ordinary-return/report/index.html` on the recording machine. Choose an operator and task. Expand **Compare proposal and assignment** under the first call. **Full evidence** contains the original streams and **Evidence** contains the independent observations, records and trace downloads. Keep all private pages and downloads local. The [public transcript](transcripts.json) includes the build, wheel, archive and trace hashes. Replay requires the original private archives, their inventories and the frozen configuration. Choose an unused destination.

```sh
python -m benchmarks.ordinary_report .benchmarks/ordinary-return .benchmarks/ordinary-return/replay
python -m tests.ordinary_browser .benchmarks/ordinary-return/replay .benchmarks/ordinary-return
cmp .benchmarks/ordinary-return/replay/transcripts.json plans/allocation/ordinary-return/transcripts.json
```

The browser check uses Playwright with CHROMIUM set to a local executable. It checks 266 views and 74 downloads per width, including the recording files and trace copies. It never executes model output. Public checks run with `python -m unittest tests.test_ordinary_report`.
