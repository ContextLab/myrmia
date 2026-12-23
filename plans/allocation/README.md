# Did Myrmia finish more work?

[Family Photo Day](photo-day/README.md) tested the [planner change](planner-inputs/README.md) with local Qwen4 35B. Both planners saw the packet and handed off after one call. Ordinary Myrmia failed verification with two calls left. Pooled Myrmia failed its summary size check with nine left. Direct Qwen scored 9.5/13 twice. Open `.benchmarks/photo-day/walkthrough.html` for the 22 calls. Next study the repeated repair prompt and missing verifier verdict. Stage 1C and formal evaluation remain open.

[The festival planner](festival/README.md) spent 11 calls reading the first 10,240 bytes and stopped with five calls left. A reporting error interrupted the comparison. Keep the attempt excluded and both later assignments unstarted. Open `.benchmarks/festival/diagnostic.html` for the verified planner sequence. The Photo Day study above follows up on the empty preview.

[Automatic splits now warn that child notes can share sources](shared-evidence.md). Reader prompts and excerpt searches exclude the generated parent instruction. The paper replay retained 16 of 19 excerpts. Check whether repeated claims are actually verified in new work. Decision errors and end-to-end delivery remain open.

[The abbreviated command in the section reader](summary-examples.md) now triggers one correction when the budget allows. In eight scripted runs, only corrected summaries reached the next task. The original recording still shows the failure. Copied evidence and malformed reviewer decisions remain open.

[The six-paper comparison stopped on its first question](paper-series/README.md). No supported delivery in four closed runs. One incomplete service check ended the series. Preserve the interrupted fifth run and all 25 unstarted assignments. Follow call 6 of 0-W in `.benchmarks/paper-series/review/0/walkthrough.html` for a child answer identical to the source summary. [Offline checks](paper-series/observer.md) reproduced the incomplete observation. The benchmark now preserves the failure stage. Measure ownership latency before attempting more training questions. Stage 1C and formal evaluation remain open.

[Updated pooled call estimates](pool-messages/README.md) matched the planner and reviewer balances in the seven-call offline comparison. A protected planner can see a lower number than the dispatch record. The original live recording remains unchanged. Test the reader deadline and updated messages on fresh papers before inferring live benefits. Stage 1C and formal benchmark evaluation remain open.

[The reader deadline change](reader-deadlines/README.md) recovered a controlled 700 ms read through final review. The 1% borrowing cap still applies. Five readers using every available second could leave 34 fewer seconds for later work. No live recovery is established. Keep the interrupted assignment untouched. Next check fresh paper requests and the stale planner and reviewer balances separately. Stage 1C and formal benchmark evaluation remain open.

[One of three verified Myrmia runs delivered on a new QASPER training question](reader-capacity/results.md). Direct Qwen also delivered in less time. A fourth Myrmia attempt timed out during reading. Follow seven calls from planning to publication in the private walkthrough. This example leaves the effect of pooling unresolved.

[The third reader spent its local allowance](reader-capacity/README.md). Replaying five replies let the shared pool fund a second follow-up. All five prompts also changed. Larger sections saved ten calls on a training paper with scripted replies. No live gain established.

[The live paragraph-label comparison stopped on its first direct call](passage-trial/README.md). Only Qwen was loaded before the request. The service also had Llama loaded afterwards. One excluded receipt, 17 unstarted assignments and no Myrmia calls. Keep the series closed. Verify a dedicated local worker before more live trials. The opt-in setting has offline delivery evidence only.

