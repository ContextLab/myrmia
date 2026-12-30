# Can two focused readings help a writer?

Ask the same model to turn the request into two questions. Give each question to a reader along with the user's request and the original excerpts. Let the writer read both reports and check them against the same excerpts. The model can decline to split a request. It then answers directly.

Compare three ways of writing from the same 32 recorded inputs. One writer works alone. Another gets two reports, each about the entire request. A third gets two reports focused on the model's questions. The test uses the [earlier free responses](../../docs/content-stream.md#can-myrmia-match-the-same-model-given-everything) for context. It isolates work after retrieval. It cannot demonstrate that Myrmia matches the quality of whole input on new tasks.

## Why test writing?

The earlier reader visited all the material. Of 526 findings it called directly relevant, 501 matched words in the original. At least one matching span for 417 reached the writer intact. This counts suggestions, including repeats. Matching ignores punctuation and case. Many passages still fell outside those matches.

Two new independent AI readers per item inspected the exact earlier writer message, originals and prior reference. They saw no replies or grades. They assessed whether the message supported a complete answer without relying on outside facts. The final column uses the original two graders' judgments on substance.

| Source | Both found enough | Both found a gap | Split | Failed despite enough |
| --- | ---: | ---: | ---: | ---: |
| Two Oz books | 8 | 0 | 0 | 8 |
| Python modules | 1 | 6 | 1 | 1 |
| Conversation history | 4 | 4 | 0 | 4 |
| Papers pasted into the request | 8 | 0 | 0 | 1 |
| Total | 21 | 10 | 1 | 14 |

