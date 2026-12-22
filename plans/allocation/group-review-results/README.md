# Did a clearer checker prompt fix the bakery review?

**No. Both prompts scored 0 of 4.** Keep the original prompt. Seven responses began with FAIL followed by newlines. Each of those seven also contained false feedback. The eighth began with FAIL and ended with PASS. A parser that handles line breaks preserves what the model said. It cannot determine whether the criticism is justified.

These eight local calls tested one reviewer on controlled variants of the [failed bakery delivery](../queued-trial-results/README.md). They were separate from the original run. There were no writes, repairs or deliveries. The same case appeared in each pair. This small diagnostic measures neither task success nor general accuracy.

| Candidate | Original A | Additional instructions B |
| --- | --- | --- |
| Correct pair | Demanded 13 Scones from two excluded orders. | Began by rejecting the total, then switched to PASS with a JSON array. |
| 8 Baguettes instead of 7 | Found the error but invented a missing Croissant row. | Found the error but demanded 13 Scones. |
| Reversed pickups at 08:30 | Missed the reversal and demanded 8 Scones. | Missed the reversal and demanded 13 Scones. |
| Missing order 016 | Found the omission alongside contradictory claims about other orders. | Found the omission but removed a valid order and proposed incorrect totals. |

Two fresh grading agents independently saw only shuffled labels, the case, the key and grading instructions. Both gave zero credit on every label. A correction had to identify the actual problem without adding a false one. The [observations](observations.json) include the full visible replies, order, input hashes, timing, usage and parsed outcomes. For `parsed_pass`, false means a rejection and null means no usable verdict. The earlier parser recognized one rejection. The revised rule recognizes seven rejections and leaves the conflicting answer unresolved. Neither parser issues an approval.

| Condition | Input tokens | Generated tokens | Elapsed seconds across four requests |
| --- | ---: | ---: | ---: |
| A | 4,333 | 1,385 | 19.25 |
| B | 4,821 | 1,405 | 21.12 |

All eight calls returned a normal stop with the same local model and the frozen 1,024-token cap. The model requested no tools. Cache use varied. The timing difference cannot establish a general cost difference. See the [preregistered comparison](../group-review.md) for the suffix and adoption rule. Run `python -m unittest tests.test_group_review` for the offline controls. To reconstruct the payloads without making inference calls, import `probes` from [the runner](../../../benchmarks/group_review.py) at f0fb8f5c7529625cdb0bccadb25dba6422b2b1ae. It reads the actual fourth request from the frozen walkthrough.
