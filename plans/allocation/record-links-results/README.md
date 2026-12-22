# Did sharing identifiers help Myrmia deliver the answer?

**No user received an answer in these four trials.** Both versions failed both tasks. On the repair task, the revised writer produced the exact requested CSV. Its checker lacked the warehouse rows needed to verify the calculations. On the grants task, neither version passed the shortlist from planning to the table readers. Keep the shared pool opt-in. Stage 1 remains open.

[Design and evaluation plan](../record-links.md) · [Call measurements](observations.json) · [Allocation index](../README.md)

## First outcomes

A is the earlier shared pool. B adds table matches. The calls column includes planning. The saved column combines section and merge summaries. Coverage counts distinct bytes in the actual section prompts, excluding extra searches and samples.

| Run | Calls (planning) | Calls left | Saved | Section bytes / total | Why it stopped |
| --- | ---: | ---: | ---: | ---: | --- |
| Repairs A | 7 (1) | 9 | 4/4 | 27,583 / 27,583 | Repeated invalid operation |
| Repairs B | 16 (10) | 0 | 4/4 | 27,583 / 27,583 | Failed check, no repair budget |
| Awards B | 10 (8) | 6 | 1/6 | 10,017 / 24,592 | Required reader reached the 512-token ceiling |
| Awards A | 16 (8) | 0 | 6/6 | 24,592 / 24,592 | Failed check, no repair budget |

| Run | Seconds | Input tokens | Cached input | Generated tokens |
| --- | ---: | ---: | ---: | ---: |
| Repairs A | 53.35 | 27,044 | 1,304 | 1,148 |
| Repairs B | 70.40 | 84,411 | 50,228 | 1,328 |
| Awards B | 40.16 | 44,851 | 30,068 | 1,229 |
| Awards A | 53.74 | 55,305 | 42,014 | 2,474 |

All first outcomes were `PromptError`. Independent graders checked the shuffled outcomes against the original sources and recomputed the keys. None met the request. All 49 calls had linked replies, 48 stopped normally and one hit its length limit. No shared notes were published. Reasoning counts were unavailable. Neither workflow had the experimental tree planning margin active.

## Which facts survived?

**Repairs.** The first planning prompts were identical. A drafted immediately and assigned one part. B spent nine calls on file searches and one on an unsplit draft. The plan itself differed before any new hint. The experiment cannot isolate the effect of the new instructions on the candidate.

| Stage | A | B |
| --- | --- | --- |
| Order reader | 3/3 assets and quantities | 3/3 assets and quantities |
| Equipment reader | Three unrelated examples, 0/3 target mappings | 3/3 asset-to-filter links |
| Warehouse reader | 0/3 stock and reservation pairs | 0/3 stock and reservation pairs |
| Combined summary | All quantities, no target filter IDs | All quantities and filters, no inventory counts |
| Writer and verifier | Never reached | 3/3 rows exact, rejected for missing evidence |

A’s independent part sent a `command` field twice instead of a workspace operation key. B supplied matching rows to the first two readers. The third reader needed a second link from asset to filter. Its input contained no ID hint. The planner had already found all nine original records and put the correct solution in its suggested check. The writer and checker both saw that suggestion and the merge, without the matching stock rows. A model-generated answer was therefore available to the writer. The correct candidate alone cannot establish that it performed the calculation. Rejection protected the requirement to verify the work.

**Awards.** Both drafts named all three projects and correctly linked two to applicant IDs and amounts. One applicant record was visible without its project mapping. A proposed three parts requiring 14 calls and B proposed two requiring 12. Only eight calls remained. Neither set of planner instructions was retained. Both memo summaries preserved the three IDs, but the separate project readers saw neither that summary nor an accepted target list. Their first model inputs were identical. No new table hint was sent in this pair.

A saved all six summaries. None carried any of the three target project-to-applicant links, organization names or eligibility decisions. The writer gave the three project IDs and no decisions. The checker rejected it. B listed unrelated inexpensive projects, including one correct shortlisted project and its amount among them, before running out of tokens. No target-to-applicant pair survived. No summary was saved for that passage. The applicant readers, merges, writer and checker were never reached.

## What the harness added

