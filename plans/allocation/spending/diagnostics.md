# Why does a useful answer disappear?

[Allocation results](README.md) · [Protocol](../next-phase.md) · [All archival judgments](archival.json) · [Checker receipts and hashes](checker-summary.json)

For a click-through record open `.benchmarks/spending/report/diagnostics.html` in the original checkout. It links the frozen files, scripted probes and stops. The menu separates the 3B control requests from the 16 isolated checker copies.

## Follow the same answers

Two independent readers compared the 35 candidate answers in the earlier 32 starts against the original obligations. One start stopped before writing. The other 31 starts produced 31 first answers and four revisions. The readers agreed on all 24 correct and 11 incorrect candidates. Treat these as regression labels. The assignment material mentioned some known failures, including Clay, so the review was only partly blind. The archived verdicts, prompts and results remain unchanged.

* Of 24 correct candidates, 16 reached the user. Four failed evidence checks and four had unusable syntax, including one failure to account for a prior correction.
* Of 11 incorrect candidates, four reached the user, four triggered a repair, and three stopped without an actionable verdict. All four repairs carried prior criticism. Three revised answers were correct. Only one made it through review.
* All 35 checks had the relevant text and candidate in view. Availability did not guarantee use. The [Clay checker](../reliability-repeat/index.html#1/3) approved excluded prose. [Paper](../reliability-new/index.html#3/3) passed an incorrect remaining balance. [Framing](../reliability-new/index.html#2/3) identified problems but mixed rejection and approval. [The recipe](../whole-new/index.html#3/3) shows a working repair and recheck.

The [offline replay tests](../../../tests/test_final_text_records.py) exercise stored replies without an endpoint. Keep a failed check separate from a missing verdict. Accepting ambiguous approval would expose users to a different failure.

## Hold the answer constant and change the checker

The live comparison used four saved candidates, two correct and two wrong. Each pair used the same current verifier input with one extra instruction in the second template. The [frozen text](../../../benchmarks/spending/rules.md) asks the checker to check each obligation internally. The grammar stayed fixed. The sixteen calls were isolated. No repair or requested tool operation was executed. The [offline analysis](../../../benchmarks/spending/diagnose.py) verifies the sent messages and classifies each response using the original review path. A rejection's explanation also needs inspection.

| Candidate | 3B, current | 3B, extra | Qwen, current | Qwen, extra |
| --- | --- | --- | --- | --- |
| Correct delivered price, lost earlier | Requested notes | Requested notes | Approved | Approved |
| Correct release notes, delivered earlier | False rejection | Rewrote the notes | Approved | Approved |
| Wrong paper balance, approved earlier | Returned a table | Returned a table | Rejected, gave 76 | Rejected, gave 76 |
| Wrong recipe total, caught earlier | Approved | Approved | Rejected | Rejected |

The two 3B approvals each quoted the same fragment of an incorrect calculation. Five 3B responses failed to supply a decision. All eight Qwen decisions matched the labels. One rejection was misleading. With the extra instruction the recipe checker caught the format violation but incorrectly described 1,150 as the right sum. The current template identified both errors. These are repeated checks of four selected answers. They show a difference between these two configurations on these inputs. They provide no evidence here that the extra instruction improved decisions or that either model will behave the same way as a writer. Qwen's current checker also gave different answers from the archived checks. The new calls used separate processes and the current rendered messages. Neither this variability nor the change in model can isolate parameter count.

All 16 responses identified the requested model and stopped normally. Combined service time was 453 seconds with 9,964 input and 3,203 generated tokens. Loading took another 229 seconds. Token receipts include generation once. The split into visible and hidden tokens was unavailable. The 3B calls used the same checker payload settings as Qwen except for model identity. A setting sent to the adapter does not prove that both models implemented it. There was no paid service.

## What happened to the published benchmark?

We prepared [QASPER v0.3](https://huggingface.co/datasets/allenai/qasper/raw/main/qasper.py) for a development pilot. The [manifest](papers.json) pins the [archive](https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz), [evaluator](https://github.com/allenai/qasper-led-baseline/blob/afd0fb96bf78ce8cd8157639c6f6a6995e4f9089/scripts/evaluator.py), license hashes, papers, questions and exact input addresses. The data license is CC BY 4.0 and the evaluator repository uses Apache 2.0. Do not distribute source papers here. Training has 888 papers and 2,593 questions. Development has 281 papers and 1,005 questions with no shared paper IDs. Only training papers entered the 12-paper hash sample. Validation stays reserved. The [adapter](../../../benchmarks/spending/qasper.py) numbers all supplied paragraphs and captions independently of gold evidence. Image contents are unavailable. One of 21 distinct evidence strings differed in whitespace on 1707.07922. It remains unmapped. The native scorer passed 14 probes covering correct, invented, duplicate, unanswerable, empty, figure and missing predictions in both modes.

**No benchmark score.** The access controls failed before any of the 24 assigned paper windows opened. No question was replaced. The frozen direct and autonomous workflows had the same local Llama 3.2 3B model, 4,096-token context without shifting, 16 calls and 600 seconds. Sixteen full windows would bound aggregate inference at 65,536 tokens. The direct arm used temperature zero, with at most 1,800 generated tokens. Myrmia used zero for planning and 0.2 for writing with different per-turn ceilings. A scripted check exposed the mismatch. An external guard prevented an automatic pilot launch while preserving the frozen controls. The actual stop record cites unverified access or limits. The separate guard would also have blocked the pilot on generation settings if access had passed.

* On scripted copies both arms listed the same file, received the same invalid-offset error, recovered, found the July 19 correction and reopened the start. The ordinary edit request was unsupported before dispatch. Neither workflow had a shared execute-and-return path. Both edit assignments were blocked with zero sends.
* In the real read control the first source views matched. The direct worker and Myrmia planner saw the same 593-byte sample. Myrmia’s writer had a 618-byte sample and fuller instructions. Neither obtained another range. Direct returned the initial 37 as final and claimed the correction was absent. The file says 42. It used 488 tokens in one call over 4.1 seconds. Myrmia used 658 tokens to plan and 2,180 on a writer cut off at 1,516 generated tokens. The writer started a malformed read command and hit its length limit before any operation ran. The Client returned a length error after 99.9 seconds. Nothing reached a checker.
* This leaves retrieval behavior, recovery with actual model choices, equal context retention, generation limits and same-claim support unresolved. The next comparison needs a common enforced generation envelope and successful real access checks first. Preserve Answer F1, text Evidence F1 and full Evidence F1 separately. Never count absent runs as a scored pilot.

[Local tools and replay instructions](../../../benchmarks/spending/README.md)
