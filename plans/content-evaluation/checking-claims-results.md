# Did going back to the source help?

**We kept the ordinary reader.** Qwen with access to the whole tree earned 65.3% of required parts. The same checks restricted to the writer’s existing excerpts also earned 65.3%. Qwen with the full input averaged 69.8%. The new method left the first answer untouched on eleven of twelve requests. It did better than whole input on complete answers, largely because it solved the three paper requests in the requested format. It missed three book details and a coding detail that both whole attempts got right.

[Start with a user request](http://127.0.0.1:47884/#case/b3) · [All 481 calls](http://127.0.0.1:47884/#summary) · [What we planned](checking-claims.md) · [Every vote](claim-votes.csv) · [Every quote location](claim-locations.csv)

## Three places to look

1. [The two books](http://127.0.0.1:47884/#case/b3) filled 105,436 tokens with the job instructions, plus 23 for the chat template. [One reader](http://127.0.0.1:47884/#call/394) found Glinda asking Mombi to reverse the spell. [Another](http://127.0.0.1:47884/#call/409) found the retelling crediting a kind sorceress. Both marked the words as directly relevant. At [call 445](http://127.0.0.1:47884/#call/445), Qwen confused Glinda undoing Jellia’s disguise with reversing the spell on Tip. It kept Mombi’s consent but dropped Glinda’s request. The [last comparison](http://127.0.0.1:47884/#call/447) returned an empty list. No final ranking distinguished the survivors. The ordinary selection then favored later material. Neither clue reached [the writer](http://127.0.0.1:47884/#call/448). It credited Glinda. The [planner](http://127.0.0.1:47884/#call/450) asked for no checks.
2. [Four berries or six?](http://127.0.0.1:47884/#call/68) The checker copied three exact quotes, including “Better take six”. It named entry 7. This was the seventh excerpt, from the second book. The code rejected the entire finding. Across both branches Qwen copied all 47 quotes exactly. Each occurred once in its displayed excerpts. It gave 23 wrong entry numbers, 19 matching excerpt position. The [later calculation](claim_locations.py) locates these words independently. It does not change any result.
3. [A code rewrite](http://127.0.0.1:47884/#call/109) correctly identified one exception but still gave the wrong relative path. The [restricted rewrite](http://127.0.0.1:47884/#call/119) gained the very same part. There is no evidence here that opening additional sources caused the gain.

## Results

The methods share earlier work. B and A used the same writing prompt. G and R also shared the planning step. The whole-input attempts U and V used the full prompt independently. Each request carries equal weight. Complete includes presentation. Substance allows a presentation error. Extra counts answers where either grader found an additional unsupported claim.

| Method | Required parts | Complete | Substance | Extra |
| --- | ---: | ---: | ---: | ---: |
| G, check the full tree | 65.28% | 4/12 | 4/12 | 7/12 |
| R, check existing excerpts | 65.28% | 4/12 | 4/12 | 7/12 |
| B, ordinary writer | 63.19% | 4/12 | 4/12 | 7/12 |
| A, second draft | 63.89% | 4/12 | 4/12 | 6/12 |
| Longer draft | 65.97% | 4/12 | 4/12 | 6/12 |
| U and V, whole input | 69.79% | 4/24 | 6/24 | 16/24 |

| Mean required parts | B | A | G and R, each | Whole |
| --- | ---: | ---: | ---: | ---: |
| Pasted QASPER papers | 100.0% | 100.0% | 100.0% | 66.7% |
| Oz books | 27.8% | 38.9% | 27.8% | 83.3% |
| Python modules | 55.6% | 55.6% | 63.9% | 69.4% |
| Authored conversations | 69.4% | 61.1% | 69.4% | 59.7% |

The difference in required parts between G and whole input was −4.51 percentage points. Resampling requests within family gave a 95% interval from −20.14 to +12.50 points. Intervals for complete and substantive success were −4.17 to +37.50 and −12.50 to +29.17. These describe this small sample. The full-input and short-window readers both made substantive errors. Neither completely solved any book request.

Against B, G gained 2.08 points on required parts with a paired interval of 0 to +6.25. Against the longer draft it lost 0.69 points with an interval of −6.25 to +4.17. It gained C1 part 2, lost B1 part 1 and made one more unsupported addition on B1. Against R the difference and both interval endpoints were zero. Complete and substantive differences and intervals were zero against all three short comparisons.

The repeated whole-input successes lost by G were [Pipt's time saving](http://127.0.0.1:47884/#compare/b1), [what the Great Book omitted](http://127.0.0.1:47884/#compare/b2), [who reversed the spell](http://127.0.0.1:47884/#compare/b3) and [the email attachment iterator](http://127.0.0.1:47884/#compare/c3). B missed all four too. Only C1 part 2 improved over B. G and R received identical part grades on every request.

The published QASPER evaluator gave G, R and B mean answer and evidence F1 of 0.344 and 0.222. A scored 0.353 and 0.222. U and V together averaged 0.039 and 0.000. Both settings of the official evaluator agreed. Both whole-input attempts wrapped JSON in Markdown on the first two papers. The evaluator counted those four predictions as missing. Human-readable content and exact answer overlap can also differ. The anonymous readers accepted longer explanations and supported alternative evidence. These are three training examples, not a benchmark-wide score.

## What ran

Qwen alone received the frozen jobs. The 4,096-token branch G made 430 calls. R replayed 417 shared calls and made 14 additional calls. U and V used 131,072 tokens of context and made 19 and 18 calls. Across 481 physical calls the provider reported 1,882,820 input tokens and 115,105 output tokens. All 43 length cutoffs were retried. All 48 conversations finished. Only C2-U used an attempt above 1,024 output tokens. Scoring it as a failure reduced whole-input parts to 67.01%, still ahead of G. No one intervened or inspected the run during operation. The records, model receipts, original bytes, history and notebook replay passed.

Ten of twelve plans were empty. These were finished one-token replies. On the two remaining requests G validated three findings and rejected eight. R validated eight and rejected three. None were marked unresolved. All three validated G findings fit. Two validated R findings did not fit. G used one rewrite and eleven fallbacks. R used two rewrites and ten fallbacks.

Twenty-four fresh AI graders each saw one shuffled packet. Identical replies appeared once in a packet. Their grades were locked before decoding. They agreed on all overall marks. Part votes split on B2-U part 3 and P1-V part 2. Extra votes split on C1-B and C1-A. A part required both votes. The [scoring code](claim_scores.py) gives every paired difference, vote and sensitivity check from the public files.

Twelve more fresh reviewers each inspected two requests without seeing grades. Two independent reviewers traced each request back to its calls and original text. **No gain or loss met the rule for attributing a change to new evidence.** G preserved all successes shared by B and both whole attempts. The [decision rule](checking-claims.md#judge-once) also required improvement over the restricted checks and longer draft, among other conditions. We did not advance. The browser test checked 481 calls, 779 ranges, twelve sets of originals and 72 answer slots.

From this directory run `python3 -B claim_scores.py claim-votes.csv claim-counts.json`. To rebuild the location table on this Mac run `python3 -B claim_locations.py ../../.benchmarks/content-lab/relationships/claims`. The archived run and the local feedback store stay separate on the recording Mac. In `.benchmarks/content-lab/relationships`, use `Open Source Checks.command` to open the [walkthrough](report/claims.py). The [browser test](report/check_claims.py) uses a disposable feedback store and a simulated reply to a visitor question.
