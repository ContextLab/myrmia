# Can Myrmia use the original files?

[Walk through a submission on the board](board-walkthrough.md). The private inspector now steps from the original request through individual sends to the saved outcome. Browser replay matched 47 calls from 24 snapshots. No change to model behavior or delivery policy. Stage 1C remains open.

[Two original Client calls](sole-results.md) verified 20 local Qwen receipts and recovered the same records on restart. Figure returned partial guidance after 16 calls. Tram stopped at review with 12 calls left. Neither solved the task. The private walkthrough and independent grading are documented with the results.

**18 December 2026 · First project intake and context milestone · Development cases**

**All 12 repeat submissions preserved every file. None delivered an answer or project.** In both tram interfaces the first Qwen planning request contained both complete files. For larger projects the planner received a partial index and samples, with access to further pages. Getting the files into the project, sending relevant evidence and using it correctly are three separate tests.

[Explore the tram question](tram.html) · [Explore the figure request](figure.html) · [Call and outcome index](observations.json) · [Original observations](../stage-0/README.md)

Open the HTML files locally. Each starts with the user’s question. Choose a submission, then expand the messages, worker replies and controller actions. The original attempts have gaps. The new transcripts show application traffic, including failed calls. The local model directory is omitted. Notes are folded by default. The reports include the available attempts, even when no answer exists.

## Same 12 attempts in the original order

The left side records the first stop on `dea9457`. The repeat used `c96fef7`. Seconds include observer startup and capture. A send counts an attempted request, even if no model started.

| ID | Case and entry | Stage 0 | Repeat first outcome | Sends | Seconds |
| --- | --- | --- | --- | ---: | ---: |
| 01 | Figure · Client default | Could not supply tree | Model startup failed | 1 | 18.875 |
| 02 | Figure · Client Qwen | Could not supply tree | Planner timed out | 1 | 90.146 |
| 03 | Figure · Board default | Observer failed to launch | Context check stopped draft | 0 | 2.436 |
| 04 | Figure · Board Qwen | No folder picker | Editable plan for a text reply | 1 | 77.198 |
| 05 | Application · Client default | Could not supply tree | Context check stopped draft | 0 | 0.148 |
| 06 | Application · Client Qwen | Could not supply tree | Three children requested pages. Run failed | 6 | 313.510 |
| 07 | Claim · Client default | Preview rejected | Preview rejected | 0 | 0.216 |
| 08 | Claim · Client Qwen | Preview rejected | Preview passed. Planner timed out | 1 | 90.135 |
| 09 | Tram · Client default | Startup failed | Startup failed | 1 | 75.589 |
| 10 | Tram · Client Qwen | Verification hit output limit | Planner timed out | 1 | 90.620 |
| 11 | Tram · Board default | Startup failed | Startup failed | 1 | 11.817 |
| 12 | Tram · Board Qwen | Draft for a web app | Plan misread as a file command. Next call timed out | 2 | 91.170 |

**What reached the planner.** For 02 and 04, the request listed 15 and 17 of 34 figure files respectively. The board draft identified the repository and paper but explicitly ruled out supplying code, even though the person asked for plotting code. The PDF was archived as binary. No evidence shows that Qwen read the figure or ran the experiment. For 06, the first request listed 20 of 34 application files. For 08, the only excerpt was bytes 0–595 of the response letter (`pmed.0040168.xml`). It contained XML and journal metadata. No text from the original paper or substantive argument from either source was shown. For 10 and 12, the original question and all 346 bytes of source data were present in the first request. A timeout leaves receipt and use uncertain.

**Where work broke down**

* **Application.** Before any file request, the planner turned the enhancement into a proposal for a text reply. Myrmia created a root and three children, explicitly assigning the third to draft that reply. Part 3 requested a listing starting at 15 and part 2 requested file 3. The adapter had cleared the allowance for project reads outside the document reader. Part 1 put a newline after `MYRMIA`. That request became a candidate answer. The verifier rejected it and the repair hit the same allowance error. The assignment stopped with ten calls unused. Three cancelled verification reservations never became sends. There was no patch to test.
* **Claim.** The default preview still had only 820 bytes against a 1,100 minimum after reserves and two copies of the brief. The Qwen endpoint reported 32,768 tokens. Preview estimated nine sections and four merges over three levels, with a minimum of 15 calls. Planning timed out before any reader ran. The estimate says nothing about how well the papers support the claim.
* **Tram.** In 12 the reply began with `MYRMIA` followed by a structured plan. The harness returned an unknown-operation error to the model. About 16 seconds remained in the planning allowance. The board never showed the plan. In 10, the new attempt stopped earlier than Stage 0.
* **Default worker.** In 01, 09 and 11 the local endpoint answered with HTTP 500 during Gemma 4 31B startup. Its error reported Metal initialization failure. The board wrapped this in HTTP 400. The other three default cases stopped before transport. These failures do not establish a network outage or model weakness.