The [plan](../record-links.md) and [prompt guide](../../../docs/prompt.md#how-agents-reply-and-how-failures-are-reported) describe this experimental path. Both versions use the shared call pool. Version 3 can repeat IDs from accepted planner instructions that also occur in a passage. Version 4 additionally looks for entire matching fields in authorized CSV and TSV rows. It uses the question as a starting point when the question names IDs. Otherwise it uses the planner's accepted instructions. It can follow one link and repeat the receiving table's header and matching rows. These are tentative matches. Shared IDs can be ambiguous.

Python retrieves the rows. The model must still interpret column meanings and rules, preserve the links through each merge, produce the answer and check it. The hints do not depend on other readers’ output. These trials ran one model call at a time. A trace records possible matches separately from the hints included in each model request. The added text costs input tokens. The harness drops optional hints before reducing the available reply or lookup space.

## Exploratory calls

The [twelve diagnostic calls](probes.json) use copies of [earlier shipment](../communication-results/README.md) reader messages. Each condition covered the two scale passages and the van table. We checked the correct weight for each load tag, and both the stock and the capacity for each final van. The original van in a reassignment was not one of the four final vans.

| Condition | Correct weights | Correct van records | Replies over 80 words |
| --- | ---: | ---: | ---: |
| A · Version 3 direct reminders | 0/4 | 1/4 | 0/3 |
| B · Expand all IDs and list matches | 3/4 | 4/4 | 0/3 |
| C · Expand from the brief and repeat selected rows | 0/4 | 4/4 | 1/3 |
| D · Expand from the brief and include both IDs and rows | 4/4 | 4/4 | 1/3 |

B introduced an unrelated load through a shared van. The reader also attached 1,012 kg to a load that weighed 817 kg. D recovered the correct fields. All replies fit the enforced byte limit. We chose later prompts after observing earlier results. The probes neither used the full harness nor measured delivery. The implemented version adds scope checks, source validation, caps and fallback behavior.

## Evaluation method

Two independent authors prepared synthetic tasks and separate grading keys. We froze the questions, attachments, keys, model, code, protocol and launcher before the first request. A used version 3 at `a016acc`. B used version 4 at `eb71c34`. Each pair used identical prompts, files and settings with fresh worker IDs. Every request started with fresh state and automatic planning, up to 16 calls and ten minutes. We ran repairs A then B, followed by awards B then A. One local Qwen4-35B A3B DFlash2 NVFP4 model served all roles with a 262,144-token window.

Only the first public return or exception counted. The launcher recorded it before opening the trace. There were no operator retries, edits or additional evidence during execution. Grading keys and commentary stayed outside the model input. Local estimated charges were zero. Caching, sampling and a shared service can affect results. The questions deliberately exercise related tables. They cannot establish general accuracy or justify a default change.

## What changed after the four trials?

We made four isolated copies of Repairs B call 16 to test whether the missing evidence mattered. We compared the original candidate and a copy with one available count changed from eight to seven. In one condition we added the nine matching source rows with their filenames and headers. Every comparison kept the tentative planner suggestion. No user request was resubmitted.

| Checker input | Earlier evidence | With the nine rows |
| --- | --- | --- |
| Correct candidate | Rejected for missing evidence | Approved with three literal quotes |
| One wrong count | Rejected using the planner’s claimed value | Rejected with the calculation 18 − 10 = 8 |

The [checker measurements](checker.json) show one observation per condition. Rejecting the wrong count without the rows does not demonstrate an independent calculation. The planner's suggested answer already contradicted that count.

The [follow-up](../record-receipts.md) gives the writer and verifier access to complete, connected records the planner retrieved through exact ID searches. On archived inputs the extraction code recovered the same nine rows from Repairs B, and none from the other three runs. Scripted Client tests exercise delivery of the rows to both roles and a funded recheck. The full version 5 protocol has no new end-to-end model trial here. No claim of improved delivery is warranted.

The remaining issue is how to preserve useful targets when an unaffordable plan is declined. A promising test is to extract candidate IDs from a user-named shortlist and validate them against the supplied tables, keeping the proposed split and its instructions separate. Measure both correct decisions and the budget left for verification.
