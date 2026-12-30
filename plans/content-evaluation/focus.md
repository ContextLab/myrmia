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

Run the model-free prompt tests with `python3 plans/content-evaluation/test_focus.py`. The study Mac keeps the detailed protocol, replay checks and large local input recordings under `.benchmarks/content-lab/relationships/focus` and the sufficiency readings under `pages` alongside it.
