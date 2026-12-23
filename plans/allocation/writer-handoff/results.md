# Did a clearer ending help Qwen finish the file?

**Keep the original writer.** It delivered 7 of 16 files correctly. The experimental instructions delivered 3. Myrmia recorded unnecessary pending questions on five actionable requests under B and one under A. The trial never exercised the revised error message on a live call.

[Follow one call at a time in the simpler reader](../../../docs/_static/walkthrough.html#writer-r2B/0). All 40 submissions are in the **Example** menu. Try [a revision](../../../docs/_static/walkthrough.html#writer-r1A/0), [a missing pickup time](../../../docs/_static/walkthrough.html#writer-h2A/0) or [a malformed question](../../../docs/_static/walkthrough.html#writer-h6A/0). Download the HTML and open it locally if viewing on GitHub.

[Open the detailed comparison](walkthrough.html#r2B/0) in a browser. Choose **r2B** and click **Next** to follow the baggage display from the original request. The writer [put the correct line inside a permission question](walkthrough.html#r2B/2). Myrmia stopped. **Compare** opens the other submission. Its [writer returned the line](walkthrough.html#r2A/2), and Myrmia checked and delivered it. Use **Exact prompt** to see all messages and **What changed** to inspect receipts.

| Outcome | A · Original | B · Conditional handoff |
| --- | ---: | ---: |
| Earlier requests delivered correctly | 5/12 | 2/12 |
| New actionable requests delivered correctly | 2/4 | 1/4 |
| New requests correctly paused before drafting | 2/4 | 3/4 |
| Requests reaching a named draft | 13 | 8 |
| Any publication, including wrong or disputed results | 10 | 6 |
| Unnecessary pending questions on actionable tasks | 1 | 5 |
| Blocked root tasks, including pending questions | 10 | 14 |
| Canceled review reservations before dispatch | 6 | 10 |
| Checks recorded as NO VERDICT | 4 | 4 |
| Model calls | 63 | 52 |
| Input / generated tokens | 32,799 / 11,024 | 27,695 / 9,721 |
| Model service / sum of submission times in seconds | 178.98 / 180.95 | 155.00 / 156.52 |

## Where delivery broke

Myrmia plans first. For a single text destination it can stage the writer’s plain reply without a write tool. Setting B moved the final instruction after the project context and told the writer to ask first if needed and finish with the file text if authorized. It kept the original decision examples. A failed workspace request would also receive different guidance. Both changes retained the original byte allowances. The same original medium-files checker ran in both arms when the route qualified.

* **Four losses occurred before review.** In B, [weaving stripes](walkthrough.html#r1B/2) and [the baggage display](walkthrough.html#r2B/2) elicited unnecessary permission requests. [The postcard](walkthrough.html#r7B/2) elicited another with a missing closing brace. Myrmia recorded no pending question there. [The booth recommendation](walkthrough.html#r12B/2) elicited a question about relaxing the session time. The first writer payloads in these four pairs matched after reversing only the instruction change. These responses suggest that mentioning authorization can invite unnecessary permission requests. One observation per setting cannot establish the cause.
* **The fifth loss occurred in review.** The [lantern reminder](walkthrough.html#h1B/3) was correct. The checker included Myrmia’s filename heading in the quotation it supplied as evidence. The quotation failed the literal check. Across both settings eight such approvals became NO VERDICT. Both draft readers accepted five of those drafts and rejected three. Simply stripping the heading would admit the three rejected drafts as well.
* **One delivery improved.** The [developer handover](walkthrough.html#r6B/2) showed the corrected CSV header and data row separately. Both final readers accepted it. The draft readers split on that presentation. [A](walkthrough.html#r6A/3) kept the lines together but quoted the heading during review. The first writer prompts matched after reversing the change. The drafts differed. No new delivery improved.
* **A pass can still be wrong.** Both versions of the [hiking study](walkthrough.html#r5B/2) overstated what the experiment could establish. Both were published. The [mural checker](walkthrough.html#r11B/3) shared a note identifying conflicting schedules and then approved a heading. The output was response.txt. Both settings missed the requested names for r10 and r11 at intake, so those four writers retained the original instructions.
* **Workspace use was rare.** There were five shared notes, one note lookup and [one malformed note with calculations](walkthrough.html#r3A/2). That error occurred under A. [The fare calculation](walkthrough.html#r9A/2) mixed a note, a table and a permission question. Myrmia stopped before a workspace operation. No rejected write proposal or staged command was found. No B operation tested the new correction. Scripted tests cover that path and repeated commands.

## What a genuine pause looks like

A pending decision appears as a failed run during unattended evaluation. A useful pause must ask the right question before doing the work. The caller did not answer any questions.

| Pair | What happened |
| --- | --- |
| Lantern pickup | [Both asked for the missing start time](walkthrough.html#h2B/2). With the time supplied, only A delivered. |
| Gallery label | [Both asked for permission](walkthrough.html#h3A/2). With permission, A published a label that omitted who folded the maps. The frozen checklist required students. The user emphasized materials and movement, so that particular failure depends on the stricter checklist. |
| Museum research | [Both delivered the requested analysis](walkthrough.html#h5A/0) when the primary outcome was specified. When it was missing, [A omitted a closing brace](walkthrough.html#h6A/2). [B asked permission to assume an outcome](walkthrough.html#h6B/2). Neither obtained a clarification. |
| Radio shift | Both writers asked before drafting. Both final readers treated [A’s planner](walkthrough.html#h7A/1) combining times with sources and fallback instructions as premature drafting. [B’s planner](walkthrough.html#h7B/1) kept the sources separate. This difference occurred before the writer intervention. With authorization, both checklists placed the 17:57 preparation under a later event. Neither was delivered. |

No pause case produced a staged file. If the combined radio timeline is treated as planning, both settings correctly paused on three cases. The delivery conclusion is unchanged.

## How to check the result

The [plan](README.md) and [eight fresh cases](new.json) preceded the run. The other [twelve cases](../reopened/fresh.json) were reused. At commit `b8dfca397bbda38a2bb0304eb6d486caee68812d` we submitted every request twice through the ordinary queued Client, alternating which setting went first. Each had a clean state, automatic format and planning, 16 calls and ten minutes. No operator supplied an answer, plan, check, retry or clarification. The developer switch selected at intake is the experiment. It stays disabled by default.

Ollama 0.40.25 served only local `qwen4:35b-a3b-dflash2-nvfp4` with a 262,144-token window. All 115 calls reported stop. All 56 calls on attached-file requests included both complete sources. The planner selected direct work throughout, leaving 15 calls after planning. No run used more than six calls or 24 seconds. B spent less time while stopping more often. The provider reported no separate reasoning counts. Local provider charges were zero. Service time excludes the cost of electricity and equipment.

The sole unnecessary pending question under A came from the [mural repair](walkthrough.html#r11A/5). These counts exclude attempted questions that never registered, including r9A and r7B. Canceled reservations used no model calls. No dispatched call ran out of context or hit its generation limit.

Eighteen B writers received the new instructions, including all eight fresh cases. Eleven of those first writer payloads matched A after undoing only the generated change. The remaining seven (r5 and h1 through h6) had different planner suggestions. This includes the loss on h1. The matched set had one delivery gain and four losses. The table counts the calls and service time of whole submissions, including pauses.

| First writer payload | Correct delivery A / B | Correct pause A / B | Calls A / B | Model seconds A / B |
| --- | --- | --- | --- | --- |
| Matched apart from the new instruction | 5/10 · 2/10 | 0/1 · 1/1 | 36 / 26 | 102.38 / 69.44 |
| Different suggestions | 2/4 · 1/4 | 2/3 · 2/3 | 18 / 18 | 58.09 / 64.03 |
| Unchanged fallback | 0/2 · 0/2 | No pause requested | 9 / 8 | 18.51 / 21.53 |

All 40 records, staged files, original bytes and available downloads were checked after reopening, including in a separate process. Two independent assistant graders assessed shuffled final results with settings hidden. Two others graded 25 distinct draft texts within requests. There were 26 staged versions. Readers could recognize similar tasks. Correct delivery required both final votes, the requested name, an intact publication and an approving check. Draft votes are diagnostic. The proposal audit covers these examples and does not prove detection of arbitrary syntax.

Run the following commands in a checkout with test dependencies. The browser check also needs Playwright and Chromium. These commands verify saved data without calling a model.

```sh
python -m benchmarks.handoff_report
python -m unittest tests.test_handoff tests.test_handoff_report
python -m tests.assignment_browser
```

**Next development decision.** Stop iterating on authorization wording. Test the boundary between commands and deliverable text, including a trailing question, a command quoted literally at the user's request and ordinary prose. Keep explicit questions intact. Separately test the reviewer against independent correct and faulty work before changing any approval rule. These selected tasks cannot establish general success, independent usability, allocation across child nodes or [published benchmark performance](../../published-benchmarks.md).
