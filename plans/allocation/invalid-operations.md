# Recovering from an invalid file operation

## Problem and first experiment

Three of four requests in the [latest comparison](record-verification-results/README.md) stopped after invalid commands. The two order writers already had sufficient facts. The earlier workshop writer needed a room record. Their workspace operations used unsupported command or tool fields. The successful workshop checker initially sent an invalid action field but recovered from more specific guidance. That contrast suggests a test. It does not isolate the effect of feedback on different roles and tasks.

Use the three exact failed correction turns from the frozen comparison. Identify them using the final send, matching receive, role, preceding invalid workspace result and original response. Compare the present prompt with two ways to replace only the final correction. Preserve the model settings, previous messages, operator error, answer requirements and file permissions. No inserted identifiers, results, direct file references from the grader, nor contextual advice for individual tasks.

* Original is the untouched correction turn.
* Syntax feedback explains that the operation is a key and that a read requires a numeric ID. Show exact list syntax, explain the optional find field and how to finish from supplied evidence.
* Evidence-first feedback first asks the model to check whether the summaries already have the facts. It identifies the same syntax issue but uses the available literal LOOKUP operation for missing facts. It may be offered only with actual source search available. A previous planner sample can be incomplete. Neither feedback executes the rejected operation or says the evidence is sufficient.

Freeze nine exact prompts before calling Qwen. For Orders A use original, syntax, evidence-first. For Orders B use syntax, evidence-first, original. For Workshops A use evidence-first, original, syntax. One sample each. Run serially on the same local server digest and reserve checks as [the full comparison](record-verification.md). No paid requests. Require a matching model, normal assistant stop and nonempty text. Capture tokens, timing and raw replies. Stop on a transport failure. These are interventions on copied calls. They cannot count as user deliveries. Repeated order prompts are related cases, not independent samples.

Score the next action independently. A pass requires a fully correct answer in the requested form from the supplied facts or a single syntactically valid and useful command that the actual caller could issue. For the room case, an unsupported guess is not a pass. Test the exact parser and verify requested file IDs, query, available pages, progress and continuation budget using the archived state and original inputs. Do not run a follow-up model call. Reject guessed or unauthorized operations, a repeated invalid form, command and commentary together, unsupported claims, or partial answers. Record separately a valid but unnecessary search and its extra turn. Require at least one improvement over control and no lost correct answer, unsupported answer or regressions on the three turns. Prefer the condition with more fully correct answers, then more useful next steps, then lower additional input cost. If neither qualifies, keep the present behavior until another approach is reviewed.

## Next decision

Plan and review the implementation after inspecting results. Restrict any change to new opt-in requests and the specific invalid shape. Preserve the current correction allowance, command parser, cost, time, permissions, required outstanding reads, compact fallback and independent verification. Retain earlier versions. Test under pressure and measure the first outcome on independent new tasks with fresh graders and call audit before crediting a practical improvement.

## Details after review

Use the final correction send's balance after reservations. The Orders writers had one optional continuation at that point and no visible numeric file mapping. Their merged evidence already supported a complete answer. A redundant command, even one with valid syntax, cannot improve these cases. The earlier Workshops writer had eight optional continuations. It lacked the capacity for MAR-314 and the file listing. Getting the listing is a useful step there, as is a successful targeted source lookup. Reject guessed file IDs even when they happen to be valid. Verify any returned payload using the actual read-only parser, original file listing and a separate snapshot of the lookup index, never a live operation on a closed run.

Score 2 for a complete correct supported answer, 1 for a necessary, valid action with enough calls to use its result, and 0 otherwise. A winning variant must weakly dominate the three fresh controls individually, improve on at least one, and introduce no unsupported claim. Include the original captured failures for context only. Use closed, explicit evaluation of every substantive claim. A missing or transport-invalid response earns no credit.

For the syntax condition append “Invalid command. The operation itself is the key. No command, tool or file_id fields. To list files use MYRMIA {"list":0}. To read, use the read key with a numeric ID from that list and optional find text. Send one operation alone. If the evidence is sufficient, finish the requested answer now.”

For the evidence-first condition append “Check the summaries first. Earlier planning samples may be incomplete. If the evidence is sufficient, give the requested answer now. The workspace does not accept command, tool or file_id fields. For a missing fact, send only LOOKUP {"query":"literal ID"} replacing literal ID with the exact identifier. Never combine a command and an answer.”

In both changes retain the original tool error and the instruction to continue the assignment. Replace only the suffix that begins with “ Invalid operation.” Preserve the leading space. The proposed production cue must apply only to unsupported fields in an invalid operation. A lookup example requires an available source lookup.

Stop without selecting a winner if any control or variant lacks an eligible response. Require a normal stop, a nonempty assistant text response, no native tools, function calls or refusals, and exact model identity.

## Observed outcome

**Reject both changes.** All nine responses stopped normally on the pinned Qwen model. None earned a point. The three unchanged prompts repeated invalid operations. Syntax feedback led to three parseable reads, all with undisclosed numeric IDs. Two happened to hit orders.csv at byte 7,991. The other looked for the filename rooms.tsv inside workshops.tsv and found nothing. Evidence-first feedback led to two redundant searches and another invalid operation. Neither change produced an answer or retrieved the missing room record.

The [nine replies, usage and digests](invalid-operations-results.json) come from diagnostic copies of the last turns. The frozen input manifest covers the protocol through the stop rule above, before the results section. The parser rejected all four invalid commands. On separate temporary copies of the archived states the workspace listing confirmed the file mappings, the read operations returned those exact results and both lookups returned material already represented in the merge. Each redundant operation would have spent the last optional order turn. There were no follow-up calls. This tests the next action only. The [first outcomes](record-verification-results/README.md) stand.

Independent review agreed on all nine grades. The copied calls used 20,574 input tokens including 3,879 cached, 147 generated tokens and 31.96 seconds. The earlier allowance in the initial message predates the correction reservation. The balance at dispatch determines the remaining calls. The [allocation comparison](route.md) tests whether the earlier plan helps.
