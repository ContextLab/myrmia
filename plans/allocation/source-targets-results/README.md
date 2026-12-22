# Did verified records survive the handoff?

**Version 5 delivered one complete answer in two requests. Version 6 delivered one partial answer and no complete answers.** Both versions used seven planning calls each time. Both produced the same correct food delivery draft. The version 6 checker copied the planner instructions and the user received an error. Keep the shared pool opt-in. Neither error was a timeout. Both occurred with calls left. We did not test a higher ceiling.

| First public outcome | Complete items delivered | Calls used / left | Input | Cached within input | Generated | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Food A · complete | 3/3 | 13 / 3 | 45,053 | 21,441 | 977 | 79.62 |
| Food B · verification error | 0/3 | 13 / 3 | 45,078 | 27,827 | 973 | 58.06 |
| Rooms B · partial | 2/3 | 16 / 0 | 51,697 | 25,634 | 1,696 | 89.65 |
| Rooms A · resource error | 0/3 | 14 / 2 | 47,698 | 30,511 | 1,237 | 46.27 |

Independent graders checked shuffled public outcomes against the questions, keys and original files. An exception earns no delivery credit. Seconds cover the public call. Estimated local API charges were $0. Reasoning counts were unavailable. The [measurements](observations.json) record model, revisions, file and trace hashes, balances, routing and per-call usage. A is `1583cbd` and B is `23a3297`. Each prompt used the same Qwen4-35B variant. All 56 sends had replies. No run timed out.

## Where the records went

**Food.** The three batch IDs came from arrivals.txt. Both planners used six workspace reads and then proposed a single assignment. The separate tree planning guard reported an unsupported workflow. Execution had three spare calls. Passage readers saw all 20,222 bytes, retained all three assignments and all three peaks, and the merge kept them in order. Both planners incidentally saw the third logger in a neighboring search result. Only exact search hits qualified for the planner handoff. A gave the writer and checker five original planner rows. B added the sixth from readings.csv line 106, using the list as its starting point. The writers agreed exactly on 9.1 °C, 6.5 °C and 8.7 °C and flagged only the first and last batches. A passed. B echoed the exact instructions and check object present in its input, despite a final verdict reminder. Myrmia stopped with three calls left. We cannot attribute that echo to the extra evidence from a single pair.

**Rooms.** The question named three workshops. Six planner searches found all six records. The seventh call supplied one assignment. Both versions left nine calls for execution including four spare. Readers saw all 19,335 bytes. The month filter rejected MAR-205 as an ID. This prevented a complete source match in B, and neither version highlighted its room row or saved it in the five original rows passed on from planning. The workshop readers retained all three bookings. Both room readers and both merges retained only two sets of room attributes. B's room reader also reported 120 rooms in a table of 144 and exceeded the suggested word count while fitting the byte allowance.

* A's plan incorrectly said ALD-310 lacked video. The writer noticed the conflict with the actual room row but mixed a command and commentary. The checker tried an invalid command, got syntax feedback and rejected the candidate. Four calls remained after the first checker send and three after the verdict. The repair sent another invalid command. At the last send one call was held and one optional. The pool declined another correction and two calls ended unspent.
* B's writer recovered from an invalid workspace operation by using LOOKUP. The result included MAR-205 with 36 seats and built-in video for 32 attendees. Call 13 gave three correct decisions. The checker lacked the lookup, rejected the first decision, then approved a revision that left it unresolved. The user did learn that ALD-310 had only 40 seats for 46 people and GRE-114 lacked video despite having 24 seats for 18 people. This exhausted the pool.

All 14 passage and merge outputs were saved. Neither pair used the shared notes or exercised a naturally declined split. The direct-ID version 6 handoff did not run on Rooms. The list version ran alongside an accepted suggestion on Food. The next tests should isolate copying the wrong reply format, loss of a writer's lookup during verification, and how to distinguish dates from validated room keys.

## How to read this comparison

The [reviewed protocol](../source-targets.md) tests whether a reader can identify the right records even if Myrmia discards a plan. The new path starts from simple IDs in the question or a single named list. It independently checks the archived tables for unambiguous row keys and an exact column link. Python selects records and preserves their provenance. The model still has to apply the user's rules, write the answer and verify it. Retrieving the records adds prompt tokens, with no extra model calls. Neither approvals nor a rejected draft can create source evidence.

The two independently written, synthetic tasks use related tables and separate grading keys. We froze both tasks, keys, source trees, protocol, model identity and launcher before submitting. A uses the version 5 shared pool at `1583cbd`. B uses version 6. Both conditions used fresh Client state, identical user prompts, files and settings within a pair, a 16-call ceiling, ten minutes, automatic planning and a single local Qwen4-35B A3B DFlash2 NVFP4 model with a 262,144-token window. Run order was batch A then B and rooms B then A. A run can choose a different route before it sees a revised hint. Local caching and sampling can affect both time and outcomes.

Only the first public response or exception counts for delivery. No manual retry, extra evidence, changed request or operator response occurred in the four runs. The interactive walkthrough separates later commentary from the captured messages. These two tasks deliberately use supported data formats. A small paired comparison cannot establish general reliability.

## Diagnostic evidence before implementation

Ten [copied calls](probes.json) used the [earlier Awards A trace](../record-links-results/README.md). Original messages for the project reader, applicant reader and writer were tested against copies with IDs and source rows added. The original project message hit its generation limit, and the other reader summarized general properties. The revised readers returned all three mappings and all three organization records. One still gave a poor estimate of the passage row count. Adding the six rows to the writer yielded three correct decisions instead of none. These were separate probes. The new reader replies were never fed to that writer.

We then tested copies of the original checker message with the new candidate and with one organization name deliberately changed. Without the rows the model rejected both for lack of evidence. With the rows it approved the correct answer using literal quotes and identified the wrong organization in the changed one. These isolated probes motivated the design. They do not measure delivery.

## What the scripted controls show

In [the declined-split test](../../../tests/test_source_targets.py), the planner proposed two subtasks using unrelated IDs. Myrmia declined the split to preserve the review margin. It used one planning call, six passage reads, three merges, a writer and a verifier, leaving two of fourteen calls unspent. Both final prompts contained four original rows in the requested target order. No invented plan ID entered execution. This checks the actual harness with scripted model replies. It cannot establish how Qwen would use the rows.

An earlier scripted attempt asking for a table without a recognized output type stopped at admission after the forced proposal. Myrmia had no admissible fallback for that request. The control above uses a recognized text task. This work leaves admission policy unchanged. A job that stops before execution cannot benefit from the new hints.

The implementation reviews exposed a tight follow-up lookup that lost previously available planner evidence. Version 6 now falls back to the earlier block when that block fits by itself. Tests cover rejected IDs returning through older reader hints, negative list headings, numbered and multiline owner instructions, and unrelated formatting instructions. These text checks are conservative heuristics. They can miss a paraphrase or omit useful evidence. They do not grant file access or certify an answer.