[Paragraph IDs now reach a simulated service through Client.ask](passage-labels/README.md#delivery-through-the-client). With fixed replies, the opt-in list appeared on all 24 root sends across 12 earlier paper runs. The other 119 sends matched the originals after accounting for run IDs. All 12 caller errors persisted. Inspect the separate comparison under each affected call. No defaults changed. Stage 1C and published benchmark work remain open.

[The reviewer experiment stopped after 15 verified replies](review-inputs/README.md). The connection check failed after call 16. Preserve the excluded receipt and 35 unstarted calls. Five verdicts parsed, none justified. A single supported draft was visible to independent full-paper readers among nine saved candidates. No comparative conclusion. [A separate offline test](passage-labels/README.md) preserved all passages while restoring 184 of 186 missing label associations across 45 writer and reviewer sends. Next test actual citation quality and delivery with source IDs available, using an isolated worker. No defaults changed.

[All 18 new QASPER training assignments closed](format-trial/README.md). One writer corrected its JSON. Neither Myrmia route delivered an answer. Nine requests reached review without a verdict. Direct Qwen returned four gradeable answers and two malformed ones. None had full independent support. No planner hit its limit. Keep protection opt-in. Next test whether reviewers can distinguish checking a draft from answering the original question, and track the evidence IDs lost during merges.

[Checking JSON before review](document-format/README.md) would reject 10 of 16 saved paper drafts. Only five had the extra call needed to attempt a correction and review. All six conforming drafts got no verdict. Scripted checks confirm the repair path and the board shows the local rejection on the writer call. No new live score. Next, measure actual correction and reviewer evidence on fresh requests. Keep planning protection opt-in. Stage 1C and published benchmarks remain open.

[Six of eighteen live allocation assignments closed](live-planning/README.md). The service lost its loaded model during a metadata check. Neither protected planner reached its cap. All four closed Myrmia callers got errors after unusable reviews with calls left. Keep protection opt-in. Next, investigate why command-shaped drafts reach review and why reviewers fail to return decisions before spending more on a capacity comparison. Preserve the stopped series. Stage 1C and the formal benchmark program remain open.

[Replaying twelve paper plans](paper-planning/README.md) freed two calls at handoff on four of five exhausted histories. One planner lost access to two relevant method names in its messages. The paper stayed attached. The word “nodes” excluded the fifth history. Keep the setting opt-in and test actual repairs on fresh requests.

[The document review reminder](paper-review/README.md) raised parsed decisions from 5 to 11 on eleven existing drafts. Neither prompt earned a fully justified decision on those drafts. The reminder stays disabled. Test planning limits separately, with visible evidence loss and actual repair capacity measured.

[Six fresh QASPER training papers](paper-followup/README.md) produced no delivered answers on either Myrmia route. Direct Qwen returned six, two supported. Eight of eleven reviewers gave no verdict. Five requests spent all 16 calls. Keep the default unchanged and test review instructions separately from reserving repair calls. The private walkthrough covers all 166 calls.

[The heading that hid a file-list command](heading.md) now triggers summary correction when funded. Both modes preserved the replacement in scripted checks. The original paper run remains unchanged. No new live score.

[A measured section can use part of the spare time](section-time.md). A controlled 560 ms response now finished with writing and review. A 750 ms response still timed out. The stress test also shows how a slower reader can leave less time for later work. No new live score.

[The long-paper study stopped on assignment two](long-papers/README.md). The first merge saved a list command and its checker gave no verdict. The second request timed out on a reader with over nine minutes left. One closed assignment and no paired scores. The private replay includes all ten calls of the closed request.

[Both operators reached Qwen on all four attachments](attachment-delivery/README.md). Only one of four delivered. Five of ten files arrived overall and both deliberate errors survived restart. [Follow the missing correction](attachment-delivery/walkthrough.html#B3/11) or [inspect the contradictory review](attachment-delivery/walkthrough.html#B2/5). The ordinary reader now rejects command-shaped summaries and can use one existing offer to correct them. Scripted verification only. Stage 1C and published benchmarks remain open.

[The interpretation study stopped on call 32 of 52](interpretation/README.md) after Qwen returned a reasoning marker in its answer. [Follow both calls on request 16](interpretation/walkthrough.html#16/0). No scores. The public adapter now withholds marked Qwen replies on recognized local and SSH routes. This correction has scripted regression evidence. Stage 1C and the published benchmark work remain open.

[Attachment wording](attachment-intent/README.md) improved assignment on seven development requests but missed all ten direct requests in each independent test. The expanded grammar also allowed extra copies. We withdrew it and retained stricter checks. [Interpretation design](attachment-intent/next.md) separates language interpretation from permission and measures what fits within the ordinary call limit. Stage 1C remains open.

[Two operators received four of ten files](operator-return/live.md). Both got the inline caption and the choir reminder from a directory. All four individual attachment requests stopped before inference. Both missing inputs gave durable errors. [Walk through the orchard lookup](operator-return/walkthrough.html#A5/0). Neither orchard run exhausted its calls. Stage 1C and live hierarchical delivery remain open. The follow-up measured wording separately from worker performance.

[One reviewed file from attachments](operator-return/results.md) now works in scripted queued CLI and Python runs, including a late correction across three merge levels. One of five independently phrased positive controls got its requested name.

[Writer instructions](writer-handoff/results.md) delivered 3/16 correct files versus 7/16 for the original. Four earlier successes stopped before review. [Compare the baggage replies](writer-handoff/walkthrough.html#r2B/2). Required pauses scored 3/4 versus 2/4, with the one difference arising during planning. Keep the experiment disabled. [Separating commands from finished text](reply-boundary/results.md) fixed four scripted failures. No collision was found in the archived downloads. Stage 1C remains open.

[Start with five examples and all 40 writer study submissions](../../docs/_static/walkthrough.html) to inspect the prompts, model replies and actions behind these results. [Reader notes](guided/README.md).

[Quoting file lines](line-review/results.md) yielded 3/12 correct files versus 6/12 with the original on reused development requests. Two losses occurred before any review. [Follow the baggage display](line-review/walkthrough.html#r2B/0) to see the checker echo a file description instead of approving the right line. Neither gain involved identical reviewed bytes. Keep the experiment off. The next comparison tested the writer’s handoff, including mixed commands and genuine questions. Stage 1C remains open.

[Ordinary file delivery](reopened/results.md) succeeded on 4/12 requests with medium review and 3/12 with auto. [Follow the stripe correction](reopened/walkthrough.html#r1B/0) from the original request through repair, review and download. All 24 submissions reopened. Nine good drafts stayed internal after unclear checks. One medium publication was disputed. Keep medium review opt-in. The next comparison tested a way to choose evidence from the file body. Stage 1C remains open.

In [12 paired cases](body-review/results.md) at medium effort, Qwen approved 11 correct drafts with JSON and revised instructions versus nine with the original prompt. Both settings rejected all 12 faulty drafts, but useful corrections fell from ten to nine. [Inspect the disputed edit](body-review/walkthrough.html#04-bad-D/walk/6) and both votes. Only the 96 isolated checks used live Qwen. Keep the current reviewer. The next comparison tested ordinary delivery after restart. Stage 1C remains open.

[Permission check](permission/results.md) passed 4/12 fresh requests versus 3/12. It recovered the [inventory answer](permission/walkthrough.html#p11B/0), missed a withdrawal and blocked two requested files. Neither setting fulfilled any of the six file requests. Original intake published intro.md after cancellation. Keep the permission check disabled. The [print shop](permission/walkthrough.html#p6A/0) and roster drafts failed review when the checker quoted a filename heading Myrmia had added. Stage 1C remains open.

[Planner agreement](route-agreement/results.md) passed 7/16 in each setting and changed no filenames. All 103 calls used local Qwen4 35B. The [pool notice](route-agreement/walkthrough.html#w4A/0) exposed an earlier fault. Both settings staged closure.txt despite deferred approval. Neither published it. Keep the experiment disabled. The next comparison tested present permission.

[Seven unassisted requests](child-assignment/results.md) passed 1/4 with natural wording and 3/3 with explicit first-sentence paths. All planners chose direct work. The experimental preflight was never exercised. [Inspect the two real writes](child-assignment/walkthrough.html#theater/0) or [the missing garden files](child-assignment/walkthrough.html#garden/0). Next, address intake before scheduling. Keep preflight disabled and Stage 1C open.

[Child handoff](child-role/results.md) scored 5/12 with ordinary messages and 2/12 with an extra role instruction on controlled child calls. Keep it disabled. [Inspect the false approval](child-role/walkthrough.html#briefs1bad/0). Check assignment compatibility before dispatch next. Actual parent delivery remains open.

[Single planner action](planner-action/results.md) produced exact lists on 4/4 requests with a schema and 2/4 without one. After independent plan review the combined scores were 3/4 and 1/4. Both conditions passed six directed command probes. [Walk through the deadline question](planner-action/walkthrough.html#c4/0) to see how a generated check changed what the user asked. No protocol qualified. Keep defaults unchanged.

[First planner comparison](work-order/results.md) scored 15/24 at intake, 19/24 from ordinary plan text and 21/24 with an explicit filename field. Neither passed. [Step through 48 Qwen calls](work-order/walkthrough.html#a03/0) with the user request, file contents, command access, exact replies and recorded effects. The study stopped at planning. Keep these cases closed and defaults unchanged.

[Filename transfer](file-wording/results.md) failed. Both parsers got 12/26 on new wording and missed all 13 requested paths. The runtime remains unchanged. Keep the 26 cases closed for scoring. Separate which names are visible from which ones the user asks to create.

[First-use delivery](single-return/results.md) finished with 0/4 requested files and 2/2 recovered missing-input stops per setting. No medium review started. [Step through the 25 real calls](single-return/walkthrough.html) from request to effects, feedback, publication and grading. [Single-file integration](single-integration.md) remains opt-in. Investigate missed filename recognition and the notice failures on fresh inputs. Keep the original attempts closed.

[Single-file reasoning](single-effort/results.md) qualified the original prompt at medium for integration testing. It approved 10/12 correct drafts and rejected all 12 faulty drafts in a matched diagnostic. [Inspect 96 Qwen reviews](single-effort/walkthrough.html). Only the review calls were live. Qualification depends on one ambiguous correction. Stage 1C delivery remains open.

[Why a review never started](time-stop.md#observed-results) now appears in the board walkthrough when the controller refuses a turn on timing grounds. Four scripted refusals recorded the estimate. Two expired runs stayed distinct. The original parallel-test miss remains unexplained. Allocation rules are unchanged.

[One spare review](named-recheck/results.md) approved 10/12 correct drafts and 5/12 wrong ones. Leave this path off. [Step through 24 checks](named-recheck/walkthrough.html) with the scripted stop and separate live Qwen call labeled.

[Six ordinary attempts](ordinary-return/results.md) recovered both missing-input errors, but delivered 0/4 requested files. Both shopping drafts passed independent content grading. Both were withheld after invalid review evidence with 13 calls left. Stage 1C remains open.

[Paired recovery](paired-return/README.md) freezes six new first-use requests. Score ordinary entry and a single caller decision separately.

## Current decision

[Two original Client calls](../stage-1/sole-results.md) verified 20 local Qwen receipts and recovered the same records on restart. Figure returned partial guidance after 16 calls. Tram stopped at review with 12 calls left. Neither solved the task. The private walkthrough and independent grading are documented with the results.

[Matched review](verifier/results.md) raised correct approvals from 4/14 to 12/14 with a requested schema, while wrong approvals rose from zero to five. Keep the deployed checker. [Inspect all 84 calls](verifier/walkthrough.html). Return to unassisted delivery.

[Concurrent reader charges](reader-charge.md) fixes a reproducible double count while a sibling asks for a lookup. The seven-call test now finishes with both lookups.

[Time expressions and recovery](clock-names.md) covers a false stop at intake and clipped identifiers. The 24 published study attempts are unchanged.

**Paired delivery** · Across [24 attempts](paired-return/results.md), none of 12 requested file sets arrived. Four correct candidates reached the selected filenames after confirmation. Both pairs failed review. [Walk through 46 calls](paired-return/walkthrough.html), including two natural splits. Keep [caller confirmation](confirm-delivery.md) optional and Stage 1C open. Test time abbreviations and the review protocol on fresh inputs.

**Independent result** · [Qwen matched 31/40 new requests](name-independent/README.md). Ten requested paths were unavailable and nine unrequested suffixes were selected. [Inspect all 40 calls](name-independent/walkthrough.html). Keep the classifier disabled. The paired study above tested actual delivery and restart.

[Qwen file selection](name-results/README.md) matched 92/94 public requests with a schema requested and 91/94 through instructions alone. The production reader matched 51/94. [All 188 calls](name-results/walkthrough.html) are available offline. Only the schema condition advanced to the [independent check](name-holdout.md). No filenames were assigned in production by this study. Delivery and restart remain open.

[Willow Street](independent-access-results/README.md) ended with an incorrect Direct answer and a Myrmia startup failure. [Inspect both previews and five live calls](independent-access-results/walkthrough.html). The ordinary guide is restored. The separate socket check passed. Keep this trial closed.

[Filename reconciliation](reconciliation/README.md) improved public intake from 41 to 44 exact lists out of 70. Both builds got 10 of 24 independent requests right. Both assigned filenames on five requests that authorized no new file. Keep the experiment disabled. The interrupted-assignment fix is active.

[Guide measurements](compact-access-results/README.md) confirmed eight supplied answers and four blocked approvals across 92 scripted calls. The candidate cost Myrmia 872 more input tokens per positive exchange and saved Direct 1,182. [Inspect every call](compact-access-results/walkthrough.html). No model generated replies.

**Stage 1C is still open.** Independent source access remains unproven. Keep the published paper pilot closed. Return to [unassisted delivery and recovery](recovery.md) with an approach that addresses both missing and unrequested paths. Keep the shared pool opt-in. Earlier recommendations below describe decisions at the time.

## Earlier evidence

[File verification](file-comparison/README.md) delivered 3/8 correct files with the original checker and 2/8 with clearer labels. Keep the original default. [Explore 48 calls](file-comparison/walkthrough.html) or verify the saved observations with `python3 -m benchmarks.file_report`. Both builds copied a menu exactly and published it under the wrong name.

[Writer questions](writer-comparison/README.md) tied on 1/4 correct files and 3/4 confirmed pauses per build. Both rejected two exact copies and published unsupported claims in a coffee comparison. Keep the original wording. [Inspect the 41 calls](writer-comparison/walkthrough.html).

[First use and recovery](first-use-results/README.md) found 0/2 requested files for each operator. Both recovered the deliberate intake error. Only the maintainer recovered a usable answer, published under the wrong name. [Explore all nine calls](first-use-results/walkthrough.html). Stage 1C remains open.

[After approval](choices/results/README.md) compares ten new requests on two builds. Repeated questions fell from four to one, but publications failing the frozen checklist rose from one to three. Neither build met an entire original request. Version 1 remains the default. [Inspect the 59 actual calls](choices/results/walkthrough.html), including the natural split on the tile estimate. Keep these requests closed.

**[Writer lookup experiments](writer-passages.md)** · Adding two source passages helped identify a wrong capacity, but a later format reminder led to a false approval. Neither change passed the diagnostic.

**[Which records reached verification?](record-verification-results/README.md)** · Version 7 delivered the workshop answer with all three decisions correct. Version 6 stopped with nine calls left. Both garden-center writers repeated invalid commands after receiving the facts. One success in two requests missed the target. Keep the pool opt-in. Stage 1 remains open.

**[Resuming a completed run](resume-cleanup.md)** · An intermittent test failure exposed a delay between returning an answer and releasing a worker. The follow-up covers immediate resume and timeouts.

**[Source records and verification](source-targets-results/README.md)** · Version 5 delivered one of two complete answers. Version 6 delivered one partial answer and no complete ones. A checker echoed the planning instructions. Another missed evidence the writer recovered through a lookup. Keep the pool opt-in. Stage 1 remains open.

**[Passing records between agents](record-links-results/README.md)** · All four user requests failed. The revised repair writer produced the exact CSV, but the checker lacked stock data. In [follow-up tests](record-receipts.md) the checker received original rows from successful planner searches. Version 5 needs fresh delivery testing. In both grants runs the planning split was declined and the table readers lost the shortlist. Test source-backed target selection when planning is skipped or declined. Keep the pool opt-in. Stage 1 remains open.

**[Agent instructions and corrections](communication-results/README.md)** · Neither pooled version delivered either answer. On matching passages, first replies were text in six of six revised calls and four of six earlier calls. The [follow-up](communication-followup.md) adds specific corrections and optional identifier hints. It has offline tests and diagnostic evidence only. Keep the pool opt-in and test how readers can pass source-backed identifiers across files. Stage 1 remains open.

**[Shared calls for agents](shared-pool-results/README.md)** · The [plan](shared-pool.md) and opt-in implementation are complete. Scripted borrowing worked. All four live requests failed. Both shared runs stopped on repeated note-shaped summaries with thirteen calls left. Test plain summary instructions separately from tool requests before changing the default. Stage 1 remains open.

**[Document planning and repair capacity](tree-planning-results/README.md)** · The [plan](tree-planning.md) and opt-in implementation are complete. A scripted repair used the saved pair. The two live pilot pairs missed eligibility. A separate eligible pair never reached the cap. No live answer was delivered. Keep the switch off by default. Investigate document lookup limits, command parsing and empty merges next. Stage 1 remains open.

**[Record evidence and review recovery](recovery-results/README.md)** · The [plan](evidence-recovery.md) covers targeted records, corrections and one budgeted recheck of a misquoted approval. Neither of two fresh GPU requests fully succeeded. One checker missed a wrong comparison. Five planning calls on the larger task left no room to repair a correctly rejected arithmetic error. A later offline change restored an omitted calculation rule in both prompts. Test protecting two calls for repair and review next. Stage 1 remains open.

**[GPU delivery trials](gpu-results/README.md)** · One of three fresh requests succeeded. The [protocol](gpu-delivery.md) preserved each first outcome. Both errors involved nonliteral review quotes. The larger task also lost titles and misapplied a correction. No timeout occurred.

**[Prompt timing and recovery](cold-results/README.md)** · The [plan](cold-service.md) separates input timing from completed answers and budgets a wait after a local planner timeout. The interrupted service study and controlled comparisons leave real task delivery open.

**[Document timing](tree-results/README.md)** · The [plan](tree-time.md) covers the whole document tree, protected checks and remaining worker time. Stage 1 remains open.

**[Allocation experiment](spending/README.md)** · The [protocol](next-phase.md) tests whether skipping an optional plan preserves a repair and recheck. The experimental setting is off by default. Stage 1 remains open. This work supersedes the earlier holds on allocation.

## Earlier findings

[Verification reliability](reliability.md) yielded [three correct returns on four previous failures](reliability-repeat/README.md) and [two on four independent requests](reliability-new/README.md). [Clay](reliability-repeat/index.html#1/3) cited both bookings but approved forbidden prose. [Paper](reliability-new/index.html#3/3) approved a wrong balance. [Framing](reliability-new/index.html#2/3) caught both errors but mixed rejection and approval syntax. Keep verification open and resource allocation on hold. Investigate how to preserve valid negative feedback and check every requested result before approval.

[Whole-answer verification](whole.md) returned [two correct answers on four previous failures](whole-repeat/README.md) and [two on four fresh requests](whole-new/README.md). The [recipe repair](whole-new/index.html#3/3) fixed two errors at once. The [sitter approval](whole-new/index.html#2/3) missed a forbidden ending. Three correct drafts never reached the user because of review failures. Keep verification open and resource allocation on hold. Investigate how to express one supported decision, including independent bookings and repair history, and how to check exclusions beyond the quoted passage.

The [single approval example](format.md) yielded [two correct returns on four previously failed requests](format-repeat/README.md) and [one on four new requests](format-new/README.md). The [two-file review](format-repeat/index.html#4/3) now cites both original bookings. [Catering](format-repeat/index.html#2/3) passed despite an unwanted recommendation. Two reviews emitted multiple approvals, and the [clay booking](format-new/index.html#2/3) remained inexpressible. Keep verification open and allocation on hold. Investigate one verdict for the entire answer and support for the requested conclusion.

The [evidence checks](evidence.md) yielded [one correct return on four repeats](evidence-repeat/README.md), previously zero, and [three on four fresh requests](evidence-new/README.md). Neither new format appeared in the 26 live calls. Inspect the [two-file review](evidence-new/index.html#2/3) and [failed recheck](evidence-repeat/index.html#3/5). Three fully correct drafts stopped at approval. Keep verification open and resource allocation on hold. Next investigate whether the checker can reliably supply the required evidence when given one applicable format at a time. Preserve the scope and sources of the original request. Keep the [planner timeout investigation](evidence.md#planning-timeout-investigation) separate.

The [requested-result checks](results.md) yielded four correct returns on eight repeated requests, previously one, and [two on four new requests](result-new/README.md). See the [inventory correction](result-repeat/index.html#4/3), [invoice approval](result-followup/index.html#1/3) and [failed field-team review](result-new/index.html#2/3). Three correct drafts stopped at review. Two planning calls timed out with different fallbacks. Keep verification open and resource allocation on hold. Investigate how to connect exact source and answer excerpts across table columns and separate passages without losing the labels, units or original context. Keep the planning failures separate from verdict problems.

The [reviewer changes](resolution.md) require an explanation for flagged table discrepancies. [Four repeats](verdict-repeat/README.md) yielded no correct returns. [Four fresh requests](verdict-fresh/README.md) yielded one. The [inventory checker](verdict-repeat/index.html#4/3) justified capacities and missed wrong leftovers. The [workshop checker](verdict-fresh/index.html#2/3) omitted the explanation for genuinely independent groups. Three correct drafts across both sets stopped on review format. Keep verification open and resource allocation on hold. Investigate how to check the requested result against its source and how to make a complete verdict easier to produce without weakening the evidence requirements.

The [clarification and calculation changes](linked.md) produced [one correct return on four repeated requests](linked-repeat/README.md) and [three correct returns plus a requested consultation on four fresh ones](linked-fresh/README.md). Inspect the [successful invoice repair](linked-fresh/index.html#1/3) and the [wrong table approved despite a warning](linked-repeat/index.html#4/3). The repeat also lost two drafts to invalid review syntax. Keep verification open and resource allocation on hold. Investigate how the reviewer resolves discrepancies and produces usable verdicts without relaxing evidence requirements.

The [conclusion and quotation changes](support.md) are implemented. [Four fresh requests](support-results/README.md) yielded no complete solutions. Three writers asked questions, including [one about an unmentioned rate](support-results/index.html#2/2). The only checker [quoted a correct headline and approved a wrong table](support-results/index.html#4/3). Both quantity writers stopped before verification. Investigate unnecessary questions and consistency across dependent results before resource allocation. The pilot cannot measure an improvement.

The [verification follow-up](verification-followup.md) separates optional plan suggestions from ordinary final answers, supplies earlier drafts on rechecks and checks selected whole-response word caps. In the [four-task pilot](verification-pilot/README.md) two answers met their frozen keys, and one additional answer satisfied the visible request. [Watch a repair](verification-pilot/index.html#2/2) or [inspect an unsupported recommendation](verification-pilot/index.html#1/2). The new controls leave semantic review and exact quotation failures open. Keep resource allocation on hold.

The [20-task live comparison](twenty-results/README.md) is complete. Both Myrmia builds delivered 13 correct solutions. Direct Qwen delivered 16 with one call per task. Eight correct drafts ended in exceptions across the two builds. No live approval used the new spacing rule. [Explore the prompts and calls](twenty-results/index.html). Investigate lost drafts and unsupported approvals before resource allocation.

[Version 4 verification](verdicts.md#step-1-results) reads complete scoped approval lines separated by blank lines. Replaying eight saved reply sequences returned six correct solutions and two clarification exceptions. The strict control returned three solutions. The [original live runs](recheck-results/README.md) remain unchanged. The [frozen study plan](verdicts.md#step-2-matched-evaluation) describes the comparison.

The [recheck study](recheck-results/README.md) tests [giving the checker the earlier draft](rechecks.md). Both candidate rechecks saw the mistake and recognized the correction. Both failed on blank lines. Compare the [same purchase on two builds](recheck-results/clock02.html).

The [independent checker study](independent-results/README.md) tested [withholding optional planner suggestions](independent-review.md) from scoped final reviews. The candidate lost two correct drafts to malformed approvals. See the [full repair sequence](independent-results/clock03.html).

The [whole-answer study](answer-results/README.md) compares two builds on four matched requests under the [reviewed plan](answer-checks.md). Each delivered one fully supported answer. Follow the [file example](answer-results/clock04.html) from user prompt to correct draft and failed verification.

The [first-pass study](first-results/README.md) covers ten original requests and long-reply warnings. A [separate follow-up](literal-results/README.md) checks the revised verdict instructions on three new requests.

The [call timing and repair study](phase-results/README.md) tests separate forecasts and checks how earlier objections reach the next reviewer.

The [time and verification diagnostics](time-check/README.md) trace three fresh attempts and one separate follow-up through individual sends and checks.

The [earlier comparison](worker-fit/README.md) examines reasoning budgets, source access and the time spent processing each prompt.

**First comparison.** See the [matched repeat on the corrected build](repeat/README.md) for the later results. The observations below retain their original build IDs and outcomes.

**No usable Client delivery in either group of eight.** The board returned one draft in four attempts on the candidate and none on the reference. That draft corrupted a source fact. The [Stage 1 gate](../planning-and-resources.md#4-implementation-order-and-acceptance-tests) stays open. Both builds preserved all submitted files. A shorter wait on failed attempts tells us little about how well the harness solves problems.

**Start with the [strict tram walkthrough](tram.html#candidate-strict-10).** The writer had the two complete files. It gave a plausible answer under an assumption, then the checker started to say PASS and ran out of output. Myrmia kept the text as a candidate and reported failure. Compare the [strict figure walkthrough](figure.html#candidate-strict-02), which stopped before a run existed. Each page starts with the original request. Use the attempt links, expand the events in time order, and unfold commentary separately. The task and call index links each assignment to its recorded messages, relationships, file ranges and available versions. An empty send list means the record has no model request for that task. The numbered messages and replies are what the application recorded. No observer wrote a child prompt, supplied an interpretation, approved a draft or repaired an answer.

[All attempts and counts](observations.json) · [Original materials](../stage-0/README.md#what-the-evaluator-supplied) · [Historical intake results](../stage-1/README.md) · [Agreed plan](../planning-and-resources.md)

## First outcomes

Reference `403151b` and candidate `ede94ec` used separate installed snapshots. Each cell links to the observed sequence and gives elapsed observer seconds, including setup inside the observer. “Start” means the discovered Gemma model failed to start on the local service, with an HTTP 500 and Metal error. “Draft limit” means generation ended at 1,800 tokens with incomplete JSON. “Review limit” means the checker stopped at 1,024 tokens. These are distinct from running out of the ten-minute submission window.

| Cell | Job | Interface | Selection | Reference | Candidate |
| --- | --- | --- | --- | --- | --- |
| 01 | Figure | Client | Default | [Start · 28.86](figure.html#reference-main-01) | [Start · 25.84](figure.html#candidate-main-01) |
| 02 | Figure | Client | Fixed | [Draft limit · 123.47](figure.html#reference-main-02) | [Draft limit · 176.04](figure.html#candidate-main-02) |
| 03 | Figure | Board | Default | [Start · 26.34](figure.html#reference-main-03) | [Start · 28.90](figure.html#candidate-main-03) |
| 04 | Figure | Board | Fixed | [Draft limit · 158.73](figure.html#reference-main-04) | [Draft limit · 136.70](figure.html#candidate-main-04) |
| 05 | Application | Client | Default | [Start · 22.49](app.html#reference-main-05) | [No change producer · 0.63](app.html#candidate-main-05) |
| 06 | Application | Client | Fixed | [Deadline · 600.29](app.html#reference-main-06) | [No change producer · 0.20](app.html#candidate-main-06) |
| 07 | Claim | Client | Default | [Section too small · 0.29](claim.html#reference-main-07) | [Section too small · 0.24](claim.html#candidate-main-07) |
| 08 | Claim | Client | Fixed | [Draft limit · 168.93](claim.html#reference-main-08) | [Planner timeout · 37.66](claim.html#candidate-main-08) |
| 09 | Tram | Client | Default | [Start · 25.60](tram.html#reference-main-09) | [Three failed starts · 64.25](tram.html#candidate-main-09) |
| 10 | Tram | Client | Fixed | [Draft limit · 127.01](tram.html#reference-main-10) | [Review limit · 137.53](tram.html#candidate-main-10) |
| 11 | Tram | Board | Default | [Start · 29.83](tram.html#reference-main-11) | [Start · 25.17](tram.html#candidate-main-11) |
| 12 | Tram | Board | Fixed | [Draft limit · 107.62](tram.html#reference-main-12) | [Incorrect draft · 72.19](tram.html#candidate-main-12) |

Both default and fixed Client conditions delivered 0/4 per build. Each default board group returned 0/2 drafts. Fixed board went from 0/2 to 1/2 drafts and remained at zero usable drafts. The board observer stopped at the first response. These four cells test drafting only. Every stopped Client attempt stays in its original group. No demonstrated avoidable refusal in these cells. An unused balance alone cannot show a successful route existed.

* **Figure.** The fixed candidate planners received the index and 20 short samples. Both proposed inspecting the notebook. Neither issued a tool call, received notebook contents or obtained a readable plot from the binary PDF. One fragment speculated about what the figure showed. No code, recreated curves or uncertainty bands could be checked. Board text areas changed CRLF to LF in 03 and 04, including diagnostic 04. Client requests matched the original bytes. The HTML preserves the original and the submitted goal separately.
* **Application.** On reference 06 a proposed change plan replaced implementation. Three analysis children were assigned. A worker invented rendering tests after seeing a file listing. The actual test checked duplicate options. A verifier could not read the requested dependency file despite about 232 seconds remaining. Two other requests timed out. The root never ran. Thirteen of sixteen sends, including planning, yielded two intermediate text versions and no patch. The candidate recognized the requested change before spending a call. Its ordinary text route still cannot produce and test that repository change.
* **Claim.** The two copies of the brief left 820 bytes for a section against a minimum of 1,100 in 07. In 08 the candidate estimated nine sections, four merges, writing and review. The draft saw XML metadata without article bodies. Its 37.44-second share expired with fifteen calls and about 563 seconds left. No reader started. The article pair was supplied by the evaluator. Independent search and a claim-by-claim review were never tested here.
* **Tram.** The files do not label the first column. The rubric checks separate editions. On that reading, edition 7 reaches Museum, Park and Abbey. Edition 6 has no departure from Quay. Treating the labels as lines and allowing transfers adds Canal. The candidate writer gave the line-7 alternative but missed the edition-6 case and denied an explicit Theatre → Quay edge. The reviewer returned no visible verdict. Fourteen calls and about 463 seconds remained. The board draft rewrote Hill → Abbey as Hill → Canal for 7. The model supplied no call limit. The parser's default of six never replaced the form's eight. One call was used.

## Separate diagnostics and sole-model runs

| Attempt | Reference | Candidate |
| --- | --- | --- |
| Board 04 | [Draft limit · 108.54](figure.html#reference-more-04) | [Draft limit · 92.91](figure.html#candidate-more-04) |
| Client 10 | [Wrong answer accepted · 202.04](tram.html#reference-more-10) | [Review limit · 109.45](tram.html#candidate-more-10) |
| Board 12 | [Draft limit · 88.15](tram.html#reference-more-12) | [Draft awaiting review · 63.79](tram.html#candidate-more-12) |
| Sole-model Client 02 | Outside reference | [Draft limit · 116.16](figure.html#candidate-strict-02) |
| Sole-model Client 10 | Outside reference | [Review limit · 130.49](tram.html#candidate-strict-10) |

The reference tram planner flagged an ambiguity. The assignment dropped its caution and substituted the original request for its check. Despite seeing both files, writer and checker pooled the editions without stating the assumption. The published bytes reopened identically and failed independent grading. The candidate diagnostic writer contradicted its own table about returning to Quay in two and four rides. Its checker returned empty text. The later board draft copied the edges correctly and called out undefined labels. It still favored unrestricted traversal. No one submitted it.

Neither strict attempt split. In 02 the planner sampled 865 bytes from 20 files and reached the limit with fifteen calls unused. In 10 the direct writer correctly excluded Quay and acknowledged the transfer assumption. It missed the edition-6 reading. Both the answer and supporting files reached the checker. Its partial PASS had a length stop. Fourteen calls and about 470 seconds remained. No published file appeared. Counting that verdict as success would hide a failure.

## Six later observations outside the comparison

**One small delivery reopened successfully.** These separate development questions do not change the twelve primary outcomes per build. They exercise the ordinary interface after fixes and preserve the first stop in every case. The examples are already public in the repository or drawn from an exposed question. They give no estimate of performance on held-out work.

### Where the models differed

On `9571034` the [two-site example](sites.html#extra-35b-ask) used the question and both original texts from the [prompt guide](../../docs/prompt.md). We supplied them as a folder to both workflows, without a tutorial check. The first messages matched across model sizes within each workflow except for model selection. All returned model IDs matched. No tool operation ran.

| Workflow | Seconds | Sends | What the user got |
| --- | ---: | ---: | --- |
| [Qwen4-35B Client](sites.html#extra-35b-ask) | 33.14 | 2 | South by 550 ms, with the conversion. The published file reopened byte for byte. |
| [Qwen4-35B direct](sites.html#extra-35b-direct) | 29.05 | 1 | Same correct answer with units. |
| [Llama 3.2 3B Client](sites.html#extra-3b-ask) | 30.90 | 6 | Failure. All three candidates were saved. |
| [Llama 3.2 3B direct](sites.html#extra-3b-direct) | 360.19 | 1 | Repeated the example read syntax and instructions within one generation. The response hit the length limit. |

The smaller writer echoed the index. Its first repair named South with the right magnitude but wrote the subtraction backwards. Its checker missed the sign error and invented a number-only format. Myrmia passed that advice along. The next answer was just “950 ms”. The wrong advice and lost goal matter independently of the writer’s ability. The two families differ in training and tokenization. This example cannot isolate model size, establish general superiority or show a gain over direct answering. The [direct adapter](../../benchmarks/project_comparison.py) has no Run or published file. Before scoring future paired folder runs, call `compare_initial_view(ordinary_trace, direct_trace)`. Keep missing or different initial views unpaired. A small-window regression test shows how differing prompt lengths can leave one arm without the end of a file. Matching views alone cannot establish full tool and budget parity. We reopened submissions in a new Client using the same state directory.

### What actually split

* [Three Oz passages](oz.html#extra-35b-oz) on `9571034` used the [reading example’s goal and texts](../../myrmia/reading.py) through ordinary Client intake. The forecast included three readers, a merge, writing and review. The draft received 3,147 of 13,267 source bytes and timed out. No tree or answer followed. The independent counts of Dorothy were 13, 0 and 5.
* [Question about published research](claim.html#extra-35b-claim) on `888c234` repeated 08 separately. The only send included the full 872-byte prompt, both filenames and 1,626 of 90,559 XML bytes. The draft timed out after 37.44 seconds. Myrmia kept fifteen calls for nine readers, four merges, writing and review. It created fourteen tasks covering both files. Each reader reservation was released before dispatch because server occupancy was unresolved. All tasks stopped, leaving about 562 seconds. **No reader saw a prompt.** The trace shows document splitting only. The final error left out the earlier timeout. No reply confirmed the served model on either document attempt.

Both used `Client.ask` with `files` and `sole_model=True` targeting Qwen4-35B. No observer imposed a split. Before launch we allowed five ten-minute starts plus fifteen minutes of setup, 2 GB and two readers for up to 25 minutes each. The later claim case had one ten-minute start, five minutes of setup, 1 GB and two readers for up to 20 minutes each. Both batches used a local CPU service, one slot and four threads. The extra timings measure the public call including its wait. They exclude setup and subsequent inspection.

## What changed after observation

Later changes protect checks and source reads, retain prior evidence during repairs, keep qualifying questions in document assignments and warn the planner when it cannot take another turn. The checker now has explicit instructions to preserve requested details and avoid invented constraints. After an interrupted send, confirmed busy service can wait within the budget. Unknown occupancy still blocks dispatch. The walkthroughs include task claims stored against task IDs which the original Run view skipped. No stored outcome was changed. Additional regressions cover edited patch requirements, long child results, deadline changes during logging and two parallel file reads under an eight-call limit.

The [repeat](repeat/README.md) measured the corrected build separately. Primary Client deliveries remained at zero. No observed stop proves that an alternative schedule could have succeeded. The parallel evaluation work in [5A](../practical-implementation.md) still needs disjoint calibration and held-out runs, matched controls, and independent fresh-user testing. No published benchmark score or general small-model capability follows from these records.

## Cost and observation limits

| Group | Observer seconds | Sends / replies | Known input / output tokens | Reported cached input | Recorded queue / service seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference primary | 1,419.46 | 23 / 16 | 23,378 / 16,062 | 9,191 | Unavailable |
| Candidate primary | 705.34 | 12 / 5 | 6,331 / 6,754 | 227 | 0.02 / 695.28 |
| Reference diagnostics | 398.73 | 5 / 5 | 4,474 / 6,423 | 2,555 | Unavailable |
| Candidate diagnostics | 266.16 | 4 / 4 | 4,345 / 4,743 | 3,282 | <0.01 / 262.97 |
| Candidate strict | 246.65 | 3 / 3 | 3,714 / 3,647 | 2,624 | <0.01 / 246.09 |
| Extra controls and Oz | 538.87 | 11 / 10 | 4,429 / 5,265 | 201 | 0.02 / 538.59 |
| Extra claim | 37.92 | 1 / 0 | Unknown | Unknown | <0.01 / 37.44 |

Service is application transport time, including failed waits. Usage on failed transports is unknown. The reference primary exercised 11 draft, 10 solve and 2 review sends. Candidate primary exercised 7 drafts, 4 solves and 1 review. These counts include repeated startup errors. They do not imply reduced compute. Loading, prefill, generation, tool and storage costs were not reliably separated. Peak memory, energy, other service work and real project owners' effort were unmeasured. External inference charges were $0.

### Reproducing the comparison

1. Use the source revisions above with Python 3.12 in fresh environments. Reconstruct the [frozen public cases](../stage-0/README.md#what-the-evaluator-supplied) with the named revisions, separators and original bytes. Check the input manifests, request digests, settings, call payloads and captured first outcomes. Keep checks and expected answers outside the job. Use fresh application state per cell. Preserve failed starts. Run 01–12 in order, then 04, 10 and 12 separately. On the candidate also run 02 and 10 with `sole_model=True`.
2. The observed host was an Apple M2 Max with 96 GiB unified memory. Default Client used local discovery. The board registered the first eligible Ollama model, with LM Studio offline. For fixed calls register the only worker on `http://127.0.0.1:18543/v1` and disable OpenJev. The dedicated Ollama-bundled llama-server used CPU, four threads, 32,768 context, one slot, no warm-up and a fresh process per build. The default service was left as found. Cache could carry between cases. The file and GGUF metadata identify `Qwen4-35B-A3B-Q4_K_M.gguf` and Qwen4-35B-A3B. The server lists 56,376,690,560 parameters. The model labels and response IDs agree. The parameter count and exact weight provenance remain unverified. Only the strict trials required single-model enforcement on the matched builds.
3. Call `Client.ask` with the exact request, using `project` for nested directories and `files` for the flat UTF-8 cases. Keep the default 16 calls and ten minutes. In Chromium, add the materials before requesting a draft, with eight calls and ten minutes. Never approve on the user's behalf. Reopen any returned publication, compare bytes and grade against the original rubric. An explicit failure, an unverified version, a draft and a verified publication are distinct outcomes.
4. The predeclared 32 starts allowed 320 minutes of submission windows, 60 minutes of overhead, 15 GB local storage and two independent readers per record. Both arms ran sequentially with separate model service from other trials. Engineering and low-priority offline tests overlapped both arms. A development test could also reach reference tokenizer metadata. Treat differences as whole-build observations only. No causal scheduling, accuracy or speed claim follows. Observer hashes include extra unused helper files in one reference diagnostic directory. The active scripts were unchanged apart from the strict switch. Reproduction can yield different model outputs.
5. Two independent readers examined each record, including the individual requests, responses, tools, intermediate versions and first stops. The walkthroughs render application events and public replies. They omit private provider internals and strip the model's local directory. Recorded payload digests cover the displayed rendering. Raw states, screenshots, source bundles and service logs remain local. The [data file](observations.json) records the build per observation. Later fixes are outside these original results.
