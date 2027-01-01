# Two files, one long message and a follow-up

[Open the recorded conversations](http://127.0.0.1:47859/#relate-combined/1/oz). Choose **User request** to see exactly what the user sent. **Read** opens a reader's input and reply. **Selected text** shows which original words reached the writer. **Final call** shows its whole prompt, its response and what happened next. **Notes** saves feedback at the current step. **Ask a question** starts a separate local call. Neither changes the recording.

## Can Myrmia match the same model given everything?

[Checking a draft against the originals](content-claims.md) explains how to try the optional reader and see which evidence reached the writer.

**Still open.** [Step through 20 new requests on this Mac](http://127.0.0.1:47880/#summary). Qwen answered 12 of 40 completely with Myrmia and 14 of 60 with the whole input. On average it met 66.25% of requirements with Myrmia and 69.44% with the whole input. The uncertainty allows both gains and losses. Neither method answered any of the five Oz questions completely. [See how a clue disappeared](http://127.0.0.1:47880/#call/540) between ranking and writing, or [check the scores and evidence](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/fresh-results.md).

[Can Qwen choose a better answer?](http://127.0.0.1:47883/#summary) It recognized a contradiction in [the sound problem](http://127.0.0.1:47883/#call/4) and rejected correct numbers when it could not see [the original paragraphs](http://127.0.0.1:47883/#call/13). The [results](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/choice-results.md) show why we kept the ordinary answer.

[What if we restore the clue?](http://127.0.0.1:47882/#call/46) One Qwen answer used the Blue Pearl. [Another ignored it](http://127.0.0.1:47882/#call/48). Across 30 changed pairs, both ordinary and expanded messages earned 60% of required points. [See all results](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/keep-writing-results.md). The ordinary approach stays in place.

[What happened when a second reader checked the answers?](http://127.0.0.1:47881/#summary) Qwen caught a contradiction in [the sound example](http://127.0.0.1:47881/#call/55), but it missed the [Blue Pearl](http://127.0.0.1:47881/#call/161) even with the relevant passage in front of it. [The results](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/draft-check-results.md) cover all 499 calls. We kept the original drafts.

### Earlier comparison

[Explore the 32 paired runs on this Mac](http://127.0.0.1:47871/#relate-b6/1/oz). Each row includes the actual starting question, both answers, the reference and two independent readings. Choose a step to see the model call, exact input, reply and effect. Questions and notes are saved separately from the recordings.

| Input | Myrmia, 4,096 | Whole input, 131,072 |
| --- | ---: | ---: |
| Eight papers pasted into the current request | 6 | 3 |
| Chapters from two Oz books per request | 0 | 1 |
| Complete Python modules | 1 | 1 |
| Earlier conversations with changes | 0 | 1 |
| **Complete answers** | **7/32** | **6/32** |
| **Correct substance including format-only errors** | **8/32** | **10/32** |

All four Myrmia wins and one loss were due to Markdown fences around JSON. On every paper the Myrmia writer saw the format instruction three times, in the recovered task, the selected opening and the closing reminder. The control saw it once. This test cannot tell us how much that mattered. On substance alone the whole input won two questions and lost none. Both methods missed 22 requests. Eighteen fresh AI agents graded the shuffled answers against the originals. Two independently graded each case, agreeing on 63 of 64 judgments. A pass required both. The exact one-sided paired test on complete answers gave p = 0.50. With a fixed set of cases and several questions per reviewer, the differences describe this particular sample. They do not establish parity.

- [The spell](http://127.0.0.1:47871/#relate-b6/49/walk). The excerpt stops just before Dorothy accepts Ugu’s decision. Despite seeing both steps, the writer skips the change to Woot’s human form and puts Mrs. Yoop in monkey form before the exchange.
- [The museum](http://127.0.0.1:47871/#relate-h6/63/walk). A reader found which model was on display. The ranking dropped that clue. The writer saw the rule and both photo descriptions yet selected the teaching copy.
- [The fixture](http://127.0.0.1:47871/#relate-c7/49/walk). The smaller writer ran out of room twice and returned no answer. The [two cancellations](http://127.0.0.1:47871/#relate-c8/61/walk) show where it succeeded.

The 32 original inputs measured 5,166 to 25,848 tokens with the package’s job framing. The control gave all entries to Qwen in one message. Myrmia used its ordinary navigator and repeated its request after the excerpts. No intervention occurred during the batch. The 24 book, code and history cases came from 24 separate AI agents. Earlier conversations were written for this test. The other eight are QASPER training examples. In separate official scoring, mean answer and evidence F1 were 0.213 and 0.206 for Myrmia and 0.048 and 0.083 for the control. Invalid JSON counted as missing. Several annotations differ from supported answers. Both readers accepted the training domain name in the eighth paper despite zero answer overlap with its description in the key.

The same local Qwen files were verified before and after the batch. The tag says 35b and Ollama reports 57.2B. All 433 calls replayed from recorded replies. The full requests included every original byte. The provider reported 23 tokens above the local count on every whole request. These checks cannot reveal internal token IDs. The smaller run used 384 calls and about 70 minutes of model time. The whole run used 49 calls and about 19 minutes. Both started with 512 output tokens and doubled after hitting the limit if space allowed. Counting the four answers needing more than 1,024 as failures leaves both scores unchanged.

## Which details did the writer keep?

[Searching for repeated phrases](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/recurrence-results.md) displaced more complete passages than it recovered on both offline replays. The ordinary reader remains unchanged.

[Compare five answers requirement by requirement](http://127.0.0.1:47878/#parts/h2). Across twelve later development requests, two whole-input attempts both passed 14 of 37 parts. A third whole attempt kept 12 of those, and the short versions kept 12 and 14. Both short attempts missed [a connection across Oz chapters](http://127.0.0.1:47878/#parts/b3) that two of three whole attempts got right. The [results](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/retention-results.md) separate what the model received from what it answered. This additional review leaves earlier grades unchanged.

## Can the writer correct one mistake?

[Step through the checks](http://127.0.0.1:47879/#summary). Qwen saw its earlier assignment and draft, proposed one change, then compared the alternatives twice in opposite orders. The original and both checked versions passed the same 12 of 44 requests on substance. Whole input also passed 12 but differed on four requests. The pooled totals hide missing answers to the spell and museum questions.

On [the pipe](http://127.0.0.1:47879/#call/91) Qwen fixed the explanation but left a contradictory return value in the answer. On [the stage cue](http://127.0.0.1:47879/#call/4) both checks accepted the wrong trigger. On [a paper](http://127.0.0.1:47879/#call/40) they rejected a misleading citation. The [results and vote table](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/local-edit-results.md) explain why the normal writer stays unchanged.

## Does it help to keep every match?

[Trace each reader observation](http://127.0.0.1:47877/#summary) to its original bytes and the writer's actual prompt. Every located phrase in the 12-request pilot reached the three experimental writers. None kept the earlier successes. On one request the ordinary writer had the same prompt twice and solved it only once. The earlier source readings were fixed for this experiment. See [results and limits](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/handoff-results.md) and [how to keep observations](content.md#reopen-a-readers-findings).

## What happened when Myrmia reread smaller pieces?

[Step through the 448 calls](http://127.0.0.1:47878/#summary). When Qwen used all six observations, the new reader kept them and reread each half. It found 732 more observations. Each fresh method passed three of twelve requests on substance. The new reader passed only the three papers, where the reader never divided a passage. The ordinary reader remains the default for these comparisons.

[Call 260](http://127.0.0.1:47878/#call/260) saw the page plan. [Call 267](http://127.0.0.1:47878/#call/267) saw the decision to swap two sections. [The writer](http://127.0.0.1:47878/#call/275) received both and printed the old page numbers. [Whole-input Qwen](http://127.0.0.1:47878/#call/276) made the same mistake. [Compare the results](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/deeper-results.md).

## What happened when the model revised its answer as it read?

[Open the 12 new requests](http://127.0.0.1:47876/#summary). Ordinary Myrmia and two whole-input runs each answered four correctly on substance. The primary whole run solved a file-path problem that ordinary Myrmia missed. Myrmia and the whole repeat solved a queue problem that the primary whole run missed. All three missed every book and conversation task.

The experimental reader updated one answer while reading pairs of original passages. It went from one correct answer after reading neighbors to none after checking distant pairs. Five runs stopped before finishing. We kept the ordinary reader.

- [Call 351](http://127.0.0.1:47876/#call/351) ended the first pass with its only correct answer. [Call 389](http://127.0.0.1:47876/#call/389) mixed up two Python queues and the final answer kept that error.
- [Call 444](http://127.0.0.1:47876/#call/444) found the evidence. Four calls later Qwen said the question was [unanswerable](http://127.0.0.1:47876/#call/448).
- [Call 422](http://127.0.0.1:47876/#call/422) shows a useful correction in a field guide. Other details stayed wrong.

[Read the full comparison](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/revision-results.md). Every call ran without intervention. The independent grading and comments came afterward.

## Did dividing the reading help?

**No improvement in this test.** [Step through the 82 calls](http://127.0.0.1:47875/#summary). We kept the excerpts from the 32 runs above and changed how Qwen wrote its answer. The planner could ask two readers different questions before answering. It returned an empty list 29 times. Myrmia used the direct answer in all three conditions on those requests.

In [the Oz example](http://127.0.0.1:47875/#call/67), the planner saw the request alone and guessed the wrong books. Both focused readers ran out of room. The writer received only the original excerpts and the request, with empty spaces for the reports. In [a conversation](http://127.0.0.1:47875/#call/29) both reports arrived, but the writer still missed important details.

Two fresh judges per request accepted 6 of 32 answers on substance in each new condition. All six put the requested JSON in Markdown, so none passed in full. The same judges accepted 9 earlier Myrmia answers and 11 earlier whole-input answers on substance. These are fresh judgments of old recordings. [Read the comparison and the limits of this test](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/focus.md#what-happened). The ordinary writer remains in place.

## Did searching the possible answers help?

**No.** [Explore all 52 questions](http://127.0.0.1:47874/#summary) or [start at the first call](http://127.0.0.1:47874/#call/1). In this separate test, Qwen picked one of four published choices. Searching for the choices as well as the question gained 4 correct answers and lost 10 compared with searching for the question alone. It retained 17 of the whole source's 28 successes and added 2. We rejected this search method.

| Source | Questions | Empty | Search by question | Also search choices | Whole |
| --- | ---: | ---: | ---: | ---: | ---: |
| Literature | 6 | 2 | 5 | 3 | 3 |
| User manuals | 12 | 5 | 7 | 6 | 9 |
| News articles | 14 | 7 | 6 | 7 | 9 |
| Game histories | 20 | 5 | 7 | 3 | 7 |
| Total | 52 | 19 | 25 | 19 | 28 |

Three examples help explain what those scores miss.

- [Question 7](http://127.0.0.1:47874/#case/7/choices) asks about five articles. The first search missed the entire second article. Searching the choices brought some of it back. Both independent readers agreed with the published answer, but only one thought the new excerpts sufficed to establish it across all five articles.
- [Question 24](http://127.0.0.1:47874/#case/24/choices) was the only other gain over both the first search and an empty source. Both readers preferred another choice. The manual allows another way to sample sound where the published answer requires a microphone. The two readers of [question 14](http://127.0.0.1:47874/#case/14/choices) also disagreed with its key. Both readers declined to pick a letter on [18](http://127.0.0.1:47874/#case/18/choices), where the overall winner was absent from the options, and [34](http://127.0.0.1:47874/#case/34/choices), where they found no supported answer. All published grades stand.
- [Question 45](http://127.0.0.1:47874/#case/45/choices) asks which statement is incorrect. Both readers found enough information in the new excerpts to decide. Qwen chose the wrong option anyway. The record shows its choice but cannot tell us why it made it.

The same model received one user message with a source block, the original question and options, and a request to answer with one letter in JSON. Whole-source requests had a 131,072-token limit. The other three used a 4,096-token limit. The full prompts measured 10,365 to 68,741 tokens before message overhead. All 204 calls ran unattended. Four identical requests were shared, giving 208 grades. Only after replay and scoring did two fresh AI readers per changed grade check the original and the shuffled excerpts without seeing Qwen's replies or the key. Neither of the two gains above passed both readers' evidence check. On 178 requests also completed in an earlier interrupted run with the same runtime and settings, 22 letters changed. Those earlier replies remain ungraded.

This local adaptation used the complete short subsets of four categories from [LongBench v2](https://huggingface.co/datasets/zai-org/LongBench-v2/tree/2b48e494f2c7a2f0af81aae178e05c7e1dde0fe9). It measures decisions given alternatives. The game histories are published transcripts. Writing new answers, handling a long incoming request and following a user's corrections need their own tests.

## Can different excerpts or instructions fix the answer?

**Sometimes.** [Compare the five replies](http://127.0.0.1:47873/#relate-b6/1/oz/answers). We tested three changes to the writing step on the same 32 earlier readings. We changed which original words reached the writer, how we asked it to answer, or both. The first and whole answers are the earlier recordings. No writer saw the other answers. No one watched or helped during the run.

| Writer | Passed all instructions | Passed on substance |
| --- | ---: | ---: |
| Earlier Myrmia | 8 | 9 |
| Short instructions after the original excerpts | 4 | 11 |
| More of the locations the readers found | 7 | 9 |
| Both changes | 5 | 11 |
| Earlier whole input | 6 | 10 |

The numbers count requests out of 32. The two best short versions each lost some answers the whole model got right. Picking a passing answer whenever one existed would yield 13 complete and 14 substantive passes. **Myrmia made no such choice.** Even that hindsight comparison loses [B6 on substance](http://127.0.0.1:47873/#relate-b6/1/oz/answers) and [P2 on formatting](http://127.0.0.1:47873/#relate-p2/1/oz/answers). Our rule required counting earlier disputed passes for whole input too. That adds [C5](http://127.0.0.1:47873/#relate-c5/1/oz/answers) to both lists. The plan required preserving all those passes before testing automatic choice. We rejected this set of alternatives.

* [The spell](http://127.0.0.1:47873/#relate-b6/21/walk). The reader saw Dorothy accept Ugu’s decision. It credited the decision to Dorothy in one note and Ugu in another. None of the four short prompts included her acceptance. All included Ugu’s refusal. [The original writer](http://127.0.0.1:47873/#relate-b6/49/walk) also saw Mrs. Yoop take Woot’s human form and reversed the sequence. [The wider selection](http://127.0.0.1:47873/#revised-b6/2/walk) covered all 27 matched locations but lost the mirror scene.
* [The museum](http://127.0.0.1:47873/#relate-h6/1/oz/answers). With the same excerpts and shorter instructions the writer picked the displayed model, M2. The original used the teaching copy, M7. Both wider selections failed. An identical prompt can produce a different reply, so this one success cannot isolate a cause.
* [The pipe](http://127.0.0.1:47873/#relate-c5/40/walk). The comparison predicted the failed rewind. All four short prompts omitted the line where `_GzipReader` passes `_PaddedFile(fp)` to its parent `DecompressReader`. The whole answer contradicted its own final table. Both fresh reviewers failed all five replies.

The wider excerpts included 777 of 782 distinct locations from the earlier reading, up from 512. They omitted 91,662 other bytes from the earlier selection. The original instructions already repeated the assignment at the end. The shorter framing also changed the wording and removed the opening assignment. In all five versions seven of eight paper answers passed on substance. With shorter instructions alone, none followed the bare JSON requirement. The official evaluator credited zero answer and evidence F1 to that version.

Two fresh readers per case graded the five replies under shuffled labels against the full originals. They agreed on all 160 judgments. Some replies mention excerpts, which can suggest the method. Different groups graded the unchanged original differently on B5 and P7. The higher number here for the original reflects new judgments. Earlier grades are preserved above and below.

H4 shared identical prompts across columns. The other prompts brought the total to 94 distinct new inputs. Qwen made 112 calls, including length retries, consuming 294,079 input and 39,315 output tokens. Three writers never finished and counted as failures. The original had one more. Four whole-input answers got a third attempt at 2,048 tokens where the short inputs that failed stopped at 1,024. All calls replayed and the model files checked before and after. The batch took 29 minutes and 17 seconds including 271 seconds waiting for capacity. Charge rose from 31% to 34%.

An earlier attempt ended after 14 replies and 11 finished writers when the computer was busy for a cumulative 15 minutes. We kept those records separate, extended the waiting limit to six hours and repeated the full unchanged list. After grading, we checked the 11 repeated answers. Seven matched exactly and four changed. We never substituted an earlier reply.

Reopen with `Open Writer Tests.command` in `.benchmarks/content-lab/relationships/` on the study Mac. Choose **Ask about this comparison** or **Note on this comparison** to attach feedback to the original writing call. The reviews and comparison go only to the later explanation. The [recorded prompt](http://127.0.0.1:47873/#plain-h6/2/walk) shows what the writer actually saw.

## Can two readings and a working note match the whole input?

**No on these requests.** [Open the three-way comparison](http://127.0.0.1:47872/#relate-h3/1/oz). This experiment replaced the normal selection process. Qwen read consecutive sections, updating one short note as it went. It then started again with the last note. In 21 returned turns the writer got that note and originals reopened from its passage numbers. On [the path comparison](http://127.0.0.1:47872/#relate-c2/63/walk), word search supplied the originals. We tested the entire method, so we cannot isolate the effect of the second reading. We left all 32 attempts alone through the end of the batch. We rejected this method.

| Scored by two new reviewers per question | Two readings | Earlier Myrmia | Whole input |
| --- | ---: | ---: | ---: |
| Complete answers, all attempts | 1/32 | 6/32 | 6/32 |
| Correct substance, all attempts | 1/32 | 7/32 | 10/32 |
| Correct substance where the new method returned an answer | 1/22 | 4/22 | 5/22 |
| Correct substance where all three returned answers | 1/21 | 4/21 | 5/21 |

The comparison reuses the previous controls without changing a word. Eighteen fresh AI reviewers saw the three answers in shuffled order with the originals and answer key. Both had to accept each answer. A split on paper 7 cost the earlier Myrmia answer a pass compared with its original grades. The new method lost four paper questions that whole-input Qwen got right even when we count just the 22 with a new reply. Its only substantive pass, [paper 4](http://127.0.0.1:47872/#relate-p4/81/walk), also passed with both controls.

- [The frame number](http://127.0.0.1:47872/#relate-h3/38/walk). The correction to F21 reached Qwen twice. The [next note](http://127.0.0.1:47872/#relate-h3/39/walk) copied the previous one, including the claim that no frame had been established. [Only four early passages](http://127.0.0.1:47872/#relate-h3/52/walk) went to the writer. It invented a scene from *The Tempest*.
- [The public dataset](http://127.0.0.1:47872/#relate-p1/39/walk). The first note treated two datasets as public. The paper calls one public. The [writer](http://127.0.0.1:47872/#relate-p1/63/walk) had the relevant wording and repeated the unsupported claim.
- [A lost reference](http://127.0.0.1:47872/#relate-p7/84/walk). Qwen wrote a range from @29 to @31. The experimental code recognized only its endpoints. [The selection](http://127.0.0.1:47872/#relate-p7/85/walk) missed @30, which contained the paragraph label E44 assigned in the test. This is a fault in the experimental reader.

Of 211 completed note updates with a preceding note on the 22 returned turns, 59 copied it exactly. Unchanged notes can be appropriate if nothing relevant was added. Four more updates ran out of space twice and kept the previous note. The writers reopened 117,703 of 796,925 source bytes. On 17 questions where the new method returned an answer and both it and the whole input failed, the new method met 39 individual requirements that whole-input Qwen missed and missed 55 that whole-input Qwen met, counting both reviewers’ lists separately. These lists overlap and vary in length. Partial credit never counts as a pass.

The local server returned ten HTTP 500 errors, eight while updating a note and two while writing the answer. The experiment included 481 attempts in about 70 minutes. The 471 replies reported 997,374 input tokens and 151,211 generated tokens. The original verifier expected a reply on every call and failed. A separate replay reproduced all 1,728 events apart from timestamps, including the failures, and checked the 22 returned turns separately. The batch remains ineligible. Its evidence cannot tell us how the interrupted cases would have ended. The two earlier whole-input wins on the spell and the museum were both interrupted here.

## What survives a long history?

[Step through six new answers](http://127.0.0.1:47867/#relate-ledgerhistory/1/oz). Three independent authors supplied a 36-message example history, 13 chapters from two books and a single 15,182-token code review request. The history is fictional. The two new replies in each conversation are actual Qwen outputs. We did not see the questions, keys or outputs until the batch ended.

| Question | Samples delivered | Myrmia | Full input with its own history |
| --- | ---: | --- | --- |
| [Station pickup](http://127.0.0.1:47867/#relate-ledgerhistory/99/walk) | 6/6 | Fail | Fail |
| [Foldout cover](http://127.0.0.1:47867/#relate-ledgerhistory/127/walk) | 3/3 | Pass | Fail |
| [Two confessions](http://127.0.0.1:47867/#relate-pairedbooks/45/walk) | 11/11 | Pass | Fail |
| [Fair warning](http://127.0.0.1:47867/#relate-pairedbooks/85/walk) | 6/7 | Fail | Fail |
| [Empty report](http://127.0.0.1:47867/#relate-pastedchange/53/walk) | 5/11 | Fail | Fail |
| [One row before failure](http://127.0.0.1:47867/#relate-pastedchange/85/walk) | 7/7 | Fail | Pass |

Two reviewers per question agreed on every grade. Separate reviewers checked what the writer saw. The readers received all 45 sampled passages. The writer received 38 in its assignment or selected originals. Five of the six inputs had enough evidence, including other evidence for the timing of the warning.

On the empty report, [the assignment](http://127.0.0.1:47867/#relate-pastedchange/25/walk) preserved the change of plan. The [selection](http://127.0.0.1:47867/#relate-pastedchange/50/walk) omitted both file-opening defaults. On the follow-up, all seven sample phrases reached the writer. The opening sentence of its reply contradicted its own subsequent explanation.

Myrmia used 51 calls and 230,634 tokens in total, with a 9,600-token window. The ordinary full-input comparison used six calls and 112,425 tokens, with a 131,072-token window. Both writers had the same 1,200-token answer allowance. All eight additional full-input checks used the same earlier messages as Myrmia. Putting the current request last and putting it first both passed only the cover follow-up among the three matched follow-ups. The checks used labeled text in a single message. Reviewers saw shuffled options without method names, although identical prior answers can identify groups of follow-ups.

All 65 calls finished without a retry. Offline replay reproduced 704 events apart from timestamps. Results on six questions cannot establish equal quality. Reopen the local comparison with `Open Histories.command` in `.benchmarks/content-lab/relationships/`.

## Does more original text help the writer?

[Compare the two replies to the station pickup question](http://127.0.0.1:47868/#ledgerhistory-1/3/1/0) or [inspect the code that the writer gained](http://127.0.0.1:47868/#pastedchange-1/2/1/0). Open **Added text** to see highlighted changes. Only the viewer adds highlights. **Replies** includes each exact prompt and raw response. **Review** shows where the judges agreed or differed. Reopen with `Open Context.command` under `.benchmarks/content-lab/relationships/`.

An offline comparison preserved all 171 original excerpts from 13 turns and used spare space after the checklist to complete definitions and paragraphs. The number of sampled passages in view rose from 94 to 97 out of 114. Ten prompts changed. On those ten we repeated the final writing step twice per version in opposite orders. The history, checklist and settings stayed fixed. The writer saw a single message and had no tools. All 40 calls completed. Two reviewers per answer agreed on 39.

The original prompts earned 4 joint passes in 20 trials, plus one disputed answer. The expanded prompts earned 9. Restoring the Cinema heading coincided with fewer wrong claims about the station photo. Neither question that gained a sampled passage improved its grade. The earlier success on two confessions failed to repeat in either version. This was a test on familiar questions with fixed prior answers. It did not meet the criteria to advance to an independent test. The navigator is unchanged.

### What if the writer prepares again with the extra text?

[Open the two checklists about Oz](http://127.0.0.1:47869/#pairedbooks-2/4/1/plus/0). Choose **Ordinary** or **More context**, then **Answer**. Both expanded checklists put a pond in the desert after the travelers had left it. Both replies repeated the mistake. Both ordinary answers passed. The records show when the error appeared. They cannot establish its cause.

A separate reader rated 1,386 short sections in 58 calls. Using its choices alone would have added eleven sampled passages and lost six. Instead, Myrmia kept all 171 original excerpts and used the ratings to add text before preparing a new checklist. This brought 103 of 114 samples into view, up from 94. The [empty report comparison](http://127.0.0.1:47869/#pastedchange-1/3/1/plus/0) still lacked the helper’s default and replacement code in every version.

Two independent reviewers per reply agreed on all 60 grades. The ordinary selection passed 10 of 26 trials. With more text it passed 6. Shortening the repeated assignment alone passed 2 of 8. In 24 pairs with changed inputs, two improved, six got worse, two passed both ways and fourteen failed both ways. No question with more sampled evidence gained a pass over ordinary. We dropped this approach.

These are repeated writing tests on 13 known turns with fixed earlier replies. The local Qwen model made 44 checklists and 66 writing attempts. Two [event order trials](http://127.0.0.1:47869/#codefresh-1/5/2/base/0) failed even with a retry and count as failures. Each **Review** links to the earlier full-input comparison. Reopen with `Open Preparation.command` under `.benchmarks/content-lab/relationships/`.

## Does sending earlier replies in their own messages help?

[Compare the cover question](http://127.0.0.1:47870/#ledgerhistory-2/4/2/selected_native). Open **Messages** for the exact role sequence and content sent to Qwen. **History** identifies the excerpts selected by the earlier run. In this example one prior assistant reply survives without the preceding user message. The second selected chat answer gets the credit right, then falsely puts the assistant in the room with Nell. **Review** links to each of the sixteen responses per question.

Seven known questions across six conversations had prior replies. We repeated each question four times per setting from the same saved history. The selected versions used the ordinary excerpts. One message put the question last with a marker. Chat used the stored roles and grouped adjacent entries from the same speaker. Neither version supplied a checklist. These tests isolate the final delivery step. They used one shared cap on retries per question.

| Prior input | Both graders passed | Mean pass rate giving each conversation equal weight |
| --- | ---: | ---: |
| Selected in one message | 11/28 | 31.25% |
| Whole in one message | 11/28 | 35.42% |
| Selected as chat | 4/28 | 10.42% |
| Whole as chat | 11/28 | 33.33% |

The reviewers agreed on 111 of 112 answers. Granting the [disputed explanation](http://127.0.0.1:47870/#crossnovel-2/4/1/selected_native) a pass raises selected chat to 14.58%. Across 114 model calls the inputs and returned answers matched the recordings. We rejected switching to chat for selected history. Equal raw totals in one message hide different failures and the extra weight of one conversation. These measurements fall short of establishing equal quality. Reopen with `Open Messages.command` in `.benchmarks/content-lab/relationships/`.

## What happens on a new conversation?

[Open both conversations](http://127.0.0.1:47865/#relate-crossnovel/1/oz). Two independent authors supplied new questions, actual source texts and separate answer keys. The local model read each question and saved its own response. After a restart it received a follow-up. A separate full-input call got the same prior response as Myrmia and the identical follow-up. Reviewers saw the supplied sources, actual history and shuffled replies only after the entire batch had finished.

| Question | Myrmia | Whole input | Whole input with Myrmia’s history |
| --- | --- | --- | --- |
| [Who met the giant?](http://127.0.0.1:47865/#relate-crossnovel/48/walk) | Fail | Fail | Same first input |
| [How did she escape?](http://127.0.0.1:47865/#relate-crossnovel/90/walk) | Pass | Fail | Fail |
| [Should the museum book another guide?](http://127.0.0.1:47865/#relate-crossguide/68/walk) | Pass | Split | Same first input |
| [Which rows belong in the file?](http://127.0.0.1:47865/#relate-crossguide/106/walk) | Fail | Fail | Fail |

Two reviewers independently graded each reply. They disagreed once, on whether a full-input answer that corrected its own arithmetic setup was usable as a short walkthrough. The table counts a pass only when both agreed. The two extra calls test the effect of earlier context. They are paired comparisons. Four turns are too few to establish general quality.

- **Two Oz novels.** The supplied chapters measured 11,571 and 12,286 tokens. Myrmia answered the follow-up by finding the mouse and the cupboard but also discussed its internal checklist. The [full-input follow-up](http://127.0.0.1:47865/#single-crossnovel/13/walk) repeated the earlier reply byte for byte even though the recorded message started with the new question.
- **A museum report.** Myrmia recovered [the change of plan](http://127.0.0.1:47865/#relate-crossguide/31/walk) inside a 17,157-token user message. Its first answer weighted all 11 visitors correctly. On the follow-up, all 18 sample phrases reached the writer, but the [checklist](http://127.0.0.1:47865/#relate-crossguide/104/walk) and writer both incorrectly called `party` an extra field. An independent Python check afterward confirmed the header is written and `visitors` alone causes the first data row to fail. The corrected export in the answer matched the file.

All runs used the same Qwen model with thinking off, 1,200 tokens for the initial answer and the same rule for one retry on length. Myrmia used a 9,600-token window. Its 45 calls had a maximum input of 6,906 tokens. Whole input used 131,072, with five calls and two additional matched calls. Its largest input was 24,983 tokens. All four smaller-window turns read the entire history. The writer received selected passages from 20% to 31% of the original bytes, including each complete prior reply on follow-up. Both initial rankings were empty. In the first museum reading 15 of 23 proposed quotes came from directions outside the section being read and could not locate evidence there.

The 52 recorded calls reproduced all 249 events in offline replay apart from timestamps. This verifies how the program used the replies. A fresh model call can return a different reply. Reopen this local viewer with `Open Conversations.command` in `.benchmarks/content-lab/relationships/`.

### Did the checklist help?

[Open the two conversations](http://127.0.0.1:47865/#relate-crossguide/1/oz) and expand **Repeat with and without the checklist** under a question. We repeated each final call twice with its saved checklist and twice without the checklist block and its related instructions. The selection and prior messages were unchanged. We reversed the order in the second round. None of the 16 answers entered the earlier conversations.

The checklist helped in the museum calculation. Both repeats with the checklist got 11 visitors and declined the extra guide. Both without it misread visitor counts and reversed the recommendation. For the export follow-up, every repeat identified the correct two parties and ultimately showed the corrected file, but all four missed the outcome of the first write. None of the four footnotes passed. All four replies about Mrs. Yoop’s escape passed. Both reviewers agreed on all 16 answers. No pair of identical requests yielded identical text. Removing the checklist reduced joint passes from two to one in each round, so the reader kept it.

### Did the reader copy from the right place?

[Compare 99 pairs of reading calls](http://127.0.0.1:47866/#ground-crossguide/1/oz). In three earlier sets of questions we saw readers copy words from the assignment that did not appear in the section they were reading. We repeated all 99 calls and also tried putting the task first, marking the boundaries of the source and changing the instructions. We left the assignment and the source text unchanged.

The revision cut suggestions found only in the assignment from 69 to 29. Matches in the original sections increased from 388 of 472 to 460 of 508. A match allows differences in punctuation, spacing and case. In the example about the White Pearl, all six of the revised suggestions matched the text. The reader then put a silken bag inside a shoe without evidence.

Two reviewers per set independently compared matched suggestions in 34 shuffled pairs. Both saw the same pattern across sets, with seven improvements, ten losses and seventeen ties. The revision lost points on the earlier conversations and research papers. It failed the requirement to preserve useful evidence on each set, so we kept the existing prompt. No trial suggestions went to a writer. Reopen this comparison with `Open Readers.command` in the study directory.

## Does reading the original guarantee a good answer?

No. [Inspect two independently written examples](http://127.0.0.1:47862/#relate-readerchange/1/oz). The 4K navigator read the entire 22,556-byte message and all 43,255 bytes of the three Python files. On the follow-up, it also read its previous request and response. Both independent graders rejected all three answers. Whole input passed only the follow-up.

| What went wrong | Where to look |
| --- | --- |
| A paragraph identifying how each worker was registered disappeared from the [short assignment](http://127.0.0.1:47862/#relate-readerchange/27/walk). The writer still received it in the excerpts, along with all four reference passages, and chose the wrong default. | [Read the prompt and reply](http://127.0.0.1:47862/#relate-readerchange/61/walk) |
| The Python test asks what an event queue prints. Both methods reversed two callbacks. Six of seven reference phrases reached the 4K writer, including the sequence counter. | [Compare the 4K retry](http://127.0.0.1:47862/#relate-codefresh/57/walk) with [the full input](http://127.0.0.1:47862/#single-codefresh/11/walk) |
| Removing a scheduled event from a copy leaves the wait at 7. Canceling it on the scheduler changes the wait to `None`. The small-window reply gives conflicting answers. | [4K reply](http://127.0.0.1:47862/#relate-codefresh/100/walk) · [Whole input with its own history](http://127.0.0.1:47862/#single-codefresh/18/walk) · [Whole input with exactly the 4K history](http://127.0.0.1:47862/#single-aligned/13/walk) |

The last comparison rebuilt the first turn from the 4K originals and verified that the tree root matched before submitting the follow-up. With that history the full-input answer also contradicted itself. One comparison cannot establish the cause. All 205 events replayed using the recorded replies, apart from local timestamps.

### What changed on a repeat?

We reran five conversations with the ordinary navigator and with an experiment that filled short gaps between selected instructions from the original text. The [expanded assignment](http://127.0.0.1:47862/#joined-readerchange/27/walk) restored the missing registration paragraph. The writer picked the right worker but omitted what the connection test verified. In [another assignment](http://127.0.0.1:47862/#joined-combined/35/walk), filling a gap pulled unrelated directions out of a pasted manual.

The ordinary repeat passed one of eight scheduled turns. The experiment passed three, all on turns where it added no text to the request. In all five conversations, the model gave different replies to identical inputs and settings before any gaps were filled. See [one reading](http://127.0.0.1:47862/#regular-codefresh/9/walk) and [its repeat](http://127.0.0.1:47862/#joined-codefresh/9/walk). We rejected the change. The 301 model calls reproduced all 1,288 events when replayed from stored replies, apart from timestamps. A replay checks how the program used each reply. A new model call can yield a different one.

The ordinary repeat includes [a reply that ran out of space twice](http://127.0.0.1:47862/#regular-codefresh/61/walk). No answer was saved and no follow-up was sent. The 2,807 input tokens left room for 1,289 output tokens. We repeated that exact message five times each at 1,024 and 1,289. One shorter call finished, none of the longer ones finished and neither grader accepted the single finished answer. All ten calls used one message from one task.

### Two changes we rejected

[Compare the five development answers](http://127.0.0.1:47861/#split-combined/1/oz). Each experiment ran unattended. Graders saw sources, requests, responses and independent references only after the whole batch closed.

- **Check a saved draft.** Qwen searched the originals for contradictions. The program located both quoted fragments before reopening the surrounding text. It found 54 exact pairs. The reader mistook a [board button and a Python method](http://127.0.0.1:47861/#match-combined-1/31/walk) for contradictory instructions. The edit dropped the method the user needed. Passing answers fell from three to two. These proposals never entered history.
- **Write separate questions.** Qwen generated 18 assignments across five turns. Each reader had a separate pass over the same originals. The writer received every report. [One reader found the correct event field](http://127.0.0.1:47861/#split-combined/230/walk) and [the writer dropped it](http://127.0.0.1:47861/#split-combined/407/walk). In the [lab message](http://127.0.0.1:47861/#split-middle/32/walk), the planner assigned both the superseded task and its replacement. Neither grader passed any of the five turns.

These two viewers use local study files. On the evaluation machine, use `Open Observations.command` or `Open Answers.command` in `.benchmarks/content-lab/relationships/` to reopen them. The commands below for the original bundled conversations work independently.

## Does a separate generation allowance help?

[Inspect all 32 final calls](http://127.0.0.1:47863/#fixed-readerchange-1/1/oz). The program took the exact final prompts from eight completed 4K turns and gave Qwen more room to generate an answer. It also prepared the corresponding whole inputs. Each follow-up used the same actual earlier 4K answer in both conditions. The original prompts, notes and excerpts stayed fixed. The new answers did not change any history.

| Evidence | Reasoning | Both graders passed | Total model time | Generated tokens | Estimated visible tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| Selected excerpts | Off | 2/8 | 59 s | 2,569 | 2,569 |
| Selected excerpts | On | 4/8 | 359 s | 20,961 | 2,565 |
| Whole input | Off | 2/8 | 218 s | 3,568 | 3,568 |
| Whole input | On | 3/8 | 645 s | 28,552 | 5,386 |

The selected prompts fit within 2,816 tokens before chat formatting. Their new total window was 12,288. The whole-input window was 131,072. All calls allowed 8,192 generated tokens shared by reasoning and the visible reply. The provider reports total generation. Counting the visible words again with the model tokenizer gives an estimate of the visible share. Total time includes reading the prompt. These measurements cannot isolate time spent reasoning.

Reasoning helped with registration, both scheduler questions and the corrected exercise on the selected excerpts. It lost both runbook answers, used the entire allowance without producing a visible illustration answer and produced one sidebar answer that split the graders. With reasoning on, both input methods passed the corrected exercise. Only the excerpts passed registration and both scheduler questions. Only whole input passed both runbook turns. With reasoning off, both passed just the runbook turns.

The comparison tests writing with fixed inputs. It cannot establish quality in fresh conversations where an earlier reply can change later work. To reopen the local viewer, use `Open Reasoning.command` in the same study directory.

### Could Qwen choose the better reply?

Six of the eight questions had one passing answer among the two excerpt replies. The program asked Qwen to choose without rewriting. The judge saw the exact writer input and two replies without settings or grades. It judged both orders separately. If the two votes differed, the program kept the ordinary reply. When only one reply finished, the program kept it without a vote.

Among the six questions with a passing answer, Qwen chose correctly in both orders four times. It chose incorrectly both times on the [runbook](http://127.0.0.1:47863/#judge-combined-1/1/walk). All five reference passages were present. The chosen answer put `passed=None` in each download record. It belongs on the `Run.record_test` call. The [CSV comparison](http://127.0.0.1:47863/#judge-combined-2/3/walk) split and the fallback supplied a fifth pass.

**The selector delivered 5/8 passing answers and lost an earlier success.** The program preserved every selected reply verbatim. The 14 choice calls added 397 seconds on the evaluation machine. All three follow-ups used previous replies from the original conversations. They differ from the first replies the selector chose. These results describe the saved answer pairs only. We kept the selector out of the navigator.

### Could the model find missing text for itself?

[Step through the lookup experiment](http://127.0.0.1:47864/#reopen-readerchange-1/1/oz). Starting with the eight earlier assignments, Qwen could search, read, list sources or finish. The writer received only additional original passages. A separate control added nearby text mechanically. Both could add up to 2,048 tokens. The total window was 16,384 with 8,192 tokens for the answer, including reasoning. The results describe repeated final calls with earlier conversation histories held fixed.

| Writer input | Both reviewers passed | Calls including lookups | Total tokens |
| --- | ---: | ---: | ---: |
| Original excerpts | 4/8 | 8 | 43,101 |
| Plus nearby text | 4/8 | 8 | 57,815 |
| Plus Qwen’s lookups | 2/8 | 28 | 172,887 |

Qwen added 5,347 new source bytes across five questions. Five of 20 command attempts exhausted their 4,096-token allowance. One attempted to put commentary in an unused field and was rejected. On the first Oz question, [the search](http://127.0.0.1:47864/#reopen-combined2-1/1/walk) added the right shoe passage. [The writer](http://127.0.0.1:47864/#reopen-combined2-1/3/walk) used its whole allowance without producing a visible reply. The other two writers also ran out.

On three questions the lookup and original writers received identical requests and still gave different answers. On [the runbook](http://127.0.0.1:47864/#reopen-combined-1/3/walk) this changed a grade. We cannot explain that difference by new evidence. We kept [the command interface](content.md) for callers. The reader does not automatically run this procedure. To reopen the local comparison use `Open Lookup.command` in the study directory.

## What was lost

In the [earlier answer](http://127.0.0.1:47859/#earlier-combined/150/walk), Qwen confused starting a planned page with retesting an existing one. It recommended four calls. With the full input it correctly recommended twelve. Both answers gave the right Python methods.

1. [The reader](http://127.0.0.1:47859/#earlier-combined/47/walk) found the option, minimum, exclusions and location of the proposed checks. The next three steps verify the words against the board guide.
2. [The comparison](http://127.0.0.1:47859/#earlier-combined/146/walk) put those three passages first.
3. [The selection](http://127.0.0.1:47859/#earlier-combined/147/walk) favored later file positions and dropped all three passages. The writer saw instructions for a different workflow.

The revised selector uses the comparison's order when deciding which equally direct excerpts fit. Ties still favor later occurrences. If separate groups cannot be reduced to one comparison, their choices remain tied. Follow-up searches run in the same order as before. Myrmia presents the surviving original text in source order.

## What happened in the model runs

Two independent reviewers graded the anonymized conversations after each batch. Both agreed on all twelve turn grades, including the earlier run. The earlier batch exposed the selection failure. The Oz task was new to the revision. The same local Qwen model handled every step. There were no hints or corrections during a batch.

| Case | First answer | Follow-up | Model calls over both turns |
| --- | --- | --- | ---: |
| Runbook, earlier 4K | Fail | Pass | 53 |
| Runbook, revised 4K | Pass | Pass | 53 |
| Runbook, full input, each batch | Pass | Pass | 2 |
| Oz, revised 4K | Fail | Fail | 41 |
| Oz, full input | Fail | Fail | 6 |

The runbook combined 67,816 bytes of files and a 25,551-byte message. The earlier and revised prompts and replies matched until the excerpt selection at step 147. The revised writer received all five reference passages, up from two. It still copied two unrelated instructions from the pasted guide. The reviewers passed the answer on the requested facts and flagged the extra advice.

The [Oz reader](http://127.0.0.1:47859/#relate-combined2/50/walk) found the blue pearl in the right shoe. [The first comparison](http://127.0.0.1:47859/#relate-combined2/104/walk) ranked that first. The [reader of the second file](http://127.0.0.1:47859/#relate-combined2/73/walk) correctly located the shoes in a pocket but said Nikobob wore the coat. He held it. Two later comparisons returned empty lists. [The selection](http://127.0.0.1:47859/#relate-combined2/107/walk) omitted that passage and every passage from the second file. Only seven of fourteen reference passages reached the writer intact. It put the white pearl in the right shoe. The full-input answer reversed the order in which Inga recovered the shoes.

On [the follow-up](http://127.0.0.1:47859/#relate-combined2/182/walk), the small-window writer saw all six reference passages but said that Inga was vulnerable when the dagger struck. [The full-input writer](http://127.0.0.1:47859/#single-combined2/17/walk) largely repeated the first answer. Its prompt began with the follow-up and ended with its own previous answer. The smaller prompt also repeated the current request at the end. The comparison tests the two complete methods. It cannot isolate the effect of window size alone.

Each full comparison requested 131,072 tokens of context. Each navigator call requested 4,096. Both began with 512 tokens for an answer and could retry with more when the measured input left space. The two 4K histories read all 93,367 and 66,395 original bytes respectively on the first turn. Each follow-up also read its own saved answer. Offline replay checked 725 events across six histories using the saved responses and corresponding code. The second example has the playback label `combined2` to distinguish it from an older example called `handoff`. The recorded messages and responses are unchanged.

An offline comparison also held the reading choices fixed on [ten research papers](content-papers.md). The ranking change increased complete supporting paragraphs from 11 of 16 to 12 of 16. No new answer was generated in that check.

## What happened when a comparison failed

[Inspect the later trials](http://127.0.0.1:47860/#relate-combined/1/oz). These additional local recordings include the unsuccessful attempts. They used the same two examples for development. The bundled replay below preserves the earlier six histories.

Requiring a choice on every comparison with a direct lead worked on eight previously empty comparisons in isolation. Repeating the original settings produced choices on two of those eight. With the proposed change, the [first Oz comparison](http://127.0.0.1:47860/#initial-combined2/103/walk) ran out of output space at 512 tokens and again at 1,024. The turn failed before the answer. We dropped that change.

We then tested asking only for the order of the same clues after an unusable comparison. This is an internal step. The reader still locates original words and the writer answers in ordinary language. The shorter requests produced valid choices on all nine stored examples in 57 to 123 output tokens. Replaying the failed comparison with its earlier settings and the separately recorded short response produced twelve valid references. This was a check of one component. It produced no answer.

To keep the broader retry, both reviewers had to accept both runbook turns and agree that at least one previously failed Oz answer now passed. [The runbook](http://127.0.0.1:47860/#relate-combined/146/walk) used the retry twice. [A speaker check](http://127.0.0.1:47860/#relate-combined/26/walk) had already mistaken a line in the guide for a user instruction. Reviewers disagreed on an unnecessary instruction to call `run.wait()` but both accepted the follow-up. [Oz](http://127.0.0.1:47860/#relate-combined2/110/walk) used no retries of this kind. The writer had ten of fourteen passages including all five about the exchange but reversed the shoes. On [the follow-up](http://127.0.0.1:47860/#relate-combined2/181/walk) it called the loss a theft. All six reference passages arrived. The writer saw speculation about someone carrying a shoe away and missed [the additional passage](http://127.0.0.1:47860/#relate-combined2/141/walk) saying that Nikobob thought the shoes were discarded. Both reviewers rejected both answers. They also regraded the earlier 4K and full-input controls and agreed with all eight earlier grades. The extra passages on this repeat cannot be attributed to the retry.

**The final code limits recovery to incomplete comparisons.** After ordinary output retries run out, a cut-off or blank comparison is discarded. If the group contains a direct lead and the shorter prompt fits, the navigator asks for just the ranking. It accepts only the identifiers of clues actually offered. If ranking still fails, original reading clues remain eligible. A completed empty list stays empty. Provider errors, actual budget violations and incomplete final answers still surface. Replaying the four earlier conversations against this narrower implementation reproduced all 464 events apart from timestamps. The nine isolated calls tested the shorter prompt directly. Eight reused inputs from completed empty lists, which the final code leaves alone. Only the component replay of a cut-off comparison and the automated tests exercised the decision to retry. None of the four replayed conversations needed it. The audit checks the repeated clues and output format. It accepts both archived retry policies.

## Did the speaker check see the introduction?

The opening shown in [the first check](http://127.0.0.1:47859/#relate-combined/22/walk) stopped after 400 bytes, partway through a word. The user introduced the pasted guide at byte 569. None of the eight checks across the revised runbook and later retry trial saw that sentence.

We tested three alternatives on twenty distinct marked passages from completed runs. Each experiment repeated the original check as a control. The control accepted all sixteen user directions and all four excerpts from a manual. Showing more of the opening gave the same result. Asking who should act on the words rejected all four manual excerpts but also rejected one genuine question. Explicitly mentioning questions still rejected the manual excerpts and lost two genuine questions. We kept the original check. These experiments measure individual classifications. The navigator can still preserve a direction through a separate opening or ending excerpt.

## What the code accepts

A file is background. A streamed message is one user turn. Supply a binary stream containing UTF-8 text, starting at its current position. The program reads to the end once. The caller closes the stream. This example assumes the [local model and tokenizer](content-relationships.md#run-the-navigator) are installed. Use a new database the first time.

```python
from myrmia import ContentNavigator, ContentReader, ContentTree, LocalChat
from myrmia.content_reader import ollama_tokenizer

model = "qwen4:35b-a3b-dflash2-nvfp4"

def navigator(tree):
    reader = ContentReader(tree, LocalChat(model), profile=model, window=4096)
    return ContentNavigator(reader, ollama_tokenizer(model))

with ContentTree("conversation.db") as tree:
    for path in ("docs/board.md", "docs/checks.md"):
        with open(path, "rb") as source:
            tree.append("file", path, source)
    with open("my-message.txt", "rb") as message:
        print(navigator(tree).turn_stream(message))

with ContentTree("conversation.db") as tree:
    print(navigator(tree).turn("Which guide documents that step?"))
```

Use `turn(text)` if you already have a string. Both methods store the original before asking the model. Empty, whitespace-only, interrupted and invalid UTF-8 messages leave the previous root intact. If a model call fails after the save, the user message stays in the tree. The stream itself may have advanced. Serialize turns that share a history.

With a token counter, the navigator previews up to eight times the window size in bytes for the direct path. Without one, it uses the available input allowance in bytes. Larger messages go through the reading process even if they compress exceptionally well. A long message can contain instructions inside pasted material. Myrmia tries to identify the speaker and can be wrong. Access to every byte does not guarantee correct interpretation.

## When a helper runs out of room

The navigator records incomplete calls and discards their drafts. It retries a length-limited reply with twice the allowance if it fits, up to 2,400 output tokens. If the checklist still fails, the writer gets the original selection without notes. A reader that cannot finish suggesting leads leaves a gap in the suggestions. The remaining readers and the search over all originals still run. The trace counts bytes shown to readers separately from failed batches.

For an incomplete reading of the user's own directions, the navigator rereads that part once in smaller overlapping pieces. It checks the original locations and asks who gave each direction. If a part is shorter than 128 bytes, a second reading also fails, or a required authorship check cannot finish, the turn stops with the original request saved. Provider failures, incorrect token counts and incomplete final replies remain errors. Saved text can be recovered even when the model fails to interpret it.

In an offline stress test, 104 of 216 simulated combinations completed before this change and 202 after. The additional completions cover 45 failed lead searches, 29 incomplete checklists and 24 histories containing only empty text or unavailable binary inputs with very long labels. For those histories Myrmia reports counts when the labels do not fit. All 14 cases forcing every instruction reader to fail still stopped. Failing only the first instruction reading allowed recovery in all 14. These simulations test control flow. Replaying the real replies on the 13 recorded questions above reproduced all 668 events apart from timestamps.

```sh
python3 -m unittest tests.test_relationship_audit.RecoveryTests
```

## Storage and memory checks

`python3 -m examples.content.stress` recovered every byte of a 51,511,296-byte message, all 10,000 later entries and 250 sampled ranges after reopening the database. This exercises storage only.

An offline test supplied a 679,936-byte message to a 4,096-token reader with a byte counter and empty reading suggestions. The largest string passed to the counter fell from 680,470 to 4,396 bytes. The revised string and stream paths both made 945 instruction calls and 850 reading calls with the stub. Run `python3 -m examples.content.stress --stream` to reproduce the stream check. It verifies the stored bytes, counts requests to the stub and reports peak traced Python allocations during the turn. This measurement excludes model memory, disk use and native allocations. The number of saved entries, candidate passages, searches and model calls can still grow with the history. The live comparisons use saved text in a byte stream and do not measure peak memory.

## Replay or repeat

The recorded walkthrough needs no inference. Restore into a new folder. The audit checks the original inputs, restarts, reader coverage, recorded model requests and responses, selected source ranges and final outputs. Each method continues from its own earlier response.

```sh
python3 -m examples.content.replay .benchmarks/mixed-view --combined
python3 -m examples.content.audit_relationships .benchmarks/mixed-view
python3 -m examples.content.serve .benchmarks/mixed-view --port 47859
```

For fresh model calls, run both examples in a new directory. Each starts with the full input and then runs the navigator from the same starting material. Only the saved runs carry retrospective assessments.

```sh
python3 -m examples.content.relationships .benchmarks/mixed-repeat --combined
python3 -m examples.content.audit_relationships .benchmarks/mixed-repeat
```
