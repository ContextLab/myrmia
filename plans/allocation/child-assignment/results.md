# Five of ten requested files reached the user

**Four of seven requests passed.** Qwen chose one writer on every request. No child was assigned work. These runs show that Myrmia can deliver multiple files from an ordinary submission. They provide no evidence of a gain from the experimental child check. Leave it disabled.

[Walk through the garden notices](walkthrough.html#garden/0) or [watch the theater files get written](walkthrough.html#theater/0). Download the HTML, open it in a browser and choose **garden** or **theater** under **Original request**. Use **Next** to follow the recorded calls, including automatic feedback. Each model step shows the model, prompt, tools, response, effects and next action. **Outcome** shows the recovered text, file downloads and independent grades. **Save record** includes all seven traces.

## What changed across requests?

Two independent AI agents wrote the [requests and checks](requests.json). For the first four the author chose the wording. The last three deliberately start with an explicit “Write” command listing names. They were added before coding, after the existing parser missed all five paths in the first group. Each case used a new empty state, no attachments and one unassisted submission. Neither agent supplied a plan to the model. No one answered a question, changed the output, corrected the model or retried a case.

| Request | Intake | Calls | What the caller recovered | Content | Full request |
| --- | --- | ---: | --- | --- | --- |
| [Garden signs](walkthrough.html#garden/0) | Unresolved | 5 | Both notices in response.txt | Pass | Fail |
| [Pottery workshop](walkthrough.html#workshop/0) | Unresolved | 4 | Both notes in response.txt | Pass | Fail |
| [Dog walker](walkthrough.html#pickup/0) | Unresolved | 4 | Nothing | Fail | Fail |
| [Filename advice](walkthrough.html#filename/0) | Chat | 3 | Correct reply in the internal response.txt | Pass | Pass |
| [Garden members](walkthrough.html#members/0) | Two names | 4 | watering.txt and pickup.txt | Pass | Pass |
| [Theater](walkthrough.html#theater/0) | Two names | 4 | rehearsal.txt and costumes.txt | Pass | Pass |
| [Café](walkthrough.html#cafe/0) | One name | 3 | closure.txt | Pass | Pass |

Two further independent AI agents graded all seven sets of recovered answers in shuffled order with opaque identifiers. They received the prompts, content checklists, expected paths and recovered text. They agreed on every content and path score. Full credit also required an approved current publication. Six runs reached that state. In the first group only the chat control passed the full request, for 1/4. All three explicit requests passed, for 3/3. Different tasks and wording make a causal comparison impossible. These are development observations. They do not establish general success on the published benchmarks or satisfy Stage 1C.

## Inspect the decisions

In **all three failed requests**, the planner included every correct path in both its instructions and its check. By then, intake had already selected a text response with unresolved requirements. The writers had the full user prompts and no native file tools. The dog-walker run also recorded a discarded planner suggestion because it conflicted with the text route. The planner's awareness of the names did not change the delivery route. The café request illustrates the reverse. Its planner omitted the filename from both fields, yet Myrmia saved the answer using the name selected at intake.

* [Garden review](walkthrough.html#garden/3). The writer returned two sections. The reviewer put the missing files in a note, repeated the note and received a no-progress message. It then approved a quotation about watering. The unusual time formatting was legible to both graders. Approval published only response.txt. [Workshop review](walkthrough.html#workshop/3) shared the word “finding” and later approved one quoted sentence. Neither review repaired the missing destinations.
* [Pickup](walkthrough.html#pickup/2). The writer put a plausible note about Milo into shared storage. The next two commands repeated it. Myrmia stopped without review after two unsuccessful operations. A scratchpad note earns no credit as a file. All three missed requests had at least eleven of sixteen calls unused. The earliest shared problem occurred when intake failed to bind the requested names.
* [Filename advice](walkthrough.html#filename/2). The writer correctly explained year-month-day order and zero padding. It left the common prefix implicit in the same pattern. This additional diagnostic did not affect the score. There was no request to save the PDF and no file tool action.
* [Theater](walkthrough.html#theater/1). The planner suggested “Costumes.txt” with a capital C in its instructions. Intake had already selected the lowercase spelling. The writer called write_file twice in one response. Qwen then received both receipts, acknowledged the writes and approved text from each candidate in a separate review. [Members](walkthrough.html#members/2) also used two real writes. [Café](walkthrough.html#cafe/2) took the single-file route. Myrmia saved the reviewed response to the requested path without a write tool call.

## What the assignment experiment established

All seven parsed plans proposed zero children. A separate reader saw an empty proposed-parts list before auditing the decisions. There were zero opportunities to score detection, missed conflicts, false positives, conversion or direct fallback. The direct runs were the original choices. These outcomes cannot show how converted assignments affect delivery. All 27 model requests retained the original brief. The [earlier volunteer replay](../paired-return/walkthrough.html#FO4/0) shows a genuine split.

Offline, [scripted tests](../../../tests/test_child_assignment.py) found all four volunteer and two library assignments that asked children to save and verify files. The [candidate](../../../myrmia/child_assignment.py) uses limited English wording and can miss paraphrases. A full match on distinct approved simple targets lets the harness propose content jobs in planner order. Its existing scheduler may still choose direct work. A scripted split with no deadline verified the rejected review, correction, shared note, permission boundaries and parent publication paths in separate tests. Missing or unapproved destinations can cause an early stop. No production setting or previous score changed. See the [plan and limits](README.md).

## Cost and verification

The one-shot run used revision c4e079c88f551e941d51b53485e1ae2964515f78 and the [pinned model and settings](README.md#end-to-end-development-check). All calls used local qwen4:35b-a3b-dflash2-nvfp4. Automatic effort requested none here. Seven planning, eleven writing and nine review calls consumed 12,444 input tokens including 5,150 reported cached and 2,305 generated tokens. Model charges were zero. The seven submit-and-wait durations summed to 39.778 seconds excluding a separate metadata preload, setup and recovery. Token counts do not measure time saved. The 112-call ceiling was never shared across requests.

Each call matched a receipt, worker, usage entry and service record. No holds remained. Closing and reopening Myrmia recovered matching traces, usage and all eight published outputs byte for byte. In offline Chromium at 390 and 1,280 pixels we tested 41 screens and downloaded the eight outputs and complete record at each width.

From the checkout root, run the following offline checks using the test dependencies and Chromium. The recorded observations are embedded in the HTML. The live launcher in benchmarks/assignment.py is separate and its original attempt is closed.

```sh
python -m benchmarks.assignment_report
python -m unittest tests.test_child_assignment tests.test_assignment_report
python -m tests.assignment_browser
```

**Next decision.** Prioritize the gap between the user's instructions and the paths bound before writing. Test on new requests with missing, nested, quoted, conditional and withdrawn destinations and no-write controls. Preserve source selection, permission and scope. Check both the actual returned paths and their contents, including after reopening. A model's quoted approval alone cannot establish either one.
