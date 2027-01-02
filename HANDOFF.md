# Myrmia research handoff

## Resumed on 30 December 2026 · updated 2 January 2027 UTC

Work on `dev/content-hierarchy`. The opt-in tree, exact reads, recordings and viewers are usable. Matching the same model with the whole input remains open. No experimental writing or search method has been promoted. Keep working on free responses, oversized prompts, files and corrected history. Earlier test questions are development examples now.

**The 52-question study has ended.** Do not restart the December launchers. [Read the results](plans/content-evaluation/README.md#searching-the-choices) or [step through the actual calls](http://127.0.0.1:47874/#summary). Searching each alternative got 19 right against 25 for searching the question and 28 with all the text. No new gain over both the first search and no source met the independent evidence test. Rejected. All 204 calls, 208 grades and 106 reported new quotations checked out. We kept all published grades. Both readers chose another letter on questions 14 and 24, and both abstained on 18 and 34.

The local study root on this Mac is `.benchmarks/content-lab/relationships`. The first attempt in `continuations` hit MLX errors. The interrupted `quiet` launcher never dispatched. After the Ollama update the separate `quiet26` attempt reached the six-hour capacity wait limit. Keep all excluded. The completed `longwait` run used the same 204 frozen requests, allowed up to 24 hours of total capacity waiting and passed offline replay. See its `after` directory for comparisons and `review` for the sealed reader work. Reopen using `Open Decisions.command` in the local study root. [Earlier writer comparison](http://127.0.0.1:47873/#relate-b6/1/oz/answers) uses `Open Writer Tests.command`. Large datasets, launch assets, private feedback and recordings remain local. A fresh clone includes the [public examples](docs/content.md) and the case results.

**Before any new model study** freeze the user inputs, conditions and evaluation independently. While running, wait only for the supervisor to exit. Never inspect progress, logs, outputs or system load during operation. Never guide the writers, change inputs, or retry individual answers. Only after closure check replay, scoring and independent reviews. Jeremy permits Claude Opus 5.6 for brainstorming, implementation or review as needed. Keep it outside model trials. Qwen alone performs these experiments.

## Reading one source at a time

The [next comparison](plans/content-evaluation/separate-sources.md) reuses the same 12 requests, initial reading and 244 selected excerpts. S separates sources. M interleaves them. The [optional reader](docs/content-claims.md#read-each-source-separately) leaves the default unchanged. The local study folder is `isolation`. Both schedules fit in 50 calls each before retries, with 16 identical reader requests. Keep all old answers and grades outside the new model prompts. Compare with fresh anonymous grades and independent process reviews after closure. A pass means test on unseen material.

## Keeping the first reader’s clues

The [development comparison](plans/content-evaluation/source-decisions.md) reuses twelve closed readings. The [new readers](docs/content-claims.md#two-ways-to-use-the-first-reading) leave the default untouched. D keeps stored direct matches. T uses the same layout with the ordinary excerpts. C asks for explicit questions and locates quotations without model-supplied source numbers. R limits that process to text the writer already saw. The B and A drafts and both whole replies U and V stay unchanged. A positive result here would only justify a new test with unseen material.

The [results](plans/content-evaluation/source-decisions-results.md) are final. **Do not relaunch `decisions`.** The 199 new Qwen calls and 48 conversations passed verification. Twenty-four blind graders and twelve further process reviewers completed two reviews per request at each stage. Use `Open First Readings.command` in the local study root. Browser checks covered all 1,814 steps, including replays, 3,413 ranges, 96 answers, notes and questions. Inspect [the route correction](http://127.0.0.1:47885/#call/1770) and [both restored clues](http://127.0.0.1:47885/#call/1692).

C reached 71.53% against whole input 70.14%, R 70.83% and B 65.97%. This does not establish parity. The two gains over B both come from H3, the same order correction R made. On books C still gets 38.89% versus whole 88.89%. D at 58.33% gets two key passages to the writer but confuses the actors and books. One D gain in B2 traced to new text. Neither advances. Investigate how Myrmia preserves the source and meaning of a statement during synthesis, with no model-specific or question-specific hints.

## Checking the sources

The [source check](plans/content-evaluation/checking-claims-results.md) finished on 2 January UTC. **Never relaunch `claims`.** Offline verification and replay passed. All twelve requests, 481 calls, 779 source ranges and 72 answer slots passed the browser checks. Twenty-four independent anonymous graders scored the answers. Twelve further reviewers inspected the process in pairs after grading. Use `Open Source Checks.command` under the local study root or [follow the Oz clues](http://127.0.0.1:47884/#call/394). The exact calls, questions and feedback live only on this Mac.

Keep the [reader](docs/content-claims.md) opt-in. Reopening the originals and restricting checks to the writer’s excerpts each earned 65.28% of required parts. Qwen given the whole input averaged 69.79%. Ten empty plans, 23 incorrect entry numbers among 47 exact quotes, and an earlier selection that dropped two direct clues all merit attention. No improvement was independently traced to newly available sources. B and G both missed four parts both whole attempts passed. See the [votes](plans/content-evaluation/claim-votes.csv) and [quote locations](plans/content-evaluation/claim-locations.csv). Any comparison reusing these requests is development work.

## Comparing finished answers

**Closed and replayed. Never restart answerchoice.** [Results](plans/content-evaluation/choice-results.md) · [All 82 votes](http://127.0.0.1:47883/#summary) · [Plan](plans/content-evaluation/choose-answer.md). The chooser earned 62.5% on required parts against 63.75% keeping the first answer. Of 15 opportunities it chose a top reply seven times against 7.33 expected by chance. Two fresh independent reviewers for each of nine changed cases traced two supported improvements. The method still fails. Use `Open Answer Decisions.command` on the recording Mac. All 322 candidates, votes, links, original requests, mobile layout and feedback passed a browser check. A simulated model answered the test question. Preserve local feedback separately.

## Writing with the restored excerpts

**Closed and replayed. Never restart keepwrite.** [Results](plans/content-evaluation/keep-writing-results.md) · [Actual calls](http://127.0.0.1:47882/#summary) · [Plan](plans/content-evaluation/keep-writing.md). The recording Mac also has `Open Writing Pairs.command`. All 100 calls, 1,018 ranges, 101 added passages and both blind votes on each answer were browser checked. The test used temporary feedback and a simulated question response. Private notes remain separate. Six fresh reviewers checked the 23 changed pairs with gains or losses. Only three gains used essential new evidence, none repeated. The 30 changed pairs tied at 60% and lost one complete answer. C5-C did not finish and P5 lost twice. Do not promote this method.

[Choosing among replies](plans/content-evaluation/complement-results.md). A perfect choice among B O A C would reach 84.58% of required parts. This uses the key after closure. A real choice must work without grades. The missed oil and Blue Pearl distinction, the line terminator and the seating order need work even with a perfect choice. No proof of full-context quality.

## Keep the writer's evidence

[Offline checks](plans/content-evaluation/keep-clues-results.md). Both replays in `keepclues` were identical. The normal 2,816-token message permitted restoring 15 of 31 missing selected clues. A 3,008-token ceiling on just the writer's message allowed all 31 while leaving 1,024 output and 64 framing tokens. Every old byte survived. This improved intact coverage by nine marks and the Blue Pearl reached both alternative messages. It met the criterion to test fresh replies. The offline replays created no new answers.

## Draft checking

**Closed, independently checked and replayed.** Do not restart `recheck`, `nomination` or `draftcheck`. The latter two were rehearsals only. [Results and reproduction](plans/content-evaluation/draft-check-results.md) · [499 calls](http://127.0.0.1:47881/#summary) · [Plan](plans/content-evaluation/draft-check.md). The recording Mac also has `Open Draft Checks.command`. Notes and later questions stay separate. All 499 calls, 685 displayed ranges and originals in the selected conversation were browser checked. The test used a throwaway feedback store and a simulated reply for visitor questions.

Qwen suggested nothing in 440 calls. Of 108 proposals, 62 had verifiable locations. Two proposals hit three of 58 deficient passage marks. Neither repeated loss qualified. All 73 calls on those two requests returned an empty array. The run took 18 h 58 min, including 17 h 55 min of capacity waits. No edits, no new answer quality claim. After closure, one reviewer independently inspected all 38 proposals on 12 previously complete drafts. Of the 17 with exact locations, 14 were false alarms. Preserve these draft-blind earlier readings for the next investigation. Compare what the readers found with what actually reached the writer. Never substitute anything from the review or the key into the model's work.

## Second reading

[Delivery check](plans/content-evaluation/second-reading-results.md) on the same 40 closed drafts. Even an ideal choice between the two saved short replies gives only nine complete answers in twenty and none on books. Keep all drafts as they are. Reopen the originals for another reader. Preparing messages for missing direct matches restored 26 of 58 marked passages, including weaker matches restored 39, and all text restored 58. Of 98 requirements, 22 still needed passages in different messages. These are offline measurements. No Qwen calls or answer changes in this step.

The repeated preparations in `reopen` have identical seals. Use `reopen/audited` as the fixed input for the next step. The [reproduction steps](plans/content-evaluation/second-reading-results.md#reproduce) include the recording and tokenizer checks. Future testing must separate whether the second reader identifies something useful, whether the writer receives the connected evidence and whether the answer improves.

## Longer input comparison

**Closed and graded.** Do not restart `fresh`. [Results and evidence](plans/content-evaluation/fresh-results.md) · [Step through 1,351 calls](http://127.0.0.1:47880/#summary) · [Reopen the viewer](plans/content-evaluation/fresh.md#reproduce-the-checks) or use `Open Longer Requests.command`. The 20 new requests include two complete books, standard library modules, pasted research papers and authored histories. Three whole attempts U V W and two ordinary B O per request. Supervisor closed at 00:10:25 UTC on 1 January. Forty shuffled reviews locked before 20 separate process inspections. Confirmed public scores, replay and browser checks including 5,132 byte ranges. One whole answer hit its final length limit.

Myrmia passed 12/40 complete and 66.25% of parts averaged by request. Whole input passed 14/60 and 69.44%. Intervals include losses. Neither solved any book question completely. Both short attempts missed four parts that two or more whole attempts passed. The full question reached all 40 short writers. In 26 of 100 cases with adequate support by independent inspection, the writer still missed the part. Trace [lost evidence](http://127.0.0.1:47880/#call/541) separately from [wrong use of available evidence](http://127.0.0.1:47880/#call/146). These are now development cases.

At 10:12 UTC on 31 December, all 254 checks still matched. The frozen rehearsal replayed 100 attempts with 1,935 simulated replies. This verifies record handling only. The fresh viewer passed a separate synthetic browser test with 220 calls, 870 byte ranges, 100 answers and feedback. The full suite in a temporary home ran 3,274 tests with 15 skips and no failures. A first run in the default home hit old mock service occupancy markers. After isolating the suite, three older assertions were stale. The corrected checks cover the reader's actual allowance, the first 3,321 bytes versus the later correction, and the final planning messages. The earlier writing viewer verified all 82 calls and 32 requests using the original archived program. Previous records and the active Myrmia implementation are unchanged.

Preserve the locked replies and judgments. Use new inputs for confirmation, including genuine shareable histories. No study so far establishes matching quality.

## Repeated words

[Offline comparison](plans/content-evaluation/recurrence-results.md) closed on 31 December. The 24 ordinary writer inputs and byte ranges matched their recordings. A search for words and phrases in distant places added six full references each time but displaced eight and eleven. It still missed the second Oz scene. No model generated an answer from the experimental selections. Keep ordinary selection and move to fresh requests. The private study and checksums are in `recurrence`. Preserve those files.

## Which parts survived?

The [comparison of 37 requirements](plans/content-evaluation/retention-results.md) is closed. [See the actual evidence for each part](http://127.0.0.1:47878/#parts/b3) on the recording Mac. Use `Open Smaller Pieces.command`. Earlier calls need the Reading in Pairs viewer too. Under `retention` in the study root, both sets of anonymous judgments are sealed. The two ordinary Myrmia runs retained 12 and 14 of the 14 parts two earlier whole-input runs got right. The third whole run retained 12. All three whole attempts shared 12 passes. There was no shared loss on these across both ordinary runs. In the long Oz paste, two of three whole attempts passed part three. Both short writers missed a needed scene that had reached both reading stages. Keep the original grades and ordinary navigator. Verify generalization with fresh materials.

## Testing one local correction

**Closed on 31 December 2026.** Keep `localedit` closed. [The recording](http://127.0.0.1:47879/#summary) contains 212 calls from 43 saved ordinary drafts and a missing answer. Use `Open Local Changes.command` on this Mac. [Results](plans/content-evaluation/local-edit-results.md) include two fresh blind grades for each of 44 requests and independent checks of 53 distinct changes. No shift in the passing cases on either attempt. Reviewers flagged five of eight accepted changes on the first pass and seven of eleven on the repeat. Do not promote this technique. Both short and whole reached 12 on substance with four differences. Look at the individual parts of the answers in the last twelve requests with three whole attempts and two ordinary attempts. Keep earlier grades unchanged.

## Rereading crowded passages

**Closed on 31 December 2026.** [Read the results](plans/content-evaluation/deeper-results.md) or [open 448 calls](http://127.0.0.1:47878/#summary). Use `Open Smaller Pieces.command` on the recording Mac. Do not restart `deeper`. The full rehearsal and replay, 24 blind grades and 12 independent inspections passed their checks. All three fresh methods got 3/12 on substance. ContentDeeper remains experimental. It missed C2 and gained P1 where no subdivision occurred. Keep the ordinary reader. All 42 opening reading requests were identical across both short methods. All 42 replies differed in text. In [call 275](http://127.0.0.1:47878/#call/275) the writer received both the page plan and the correction but got the pages wrong. [Call 240](http://127.0.0.1:47878/#call/240) offered a broken snippet after a good diagnosis. Distinguish mistakes already in a draft from those that a new check might introduce.

## Keeping observations separate

The [offline replay](plans/content-evaluation/findings.md) reopened every reader finding across 44 ordinary turns from both closed comparisons. Of 960 with a location, 679 had a whole match in the writer excerpts. The reader called 655 located findings direct. Of those, 95 were absent. The opt-in observer records each separately and checks the original bytes without changing the writer.

**The [writer comparison](plans/content-evaluation/handoff-results.md) is closed.** Do not restart `findings` in the local study root. Use `Open Reader to Writer.command` on this Mac or [see all 69 calls](http://127.0.0.1:47877/#summary). All matches and wider excerpts each passed 3/12 on substance. Notes and the repeated ordinary writer each passed 2/12. Earlier ordinary passed 4/12 and both earlier whole answers passed 3/12 each with fresh reviewers. A split on P1 lowered both whole scores from four. All 24 judgments and separate process inspections are locked. Reject the three changes. The ordinary reader remains the default of this comparison.

In 11 closed histories, 30 of 32 reading groups produced the maximum six observations. Of 104 earlier user messages, 54 had no located observation. On H2 the reader identified the correct file, but its quote pointed to another message. [Call 46](http://127.0.0.1:47877/#call/46) missed the page numbers. Look beyond quoting a single passage per finding. Do not treat any reader statement as established without checking its sources. Preserve the whole-input goal and independent fresh evaluation.

**Following notes back to originals** now works separately from the writer. [See the test](plans/content-evaluation/connections.md) or open the post-run lookup on [call 46](http://127.0.0.1:47877/#call/46). At the original X ceiling the new links brought back the filename in H2. Forcing all links into one message reduced complete author quotations from 80 to 63 of 112. The comparison used no model calls. Keep the lookup available and leave the writer unchanged. The closed archives are under `connections` in the local study root.

## Revising during reading

**The [12-request pilot](plans/content-evaluation/revision-results.md) closed and replayed.** All 666 calls and the original requests are available in [Reading in Pairs](http://127.0.0.1:47876/#summary). Use `Open Reading in Pairs.command` on this Mac. See `revision` in the local study root. Do not restart. The 24 blind assessments are locked, with a separate review of each case’s edits. Qwen got 4/12 right on substance using the ordinary reader and 4 each time with whole input. The primary whole call passed C1 and missed C2. Both ordinary and repeated whole reversed those outcomes. Rewriting a draft achieved 1/12 after adjacent pairs and 0/12 after all attempted pairs. Five revision runs never finished. Reject both variants. Keep the opt-in reader available to reproduce the failure, without changing defaults. Investigate how to preserve new findings without replacing an entire answer every step.

## Focused readings on 30 December

**The [writing comparison](plans/content-evaluation/focus.md#what-happened) has ended.** Do not restart it. [Step through all 82 calls](http://127.0.0.1:47875/#summary) or use `Open Focused Readings.command` in the local study root. The planner divided only three of 32 requests. Five of 12 reports hit the limit. The three new methods each passed 0 in full and 6 on substance against 9 for earlier Myrmia and 11 for whole input on substance under the same new judges. No supported gain. No default changed.

The initial `focus` study stopped during disk exhaustion on December 30. It is excluded. The watcher could not save the exit code. We preserved the original files and independently replayed all 56 received replies, reproducing the 55 saved logical entries and the interruption by simulating a failed write. No grades or quality analysis. See `focus/after/outcome.md`.

The second attempt in `focusspace` ended with a refused connection on request 19 around the time the Mac restarted. Its 18 replies also stay excluded. Offline replay verified the interruption.

The separate `focusboot` run completed with no carried-over replies. Its plan, launchers, preflight, physical replay, blind assessments and sealed results live in that folder. Offline checks cover the provider messages, questions, report handoffs and both grading packets. See [running the reports](plans/content-evaluation/README.md#local-recordings). Keep the disk-space and capacity checks on future studies. The planner received only a recovered goal and the writer sometimes lacked evidence. The [earlier evidence review](plans/content-evaluation/sufficiency.csv) found enough on 21 requests including 14 earlier misses. Preserve exact access and investigate how to connect distant passages. Use new examples and whole-input comparisons on the same runtime before any quality claim.

## Quality target and earlier evidence

The active question is whether [Myrmia can match Qwen with the whole input](docs/content-stream.md#can-myrmia-match-the-same-model-given-everything). Keep the [originals accessible](docs/content.md) and test quality separately. The ordinary reader passed 8 of 32 on substance against 10 for whole input. It lost the spell and museum questions. The experimental two readings with a working note did worse and remain outside the main implementation.

[Different short views](docs/content-stream.md#can-different-excerpts-or-instructions-fix-the-answer) sometimes helped. Two versions earned 11 of 32 on substance against 10 for the whole input. Both still lost earlier successes. Even choosing retrospectively among four replies missed the spell. We ruled out choosing among this set. Keep the ordinary method. Next investigate reopening the original text when a particular part of the answer needs checking. Preserve the actual user experience. Freeze inputs first and leave all runs alone until the entire batch exits. Only then inspect calls and have fresh reviewers score anonymous answers.

[Family Photo Day](plans/allocation/photo-day/README.md) tested the [planner change](plans/allocation/planner-inputs/README.md) with local Qwen4 35B. Both planners saw the packet and handed off after one call. Ordinary Myrmia failed verification with two calls left. Pooled Myrmia failed its summary size check with nine left. Direct Qwen scored 9.5/13 twice. Open `.benchmarks/photo-day/walkthrough.html` for the 22 calls. Next study the repeated repair prompt and missing verifier verdict. Stage 1C and formal evaluation remain open.

[The festival planner](plans/allocation/festival/README.md) spent 11 calls reading the first 10,240 bytes and stopped with five calls left. A reporting error interrupted the comparison. Keep the attempt excluded and both later assignments unstarted. Open `.benchmarks/festival/diagnostic.html` for the verified planner sequence. The Photo Day study above follows up on the empty preview.

[Automatic splits now warn that child notes can share sources](plans/allocation/shared-evidence.md). Reader prompts and excerpt searches exclude the generated parent instruction. The paper replay retained 16 of 19 excerpts. Check whether repeated claims are actually verified in new work. Decision errors and end-to-end delivery remain open.

[The abbreviated command in the section reader](plans/allocation/summary-examples.md) now triggers one correction when the budget allows. In eight scripted runs, only corrected summaries reached the next task. The original recording still shows the failure. Copied evidence and malformed reviewer decisions remain open.

[The six-paper comparison stopped on its first question](plans/allocation/paper-series/README.md). No supported delivery in four closed runs. One incomplete service check ended the series. Preserve the interrupted fifth run and all 25 unstarted assignments. Follow call 6 of 0-W in `.benchmarks/paper-series/review/0/walkthrough.html` for a child answer identical to the source summary. [Offline checks](plans/allocation/paper-series/observer.md) reproduced the incomplete observation. The benchmark now preserves the failure stage. Measure ownership latency before attempting more training questions. Stage 1C and formal evaluation remain open.

[Follow the theater run](docs/_static/walkthrough.html#theater/0/start). Calls now keep one number and role across Inputs, Response and Changes. Select **What happened next** after the [two writes](docs/_static/walkthrough.html#theater/2/changes) to inspect the four messages on the next call. [Checks and scope](plans/allocation/guided/call-navigation.md). The recordings are unchanged.

[Updated pooled call estimates](plans/allocation/pool-messages/README.md) matched the planner and reviewer balances in the seven-call offline comparison. A protected planner can see a lower number than the dispatch record. The original live recording remains unchanged. Test the reader deadline and updated messages on fresh papers before inferring live benefits. Stage 1C and formal benchmark evaluation remain open.

[The reader deadline change](plans/allocation/reader-deadlines/README.md) recovered a controlled 700 ms read through final review. The 1% borrowing cap still applies. Five readers using every available second could leave 34 fewer seconds for later work. No live recovery is established. Keep the interrupted assignment untouched. Next check fresh paper requests and the stale planner and reviewer balances separately. Stage 1C and formal benchmark evaluation remain open.

[Walk through seven live Qwen calls on a QASPER training paper](plans/allocation/reader-capacity/results.md). Open `.benchmarks/reader-capacity/walkthrough.html` and select **96 KB · shared pool · 0-W**. One of three closed Myrmia runs and direct Qwen delivered independently supported answers. Both had low F1. A fourth Myrmia attempt timed out on call 9 with over nine minutes left overall. Keep the partial records and unresolved private reservation intact. Next examine reader deadlines and stale optional-call counts, then test planning reserves separately. No defaults changed. Stage 1C and formal benchmark evaluation remain open.

[Step through one call at a time](docs/_static/walkthrough.html#theater/0/start) with separate screens for inputs, reply and changes. [The private board](plans/allocation/guided/board-focus.md) now provides the same sequence on your own submissions, including recorded assignment titles and note text.

[The private Qwen service completed its first live test](plans/allocation/isolated-worker/README.md#what-the-caller-got). All five calls matched the trace. **No answer reached the caller.** The third reader put the right answer in a note command after using its one follow-up. Eleven calls remained uncommitted at failure. Inspect calls 4 and 5 in `.benchmarks/isolated-worker/attempt/walkthrough.html`. Preserve that attempt. Investigate communication and local versus shared allowances before interpreting another live comparison. No defaults changed.

[The live paragraph-label comparison stopped on its first direct call](plans/allocation/passage-trial/README.md). Only Qwen was loaded before the request. The service also had Llama loaded afterwards. One excluded receipt, 17 unstarted assignments and no Myrmia calls. Keep the series closed. Verify a dedicated local worker before more live trials. The opt-in setting has offline delivery evidence only.

[Paragraph IDs now reach a simulated service through Client.ask](plans/allocation/passage-labels/README.md#delivery-through-the-client). With fixed replies, the opt-in list appeared on all 24 root sends across 12 earlier paper runs. The other 119 sends matched the originals after accounting for run IDs. All 12 caller errors persisted. Inspect the separate comparison under each affected call. No defaults changed. Stage 1C and published benchmark work remain open.

[The reviewer experiment stopped after 15 verified replies](plans/allocation/review-inputs/README.md). The connection check failed after call 16. Preserve the excluded receipt and 35 unstarted calls. Five verdicts parsed, none justified. A single supported draft was visible to independent full-paper readers among nine saved candidates. No comparative conclusion. [A separate offline test](plans/allocation/passage-labels/README.md) preserved all passages while restoring 184 of 186 missing label associations across 45 writer and reviewer sends. Next test actual citation quality and delivery with source IDs available, using an isolated worker. No defaults changed.

[All 18 new QASPER training assignments closed](plans/allocation/format-trial/README.md). One writer corrected its JSON. Neither Myrmia route delivered an answer. Nine requests reached review without a verdict. Direct Qwen returned four gradeable answers and two malformed ones. None had full independent support. No planner hit its limit. Keep protection opt-in. Next test whether reviewers can distinguish checking a draft from answering the original question, and track the evidence IDs lost during merges.

[Checking JSON before review](plans/allocation/document-format/README.md) would reject 10 of 16 saved paper drafts. Only five had the extra call needed to attempt a correction and review. All six conforming drafts got no verdict. Scripted checks confirm the repair path and the board shows the local rejection on the writer call. No new live score. Next, measure actual correction and reviewer evidence on fresh requests. Keep planning protection opt-in. Stage 1C and published benchmarks remain open.

[Six of eighteen live allocation assignments closed](plans/allocation/live-planning/README.md). The service lost its loaded model during a metadata check. Neither protected planner reached its cap. All four closed Myrmia callers got errors after unusable reviews with calls left. Keep protection opt-in. Next, investigate why command-shaped drafts reach review and why reviewers fail to return decisions before spending more on a capacity comparison. Preserve the stopped series. Stage 1C and the formal benchmark program remain open.

[Replaying twelve paper plans](plans/allocation/paper-planning/README.md) freed two calls at handoff on four of five exhausted histories. One planner lost access to two relevant method names in its messages. The paper stayed attached. The word “nodes” excluded the fifth history. Keep the setting opt-in and test actual repairs on fresh requests.

[The document review reminder](plans/allocation/paper-review/README.md) raised parsed decisions from 5 to 11 on eleven existing drafts. Neither prompt earned a fully justified decision on those drafts. The reminder stays disabled. Test planning limits separately, with visible evidence loss and actual repair capacity measured.

[Six fresh QASPER training papers](plans/allocation/paper-followup/README.md) produced no delivered answers on either Myrmia route. Direct Qwen returned six, two supported. Eight of eleven reviewers gave no verdict. Five requests spent all 16 calls. Keep the default unchanged and test review instructions separately from reserving repair calls. The private walkthrough covers all 166 calls.

[The board now shows summary rejections](plans/allocation/summary-display.md) and identifies when the next recorded request includes that reply for the same node. Archived examples retain the decisions made at the time.

[The heading that hid a file-list command](plans/allocation/heading.md) now triggers summary correction when funded. Both modes preserved the replacement in scripted checks. The original paper run remains unchanged. No new live score.

[A measured section can use part of the spare time](plans/allocation/section-time.md). A controlled 560 ms response now finished with writing and review. A 750 ms response still timed out. The stress test also shows how a slower reader can leave less time for later work. No new live score.

[The long-paper study stopped on assignment two](plans/allocation/long-papers/README.md). The first merge saved a list command and its checker gave no verdict. The second request timed out on a reader with over nine minutes left. One closed assignment and no paired scores. The private replay includes all ten calls of the closed request.

[Walk through a pair of file writes](docs/_static/walkthrough.html#theater/0) or [follow a search](plans/allocation/operator-return/walkthrough.html#A5/0). Both readers now separate model inputs, replies and effects. The recorded outcomes are unchanged.

[Both operators reached Qwen on all four attachments](plans/allocation/attachment-delivery/README.md). Only one of four delivered. Five of ten files arrived overall and both deliberate errors survived restart. [Follow the missing correction](plans/allocation/attachment-delivery/walkthrough.html#B3/11) or [inspect the contradictory review](plans/allocation/attachment-delivery/walkthrough.html#B2/5). The ordinary reader now rejects command-shaped summaries and can use one existing offer to correct them. Scripted verification only. Stage 1C and published benchmarks remain open.

[The interpretation study stopped on call 32 of 52](plans/allocation/interpretation/README.md) after Qwen returned a reasoning marker in its answer. [Follow both calls on request 16](plans/allocation/interpretation/walkthrough.html#16/0). No scores. The public adapter now withholds marked Qwen replies on recognized local and SSH routes. This correction has scripted regression evidence. Stage 1C and the published benchmark work remain open.

[Attachment wording](plans/allocation/attachment-intent/README.md) improved assignment on seven development requests but missed all ten direct requests in each independent test. The expanded grammar also allowed extra copies. We withdrew it and retained stricter checks. [Interpretation design](plans/allocation/attachment-intent/next.md) separates language interpretation from permission and measures what fits within the ordinary call limit. Stage 1C remains open.

[Two operators received four of ten files](plans/allocation/operator-return/live.md). Both got the inline caption and the choir reminder from a directory. All four individual attachment requests stopped before inference. Both missing inputs gave durable errors. [Walk through the orchard lookup](plans/allocation/operator-return/walkthrough.html#A5/0). Neither orchard run exhausted its calls. Stage 1C and live hierarchical delivery remain open. The follow-up measured wording separately from worker performance.

[One reviewed file from attachments](plans/allocation/operator-return/results.md) now works in scripted queued CLI and Python runs, including a late correction across three merge levels. One of five independently phrased positive controls got its requested name.

[Separating commands from delivered text](plans/allocation/reply-boundary/results.md) stopped four scripted mixed replies before review. No affected drafts or downloads appeared in six prior Qwen studies. No live gain established. Next return to Stage 1C and resource allocation using the original practical requirements. Keep the experimental writer off.

[Follow the weaving revision](docs/_static/walkthrough.html#writer-r1A/0) in the guided reader. It now covers 45 submissions and 139 actual calls including all 40 writer study runs. [Reading guide](plans/allocation/guided/README.md). Presentation only. The original recordings, scores and runtime are unchanged.

[Writer instructions](plans/allocation/writer-handoff/results.md) delivered 3/16 correct files versus 7/16 for the original. Four earlier successes stopped before review. [Compare the baggage replies](plans/allocation/writer-handoff/walkthrough.html#r2B/2). Required pauses scored 3/4 versus 2/4, with the one difference arising during planning. Keep the experiment disabled. Stage 1C remains open.

[Follow a request](docs/_static/walkthrough.html) gives readers one starting point for five archived submissions and 24 Qwen calls. [Reproduction and scope](plans/allocation/guided/README.md). This changes presentation only.

[Quoting file lines](plans/allocation/line-review/results.md) yielded 3/12 correct files versus 6/12 with the original on reused development requests. Two losses occurred before any review. [Follow the baggage display](plans/allocation/line-review/walkthrough.html#r2B/0) to see the checker echo a file description instead of approving the right line. Neither gain involved identical reviewed bytes. Keep the experiment off. The next comparison tested the writer’s handoff, including mixed commands and genuine questions. Stage 1C remains open.

[Ordinary file delivery](plans/allocation/reopened/results.md) succeeded on 4/12 requests with medium review and 3/12 with auto. [Follow the stripe correction](plans/allocation/reopened/walkthrough.html#r1B/0) from the original request through repair, review and download. All 24 submissions reopened. Nine good drafts stayed internal after unclear checks. One medium publication was disputed. Keep medium review opt-in. The next comparison tested a way to choose evidence from the file body. Stage 1C remains open.

In [12 paired cases](plans/allocation/body-review/results.md) at medium effort, Qwen approved 11 correct drafts with JSON and revised instructions versus nine with the original prompt. Both settings rejected all 12 faulty drafts, but useful corrections fell from ten to nine. [Inspect the disputed edit](plans/allocation/body-review/walkthrough.html#04-bad-D/walk/6) and both votes. Only the 96 isolated checks used live Qwen. Keep the current reviewer. The next comparison tested ordinary delivery after restart. Stage 1C remains open.

[Permission check](plans/allocation/permission/results.md) passed 4/12 fresh requests versus 3/12. It recovered the [inventory answer](plans/allocation/permission/walkthrough.html#p11B/0), missed a withdrawal and blocked two requested files. Neither setting fulfilled any of the six file requests. Original intake published intro.md after cancellation. Keep the permission check disabled. The [print shop](plans/allocation/permission/walkthrough.html#p6A/0) and roster drafts failed review when the checker quoted a filename heading Myrmia had added. Stage 1C remains open.

[Planner agreement](plans/allocation/route-agreement/results.md) passed 7/16 in each setting and changed no filenames. All 103 calls used local Qwen4 35B. The [pool notice](plans/allocation/route-agreement/walkthrough.html#w4A/0) exposed an earlier fault. Both settings staged closure.txt despite deferred approval. Neither published it. Keep the experiment disabled. The next comparison tested present permission.

[Read a model turn](plans/allocation/child-assignment/walkthrough.html#theater/0) from the original prompt through two tool requests, write receipts, review and download. **Garden** shows the same note command shared once and rejected on repetition. [Board instructions](docs/board.md#walk-through-a-submission) and [checks](plans/stage-1/board-walkthrough.md#reading-a-model-turn) cover the updated view. Both offline studies retain their earlier data.

[Seven unassisted requests](plans/allocation/child-assignment/results.md) passed 1/4 with natural wording and 3/3 with explicit first-sentence paths. All planners chose direct work. The experimental preflight was never exercised. [Inspect the two real writes](plans/allocation/child-assignment/walkthrough.html#theater/0) or [the missing garden files](plans/allocation/child-assignment/walkthrough.html#garden/0). Next, address intake before scheduling. Keep preflight disabled and Stage 1C open.

[Child handoff](plans/allocation/child-role/results.md) scored 5/12 with ordinary messages and 2/12 with an extra role instruction on controlled child calls. Keep it disabled. [Inspect the false approval](plans/allocation/child-role/walkthrough.html#briefs1bad/0). Check assignment compatibility before dispatch next. Actual parent delivery remains open.

[Single planner action](plans/allocation/planner-action/results.md) produced exact lists on 4/4 requests with a schema and 2/4 without one. After independent plan review the combined scores were 3/4 and 1/4. Both conditions passed six directed command probes. [Walk through the deadline question](plans/allocation/planner-action/walkthrough.html#c4/0) to see how a generated check changed what the user asked. No protocol qualified. Keep defaults unchanged.

[First planner comparison](plans/allocation/work-order/results.md) scored 15/24 at intake, 19/24 from ordinary plan text and 21/24 with an explicit filename field. Neither passed. [Step through 48 Qwen calls](plans/allocation/work-order/walkthrough.html#a03/0) with the user request, file contents, command access, exact replies and recorded effects. The study stopped at planning. Keep these cases closed and defaults unchanged.

[Filename transfer](plans/allocation/file-wording/results.md) failed. Both parsers got 12/26 on new wording and missed all 13 requested paths. The runtime remains unchanged. Keep the 26 cases closed for scoring. Separate which names are visible from which ones the user asks to create.

[First-use delivery](plans/allocation/single-return/results.md) finished with 0/4 requested files and 2/2 recovered missing-input stops per setting. No medium review started. [Step through the 25 real calls](plans/allocation/single-return/walkthrough.html) from request to effects, feedback, publication and grading. [Single-file integration](plans/allocation/single-integration.md) remains opt-in. Investigate missed filename recognition and the notice failures on fresh inputs. Keep the original attempts closed.

[Single-file reasoning](plans/allocation/single-effort/results.md) qualified the original prompt at medium for integration testing. It approved 10/12 correct drafts and rejected all 12 faulty drafts in a matched diagnostic. [Inspect 96 Qwen reviews](plans/allocation/single-effort/walkthrough.html). Only the review calls were live. Qualification depends on one ambiguous correction. Stage 1C delivery remains open.

[Why a review never started](plans/allocation/time-stop.md#observed-results) now appears in the board walkthrough when the controller refuses a turn on timing grounds. Four scripted refusals recorded the estimate. Two expired runs stayed distinct. The original parallel-test miss remains unexplained. Allocation rules are unchanged.

[Walk through a submission on the board](plans/stage-1/board-walkthrough.md). The private inspector now steps from the original request through individual sends to the saved outcome. Browser replay matched 47 calls from 24 snapshots. No change to model behavior or delivery policy. Stage 1C remains open.

[One spare review](plans/allocation/named-recheck/results.md) approved 10/12 correct drafts and 5/12 wrong ones. Leave this path off. [Step through 24 checks](plans/allocation/named-recheck/walkthrough.html) with the scripted stop and separate live Qwen call labeled.

[Six ordinary attempts](plans/allocation/ordinary-return/results.md) recovered both missing-input errors, but delivered 0/4 requested files. Both shopping drafts passed independent content grading. Both were withheld after invalid review evidence with 13 calls left. Stage 1C remains open.

[Two original Client calls](plans/stage-1/sole-results.md) verified 20 local Qwen receipts and recovered the same records on restart. Figure returned partial guidance after 16 calls. Tram stopped at review with 12 calls left. Neither solved the task. The private walkthrough and independent grading are documented with the results.

**Paired delivery** · Across [24 attempts](plans/allocation/paired-return/results.md), none of 12 requested file sets arrived. Four correct candidates reached the selected filenames after confirmation. Both pairs failed review. [Walk through 46 calls](plans/allocation/paired-return/walkthrough.html), including two natural splits. Keep [caller confirmation](plans/allocation/confirm-delivery.md) optional and Stage 1C open. Test time abbreviations and the review protocol on fresh inputs.

**Independent result** · [Qwen matched 31/40 new requests](plans/allocation/name-independent/README.md). Ten requested paths were unavailable and nine unrequested suffixes were selected. [Inspect all 40 calls](plans/allocation/name-independent/walkthrough.html). Keep the classifier disabled. The paired study above tested actual delivery and restart.

[Qwen file selection](plans/allocation/name-results/README.md) matched 92/94 public requests with a schema requested and 91/94 through instructions alone. The production reader matched 51/94. [All 188 calls](plans/allocation/name-results/walkthrough.html) are available offline. Only the schema condition advanced to the [independent check](plans/allocation/name-holdout.md). No filenames were assigned in production by this study. Delivery and restart remain open.

[Willow Street](plans/allocation/independent-access-results/README.md) is closed. Direct missed the correction. The live Myrmia path stopped before startup. [Eight observed steps](plans/allocation/independent-access-results/walkthrough.html) separate both previews from five live calls and the bind failure. A disposable socket verified the new handoff wait. Keep the guide disabled and the paper pilot closed. Continue Stage 1C with [missing and unrequested destinations](plans/allocation/reconciliation/README.md) and [independent delivery](plans/allocation/recovery.md).

[Controller cleanup](plans/allocation/drive-cleanup.md) fixes the immediate revision race on the lower-level local wait. The original reader regression failed twice in twelve repetitions before the change and passed 32 after it. A cleanup timeout leaves a completed publication intact.

[Starting fast calls](plans/allocation/dispatch-room.md) addresses a premature dispatch stop seen during the offline regression run. With an isolated slot, the revised allocator survived simulated 130 and 180 ms delays while preserving two calls. Both policies cancelled a send delayed 300 ms. This result concerns timing only.

[After approval](plans/allocation/choices/results/README.md) compares ten new requests on two builds. Repeated questions fell from four to one, but publications failing the frozen checklist rose from one to three. Neither build met an entire original request. Version 1 remains the default. [Inspect the 59 actual calls](plans/allocation/choices/results/walkthrough.html), including the natural split on the tile estimate. Keep these requests closed. Next, check independent first-user delivery and recovery with the public guides.

[Explicit user decisions](plans/allocation/decision-results/README.md) now distinguish clarification, consent and a changed brief. In the [live walkthrough](plans/allocation/decision-results/walkthrough.html) Qwen asked before combining two labels and then asked again after the one permitted simulated approval. No report was delivered. Thirteen calls remained. The paired test above followed this observation.

[QASPER on short training papers](plans/allocation/short-results/README.md) produced 7 returns from 12 Myrmia requests and 12 from Direct, including three malformed Direct replies. Neither method earned full answer and evidence credit on any question. All 51 calls contained their full requests. [Inspect the separate smoke example](plans/allocation/short-results/walkthrough.html). The original pilot and validation work remain open.

[Destination recognition](plans/allocation/directions-results/README.md) improved from 19 to 28 matches on 36 development requests. Both readers made identical predictions on all 24 independent requests and matched 14. Only 6 of 16 actual file requests had a complete list. The original reader remains in production. The fifth trial stays sealed.

Can a small model solve a problem whose reasoning or evidence exceeds one call?
Keep the original question, break reasoning and data down independently, exchange
checked intermediate results, and verify the combined answer against that question.
Report what the model contributed, what Python solved, and what remains unknown.
A proof for a precise specification is conditional on that specification matching
the user's intent. An empirical accuracy estimate needs separate evidence.

## Current scope

[Project command failures](plans/allocation/role-errors.md) now trigger one correction and a stop on the second consecutive error. The offline apron replay used 3 calls instead of 15 and still delivered neither file. Identifying the requested outputs remains a separate problem.

[File recognition](plans/allocation/intent/README.md) failed the predeclared diagnostic on call eight. No new classifier is enabled. The reserved requests stayed sealed.

[Apron lists](plans/allocation/fourth-queued-results/README.md) also failed. Correct contents appeared in 14 writer replies. The text route gave the writer no file tools. [Inspect all 15 calls](plans/allocation/fourth-queued-results/walkthrough.html).

[Print shop delivery](plans/allocation/third-queued-results/README.md) failed before grouped verification. Intake missed a named note. The single-file checker spent 13 calls repeating invalid commands. [Inspect all 16 calls](plans/allocation/third-queued-results/walkthrough.html).

[Continuation limits](plans/allocation/continuation.md) can now be previewed from Python, the CLI and the board. A renewal replaces unused calls. See the [example](docs/python.md#preview-a-continuation). The [opt-in local verification plan](plans/allocation/ollama-file-review.md) follows the two controlled comparisons below.

[Volunteer delivery](plans/allocation/second-queued-results/README.md) also failed with two correct candidates. See [all six calls](plans/allocation/second-queued-results/walkthrough.html). The checker overlooked an existing row. The writer also encountered a failed read and an empty directory listing despite full inline data.

[Two prompts](plans/allocation/group-review-results/README.md) each scored 0/4. New grouped checks accept line breaks after a verdict and bind the grammar at dispatch. Earlier charged reviews keep their old rules. The [reasoning comparison](plans/allocation/effort-review-results/README.md) scored 4/4 at medium and 0/4 at none on one bakery case. The [volunteer comparison](plans/allocation/volunteer-review-results/README.md) scored 4/4 at medium and 1/4 at none. This qualifies medium for allocation planning. Both comparisons bypassed the product adapter.

The [bakery trial](plans/allocation/queued-trial-results/README.md) delivered neither CSV. Both saved candidates were correct. The reviewer counted superseded orders and the parser misread its rejection. The [walkthrough](plans/allocation/queued-trial-results/walkthrough.html) preserves all four calls. Stage 1 remains open.

[Queued delivery](plans/queued-delivery.md) now accepts explicit lists of new text files with a native chat worker. Offline controls cover grouped writes, checks, interruption and reopening. The [live trial](plans/allocation/queued-trial.md) measures one fresh request under ordinary limits. Keep its first outcome and check the contents independently.

The [first autonomous access attempt](plans/allocation/autonomous-access-results/README.md) stopped when Direct Llama 3.2 3B repeated the tool instructions and hit its output limit. Zero operations ran. Myrmia did not start and the paper comparison remains closed.

The [local service experiment](plans/allocation/checked-access-results/README.md) measured all 50 scripted calls and 26 Client reservations. The longest input fit with 2,140 tokens left after the margin. Autonomous retrieval and paper scoring remain open.

**[Scripted project access](plans/allocation/measured-access-results/README.md)** · The new local counting option retained the original and corrected entry in both command formats. The checker had to reopen a page. This used simulated replies and counts. Real access and paper scoring remain open.

**[Project results](plans/project-results.md)** · On copies of four saved submissions the new results view found one current publication in each success and none in either failure. The [local tokenizer](plans/allocation/project-token-fit-results/README.md) fit all five exchanges in 1,699 tokens or fewer. Keep the 3B comparison blocked pending equal access. Stage 1 is open.

**[Two fresh requests](plans/allocation/shared-identifiers-results/README.md)** · Both versions delivered the correct vehicle schedule. Neither delivered the ticket report. The new list hint did not run. The ticket repair had all six original rows, then the checker lost them. Keep the shared pool opt-in. [Scripted 3B access](plans/allocation/scripted-access-results.md) remains blocked before paper scoring. Stage 1 is open.

**[Planning and delivery](plans/allocation/route-results/README.md)** · Across four development repeats, automatic planning delivered two correct answers in 45 calls. Disabling planning delivered three in 22 calls. The improvement fell short of the decision rule. Keep automatic planning unchanged and the shared pool opt-in. Stage 1 remains open.

**[Which records reached verification?](plans/allocation/record-verification-results/README.md)** · Version 7 delivered the workshop answer with all three decisions correct. Version 6 stopped with nine calls left. Both garden-center writers repeated invalid commands after receiving the facts. One success in two requests missed the target. Keep the pool opt-in. Stage 1 remains open.

**[Source records and verification](plans/allocation/source-targets-results/README.md)** · Version 5 delivered one of two complete answers. Version 6 delivered one partial answer and no complete ones. A checker echoed the planning instructions. Another missed evidence the writer recovered through a lookup. Keep the pool opt-in. Stage 1 remains open.

**[Passing records between agents](plans/allocation/record-links-results/README.md)** · All four user requests failed. The revised repair writer produced the exact CSV, but the checker lacked stock data. In [follow-up tests](plans/allocation/record-receipts.md) the checker received original rows from successful planner searches. Version 5 needs fresh delivery testing. In both grants runs the planning split was declined and the table readers lost the shortlist. Test source-backed target selection when planning is skipped or declined. Keep the pool opt-in. Stage 1 remains open.

**[Agent instructions and corrections](plans/allocation/communication-results/README.md)** · Neither pooled version delivered either answer. On matching passages, first replies were text in six of six revised calls and four of six earlier calls. The [follow-up](plans/allocation/communication-followup.md) adds specific corrections and optional identifier hints. It has offline tests and diagnostic evidence only. Keep the pool opt-in and test how readers can pass source-backed identifiers across files. Stage 1 remains open.

**[Shared calls for agents](plans/allocation/shared-pool-results/README.md)** · The [plan](plans/allocation/shared-pool.md) and opt-in implementation are complete. Scripted borrowing worked. All four live requests failed. Both shared runs stopped on repeated note-shaped summaries with thirteen calls left. Test plain summary instructions separately from tool requests before changing the default. Stage 1 remains open.

**[Document planning and repair capacity](plans/allocation/tree-planning-results/README.md)** · The [plan](plans/allocation/tree-planning.md) and opt-in implementation are complete. A scripted repair used the saved pair. The two live pilot pairs missed eligibility. A separate eligible pair never reached the cap. No live answer was delivered. Keep the switch off by default. Investigate document lookup limits, command parsing and empty merges next. Stage 1 remains open.

**[Record evidence and review recovery](plans/allocation/recovery-results/README.md)** · The [plan](plans/allocation/evidence-recovery.md) covers targeted records, corrections and one budgeted recheck of a misquoted approval. Neither of two fresh GPU requests fully succeeded. One checker missed a wrong comparison. Five planning calls on the larger task left no room to repair a correctly rejected arithmetic error. A later offline change restored an omitted calculation rule in both prompts. Test protecting two calls for repair and review next. Stage 1 remains open.

**[GPU delivery trials](plans/allocation/gpu-results/README.md)** · One of three fresh requests succeeded. The [protocol](plans/allocation/gpu-delivery.md) preserved each first outcome. Both errors involved nonliteral review quotes. The larger task also lost titles and misapplied a correction. No timeout occurred.

**[Prompt timing and recovery](plans/allocation/cold-results/README.md)** · The [plan](plans/allocation/cold-service.md) separates input timing from completed answers and budgets a wait after a local planner timeout. The interrupted service study and controlled comparisons leave real task delivery open.

**[Document admission](plans/allocation/tree-results/README.md)** · The [reviewed plan](plans/allocation/tree-time.md) preserves default planning and review. The two-slot unit schedule now matches the oracle. The four earlier serial reader deadlines remain unchanged on replay. See the new results for delivery evidence and open work.

**[Allocation experiment](plans/allocation/spending/README.md)** · The [protocol](plans/allocation/next-phase.md) tests whether skipping an optional plan preserves a repair and recheck. The experimental setting is off by default. Stage 1 remains open. This work supersedes the earlier holds on allocation.

## Earlier findings

[Verification reliability](plans/allocation/reliability.md) yielded [three correct returns on four previous failures](plans/allocation/reliability-repeat/README.md) and [two on four independent requests](plans/allocation/reliability-new/README.md). [Clay](plans/allocation/reliability-repeat/index.html#1/3) cited both bookings but approved forbidden prose. [Paper](plans/allocation/reliability-new/index.html#3/3) approved a wrong balance. [Framing](plans/allocation/reliability-new/index.html#2/3) caught both errors but mixed rejection and approval syntax. Keep verification open and resource allocation on hold. Investigate how to preserve valid negative feedback and check every requested result before approval.

[Whole-answer verification](plans/allocation/whole.md) returned [two correct answers on four previous failures](plans/allocation/whole-repeat/README.md) and [two on four fresh requests](plans/allocation/whole-new/README.md). The [recipe repair](plans/allocation/whole-new/index.html#3/3) fixed two errors at once. The [sitter approval](plans/allocation/whole-new/index.html#2/3) missed a forbidden ending. Three correct drafts never reached the user because of review failures. Keep verification open and resource allocation on hold. Investigate how to express one supported decision, including independent bookings and repair history, and how to check exclusions beyond the quoted passage.

The [single approval example](plans/allocation/format.md) yielded [two correct returns on four previously failed requests](plans/allocation/format-repeat/README.md) and [one on four new requests](plans/allocation/format-new/README.md). The [two-file review](plans/allocation/format-repeat/index.html#4/3) now cites both original bookings. [Catering](plans/allocation/format-repeat/index.html#2/3) passed despite an unwanted recommendation. Two reviews emitted multiple approvals, and the [clay booking](plans/allocation/format-new/index.html#2/3) remained inexpressible. Keep verification open and allocation on hold. Investigate one verdict for the entire answer and support for the requested conclusion.

The [evidence checks](plans/allocation/evidence.md) yielded [one correct return on four repeats](plans/allocation/evidence-repeat/README.md), previously zero, and [three on four fresh requests](plans/allocation/evidence-new/README.md). Neither new format appeared in the 26 live calls. Inspect the [two-file review](plans/allocation/evidence-new/index.html#2/3) and [failed recheck](plans/allocation/evidence-repeat/index.html#3/5). Three fully correct drafts stopped at approval. Keep verification open and resource allocation on hold. Next investigate whether the checker can reliably supply the required evidence when given one applicable format at a time. Preserve the scope and sources of the original request. Keep the [planner timeout investigation](plans/allocation/evidence.md#planning-timeout-investigation) separate.

The [requested-result checks](plans/allocation/results.md) yielded four correct returns on eight repeated requests, previously one, and [two on four new requests](plans/allocation/result-new/README.md). See the [inventory correction](plans/allocation/result-repeat/index.html#4/3), [invoice approval](plans/allocation/result-followup/index.html#1/3) and [failed field-team review](plans/allocation/result-new/index.html#2/3). Three correct drafts stopped at review. Two planning calls timed out with different fallbacks. Keep verification open and resource allocation on hold. Investigate how to connect exact source and answer excerpts across table columns and separate passages without losing the labels, units or original context. Keep the planning failures separate from verdict problems.

The [reviewer changes](plans/allocation/resolution.md) require an explanation for flagged table discrepancies. [Four repeats](plans/allocation/verdict-repeat/README.md) yielded no correct returns. [Four fresh requests](plans/allocation/verdict-fresh/README.md) yielded one. The [inventory checker](plans/allocation/verdict-repeat/index.html#4/3) justified capacities and missed wrong leftovers. The [workshop checker](plans/allocation/verdict-fresh/index.html#2/3) omitted the explanation for genuinely independent groups. Three correct drafts across both sets stopped on review format. Keep verification open and resource allocation on hold. Investigate how to check the requested result against its source and how to make a complete verdict easier to produce without weakening the evidence requirements.

The [clarification and calculation changes](plans/allocation/linked.md) produced [one correct return on four repeated requests](plans/allocation/linked-repeat/README.md) and [three correct returns plus a requested consultation on four fresh ones](plans/allocation/linked-fresh/README.md). Inspect the [successful invoice repair](plans/allocation/linked-fresh/index.html#1/3) and the [wrong table approved despite a warning](plans/allocation/linked-repeat/index.html#4/3). The repeat also lost two drafts to invalid review syntax. Keep verification open and resource allocation on hold. Investigate how the reviewer resolves discrepancies and produces usable verdicts without relaxing evidence requirements.

The [conclusion and quotation changes](plans/allocation/support.md) are implemented. [Four fresh requests](plans/allocation/support-results/README.md) yielded no complete solutions. Three writers asked questions, including [one about an unmentioned rate](plans/allocation/support-results/index.html#2/2). The only checker [quoted a correct headline and approved a wrong table](plans/allocation/support-results/index.html#4/3). Both quantity writers stopped before verification. Investigate unnecessary questions and consistency across dependent results before resource allocation. The pilot cannot measure an improvement.

The [verification follow-up](plans/allocation/verification-followup.md) separates optional plan suggestions from ordinary final answers, supplies earlier drafts on rechecks and checks selected whole-response word caps. In the [four-task pilot](plans/allocation/verification-pilot/README.md) two answers met their frozen keys, and one additional answer satisfied the visible request. [Watch a repair](plans/allocation/verification-pilot/index.html#2/2) or [inspect an unsupported recommendation](plans/allocation/verification-pilot/index.html#1/2). The new controls leave semantic review and exact quotation failures open. Keep resource allocation on hold.

The [20-task live comparison](plans/allocation/twenty-results/README.md) is complete. Both Myrmia builds delivered 13 correct solutions. Direct Qwen delivered 16 with one call per task. Eight correct drafts ended in exceptions across the two builds. No live approval used the new spacing rule. [Explore the prompts and calls](plans/allocation/twenty-results/index.html). Investigate lost drafts and unsupported approvals before resource allocation.

[Version 4 verification](plans/allocation/verdicts.md#step-1-results) reads complete scoped approval lines separated by blank lines. Replaying eight saved reply sequences returned six correct solutions and two clarification exceptions. The strict control returned three solutions. The [original live runs](plans/allocation/recheck-results/README.md) remain unchanged. The [frozen study plan](plans/allocation/verdicts.md#step-2-matched-evaluation) describes the comparison.

The [recheck study](plans/allocation/recheck-results/README.md) on `ba9dfc7` and `f5ad080` returned two correct answers on the reference and one on the candidate in four starts each. Both candidate rechecks received the exact earlier draft and correctly identified the fix. Blank lines blocked both repairs and one on the reference. Compare [the two clip approvals](plans/allocation/recheck-results/clock02.html). Each build also raised one useful clarification. The [spacing follow-up](plans/allocation/rechecks.md#follow-up-after-the-frozen-comparison) has a positive offline control. The new live comparison had no matching blank-line case.

The [independent checker study](plans/allocation/independent-results/README.md) on `4e4bb9f` and `58ae359` delivered two correct results on the reference and zero on the candidate. Optional planner hints were absent from candidate reviews. No calls timed out. The [seed correction](plans/allocation/independent-results/clock03.html#candidate-strict-03) and [pottery calculation](plans/allocation/independent-results/clock04.html#candidate-strict-04) both stopped after correct drafts because the checker violated the approval grammar. Keep the delivery checkpoint open. The [scoped prompt follow-up](plans/allocation/independent-review.md#after-the-comparison) clarifies quotation and recheck wording. The recheck study above includes this change in both builds.

The [whole-answer comparison](plans/allocation/answer-results/README.md) on `174f57a` and `8898b49` found one fully supported delivery in four requests on each build. The candidate [asked a useful question](plans/allocation/answer-results/clock01.html#candidate-strict-01), timed out on an explicit rule and [lost a correct draft](plans/allocation/answer-results/clock04.html#candidate-strict-04) to an invalid review. Checkers and writers shared planner-suggested totals. Keep the delivery checkpoint open.

The [first-pass study](plans/allocation/first-results/README.md) on `e03b48f` stopped all ten requests on malformed verdicts. The checker described three real ambiguities and still endorsed two guesses. On `e9a1cb7` the [separate verdict follow-up](plans/allocation/literal-results/README.md) reopened three results but only one met the criteria. The [discount](plans/allocation/literal-results/clock02.html) and [raw number](plans/allocation/literal-results/clock01.html) show why quotes alone cannot establish correctness. Every supported held-out call fit despite full-limit warnings. Keep the [new scenarios](docs/prompt.md#how-the-budget-works) advisory and the delivery gate open.

The [call timing and repair report](plans/allocation/phase-results/README.md) on `f5a37a3` records a blocked [tram repair](plans/allocation/phase-results/tram.html) and [five short timing requests](plans/allocation/phase-results/README.md#what-did-the-clock-predict). The checker received the earlier review but misquoted the revised answer and missed an unsupported assumption. Three calls had supported forecasts. One writer took 10.03 seconds against 2.05 predicted. Keep the [new clocks](docs/prompt.md#how-the-budget-works) observational and the delivery checkpoint open.

The [time and verification diagnostics](plans/allocation/time-check/README.md) on `026ace0` delivered 0/3 first attempts. [Figure 8](plans/allocation/time-check/figure.html) kept lookup times separate from writing. [Research](plans/allocation/time-check/claim.html) finished three summaries and timed out on the fourth. The [separate tram follow-up](plans/allocation/time-check/tram.html#repeat-strict-10) on `3e12f07` reopened a repaired answer that still assumed the meaning of the first column. The delivery checkpoint stays open.

The [reasoning and context comparison](plans/allocation/worker-fit/README.md) on `ea066af` found zero fully usable primary Client results in eight attempts. One answer reopened but the checker passed an unresolved ambiguity. The [paired reasoning walkthrough](plans/allocation/worker-fit/dial.html) shows the same response targets with thinking disabled and high. See [worker settings and token costs](docs/prompt.md#how-the-budget-works). The delivery checkpoint stays open.

The earlier [corrected allocation comparison](plans/allocation/repeat/README.md) repeated the 32 scheduled starts
on `403151b` and `f66f22e`. Both returned 0/8 primary Client deliveries and 0/4 board drafts.
[Research readers](plans/allocation/repeat/claim.html#candidate-main-08) received assignments
covering both XML files. Every read timed out. The [tram diagnostic](plans/allocation/repeat/tram.html#candidate-more-10)
published a repair that reopened but missed one interpretation. Keep it separate from
the first attempt and the [strict walkthrough](plans/allocation/repeat/tram.html#candidate-strict-10).

Read the [intake comparison](plans/stage-1/README.md), [tram calls](plans/stage-1/tram.html)
and [figure calls](plans/stage-1/figure.html) alongside the [Stage 0 baseline](plans/stage-0/README.md).
All 12 repeat submissions archived the originals. None completed the user's job.
Submission history, bounded project access, scratch notes and early failure records are available.
The [planning and resource allocation work](plans/planning-and-resources.md) now includes
an [observed comparison](plans/allocation/README.md) and strict Qwen walkthroughs for
[Figure 8](plans/allocation/figure.html#candidate-strict-02) and
[tram reachability](plans/allocation/tram.html#candidate-strict-10).
Both matched builds delivered 0/8 usable Client results. Do not credit later fixes to
those runs. A separate [two-site question](plans/allocation/sites.html#extra-35b-ask)
reopened successfully with Qwen. A [later document split](plans/allocation/claim.html#extra-35b-claim)
blocked before any reader send. Preserve the original prompts and frozen work before any further trials.
Keep the delivery, recovery and independent evaluation gates open in the
[implementation sequence](plans/practical-implementation.md).
The [roadmap](plans/practical-plan.md) maps the goals to evidence.
The [project briefs](plans/practical-scope.md), [design](plans/practical-design.md)
and [evaluation protocol](plans/practical-evaluation.md) describe proposed work.
The [published benchmark plan](plans/published-benchmarks.md) adds three
external comparisons with separate scoring and a small development pilot.
Measure what a person gets through the ordinary interface with their original
materials. Keep evaluator checks separate. Preserve the first outcome, any
questions and the work left to the person. Record specialized setups and
developer interventions as development experiments. Logic tasks cover one
part of the scope. The earlier experiments below remain useful for diagnosis.

The current request sets aside further work on altered run records. The previous
reader experiment stopped during P6b. Its staged snapshot and review notes are
preserved locally, outside this implementation. Its results remain uncertified.
Keep ordinary source checks, budgets, and independent answer verification.
Use public development examples and synthetic inputs for the earlier work below.
The proposed practical trials also allow explicitly authorized project materials.
No held-out study, paid calls, release, or claim of general reliability follows
from this work. The public development cases stay out of later evaluation sets.

## Ten further path questions

See the [case-by-case results, costs and replay instructions](plans/small-worker/ten/README.md).
Independent designers and reviewers checked ten synthetic specifications and
the internal calls. Llama 3B, OpenJev 9B and Qwen4 35B A3B respectively
solved 0, 0 and 1 directly. Without Python answer repairs the original
harness scored 0, 1 and 6. With revised child prompts and optional edition
and relation filtering it scored 0, 0 and 8. Giving separate credit for
order-only errors changes the comparison. All whole prompts fit. The runs
do not measure autonomous large-file navigation or free-text translation.
The exact solver was faster on these inputs. Preserve the strict scores
when experimenting with `normalize_sets=True`. Run
`python3.12 -B -m benchmarks.audit_worker_ten` to check the saved trials.

## Development checks agreed before implementation

1. Start with the [eight-part decision](plans/task-graph/EXPERIMENTS.md#e3-required-eight-part-experiment).
   Give the program just the original text. No answer, file order, domain names,
   graph, or supplied byte offsets. Require agreement with the independent reference
   on all eight variants in both domains, in original and shuffled order. Missing
   information, conflict and failed tests are different outcomes.
2. Exercise the same worker interface on [relational queries](docs/task-graphs.md)
   with scoped paths, branching, repeated facts and multiple documents. Compare to
   the independent verifier. Check both a wrong first prediction and a correct
   prediction used by a parent. Unknown instructions must remain unresolved.
3. Use a small local model on public examples. Compare against a single call
   under the same context bound where it fits and an exact computation. Report
   actual calls, tokens, elapsed time, worker mistakes and fallback separately.
   A task too large for a single call is ineligible for that comparison.
4. Reopen saved work and check the final result. Run the applicable Lean proofs
   on the formal queries. Spell out which translations and decisions remain
   outside those proofs. These development tests give no credit for unmet
   [original experiments](plans/task-graph/EXPERIMENTS.md).

## Follow-up after the first larger model

The first OpenJev 9B path trial passed three checks and missed four of six
target lookups. Compare a second, explicitly exploratory policy on the same
two paths. On the first wrong set prediction, retire set lookup for keys of
that width in this run. Try smaller comparisons with their own controls for
the missed group and later groups. Require the same verified endpoints,
preserve the original miss and charge all calls within the 32-call budget.
Report incorrect proposals, exact repairs, accepted contributions and time.
An improvement on these examples cannot establish a population gain.

## Separating prompt, worker and controller effects

The first guided prompts changed the facts' layout as well as the instructions.
Cross two instruction styles with two lossless layouts on the same four cases,
using each of the three local models and the same output grammar. Retain the
two directory questions. Add an unrelated vocabulary with a repeated endpoint
and a no-match case. Define expected answers independently before inference.
Score first responses before any checking or repair. Distinguish format errors,
incapacity to fit a prompt and valid but incorrect answers. No global capability
claim follows from failure on four cases.

Use the detailed format for a separate test of the harness. Let the model attempt
a complete task where it fits. On a miss, simplify to one step and supply the
exact intermediate subjects. Fall back to exact computation only when needed.
Account for every stage separately. Check every final answer against the
formal goal. Compare against the exact solver with no model. Preserve failed
predictions even when the final result is correct.

## Current implementation and results

See the [worker guide](docs/small-workers.md) for the API and the
[development report](plans/small-worker/README.md) for the evidence,
including negative results. Run `python3.12 -B -m benchmarks.worker_summary`
to regenerate the totals. Model comparisons use synthetic inputs and
local weights. The original study remains paused.

The graph now supplies the request, source hierarchy, file windows,
checked job inputs and shared live notes to the new graph workers. Users
provide the task once. The controller generates the child instructions.
The worker exchange is bounded and a wrong answer cannot select the
interpretation or override a checked handoff. The decision compiler,
path solver, and model transport are separate. Informal notes are local
to the open handle. Reopening restores checked work. The adapters still
use exact reference computations and do not issue delivery credits.

In the four-question workspace trial the number of tasks solved without
an exact repair was 0/4, 2/4 and 3/4 for Llama, OpenJev and Qwen. The
96-row trial exposed particular difficulty with empty batches. Shrinking
pages and retrying smaller groups produced one correct 3B batch and
used the full budget. Further work should test whether the next call is
worth making, particularly on empty groups, and evaluate new tasks with
independently defined semantics. A controller that already has a cheap
exact rule should generally use it. Extending the guarantees to arbitrary
free text and to the existing chat and board paths remains open.