The [case table](sufficiency.csv) shows both votes. In it, 1 means both original judges passed the answer on substance and 0 means they did not. The 21 gap reports included 15 distinct quotations across 11 cases. Each appeared in a passage the model read earlier and was absent verbatim from the final input. A writer can sometimes infer the answer anyway. Both versions passed a code case where both new readers judged the excerpt insufficient. Both readers found sufficient support on the [spell](http://127.0.0.1:47871/#relate-b6/49/walk) and the [museum](http://127.0.0.1:47871/#relate-h6/63/walk), despite omitted confirmation. Those were the two earlier losses to whole input on substance. The judgments do not establish why the answers failed.

## What changes

An [earlier division of work](../../docs/content-stream.md#two-changes-we-rejected) lost correct information during assembly. Here each answering call keeps all the selected excerpts. The planner sees only the goal, including any incidental text retained when recovering a request longer than the window. Compare the [prompts and decision rules](focus.py). No example, grade, human-selected subquestion or original answer goes to the model. The host handles budgets, logging and storage. The prototype leaves conversation history unchanged.

The new calls use Qwen at 4,096 tokens, with up to 256 generated for planning, 120 per report and 1,024 for writing. All three methods share the same writer instructions. An incomplete report leaves an empty space. A missing final answer fails. A declined or invalid plan shares the direct answer across all three methods. Repeating the general question with the same seed can produce identical reports. Focusing also changes prompt diversity. A single run cannot isolate the cause of a difference.

Freeze the comparison before dispatch and inspect only after the entire batch exits and replays. Give two fresh judges each original, reference and shuffled set of unique replies. Keep the plan and methods hidden. Check all workers separately before decoding grades. Both judges must agree to award a pass. For advancement, protect even a whole-input success credited by one judge. A new supported gain requires both judges to fail both comparison methods. Count full passes, substance including presentation-only errors, every prior whole-input success lost, and whether gains occurred where both short reports actually supplied supported evidence. The older ordinary and whole responses used a previous Ollama runtime and different output allowances. A promising result still requires a fresh end-to-end test with new requests and same-runtime controls.

Run the model-free prompt tests with `python3 plans/content-evaluation/test_focus.py`. The study Mac keeps the detailed protocol, replay checks and large local input recordings under `.benchmarks/content-lab/relationships/focusboot` and the sufficiency readings under `pages` alongside it.

## What happened

[Open the recordings](http://127.0.0.1:47875/#summary). The planner returned `[]` on 29 of 32 requests. In those 29 cases the three methods shared one direct answer and its grades. The only splits were [H8](http://127.0.0.1:47875/#call/29), [C8](http://127.0.0.1:47875/#call/59) and [B3](http://127.0.0.1:47875/#call/67). None passed in any new condition. We rejected this design. Three splits tell us little about how well two good questions could work.

| Method | Complete | Correct substance | Books | Code | History | Papers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 0 | 6 | 0 | 0 | 0 | 6 |
| General readers | 0 | 6 | 0 | 0 | 0 | 6 |
| Focused readers | 0 | 6 | 0 | 0 | 0 | 6 |
| Earlier Myrmia | 8 | 9 | 1 | 1 | 0 | 7 |
| Earlier whole | 7 | 11 | 1 | 2 | 1 | 7 |

Family columns count substance out of eight. The [case table](focus-results.csv) preserves both independent votes. P means complete, T means a presentation issue only and F means failed. Both judges had to accept an answer. Only B4 for earlier Myrmia split on substance. Identical replies within a request were graded once by each judge. The same two judges per request also read the earlier answers with labels hidden. Differences from the [original scores](../../docs/content-stream.md#can-myrmia-match-the-same-model-given-everything) reflect different judgments of unchanged answers. The older controls used Ollama 0.40.25 and could retry with more output space. No causal comparison with them is possible here.

* All six new substantive successes wrapped JSON in Markdown. P8 also added an explanation. We scored the actual text. No answer was repaired. The new methods had no wins over either earlier recording on either measure.
* On the 21 earlier inputs judged sufficient, substance totals were 6 for each new method, 8 for earlier Myrmia and 10 for whole. On the ten judged insufficient they were 0, 1 and 1. No answer passed on the disputed input. All six new successes came from direct answers reused after an empty plan.
* A separate reviewer per case assessed the process without grades. On H8 the questions partly covered the request. B3 guessed the wrong books and C8 introduced assumptions about the environment. Five of 12 reports ran out of space. No report earned the reviewer’s full support. Both focused reports on B3 and both general reports on C8 were omitted. Those writers got exactly the direct prompt and returned different text despite fixed settings. The provider reported different numbers of cached tokens on those repeated prompts. General readers came first on all three splits. We cannot infer that the cache or the ordering caused any differences. Four of 38 writers reached their limit, the direct writer on C7 and all three writers on C8. None of those four supplied an answer.

### Where whole input did better

On substance the new methods lost B6, C1, C8, H6 and P2. For complete answers the losses also included P5 and P8. We also protect C5 because of a previous disagreement. Both new judges rejected that whole answer.

* [B6](http://127.0.0.1:47875/#case/b6) gave the spell's steps in the wrong order. [H6](http://127.0.0.1:47875/#case/h6) selected a teaching copy and missed a later change of exhibit. Both planners returned empty lists.
* [C1](http://127.0.0.1:47875/#case/c1) described uppercasing but returned a lowercase value. [C5](http://127.0.0.1:47875/#case/c5) gave an incorrect numeric return as well as the exception. [C8](http://127.0.0.1:47875/#case/c8) never finished.
* [P2](http://127.0.0.1:47875/#case/p2) turned a potential conflict into a requirement. [P5](http://127.0.0.1:47875/#case/p5) and [P8](http://127.0.0.1:47875/#case/p8) failed the requested presentation.

The completed run used Ollama 0.40.26 and the same local Qwen files, seed 7, temperature zero and thinking off. After closure all 82 calls replayed from recordings. The provider counted 130,845 input tokens, exactly 23 extra per call over local measurements, and 17,648 output tokens. Inference took about seven minutes. The separate local archive is `focusboot`. The incomplete attempts in `focus` and `focusspace` are excluded. No one inspected replies or directed the model during the batch.
