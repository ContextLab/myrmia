# What stopped the third reader?

[Plan](plan.md) · [Controlled observations](controls.json) · [Original run](../isolated-worker/README.md#what-the-caller-got)

**The local follow-up allowance ran out.** The original live Qwen run ended after five of sixteen calls. The reader had already spent its one extra call correcting a malformed command. The next note request contained the right number, but Myrmia never published it or delivered an answer.

## Keeping the first five replies fixed

An offline worker returned the original five public replies in order. The default client sent the same five payloads after normalizing generated run IDs. The second client used the shared pool. It assigned the same work, but all five prompts changed. Pooling also changes communication and planning instructions.

Both clients rejected the extra text after the notes command on call 4. The pooled reader had six optional calls before the correction, then five when it proposed following the note request on call 5. The pool funded call 6. Only after its matching reply did Myrmia publish the note. Four optional calls remained then. The run reached the reviewer and stopped with four calls uncommitted.

Calls 6 through 12 received the placeholder “End of simulated history.” This deliberately produces an unusable review. The experiment establishes the mechanism for borrowing another call. It cannot tell us which response a live model would have given, or whether pooling improves accuracy.

## How much work did a larger section remove?

Using scripted answers and a fixed plan, both allowance settings produced these counts. Each route also sent a planning request, a writer request and a review request. We checked every passage against the file bytes and verified complete coverage. Both larger readers received the entire file in their initial messages. Both the writer and reviewer saw the original prompt and final reader summary. The reviewer also saw the writer’s exact draft. The writer received MYRMIA and LOOKUP directions. The reviewer received MYRMIA directions alone. Neither received native function definitions. A larger reader can still lose evidence in its summary.

| Source | Section limit in bytes | Section calls | Merge calls | Total calls |
| --- | ---: | ---: | ---: | ---: |
| Library reports | 12,000 | 6 | 1 | 10 |
| Library reports | 96,000 | 1 | 0 | 4 |
| QASPER training paper 1806.11322 | 12,000 | 8 | 3 | 14 |
| QASPER training paper 1806.11322 | 96,000 | 1 | 0 | 4 |

These are counts under controlled replies. They provide no accuracy, token savings or time estimate. The source hierarchy and local window checks remain in force.

Run `python -m unittest tests.test_reader_capacity tests.test_shared_pool` for the offline controls. On the collection machine, `python -m benchmarks.long_papers.reader_capacity` also verifies the private recording and pinned training data and reproduces the JSON. No inference is required. The caller now distinguishes an absent offer, a spent local allowance and a refusal by the pool. Older errors remain readable. No defaults changed.
