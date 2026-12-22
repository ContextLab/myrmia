# Did clearer instructions get an answer to the user?

**Neither version delivered either answer.** All four requests raised `PromptError`. Both independent graders marked all four unsuccessful. With the revised instructions, more readers returned usable text immediately. Two agents still confused workspace operations with other commands. Across files, readers often summarized a table without preserving the specific rows another agent needed. Keep the shared pool opt-in. Stage 1 remains open.

[Reviewed protocol](../communication.md) · [Trial measurements](observations.json) · [Later changes](../communication-followup.md) · [Allocation index](../README.md)

## Four first outcomes in run order

A used the earlier shared pool. B used the same pool with version 2 instructions. Each document tree needed six section summaries, three merges, a writer and a checker. The saved column counts sections and merges. Calls include planning.

| Run | Calls (planning) | Left | Saved | Unique section bytes / total | User outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| Shipment A | 6 (3) | 10 | 1/9 | 13,173 / 35,427 | Repeated bare note |
| Shipment B | 14 (3) | 2 | 9/9 | 35,427 / 35,427 | Repeated invalid search |
| Exhibit B | 10 (3) | 6 | 5/9 | 26,483 / 35,844 | Repeated invalid merge command |
| Exhibit A | 16 (1) | 0 | 9/9 | 35,844 / 35,844 | Failed verification with no repair budget |

| Run | Seconds | Input | Cached input | Generated |
| --- | ---: | ---: | ---: | ---: |
| Shipment A | 35.52 | 22,874 | 7,170 | 971 |
| Shipment B | 65.86 | 44,064 | 15,923 | 2,157 |
| Exhibit B | 42.93 | 28,065 | 6,156 | 970 |
| Exhibit A | 93.89 | 70,099 | 35,423 | 3,333 |

The independent trace review accounted for ten planning calls and 36 execution calls. All 46 returned normally. None hit a generation or time limit. Reasoning token counts were unavailable. All 18 section assignments contained byte-exact passages and all eight merges received the corresponding child text. No shared note was published. The pool let one reader take four extra turns in Exhibit A. This recovered some facts and spent the entire repair margin. Calls left at a failed dependency could not automatically restart a stopped agent.

### Which steps improved?

| Measure | A | B |
| --- | ---: | ---: |
| First reply was text on sections reached by both | 4/6 | 6/6 |
| First reply was text on all sections reached | 6/8 | 10/10 |
| Saved sections within 80 words | 4/7 | 10/10 |
| First reply was text on merges reached | 3/3 | 4/5 |
| Saved merges within 80 words | 0/3 | 3/4 |
| Accepted answers | 0/2 | 0/2 |

All saved summaries fit the enforced byte limit. Different branches ran in each condition. These are observations from two synthetic tasks with several changes bundled together. They cannot establish a general effect.

**Shipment.** Both planners used two lookups and drafted instructions. In A, the accepted instructions included all four load tags and vans. The first reader wrongly declared two orders absent from the file. The second found them but sent two bare note objects. In B the readers limited absence claims to the passage and retained all four order assignments and the dispatch correction. The raw B draft already listed the four load tags and vans under `resolved`. Myrmia kept the planner’s instructions, which omitted all four tags. The parallel scale and van readers lacked the target load tags or vehicle IDs. They saw the rows but dropped the individual weights and limits. The writer tried a document query with the MYRMIA prefix twice. The correction never explained LOOKUP. Neither attempt reached the search tool.

**Exhibit.** B used two searches before drafting the four corrected tour IDs. The register and installation readers lacked that list. They retained no usable target ranges or case assignments and confused lenders with cases. A merge sent an unsupported action field twice, changing list to notes. A used a single draft and the optional split was discarded. Its first reader listed files and read three excerpts. It recovered two titles and ranges, two case assignments and one reading. The final merge quoted the correct 37–57% readings for Case-39 while claiming the log stopped before Case-39. The writer lost the two ranges. The checker correctly rejected the incomplete answer, though it wrongly claimed two case assignments were visible to it. This was the only verification call. Neither revised run exercised the new quotation guidance. No approval, repair or recheck occurred.

