# What survived the shorter window?

**We still cannot say Myrmia matches whole-input quality.** A larger share of Myrmia’s answers was fully correct (12/40 versus 14/60), but it met a smaller share of the requirements on average (66.25% versus 69.44%). The same prompt could produce very different answers. Neither method produced a fully correct answer on any of the five Oz comparisons.

[Explore the 1,351 calls on the recording Mac](http://127.0.0.1:47880/#summary) · [Read the plan](fresh.md) · [Check both votes](fresh-votes.csv) · [Trace the calls](fresh-calls.csv) · [Check original passages](fresh-passages.csv)

## Three calls worth opening

* [A successful correction](http://127.0.0.1:47880/#call/621). A customer arrives at 3:20 on Friday with a replacement print. Both Myrmia writers applied the changed cutoff and promised the replacement by one on Saturday. The [whole-input answer](http://127.0.0.1:47880/#call/631) described a three o'clock cutoff, then treated 3:20 as early enough for same-day service.
* [The right rule, the wrong sound](http://127.0.0.1:47880/#call/146). Turning a dial changes the display. Kit’s story keeps playing. The brass button plays a sound from the active story. Both writers had all the relevant passages, explained that Kit was still on air, then played Viv's lane rope instead of Kit's scraper. All three whole answers got this part right.
* [A clue that disappeared](http://127.0.0.1:47880/#call/529). Qwen found the passage that explains why Inga can row. The [last ranking](http://127.0.0.1:47880/#call/540) kept that clue, eighth. The [writer](http://127.0.0.1:47880/#call/541) never saw the Blue Pearl. It attributed the boat's movement to rightful ownership. The other short reading [found the same explanation](http://127.0.0.1:47880/#call/494) and [lost it too](http://127.0.0.1:47880/#call/507). All three whole answers passed this part.

Choose **User request** to see the original, **Next** to follow the actual calls, or **Answers and grades** to compare the five attempts. Use **Note or question** on a step to leave a saved comment or ask local Qwen about the recording. Questions are separate from the study. The explanation can omit the middle of a long message. The original is available in full.

## Twenty requests, five attempts each

Qwen saw each request in three whole attempts with 131,072 tokens available and two Myrmia attempts with 4,096 per call. U, V and W denote whole attempts. B and O denote Myrmia. The same seed and settings can still produce different replies. Two independent AI reviewers saw the complete inputs and shuffled anonymous replies after closure. They had to agree for credit. The 40 review packets, two per request, were graded and locked before 20 separate reviews of how the replies arose.

| Measure | Myrmia | Whole | Myrmia minus whole | 95% interval in points |
|---|---:|---:|---:|---:|
| Required parts, equal weight per request | 66.25% | 69.44% | −3.19 | −16.04 to +11.46 |
| Complete answer | 12/40 | 14/60 | +6.67 | −7.50 to +21.67 |
| Correct except possibly presentation | 13/40 | 16/60 | +5.83 | −10.83 to +25.00 |

Each interval resamples the twenty requests within family, keeping their attempts together. All include both gains and losses. These are diagnostic results from a small set. The 59 parts and 100 attempts are dependent. The two reviewers disagreed on two overall judgments and ten part judgments. No request was excluded. One whole attempt on C3 ended at [2,048 output tokens](http://127.0.0.1:47880/#call/579) after two earlier cutoffs and counts as missing. In a separate stress test, counting all five attempts that requested over 1,024 tokens on any call as failures changed the part difference to +2.36 points. All five were whole attempts. Neither answer-level result changed.

| Inputs | Myrmia parts | Whole parts | Myrmia complete | Whole complete |
|---|---:|---:|---:|---:|
| Pasted papers | 75.0% | 80.0% | 5/10 | 9/15 |
| Oz books | 47.5% | 45.6% | 0/10 | 0/15 |
| Python modules | 70.0% | 66.7% | 2/10 | 2/15 |
| Authored conversations | 72.5% | 85.6% | 5/10 | 3/15 |

Whole attempts U, V and W each met about 69% of requirements (69.58%, 69.17%, 69.58%). They answered 5, 3 and 6 requests completely. Compared with the mean of their two peers their complete rates differed by +2.5, −12.5 and +10 points. B and O met 67.50% and 65.00% of requirements and answered 7 and 5 requests completely.

These are new questions, with some previously used sources. Two Oz pairs were pasted into the request. [B5](http://127.0.0.1:47880/#case/b5) supplied all chapters of two books. Its actual full message used 99,411 tokens. The five conversations were written independently for this comparison. Genuine conversations and new confirmation tasks remain necessary.

## Where information was lost

The exact question reached all 40 short writers. We checked the saved writer messages against the originals at their recorded UTF-8 byte positions. Each non-paper request had two to four requirements with short supporting passages chosen before the study. Of 95 marked passages, 67 reached B intact, four arrived in part and 24 were missing. For O the counts were 65, five and 25. The [location table](fresh-passages.csv) uses a zero-based start and an excluded end. Complete means one original range or recovered direction slice included the entire marked passage. Other text could convey the same fact.

The separate process reviewers judged the evidence and directions sufficient in 100 of 118 short part attempts. In 26 of those 100, the answer still missed the requirement. Both short attempts missed four parts that at least two whole attempts passed. Two are the sound (H1 part 2) and rowing (B3 part 4) examples above. The other two show why it helps to inspect the exact question.

* [C2](http://127.0.0.1:47880/#call/354) asked why a Python diff appeared for the same dictionary and why the next output stuck to the last line. Both Myrmia answers supplied useful fixes. Both graders also required explaining why the explicit line terminator governed control lines only. B left that implicit (part 3). [O](http://127.0.0.1:47880/#call/382) also pictured the wrong ending. The user did not explicitly name that requirement. Both writers were judged to have enough evidence on that part.
* [H5](http://127.0.0.1:47880/#call/1342) asked who should receive eight signed prints. B’s [reader](http://127.0.0.1:47880/#call/1337) found the revised rule. Its writer never received it. [O](http://127.0.0.1:47880/#call/1351) saw it and reserved the artist's copy but started counting from the wrong chair. Both skipped Tom and Dev (part 3). B also skipped Inez.

The reverse pattern occurred on eight parts, with both short attempts passing and at most one whole attempt passing. Those parts were P2 (1 and 2), C2 (1 and 2), B3 (1), H3 (4) and B5 (2 and 3). Both short answers also passed on substance on P2 where no whole attempt did. Both short answers were fully correct on H3 and H4. None of the six whole attempts passed those requests. These flags are leads to investigate. They do not establish an effect.

## Five published questions

These five QASPER training questions use the pinned evaluator. Mean F1 ranges from zero to one. The native evaluator scores the exact submitted format. Human-readable substance and native scores can differ. No answer was repaired.

| Attempt | Answer F1 | Evidence F1 | Text-only evidence F1 | Missing native prediction |
|---|---:|---:|---:|---:|
| U | 0.0597 | 0.1790 | 0.1790 | 1 |
| V | 0.0361 | 0.1011 | 0.1011 | 1 |
| W | 0.0597 | 0.1790 | 0.1790 | 0 |
| B | 0.2805 | 0.3800 | 0.4333 | 0 |
| O | 0.0669 | 0.3000 | 0.3333 | 0 |

Text-only answer scores matched the full scores. The two output allowance tables matched here. No benchmark-wide conclusion follows from five questions.

## Recording checks

The full comparison used only the local Ollama tag `qwen4:35b-a3b-dflash2-nvfp4` with reported parameter size 57.2B, thinking off, temperature zero and seed 7. The model batch ran from 10:13:24 UTC on 31 December 2026 until 00:10:25 UTC on 1 January 2027. Nobody inspected or guided the work during the run. The supervisor verified and replayed the calls before exit. The 1,351 calls used 4,484,299 input and 317,637 output tokens with 112 length stops. Qwen received one message per call. Myrmia handled file reads and storage. No answer key entered a model request.

The browser check verified every call, 5,132 displayed byte ranges, 20 originals and 100 answer slots. It tested notes and simulated visitor replies with a disposable store. On the recording Mac use `Open Longer Requests.command` in `.benchmarks/content-lab/relationships`. [Reproduce the scores and open the report](fresh.md#reproduce-the-checks). The private recordings, sources, answer keys and visitor feedback remain local.
