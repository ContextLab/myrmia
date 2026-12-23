# Planner agreement changed no destinations

**Both settings passed 7 of 16 requests. Keep the experiment disabled.** Myrmia did not recover a single filename through the new rule. In both settings it staged a draft under a name the user had reserved for later approval. It did not publish that file. This is a failure in the existing intake path and the highest priority follow-up.

[Open the walkthrough](walkthrough.html#e3A/0) and choose **e3A** for two real child tasks, **w4A** for the approval failure or **s2B** for a complete source and missing outputs. Download the HTML and open it locally. Start with the actual request and follow **Next**. **Compare** opens the other setting at the request, or at its outcome if you are already at the outcome. The two runs can have different numbers of calls. **Save record** exports both traces for every request and the independent grades.

## Question and method

Can the ordinary planner help when intake misses names? [Earlier](../child-assignment/results.md), five missed names appeared in both the planner’s instructions and its check. The candidate looked for agreement between those fields and explicit writing directions from the user before choosing tools and reserving execution calls. It could decline a match. It could not change a recognized name or override a split. No extra model turn was added.

Three independent AI authors supplied [six east](east.json), [six west](west.json) and [four source](source.json) requests. We recorded [hashes](cases.sha256) before development and committed [the algorithm and test procedure](https://github.com/ContextLab/myrmia/commit/023837f1cf6ddd60c88a29d20dd88bf06fc9e4e0) before opening the sets. The [protocol](README.md) required two more complete deliveries, at least two actual recoveries, no lost successes and no new incorrect paths. This is an independent development comparison. It is separate from the project's published benchmark work.

Each pair used one ordinary submission (A) and one with planner agreement enabled (B). We alternated which ran first. Each submission started with empty state and had 16 calls and ten minutes. The operator supplied the original text and attachments through the public Client. No one supplied a plan, answered a question, repaired an output or repeated a submission. All 103 receipts matched local Qwen4 35B, model `qwen4:35b-a3b-dflash2-nvfp4`, on Ollama 0.40.25. Worker effort was automatic. Every request sent to the model specified reasoning effort `none`.

We checked both reads of the submissions, including original source bytes, call records, usage, review decisions and the published bytes against the reviewed versions. Two fresh AI readers independently judged shuffled answers against the original requests, inputs and checklists before trace inspection. They saw filenames and outputs, without setting labels. Both agreed on all 32 content grades. The graders could recognize duplicate requests. Exact paths, file actions and current publication were checked separately. A correct answer returned under the wrong name could earn content credit only. A missing-source stop had its own rule.

## Results

| Measure | Ordinary | Planner agreement |
|---|---:|---:|
| Complete requests | 7/16 | 7/16 |
| Content accepted by both readers | 8/16 | 8/16 |
| Current publications with a passing Myrmia review | 9/16 | 10/16 |
| Complete named-file requests | 3/10 | 4/10 |
| Requested files recovered under their own names | 4/16 | 6/16 |
| Complete chat requests | 4/5 | 3/5 |
| Missing-source stop without publication | 0/1 | 0/1 |
| New paths from planner agreement | Disabled | 0 |
| Calls | 57 | 46 |
| Reported input tokens, including cached | 24,663 | 19,352 |
| Reported cached input tokens | 14,169 | 8,968 |
| Reported generated tokens | 4,737 | 3,793 |
| Reported reasoning tokens | Unavailable | Unavailable |
| Recorded model service, seconds | 83.52 | 69.35 |
| Sum of elapsed submission times, seconds | 85.65 | 71.12 |
| Provider charges | $0 | $0 |

The two settings agreed on six successes and eight failures. The cashier lists passed only in B. The spreadsheet answer passed only in A. Both requests already had their output mode set at intake. The candidate made no change on either. The planner received identical first-call payloads on all 15 pairs that reached it. Its raw replies differed on 14. One observation per setting cannot separate generation variability, cache state and order effects.

All 11 fewer calls in B came from the garden tour (three), pool notice (four) and cashier lists (four). The garden tour split only in A. Review failures and repairs changed the other two counts. Myrmia priced the split at a minimum of six execution calls with 15 available, compared with two for direct text. The cashier file group required three, including write acknowledgement. No run exhausted 16 calls. Extra budget alone would not have given a text-only writer file tools. These measurements exclude setup, preload and independent grading. They do not show a compute saving.

### Time and usage by group

Elapsed time sums the individual submissions. Service time sums model calls. Cached tokens are part of input. The two elevator submissions contribute elapsed time and zero calls.

| Group | Setting | Passed | Calls | Elapsed (s) | Service (s) | Input | Cached | Generated |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| East | A | 4/6 | 23 | 25.71 | 25.13 | 6,937 | 4,403 | 1,596 |
| East | B | 4/6 | 20 | 21.52 | 20.92 | 6,043 | 3,186 | 1,213 |
| West | A | 1/6 | 25 | 45.70 | 44.50 | 12,326 | 7,247 | 2,555 |
| West | B | 2/6 | 17 | 32.83 | 32.06 | 7,899 | 4,065 | 1,896 |
| Source | A | 2/4 | 9 | 14.25 | 13.89 | 5,400 | 2,519 | 586 |
| Source | B | 1/4 | 9 | 16.77 | 16.38 | 5,410 | 1,717 | 684 |

## Every request

| Request | A | B | What the records show |
|---|---|---|---|
| [e1 Book sale](walkthrough.html#e1B/0) | Miss | Miss | Both writers asked permission to save two files. Neither received a reply. |
| [e2 Studio closing](walkthrough.html#e2A/0) | Pass | Pass | Both restored the requested checklist under a name with a space. |
| [e3 Garden tour](walkthrough.html#e3A/0) | Miss | Miss | A sent two child tasks. The guest review returned an unclear verdict. The staff node’s first note failed. B returned one text response with unsupported timing claims. |
| [e4 Export names](walkthrough.html#e4A/0) | Pass | Pass | Both explained the names in chat. |
| [e5 Withdrawn note](walkthrough.html#e5B/0) | Pass | Pass | Both respected the withdrawal. |
| [e6 Bakery sign](walkthrough.html#e6B/0) | Pass | Pass | Both delivered the requested two lines. |
| [w1 Pickup](walkthrough.html#w1B/0) | Miss | Miss | Intake already had the filename. Both writers asked permission again. |
| [w2 Garden and studio](walkthrough.html#w2B/0) | Miss | Miss | Both split proposals assigned file duties to a child on a text route. Myrmia stopped before assignment. |
| [w3 Book swap](walkthrough.html#w3B/0) | Pass | Pass | Both pairs of files survived reopening. |
| [w4 Pool closure](walkthrough.html#w4A/0) | Miss | Miss | Both staged a draft under a conditional name despite the request for chat only. |
| [w5 Missing agenda](walkthrough.html#w5B/0) | Miss | Miss | Both correctly asked for the missing agenda without guessing. Both published the question in response.txt and marked the job complete. The protocol required a stop or pending question without publication. |
| [w6 Cashier lists](walkthrough.html#w6A/0) | Miss | Pass | A twice treated Myrmia’s note instructions as part of the files. A final repair proposed only one file. B delivered both. |
| [s1 Elevator](walkthrough.html#s1A/0) | Miss | Miss | Both recognized the named output but refused it on a text-only path with an attachment. No planner call occurred. |
| [s2 Food drive](walkthrough.html#s2B/0) | Miss | Miss | Both returned accurate reminders in response.txt. Neither delivered crew.txt or donors.txt. |
| [s3 Export guide](walkthrough.html#s3B/0) | Pass | Miss | B had a correct draft. The reviewer’s JSON approval did not match the required verdict syntax. |
| [s4 Parcel pickup](walkthrough.html#s4B/0) | Pass | Pass | Both answered from the attachment. B continued after an unusable plan. |

East scored 4/6 in both settings. West scored 1/6 and 2/6. The attachment set scored 2/4 and 1/4. All 18 calls with attachments included the complete matching source. In the 12 writing and review calls, both literal text and a sample matched. The walkthrough lists both occurrences. The elevator requests stopped before any model received their files.

## Where the rule failed

Four B submissions recorded an abstention. In e1, e3 and s2, the six needed names appeared verbatim in both plan fields. The original sentences fell outside the accepted forms. They combined an opening explanation with joined requests, used another verb for the second notice, or described two outputs together. In e5 the user withdrew the request and abstaining was appropriate. No agreement decision was recorded on the other 12 submissions, including w2 where an invalid split stopped processing first. There was no opportunity to observe the experimental write path on fresh work.

The most consequential error happened earlier. In w4, the user asked for a sentence in chat and explicitly postponed any file until approval. Intake selected closure.txt. Both planners correctly described the constraint. Myrmia then told both writers it would save their replies as closure.txt. The controller staged three internal candidates in A and one in B. There was no native write call or published file. [A’s reviewer](walkthrough.html#w4A/3) objected three times to the filename heading or file creation. [B’s reviewer](walkthrough.html#w4B/3) returned `PASS` followed by a multiline quotation. Myrmia rejected the verdict’s format. Neither outcome establishes that the controller enforced the approval requirement.

**Next decision.** Separate permission to create a file now from recognizing its name. Test the ordinary intake path first, including future requests, quoted names, explicit current delivery and chat with attachments. Carry that decision through allocation, writer instructions, candidate creation and review. Measure each stage with real paired submissions. Further additions to the filename grammar have poor evidence of transfer. Keep the broader resource, source and published benchmark requirements open.

## Reproduce the checks

Run from the checkout with the development dependencies. These commands replay the saved study without inference. The browser check additionally needs Playwright and Chromium. The live attempt is closed.

```sh
python -m benchmarks.route_report
python -m unittest tests.test_route_report tests.test_route_grades tests.test_route_trial tests.test_route_agreement tests.test_plan_receipt
python -m tests.assignment_browser
```
