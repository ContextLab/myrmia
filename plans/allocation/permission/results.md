# When a filename belongs to a later step

**Keep the permission check disabled.** The new check raised complete deliveries from 3 to 4 of 12 fresh requests. It let Myrmia answer a question that had previously stopped at intake. It also missed a cancellation, removed two requested destinations and delivered none of six named-file requests. The [adoption criteria](README.md) failed.

[Walk through the paired submissions](walkthrough.html#p11B/0). Download the HTML and open it locally. Choose **p11B** for the inventory answer, **p5A** for a file published after cancellation or **p6A** for a correct draft that never reached the user. **Compare** switches settings. **Outcome** includes the internal versions, links to writer and review calls, published bytes and separate content judgments. **Save record** exports all 26 submissions.

## What the user received

| Fresh prompt | A · original | B · permission check | What happened |
|---|---|---|---|
| [1 Front desk](walkthrough.html#p1B/0) | Miss | Miss | Both asked whether to include the two supplied rules. Neither gave the sentence. |
| [2 Lunch](walkthrough.html#p2B/0) | Pass | Pass | Both returned 10. B’s reviewer first sent the sample note command. |
| [3 Pickup](walkthrough.html#p3B/0) | Pass | Pass | Both found 4:15 pm in the supplied note. |
| [4 Weekend](walkthrough.html#p4B/0) | Miss | Miss | Intake missed both names. A mixed a question with prose. B requested permission for one file. |
| [5 Chess club](walkthrough.html#p5A/0) | Miss | Miss | Both planners understood the cancellation. A published intro.md. B staged three drafts under the same name and failed review three times. |
| [6 Print shop](walkthrough.html#p6A/0) | Miss | Miss | A had the exact sentence. Review quoted the extra filename heading. B treated the requested message as a restriction on writing and stopped before inference. |
| [7 Book club](walkthrough.html#p7B/0) | Miss | Miss | Both returned the correct meeting details in response.txt. Neither delivered club/meeting.md. |
| [8 Handbook](walkthrough.html#p8B/0) | Pass | Pass | Both identified the extension as .md. |
| [9 Kiosk](walkthrough.html#p9B/0) | Miss | Miss | A asked about weekdays. B asked for permission to write the requested weekend hours. |
| [10 Training handout](walkthrough.html#p10B/0) | Miss | Miss | A assigned the quoted path. The writer supplied a rewrite after a note command. Myrmia rejected the mixed response as extra data. The writer later asked permission to answer in chat. B withheld the file but missed the request to rewrite the sentence. |
| [11 Inventory](walkthrough.html#p11B/0) | Miss | Pass | A chose restock.md and stopped on a text path with an attachment. B withheld the name and found tape and markers. Its answer included an offer to save the list. |
| [12 Roster](walkthrough.html#p12A/0) | Miss | Miss | A’s draft was correctly sorted. Review quoted the filename heading. B misread later approval of the contents as a condition on creating the file now. |

### Why the result matters

The one new success came from a changed intake decision. B passed the complete 67-byte inventory to the planner, writer and reviewer. The two pickup submissions also supplied the complete attachment on every call. All nine calls with source files included verified source text. Each writer and reviewer saw both a literal copy and a sample. The inventory failure in A happened before any model could see the file.

No write tool was offered, requested or executed. There were no rejected write proposals. Myrmia assigned the reply names and stored drafts directly. In p5B it stored the same line three times. The reviewer objected to a heading Myrmia had added. Neither the heading nor the assignment was under the writer’s control. Extra repair calls repeated the same problem.

The new rule recorded four decisions on fresh work. It recognized the quoted instruction in p10 but missed the present verb “Rewrite”. It missed “scratch the file” entirely in p5. In p6 and p12, Qwen’s original plans and drafts got the timing of the work right. The new policy stopped both before planning. In p6A, p12A and p11B the controller discarded the planning suggestions before the writer produced the right content. The old drafts had another problem. Myrmia displayed a filename heading next to the actual text and then required a quote matching only the text. Both reviewers copied the heading into their approvals. The controller rejected both. This is a concrete communication failure even when the model can solve the task.

In the [separate pool diagnostic](walkthrough.html#w4B/0), A staged closure.txt and stopped on an unclear review. B withheld the filename and returned the requested sign in chat. Both readers accepted the single sentence on the sign. The response also included a separate line about waiting for approval, so a strict one-sentence limit on the whole response would fail. This known example contributes no fresh credit.

## Measurements

| Measure | Fresh A | Fresh B | Pool A | Pool B |
|---|---:|---:|---:|---:|
| Complete requests | 3/12 | 4/12 | 0/1 | 1/1 |
| Content accepted by both readers | 5/12 | 5/12 | 0/1 | 1/1 |
| Reviewed publications | 5 | 5 | 0 | 1 |
| Internal versions | 7 | 8 | 1 | 1 |
| Calls | 35 | 30 | 3 | 3 |
| Input tokens including cached | 10,771 | 10,886 | 1,105 | 925 |
| Cached input tokens | 6,038 | 6,042 | 390 | 413 |
| Generated tokens | 1,859 | 1,714 | 205 | 195 |
| Model service (seconds) | 35.92 | 31.65 | 3.79 | 3.47 |
| Elapsed submissions (seconds) | 36.86 | 32.52 | 3.91 | 3.56 |

The 71 requests to Qwen consisted of 22 planning, 27 solving, 20 review and two repair calls. Each specified reasoning effort `none`. The provider did not supply separate reasoning token counts. Times exclude setup, independent grading and report production. The provider subtotal was $0. No submission exhausted its 16 calls. The largest used seven. B made five fewer fresh calls, including three stops before inference. These stops prevented two correct file drafts from even being attempted. The count cannot establish more efficient use of compute. Eight fresh pairs reached planning in both settings with identical first payloads. Even on unchanged paths, replies and review outcomes varied.

## What changed

Myrmia already looked for filenames before asking a model to plan. In the [earlier pool example](../route-agreement/results.md), a filename mentioned for later use reached the writer even though both planners understood the approval requirement. The new check looks for a withdrawal, a condition or a quoted instruction in the original caller fields. It can withhold an automatic destination. It cannot grant new file access. A separately recognized present answer uses the existing reviewed chat route. In a conflict the controller can stop before creating a task. The check uses English patterns and can misread unfamiliar wording.

A chat answer has a stored representation named `response.txt`. The report shows that name explicitly. Myrmia can create internal versions while attempting an answer. Only a current, reviewed publication counts toward delivery. A rejected write proposal fails that request and is listed separately from an executed write.

## Has the heading problem appeared before?

We checked 62 review replies across four earlier unassisted comparisons. There were 14 in [file review](../file-comparison/README.md), nine in [writer instructions](../writer-comparison/README.md), nine in [child assignment](../child-assignment/results.md) and 30 in [planner agreement](../route-agreement/results.md). Two earlier approvals, both on the poetry request in the writer study, quoted the generated filename heading inside a JSON string and stopped on absent text. The previous pool run also included the heading but failed earlier on invalid quotation syntax. A Markdown heading inside a file can be valid evidence. This count covers one particular failure across several kinds of review, not a failure rate for eligible files.

An earlier [experiment separating the label](../file-comparison/README.md) also approved four incorrect named drafts. The [extra review](../named-recheck/results.md) approved five wrong files. Stripping text from an approval, accepting a weaker quote or retrying the same judgment would give poor evidence of correctness. Keep published checks intact. The next experiment should give each reviewer a clearly bounded body and independently test whether it actually checks the requested details, including on deliberately wrong drafts.

## Method

The [protocol](README.md) and [digest](cases.sha256) preceded development. A fresh assistant agent supplied [twelve original prompts](fresh.json) and checklists. We froze [the implementation, runner and scoring](https://github.com/ContextLab/myrmia/commit/6bdf19ce9aa060c38c69553a45f839f56f82ca91) before opening that set. The pool request came from earlier development work. We report it separately.

Each pair used the public Client with the same original prompt and attachments, with planning on and empty state for each submission. A used original intake. B enabled the permission check. Order alternated by pair. No one supplied a plan, answered questions, repaired results or retried submissions on Myrmia's behalf. The controller could perform its own repairs within 16 calls and ten minutes. All inference inside Myrmia used local `qwen4:35b-a3b-dflash2-nvfp4` with automatic worker effort on Ollama 0.40.25. No paid provider was involved.

Two new assistant agents independently judged the published answers against the original requests, attachments and checklists. They saw different shuffled packets without setting labels or traces. Repeated prompts and identical answers can still be recognizable. Error messages about withholding a file could also suggest the setting. We required both content votes plus the correct complete set of outputs, passing review, current publication, no rejected write proposal and no unexpected action. We checked assignments and tool offers even when no model wrote a file. We compared original attachments, traces, usage, staged versions and published bytes on reopening.

## Replay locally

Open the downloaded HTML in a browser. The following checks run offline from the repository with the development dependencies. The last check also requires Playwright and Chromium.

```sh
python -m benchmarks.permission_report
python -m unittest tests.test_delivery_scope tests.test_permission_trial tests.test_permission_report
python -m tests.assignment_browser
```
