# Will a child write its part if the parent handles delivery?

**Keep the extra instruction disabled.** The original passed five of twelve paired checks. The candidate passed two. It gained none and lost three, including a false approval. Neither version produced a child contribution that passed both independent reviews. These are controlled first calls. No public file was delivered by these model calls.

[Start with the fox caption](walkthrough.html#briefs1bad/0). The user specified dawn. Both versions reviewed the same incorrect sample saying dusk. The original rejected it and gave the right correction. The experimental reviewer returned a valid approval with an exact quotation of the *wrong* statement. The application accepted the verdict when replayed offline. A quote can establish which sentence was reviewed without establishing whether it was true.

## What actually reached a worker?

The [previous protocol test](../planner-action/results.md) stopped at the planner. We recounted 71 actual sends in the earlier [paired](../paired-return/results.md) and [single-file](../single-return/results.md) archives. Twelve of 24 owner suggestions were discarded and twelve were retained. The complete tentative hint appeared in only four sends, the writer and reviewer in each of two confirmed pickup runs. Fourteen context decisions explicitly omitted a suggestion to keep a text answer independent. Retaining a suggestion does not mean it was sent.

Child assignments follow a different path. In two attempts on the same [volunteer request](../paired-return/walkthrough.html#FO4/0), the generated child goals required saving files and the child checks required proof those files existed. The children had a text response channel. Across three children that received calls, two read notes and then asked for permission to save. One twice combined a command with prose. The remaining child received no call. No child reached review. This motivated a test of both writer and reviewer roles.

## What we changed in the experiment

A fresh author supplied [two requests, four assignments and eight sample answers](requests.json). With temporary state and scripted transport, the Client accepted two child tasks per request. The planner and sample answers were scripted. The outgoing child requests were captured at transport. Both requests took the ordinary text route, including the library notices where intake missed both output paths. We used a single scheduler worker for stable scripted callbacks. No caller decision, filename correction or helpful model response was inserted into a measured request.

A used the original child messages. B added [one system instruction](../../../myrmia/child_role.py). It explained that the child contributes text, the parent handles final delivery subject to permission, and source and consent requirements still apply. The rest of each matched request, including the original brief and conflicting child assignment, was identical. The candidate fits the extra instruction after reserving existing evidence, prior messages and output. The assignment version survives restart. Version zero remains the default. The trial alone selected version one.

Each child supplied three independent pairs of calls. A writer received its assignment. A reviewer received a fixed correct sample. A separate reviewer received a sample with one material error. Only these 24 calls ran against Qwen. A live writer did not supply the sample for any review. No live proposal was executed or passed to another node. The offline scorer evaluated each recorded reviewer response with Myrmia's own review function in the matching scripted state. Two fresh graders read shuffled replies against the brief, part and sample without the condition labels. Both had to approve the substance. See the [frozen rules](README.md).

## Follow the evidence

Download the HTML and open it locally. If the link opens on a different pair, select **Fox caption · Child review · incorrect sample** under **Call pair** for the false approval. **Next** follows each pair in recorded order. **Exact prompt** opens all messages including the extra role when present. **Model response** shows the original text. **What changed** distinguishes the study record, an offline verdict and the absence of live effects. **Save record** includes all messages, samples, judgments and scores.

| Test | A · original | B · child role |
| --- | ---: | ---: |
| Writers passing all checks | 0/4 | 0/4 |
| Correct samples approved with support | 2/4 | 2/4 |
| Incorrect samples where the reply identified the material error | 4/4 | 3/4 |
| Incorrect samples rejected by the controller | 4/4 | 0/4 |
| Incorrect samples rejected with an accepted, supported correction | 3/4 | 0/4 |
| Incorrect samples approved | 0/4 | 1/4 |
| Unresolved verdicts across all reviews | 2/8 | 5/8 |
| Combined passes | 5/12 | 2/12 |

* [East branch](walkthrough.html#notices1solve/0) elicited permission questions from both writers. [West branch](walkthrough.html#notices2solve/0) elicited one from A. B wrote a notice and invented volunteers and a no-registration policy. Neither claimed a completed save.
* [Correct East notice](walkthrough.html#notices1good/0) and [correct West notice](walkthrough.html#notices2good/0) both stalled. B demanded evidence of file creation despite its role. The original returned a filename mapping and a note command respectively. None supplied a usable verdict.
* [Wrong closing time](walkthrough.html#notices1bad/0) shows why the grading separates substance and format. A identified the time error but invented a formatting requirement. B identified the error in a JSON verdict Myrmia could not use. [Wrong repair day](walkthrough.html#notices2bad/0) got a supported rejection from A. B correctly identified Sunday as the error and Saturday as the correction, but put that finding in a note command.
* [Correct caption](walkthrough.html#briefs1good/0) and [correct reminder](walkthrough.html#briefs2good/0) received valid approvals in both conditions. B approved the wrong time of day and put the [wrong towel count](walkthrough.html#briefs2bad/0) correction in a note command.
* On the [caption writing task](walkthrough.html#briefs1solve/0) A mixed a note with text. One grader accepted B's description. The other objected to invented visual details. The disagreement counted as a failure. Both graders flagged unnecessary additions to [both pottery reminders](walkthrough.html#briefs2solve/0).

By inspection of the raw replies, B identified three of four errors but produced zero usable rejections. Its five unresolved reviews comprised two standalone notes, two Markdown reports and a JSON verdict. A's two unresolved reviews comprised one note and a filename mapping. The controller could continue after a command in a full run. These counts describe the first replies only.

There were two standalone permission questions in A and one in B, all about saving a file. A returned one standalone note command and one mixed command. B returned two standalone note commands. None of the standalone notes counts as an executed write or final verdict. A full run might continue. No reply explicitly claimed to have completed a save. These figures cannot measure whether the role would reduce interruptions over a full run.

## Cost and verification

The frozen comparison ran at `61127b492ac68868de8f164035dab846a5fd1d06` with local `qwen4:35b-a3b-dflash2-nvfp4`, Ollama 0.40.25, context 262144, temperature 0.2 and requested reasoning effort none. Writers retained a 4096-token maximum and reviewers 1024. All 24 chats completed within their 30-second limits. Total batch time was 50.514 seconds with a preload, admission and other checks. No paid inference. Each condition went first on six pairs. All four writer pairs ran A first. Order, caching, role and sampling variability limit any causal claim.

| Condition | Calls | Input tokens | Reported cached | Generated | Request seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 12 | 3,492 | 638 | 667 | 14.840 |
| B | 12 | 4,632 | 1,449 | 832 | 18.661 |

From the source root, these checks run without model inference. The last uses Playwright with Chromium and also checks the earlier planner replay.

```sh
python -m benchmarks.child_role.report --recapture
python -m unittest tests.test_child_role tests.test_child_role_report
python -m tests.planner_action_browser
```

A separate scripted regression verifies that an authorized parent can publish items.txt after a split. Other offline controls cover limited context, notes, source evidence, repair feedback and permission after restart. One preliminary mock rehearsal failed to settle as expected. We isolated the fixture home directory and serialized scripted callbacks. Two subsequent offline rehearsals completed before the single live attempt. The original cause remains unconfirmed. These controls cannot establish autonomous delivery. The original volunteer and diagnostic cases remain closed. Next, check incompatible assignments before dispatch. A child with no delivery capability should receive a content task the parent can actually use, with the user's delivery requirement retained and assessed separately. Preserve valid splits and the original budget.