## What changed

The [Python prompt guide](../../../docs/prompt.md#how-agents-reply-and-how-failures-are-reported) documents the protocol. New pooled requests distinguish the assigned deliverable from an optional, standalone tool turn. Correction wording distinguishes command-like summaries, invalid operations and searches with no new evidence. Readers are reminded that their passage may be incomplete. Merges should retain matches from other passages. Document reviewers are asked to copy continuous spans exactly, without inventing formatting. The verifier still requires literal quotations. A recheck must fit the existing budget and remain bound to the candidate.

`PromptError` continues to mean that a run stopped without an accepted answer. It now carries a category, a hint and a task ID when identifiable. The original message and receipts remain available. A provider can respond normally even when a reader fails its assignment or verification prevents delivery.

## Diagnostic comparison

The [14 diagnostic results](probes.json) come from seven pairs of single calls on copies of the earlier traces. The first condition alternated. The revised reader instruction produced text outside a command or tool object in four of four cases, compared with one of four. The revised correction did so in both cases, compared with neither. Both revised corrections still overgeneralized about absent records. The revised checker produced literal quotes in its single test. The earlier wording elicited a nonliteral approval.

The probes changed the wording in one part of a conversation at a time. They are neither a new end-to-end trial nor an estimate for unseen work. The shipped instructions also retain tool syntax, support compact contexts and include role-specific reminders. No diagnostic call counts toward live delivery.

## Evaluation method

Two independent authors prepared the requests and separate answer keys. A ran the earlier pooled implementation at `125d5c6`. B ran `6f564a2`. Each run used the same public `Client.ask` arguments including `shared_pool=True`, automatic planning, a fresh state directory and one local service slot. The model was Qwen4-35B A3B DFlash2 NVFP4 with a measured context of 262,144. Each request had up to 16 calls and ten minutes. The order was shipment A then B, exhibit B then A. The launcher checked the source trees, task and key hashes, model digest, window, version and resource conditions.

Only the first response or exception counts. It was recorded before inspecting each trace. No task was repeated or modified. Graders saw shuffled first outcomes without diagnostic attributes, timing or version labels. A different reviewer examined the internal process. Private interactive pages preserve the original request, attachments, messages, tool traffic, receipts and outcome with separate after-the-fact commentary.

A document reply can be ordinary text, a command or a command-shaped object. The measurements count whitespace-separated words against the advisory cap and UTF-8 bytes against the enforced size cap separately. A saved summary passed the harness checks, which do not guarantee every statement is supported. Section coverage counts unique file bytes in exact passage blocks and excludes planning samples and additional excerpts. A later missing stage gets no credit. Local estimated charges were zero. Sampling, shared service state and caching can affect the comparisons.

## What changed after the comparison?

Six [paired diagnostic probes](followup.json) used copies of B messages. In both correction pairs, the generic wording led to another invalid command. A specific correction led to a literal LOOKUP on shipment call 14 and a valid workspace listing on exhibit call 10. No probe executed a command.

On exhibit calls 4, 5, 7 and 8, an extra line named identifiers in both the planner instructions and the passage. The new responses linked four of four objects to humidity ranges and four of four to installed cases. Controls linked none. An endpoint in a range of IDs did not count as a match. Two titles were still missing and two lenders were mislabeled as cases. These isolated replies tested wording. They did not undergo the full summary, merge or verification process.

Version 3 implements the [reviewed follow-up](../communication-followup.md) for new pooled requests. Specific corrections and tentative matches use existing permissions and budgets. The harness drops an optional hint when a follow-up needs its space. Earlier queued requests retain their version. Offline tests cover these behaviors. **Version 3 has no end-to-end result here.** The four original outcomes remain unchanged.

The next question is how to carry an identifier discovered in one file to the reader of another. For example, the Shipment B draft contained the load tags, but the accepted instructions omitted them. The version 3 hint can only use those instructions. Test whether passing source-backed links to dependent readers retains the exact records through merge and review. Measure complete delivery and the calls left for repair on fresh tasks.
