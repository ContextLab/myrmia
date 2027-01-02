# What changed when Myrmia checked its own drafts?

**One conversation improved. The books are still hard.** Checking drafts against the originals earned 71.5% of required parts on twelve development requests. Giving Qwen everything at once averaged 70.1%. The entire gain over the first draft came from correcting the order of two print shops. The same correction worked using only the excerpts the writer already had. On books the short reader scored 38.9% against 88.9% for whole input. Neither new method qualifies for confirmation.

[Open the recording on this Mac](http://127.0.0.1:47885/#summary) · [Read the plan](source-decisions.md) · [Inspect the votes](decision-votes.csv) · [Try the readers](../../docs/content-claims.md#two-ways-to-use-the-first-reading)

## Walk through two real answers

[**Which shop comes first?**](http://127.0.0.1:47885/#case/h3) The user wants a slip explaining how to print a bookmark at two stops. In [the first draft](http://127.0.0.1:47885/#call/1770) Qwen said visitors could start at either shop, even though the writer had the corrected order. Qwen [asked about order](http://127.0.0.1:47885/#call/1773). The [fifth check](http://127.0.0.1:47885/#call/1778) copied three exact phrases from the organizer’s update. The [rewrite](http://127.0.0.1:47885/#call/1779) put Plover Press first. The [restricted check](http://127.0.0.1:47885/#compare/h3) also passed using the same list of questions. This looks like a benefit of checking a specific detail again. We cannot attribute it to finding new text.

[**Who reversed the spell?**](http://127.0.0.1:47885/#case/b3) The [first draft](http://127.0.0.1:47885/#call/1429) credited Glinda. The [planner](http://127.0.0.1:47885/#call/1432) proposed six checks. [One](http://127.0.0.1:47885/#call/1434) found a genuine passage about a different spell on the royal family of Ev. The [rewrite](http://127.0.0.1:47885/#call/1439) kept both errors. It credited Glinda in the first book and Ozma herself in the retelling.

The [other writer](http://127.0.0.1:47885/#call/1692) saw both Glinda’s request for Mombi to reverse the transformation and the retelling’s reference to a kind sorceress. It got the sorceress right. It still credited Glinda for the transformation and put the Wizard’s visit to Mombi in the wrong book. The [two whole-input replies](http://127.0.0.1:47885/#compare/b3) got both required distinctions right but made additional mistakes. Getting the evidence into a message and using it correctly remain separate problems.

## Paired results

This test reused the same [earlier inputs](checking-claims-results.md), original readings, drafts and whole-input replies. A new set of independent graders saw the eight answers anonymously. Identical answers were shown once in each packet. Two votes had to agree to pass each requirement. Each request counts equally. Complete includes the requested format. Substance allows a presentation error. Extra counts replies where either grader reported an unsupported additional claim.

| Method | Required parts | Complete | Substance | Extra |
| --- | ---: | ---: | ---: | ---: |
| C, check against all originals | 71.53% | 5/12 | 5/12 | 4/12 |
| R, check only ordinary excerpts | 70.83% | 5/12 | 5/12 | 3/12 |
| B, first draft | 65.97% | 4/12 | 4/12 | 6/12 |
| A, second draft | 63.89% | 4/12 | 4/12 | 5/12 |
| Longer draft | 65.97% | 4/12 | 4/12 | 5/12 |
| D, keep direct matches | 58.33% | 4/12 | 4/12 | 7/12 |
| T, group ordinary excerpts | 52.08% | 2/12 | 2/12 | 7/12 |
| U and V, whole input | 70.14% | 4/24 | 6/24 | 15/24 |

| Mean required parts (%) | C | R | B | A | D | T | Whole |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pasted papers | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 83.3 | 66.7 |
| Books, including one pasted request | 38.9 | 27.8 | 38.9 | 38.9 | 33.3 | 22.2 | 88.9 |
| Python modules | 55.6 | 63.9 | 55.6 | 55.6 | 55.6 | 66.7 | 69.4 |
| Authored conversations | 91.7 | 91.7 | 69.4 | 61.1 | 44.4 | 36.1 | 55.6 |

The following differences in required parts are in percentage points with paired 95% intervals. We resampled whole requests within families 20,000 times. The intervals describe the twelve development examples. They cannot resolve general parity.

| Comparison | Difference | Interval |
| --- | ---: | ---: |
| C against whole input | +1.39 | −12.85 to +17.71 |
| C against B or longer | +5.56 | 0 to +16.67 |
| C against R | +0.69 | −4.17 to +6.25 |
| D against whole input | −11.81 | −29.51 to +7.64 |
| D against B or longer | −7.64 | −22.92 to +6.25 |
| D against T | +6.25 | −2.78 to +15.97 |

Both checks produced complete answers on the three papers and conversations H1 and H3. C’s interval against whole input was +4.17 to +41.67 on complete answers and −4.17 to +37.50 on substance. For D these were −4.17 to +37.50 and −12.50 to +29.17. The full [calculation](decision_scores.py) includes every comparison, change, vote split and interval.

## Where the gap remains

Both whole attempts passed five parts that B missed. C recovered none. D recovered B1 part 1 but lost B3 part 1, which B and both whole replies passed.

* [B1](http://127.0.0.1:47885/#compare/b1) concerns a six-year remedy. C assumed the search would take six years. Starting in parallel saves the time spent searching.
* [B2](http://127.0.0.1:47885/#compare/b2) asks what the Book of Records reports about the war and what Glinda’s later investigation establishes. Both candidates missed parts 2 and 3.
* [B3](http://127.0.0.1:47885/#compare/b3) asks which account assigns responsibility and credit to whom. Both candidates missed the reversal.
* [C3](http://127.0.0.1:47885/#compare/c3) asks why an inline logo is still yielded. C gave the general rule instead of the special handling of non-root parts in a related message. Both candidates missed part 4.

C improved H3 parts 1 and 2 over B, with no other changes in passed parts. The longer draft tied B on average, gaining B1.1 and losing B1.2. C passed B1 part 2 where R split, missed C1 part 2 where R passed, and had one more unsupported answer on C2. D gained B1.1, B2.1 and C1.1 over B, losing B1.2, B3.1, C3.2 and H2.2–4. Compared with T, D gained B2.1, H1.3 and P3.1 but lost C2.2.

## How much work was shared?

The 4,096-token Qwen runs used 199 new calls with 495,747 reported input and 45,460 output tokens. There were 21 length cutoffs. All 48 conversations finished. The earlier whole-input attempts used the same model with 131,072 tokens. No intervention or inspection occurred during operation. The supervisor verified the model receipts and repeated the entire study offline. The walkthrough distinguishes physical calls from repeated steps and shows the actual conversation history and reader records.

C made 97 new calls and replayed 404 earlier ones. R made 74 and reused 404 earlier calls plus 21 from C. Qwen proposed 60 questions across all twelve requests. All quotes matched uniquely in 49 findings for C and 51 for R. This checks location only. C rejected six findings and left five unresolved. R rejected two and left seven unresolved. Of the proposed quotations, 131 of 137 in C and 124 of 127 in R had one exact location. The rest were ambiguous or absent. C packed 45 findings and R packed 49. H2’s rewrite exhausted both attempts, so C delivered the first draft. R completed all twelve rewrites.

T and D each replayed 374 earlier calls and made 14 new calls. D also replayed T’s identical writing call on P1. On the other eleven requests D earned 54.55% against T’s 47.73%. All direct matches fit. On B2 and B3 they displaced 2,491 bytes of ordinary text in total. On those two requests D earned 16.67% against zero. On the other ten it earned 66.67% against 62.50%. No fallback occurred in either branch.

## Could reviewers trace the gains?

Twelve additional fresh reviewers inspected two cases each without seeing the grades. We locked their reports before checking agreement. There was one agreement on a gain from new text and none on a loss. [D on B2](http://127.0.0.1:47885/#call/1003) explained that both Glinda’s Book of Records and her instruments were gone. [T](http://127.0.0.1:47885/#call/926) missed it. Both reviewers independently identified the same words in direct match 17. D replaced other excerpts on this request and introduced unsupported details. The result is consistent with using the added words. It does not isolate the cause.

This table counts requirements, cumulatively from left to right. Changed means the final writing input differed from the control. New means the writer of the delivered answer received previously unseen bytes inside a direct match or a packed quote. H2’s failed rewrite saw 96 such bytes. Its delivered first draft saw none. Missed requires completed replies without fallback, with both graders failing both drafts and the control on that requirement. Available means both process reviewers identified the same decisive new words, whether or not the candidate used them. Gain also requires a correct answer on that requirement and agreement on its use.

| Method and family | Parts | Changed | New | Missed | Available | Gain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| C papers | 6 | 6 | 0 | 0 | 0 | 0 |
| C books | 8 | 8 | 8 | 4 | 0 | 0 |
| C code | 11 | 11 | 7 | 3 | 0 | 0 |
| C history | 11 | 11 | 4 | 0 | 0 | 0 |
| D papers | 6 | 4 | 4 | 0 | 0 | 0 |
| D books | 8 | 8 | 8 | 4 | 3 | 1 |
| D code | 11 | 11 | 11 | 3 | 0 | 0 |
| D history | 11 | 11 | 11 | 3 | 0 | 0 |

The two-family requirement could not be met with these opportunities. The readers identified two other opportunities for D, B2 part 3 and B3 part 2. It missed both. All three opportunities came with displacement. C omitted some source bytes visible to R in ten of twelve messages that produced the delivered answers. This includes changes to the surrounding text. C and R earned 68.33% and 67.50% on those ten and tied at 87.50% on the other two. We also ruled out advancement because C had more unsupported answers than R and D lost quality. [Inspect each opportunity](decision-opportunities.csv) or run `python3 -B decision_audit.py decision-opportunities.csv`.

## How robust are the grades?

Twenty-four fresh AI graders scored the replies before the mapping was decoded. They agreed on all overall and extra marks. They split on B1-R part 2 and H2-U part 4. Among unchanged replies, the new grades added a pass to B1-B part 2 and B2-U part 3, removed one from H2-U part 4, and changed P1-V part 2 from a split to two failures. The new reviewers no longer flagged additional unsupported claims in C1-B, C1-A or H1-V. Earlier votes remain intact. This explains why historic answers have different scores across studies.

The published QASPER evaluator gave C answer and evidence F1 of 0.355 and 0.333, R 0.348 and 0.222, D 0.196 and 0.222, T 0.189 and 0.333, B 0.344 and 0.222 and A 0.353 and 0.222. Whole replies averaged 0.039 and zero. Four of the six whole replies wrapped JSON in Markdown and counted as missing. These are three training requests. The AI graders’ judgments of support and automated overlap measure different things. Only C2-U used an allowance above 1,024 output tokens. Counting it as failed reduced whole-input credit to 67.36%.

Run `python3 -B decision_scores.py decision-votes.csv claim-counts.json` from this directory to reproduce the scores. The large inputs, closed recordings and private feedback stay on the recording Mac. Use `Open First Readings.command` in `.benchmarks/content-lab/relationships`. The [browser test](report/check_decisions.py) checked 1,814 displayed steps, 3,413 original ranges, twelve sets of inputs, 96 answer slots, notes and questions. Of those steps, 1,593 display earlier calls and 22 reuse a new call. Notes use local storage on the server. A visitor question goes to Qwen separately. The test used a disposable store and a simulated reply to that question.
