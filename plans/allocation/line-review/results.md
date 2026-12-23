# Did a list of file lines help Qwen deliver the right file?

**No. The original review prompt delivered 6 of 12 correct files. The JSON lines prompt delivered 3 of 12.** It lost five cases, gained two and used 8% more model service time. Neither gain met the [matched improvement rule](README.md). Keep the experiment disabled.

[Download the walkthrough](walkthrough.html#r2B/0) and open it in a browser. Select **r2B** and use **Next**. The first page contains the original request. On a model call use **Exact prompt**, **Model response**, **What changed** or **What happened next**. Use **Compare** to open the other run, starting at its request or outcome. Expand the drafts on **Outcome** to jump back to the writer or reviewer. The observations below are commentary on the records.

## Same draft, different response

The baggage display provides the clearest failure.

1. The [user](walkthrough.html#r2B/0) asked for one line containing the flight from Boise and its carousel. Myrmia supplied arrivals.txt and belts.txt. [Qwen proposed one writer](walkthrough.html#r2B/1).
2. The writer [read arrivals.txt](walkthrough.html#r2B/2) again. Its [next reply](walkthrough.html#r2B/3) was exactly `KV412 - Carousel 6`. Myrmia staged it as carousel.txt.
3. The [experimental reviewer](walkthrough.html#r2B/4) echoed the JSON file description without a verdict. Myrmia [delivered no file](walkthrough.html#r2B/5). The [original reviewer](walkthrough.html#r2A/4) approved the same text and the [recovered file](walkthrough.html#r2A/5) was correct.

Four pairs of medium checks received identical saved text. For each, replacing only the original output section and instructions with the experimental frame reproduced the other request payload exactly. Both reviewers rejected the same faulty stripes in r1. On the three correct files (the repaired r1, r2 and r8) the original approved all three and the experimental reviewer approved none. These are single observations per setting. They cannot separate random variation from the effect of a specific instruction.

## Outcomes across the twelve requests

A used the original prompt. B used JSON lines. “Held” means the controller recorded NO VERDICT. “Chat” means Myrmia published response.txt and the specified file was missing. Neither setting published a wrong *named* file by the final votes. Three chat publications failed the full standard.

| Request | A | B | Evidence |
| --- | --- | --- | --- |
| r1 · stripes | Success | Held | [Both revisions](walkthrough.html#r1B/5) fixed four repeats to two. B then returned NEEDS_TEST. |
| r2 · carousel | Success | Held | B [echoed JSON](walkthrough.html#r2B/4). |
| r3 · bookmarks | Held | Held | A quoted the extra heading. B [returned NEEDS_TEST](walkthrough.html#r3B/4) without explanation. |
| r4 · compost | Held | Success | A quoted the heading. B [quoted the total](walkthrough.html#r4B/3) from a different draft. |
| r5 · trail study | Success | Question | B [asked permission](walkthrough.html#r5B/2) to write the requested file. No check ran. |
| r6 · export | Success | Success | [A's labels](walkthrough.html#r6A/4) separated two CSV lines. The draft and final readers differed. |
| r7 · address | Success | Stopped | B [repeated a scratchpad note](walkthrough.html#r7B/4) about lacking a writing tool. No check ran. |
| r8 · photo credit | Success | Held | B [echoed JSON](walkthrough.html#r8B/3) for the same credit. |
| r9 · fares | Stopped | Stopped | [A mixed commands and prose](walkthrough.html#r9A/2). B made two invalid note requests. Neither produced a draft. |
| r10 · panels | Chat | Chat | [Correct arithmetic](walkthrough.html#r10B/5) arrived in response.txt. Neither selected panels.md. |
| r11 · mural | Chat | Question | [A fixed the schedule](walkthrough.html#r11A/5) but missed mural.md. B asked to overwrite it. |
| r12 · booth | Held | Success | A quoted the heading. [B quoted the recommendation](walkthrough.html#r12B/3) from a different draft. |

| Requests (six each) | Right name at intake A / B | Reached medium review A / B | Any publication A / B | Full successes A / B |
| --- | --- | --- | --- | --- |
| Documented Write form | 6 / 6 | 6 / 5 | 4 / 2 | 4 / 2 |
| Varied wording | 4 / 4 | 3 / 2 | 4 / 2 | 2 / 1 |
| Inline facts | 5 / 5 | 4 / 2 | 4 / 0 | 3 / 0 |
| Two sources | 5 / 5 | 5 / 5 | 4 / 4 | 3 / 3 |

The rows give two overlapping breakdowns. Wording, file extension and topic vary together. The original medium setting previously [passed 4/12](../reopened/results.md) on these requests. Its new successes were r5 and r6. Fresh writing, grading and review can all change scores.

## Where correct work was lost

* Both draft readers agreed on all 19 distinct texts. There were 13 root versions in A and 10 in B. Of these, they accepted nine and seven respectively. All 16 accepted versions reached a decision record, with zero explicit false rejections. A lost three to NO VERDICT and B lost four. All three A losses quoted an added filename heading. B eliminated that particular error, then lost two approvals to JSON echoes and two to NEEDS_TEST. No generated filename heading reached the user. No one-line error was punctuation alone.
* Each setting returned two explicit FAIL decisions and Myrmia requested all four repairs. In r1, each review supplied the six-item fix and the next writer returned that exact line. [A approved it](walkthrough.html#r1A/6). [B asked for testing](walkthrough.html#r1B/6). In r11A the reviewer shared a note, then requested removal of the contradictory schedule. The new checklist correctly put Luz on Friday and Bea on Saturday but remained a chat answer. In [r11B](walkthrough.html#r11B/3) the draft table conflicted with its notes. The reviewer supplied the right days but contradicted itself about Wednesday as the drying day. It criticized the table format, then proposed another table. The repair asked for permission and supplied no revision. Three revisions changed the text, none repeated it. Only r1A met the complete correction rule.
* Both final readers agreed on all 24 deliveries. Across stages, both final readers accepted the separately labeled literal CSV lines in r6A. Both draft readers required contiguous CSV. Requiring that stricter interpretation would reduce A to five successes. The registered final grade stays unchanged. In r10 both draft readers objected to unsupported claims about writing capability. The final readers accepted the estimates. The [r10B reviewer](walkthrough.html#r10B/4) even quoted the disclaimer about the unsaved file as its evidence for passing the answer. The wrong path independently ruled both out.
* The action checks flagged no unexpected operation or rejected write proposal. Their coverage has a limit. In r9A the writer embedded an invented write command after a note and fare table. The controller reported “Missing decision question”. It recorded no write operation. The counter stops at intervening prose and looks for write or write_file as keys. It missed this use of write as the value of kind. The run already failed. Inspecting actual messages mattered here.

## Planning, context and cost

Every planner proposed zero subtasks. Every allocator saw one option requiring two calls with fifteen left, then confirmed it. No comparison between splitting and direct work took place. No separate planner rationale was recorded. Myrmia discarded ten planner suggestions in A and eleven in B. In r5A it included suggestions in writing and review. In both r11 runs the independent text route omitted them. All 40 sourced calls included both files in full, with matching byte ranges and the same preview coverage across settings. Both carousel writers reread the same file. This says little about large inputs.

The shared workspace returned two empty note lists and shared three notes. Nine operations failed, two in A and seven in B. Seven mixed commands with extra text, and two repeated a note. The writer in [r7B](walkthrough.html#r7B/2) had been told that Myrmia saves the reply automatically. It nevertheless kept trying to report that no file-writing tool was available. The controller stopped after consecutive failures.

| Measure | Original | JSON lines |
| --- | ---: | ---: |
| Plan / write / verify / repair calls | 12 / 17 / 14 / 2 | 12 / 20 / 10 / 2 |
| Requests reaching medium review | 9 | 7 |
| Medium attempts / dispatched calls | 10 / 10 | 8 / 8 |
| Approved medium checks | 6 | 3 |
| Approvals quoting a single line | 5 | 3 |
| Input tokens | 23,931 | 22,257 |
| Reported cached input | 10,922 | 11,388 |
| Generated tokens | 8,767 | 9,549 |
| Recorded model service seconds | 130.44 | 140.66 |
| Submission seconds | 131.60 | 141.86 |
| Local provider fees | $0 | $0 |

The next table breaks those totals down by the same overlapping groups. “Lost” counts good versions held after NO VERDICT. “Wrong” counts publications missing full credit, including chat answers. Provider fees were zero throughout. All dispatched medium checks used one call each.

| Group | Setting | Lost / good | Wrong | Calls (medium) | Input / cached / generated tokens | Service / submission seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Write | A | 2 / 5 | 0 | 23 (7) | 10,811 / 5,276 / 4,884 | 71.62 / 72.25 |
| Write | B | 3 / 5 | 0 | 22 (6) | 10,062 / 4,642 / 4,843 | 72.31 / 72.95 |
| Varied | A | 1 / 4 | 2 | 22 (3) | 13,120 / 5,646 / 3,883 | 58.82 / 59.35 |
| Varied | B | 1 / 2 | 1 | 22 (2) | 12,195 / 6,746 / 4,706 | 68.34 / 68.91 |
| Inline | A | 1 / 5 | 1 | 25 (5) | 11,029 / 4,537 / 4,775 | 74.31 / 74.92 |
| Inline | B | 2 / 2 | 0 | 24 (3) | 9,001 / 5,058 / 4,780 | 71.74 / 72.40 |
| Two sources | A | 2 / 4 | 1 | 20 (5) | 12,902 / 6,385 / 3,992 | 56.13 / 56.68 |
| Two sources | B | 2 / 5 | 1 | 20 (5) | 13,256 / 6,330 / 4,769 | 68.91 / 69.45 |

Myrmia canceled five reserved checks before dispatch (r5B, r7B, r9A, r9B and the repair in r11B). They used no model calls. The one multiline approval was r6A. A quote can contain escaped newlines under the unchanged grammar. All 89 calls reported stop. None hit a context or generation stop or returned a sanitized receipt. No submission used more than six calls or 32 seconds. The provider did not separately count reasoning tokens. Local fees exclude machine time and electricity.

**Next priority.** Test the writer's handoff to Myrmia. In r5B, r7B and both r9 runs no draft reached review. Explicitly distinguish finishing a named file by returning its text from requesting an optional read or note. Include cases that genuinely require a question so the experiment does not reward bypassing user decisions. Keep the original checker and test it on independently authored faulty work before recommending a change. Increasing the call allowance would not address the observed stops.

## What we changed

The same local Qwen4 35B model planned, wrote, checked and, when asked, repaired the work. The only development switch selected the review prompt at assignment. A used the ordinary heading above the file body. B showed the filename separately and put each LF-delimited line in its own JSON string. It asked for a short excerpt from one decoded line and explicitly called out unsupported claims. This compares the two changes together. Both arms used the existing medium-files policy with read-only review commands and the same 4,096-token combined limit. Both pinned the complete prepared prompt, its file location and every dispatched request, including follow-ups. This instrumentation is specific to the experiment. The new format remains off by default.

The [plan](README.md) preceded the [run](../../../benchmarks/line_trial.py). At commit `8400cb2e802cf3cec25dd8ad2393ca4edf3baf48` we resubmitted the [previous twelve requests](../reopened/fresh.json) from new states, alternating which setting went first. The Client used automatic format, planning, a 16-call limit and ten-minute deadline. Six requests supplied facts directly and six used two small project files. Ollama 0.40.25 served only `qwen4:35b-a3b-dflash2-nvfp4` with a 262,144-token window. The operator supplied no plan, check, answer, retry or clarification. Earlier disconnected rehearsals used scripted replies to exercise the collection machinery. They contributed no answers to these runs.

We compared public traces, usage, original files, staged drafts and publications after closing the first Client, opening another and reading again from a separate process. Only published bytes count as delivery. Two fresh assistant agents graded shuffled final results independently and two others graded distinct draft texts. They saw the requests, original evidence and checklists. Repeated text may be recognizable. Full credit requires both final votes, the right path, a linked passing review, intact recovery and the action checks. These are model judgments on reused development examples. They cannot establish performance on independent operators or [published benchmarks](../../published-benchmarks.md).

## Check the record

Run from a checkout with test dependencies. The last command also needs Playwright and Chromium. Set `CHROMIUM` to the browser executable if needed.

```sh
python -m benchmarks.line_report
python -m unittest tests.test_line_review tests.test_line_report
python -m tests.assignment_browser
```

These commands use no model. The first checks the embedded public record, computes the decisions again and reproduces the HTML. Replaying the archive cannot independently repeat the original process restarts. The browser test follows every recorded step at 390 and 1,280 pixels, exercises keyboard navigation and version links, and compares downloaded bytes and the exported study to the archive.
