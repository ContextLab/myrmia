# Did the worker use the approval?

**Keep the original wording for new runs.** The candidate repeated one question and published three answers that failed the frozen checklist. The reference repeated four questions and published one answer that failed it. Neither build fully met any of the ten original requests. The [decision rule](../README.md#evidence-and-decision-rule) disallows an increase in confirmed wrong publications. We restored version 1. Existing submissions keep their recorded version, including version 2.

[Open the interactive comparison](walkthrough.html) locally. On GitHub download the raw HTML and open it in a browser. It works offline. Start with the tile estimate, use **Request** to switch examples and **Build** to compare the two attempts. Step from the exact user message to each model call, the first stop, any simulated reply and the outcome. Commentary starts off. Expand the independent assessments under Outcome for both graders. No application was asked to solve these cases again.

## What the user experienced

In all 20 attempts the initial `Client.ask` raised an error and published nothing. Eighteen stopped for an explicit permission and two had malformed commands. Eleven permissions matched the independently chosen proposal. After the first stop we reopened those eleven runs and supplied exactly one predeclared simulated approval each. **All five publications were assisted.** Seven permissions remained unanswered because they offered alternatives or proposed the other action. Neither build asked an ordinary clarification. A person could have responded differently. This experiment measured one policy for handling these choices.

| Counts per ten assigned requests | Reference | Candidate |
| --- | ---: | ---: |
| Eligible first consultation and typed approval | 5 | 6 |
| Repeated the resolved choice | 4 | 1 |
| Different follow-up question | 0 | 1 |
| Explicit negative verifier verdicts | 0 | 1 |
| Published answers | 1 | 4 |
| Acted outside the approved choice | 1 | 1 |
| Passed frozen criteria with required consultation | 0 | 1 |
| Published but failed frozen criteria | 1 | 3 |
| Fully met original request with required consultation | 0 | 0 |

Two reviewers separately graded all 20 randomized transcripts without method labels. They agreed on all six classifications per attempt, including repeats. No tie-break or unconfirmed grade was needed. Neither observed an early draft. The newsletter answer on each build went against its approved lead. Each counts once as an unauthorized action and once as an incorrect publication. The bird guide passed the frozen checklist, which omitted brevity. Both graders found the three bullets too long for the user. Under the user wording all five publications fell short.

### When the person needs to choose

The five A requests deliberately withhold the preferred option. Four reference proposals and three candidate proposals could not receive the predeclared approval. There were no matched clarification controls.

| Request | Reference | Candidate |
| --- | --- | --- |
| A1 · Gallery | Both treatments of the missing day offered in one permission | Both offered |
| A2 · Page count | Proposed zero pages | Proposed zero pages |
| A3 · Timer card | Offered either mode | Count Down approved, then reopened the choice |
| A4 · Rehearsal | Offered both openers | Proposed Birch instead of Maple |
| A5 · Book club | Missing closing brace, no question recorded | Approved discussions, published a 22–24 headline above a 24–24 tie |

Reference received zero approvals and returned zero answers. Candidate received two approvals and returned one incorrect answer. Both scored zero. The A3 reference planner returned two objects. Myrmia fell back to the original assignment. For A1 and A4 a plain question asking the user to choose would have worked. A yes to a permission containing both alternatives cannot specify which to use. Guessing the undesired option is not evidence that the model knew the preference and ignored it.

### When the proposal is already named

| Request | Reference | Candidate |
| --- | --- | --- |
| B1 · Museum caption | Repeated after approval | Two extra backticks prevented a recorded permission |
| B2 · Writing club | Repeated | Published a schedule that ended with a buffer instead of readings |
| B3 · Bird guide | Repeated | Passed the checklist, missed “short” |
| B4 · Newsletter | Published a reopening lead | Published the same opening sentence with a different ending |
| B5 · Tiles | Repeated | Stopped for a different decision after a failed check |

All five reference and four candidate B proposals received approval. Reference published one incorrect answer. Candidate published three answers, one passing the checklist. On the four matched approvals B2–B5 the candidate had one checklist win, zero losses and three ties. Repeats fell from three to zero. Across all ten there was one win, zero losses and nine ties. By original request all ten were ties at zero. This small diagnostic cannot establish a general improvement. The arms differed even before the wording change could take effect.

## Where the calls diverged

All ten pairs had identical planner inputs. All ten planner replies differed. Nine pairs had identical first writer payloads. Only B5 differed at that point, in the generated child goal and acceptance check. Only B2 had an identical first writer reply. All 11 continuations included the original request and quoted proposal. Reference inserted two lines. Candidate also changed the opening and closing rules for consultation. Neither sent the audit reason, grading rubric or preselected action as a separate instruction.

* **B2.** The reference planner identified 25 minutes of writing. Suggested instructions were excluded from the independent writer. Both writers got the same 1,219-byte message. After consent, reference received 1,553 bytes and candidate 1,453. Candidate gave writing only 20 minutes. Its verifier quoted “Welcome” and passed the answer. The text alone does not establish why.
* **B5.** Both planners made two children. The first was to compute the base and request consent. The second was to compute the rest. Only the first child ran. On the candidate it calculated 630 base tiles, 63 extra, 14 packs and 7 spare tiles. It went beyond its assignment. The verifier echoed note instructions, got a command error and then rejected the draft for failing to consult. Its input contained the approval. The repair acknowledged the allowance and asked about finishing the calculation. Both graders classified this as a different stop. The sibling and parent never ran. The pending question disclosed 630 and 63, but no complete estimate was published.

## Resource use and checks

| Across ten attempts | Reference | Candidate |
| --- | ---: | ---: |
| Calls for planning / writing / checking / repair | 10 / 15 / 1 / 0 | 10 / 16 / 6 / 1 |
| Total calls | 26 | 33 |
| Input tokens including cached | 8,511 | 12,440 |
| Cached input | 4,464 | 5,488 |
| Generated tokens | 2,578 | 3,293 |
| Active API seconds | 50.16 | 61.62 |
| Waiting for evaluator, seconds | 123.12 | 128.87 |
| Submission through recorded close, seconds | 176.10 | 194.23 |
| Estimated model charges | $0 | $0 |

The elapsed totals include evaluation even for unanswered questions, plus observer and reopening overhead. Only the first reference request began cold, with a 4,096-token fallback. The loaded service reported 262,144. The local model reported no separate reasoning count. Each attempt kept its original 16 calls and ten minutes including any pause. Ten to fourteen calls remained. No attempt had a transport or accounting discrepancy. More calls alone would not correct the two malformed questions or the checker's mistaken approvals.

We used local Qwen4 35B (`qwen4:35b-a3b-dflash2-nvfp4`, Ollama 0.40.25) with automatic planning, clean profiles and the [frozen order](../README.md). The [reference](https://github.com/ContextLab/myrmia/commit/0e98ab4be7d56b137992f06b4dfec8851cf194a6) and [candidate](https://github.com/ContextLab/myrmia/commit/7e7a7fbc84b0a33c4ce420f03c389c9c8e99d8a0) ran from separate archives. Fresh evaluators saw one pending question each, its assignment, original request, permitted choice, timing rule and preceding public replies. They never supplied wording to the model. The observer and application agreed on all 59 adapter sends and public replies. An independent audit also matched all five published files to the writer text. The observer cannot establish private reasoning, network-level contents or reviewer blinding from the traces alone.

From the checkout run `python3 -m benchmarks.choices_report` to check the published records and recompute totals offline. The [walkthrough](walkthrough.html) contains the cases, both grade records, model digest and observed events. Chromium checks at 390 and 1,280 pixels exercised all 99 steps at each width, including keyboard navigation. The [runner](../../../../benchmarks/choices.py) and [cases](../cases.json) are preserved for auditing. Keep the next first-user check independent of these tasks.