## Separate follow-ups

Build `26feb9b` preserved page allowances, accepted whitespace after the command prefix, shortened project instructions and allowed up to 300 seconds for planning with attachments inside the original overall deadline. The three observations below are new submissions. None replaces an earlier row.

* **04 · Figure board.** After 190.160 seconds the model hit the 1,800-token output limit. The incomplete plan did not reach the form.
* **10 · Tram Client.** The draft took 136 seconds. Myrmia used the three suggested tasks, kept the question as the check and sent both files in each initial child request. The three sends shared one CPU slot. One child requested file 0 again and Myrmia supplied it. The second reported Museum, Park, Abbey and Canal if movement between 7 and 6 is allowed. It also gave the answer without Canal under a single-route interpretation. The third flagged the ambiguity but contradicted the second on two facts. It placed Quay at ride four and said no edge leaves Theatre. The loop returns to Quay at ride three, and the files include Theatre → Quay. Neither review settled this conflict. Under the evaluator’s edition interpretation, edition 7 gives Abbey, Museum and Park. Edition 6 has no outgoing tram from Quay. The user never specified this rule. The two reviews and one continuing solve timed out at the common deadline. Seven sends, four replies, no root answer. The Client raised `PromptError` after 600.264 seconds.
* **12 · Tram board.** After 82.443 seconds the form showed “Four-ride reachability from Quay”. It proposed an edge inventory and an analysis under alternative travel rules. The parsed suggestion was ten calls. The board kept the existing eight-call allowance and ten-minute deadline. The observer stopped before approval. No tasks ran.

Across the three follow-ups, nine sends in 872.87 observed seconds produced six replies with 5,020 reported prompt tokens and 10,533 completion tokens. Three calls lacked usage. No user-facing answer or project was delivered.

**Later corrections tested offline.** Build `1620ae9` distinguishes a schema-valid prefixed plan from a workspace command. Replaying the first reply from 12 through a mocked transport produced the editable title “Four tram rides from Quay” in one call with no workspace operation. The replay proves parsing only. Builds `9e578c0` and `c81acaa` also preserve explicit context limits, cap paged llama.cpp requests at the live window, include discovery time in planning and record file tool results even if the next call is refused. No live observation above used these later changes.

## What was measured

* **Inputs.** The [same four development cases](../stage-0/README.md#what-the-evaluator-supplied) used fresh state for each attempt. The 12 repeats matched all 216 archived file occurrences by relative path and SHA-256. That is 72 distinct paths across the four projects, counted repeatedly across conditions. Ten submitted goals matched byte for byte. The board converted CRLF to LF in 03 and 04. This comparison preserves the original missing observation in 03.
* **Human work.** The observer used the public Client or Chromium with a persistent Playwright environment. For nested inputs it passed the folder through `project=` or the board folder picker. Otherwise it passed both text files. Board observation ended at the first response to **Draft run**. No one accepted, edited or retried a draft in place. No one added an interpretation, test, task graph or solution. Real owner effort remains unknown.
* **Model selection.** Default used local discovery. Fixed runs used one local llama-server slot with four CPU threads and Qwen4-35B-A3B Q4_K_M, 32,768 context and `MYRMIA_OPENJEV=off`. The observer selected the only offered model. It did not enable the newer strict `sole_model` switch. Every recorded fixed reply reported the requested model. A timed-out call has no returned model ID. This evidence covers application requests and available responses, with no independent attestation of server internals.
* **Cost and limits.** The 12 repeats took 861.86 observed seconds in total. There were ten planning sends, three solves, one verification and one repair. Eight replies reported 7,531 prompt tokens and 5,713 completion tokens combined. Four timeouts and three startup failures lack usage. Local calls incurred no API charges. Offline testing overlapped the trials, including all four timeouts. CPU contention may have affected timing. These observations cannot isolate speed, prompt quality or model size.
* **Records.** The local evidence in ignored `.benchmarks/m1/` includes frozen inputs, scripts, fresh states, traces, board captures and outcomes. The [index](observations.json) separates the original build, repeat source tree and follow-up commit. The clickable views omit server internals and authentication data. They expose the text sent to the model, not all archived file bytes. Per-call timeouts absent from older traces are marked unrecorded.

## What to try next

Before dispatching children, estimate the cost of the split, further file reads and mandatory reviews against the actual execution slots and remaining deadline. Record that decision, then repeat the unchanged questions on an otherwise idle server. Check whether the user gets an answer and whether it respects ambiguities in the inputs. Preserve the no-intervention condition.

The [first implementation checkpoint](../practical-implementation.md#1-make-one-whole-run-observable) remains open. A directory can now be archived and inspected. Binary interpretation, a verified multi-file delivery, restart and clarification workflows, independent usability checks, comparisons across model sizes and [published benchmarks](../published-benchmarks.md) remain separate work.
