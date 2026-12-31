# Does rereading smaller pieces improve the answer?

**Keep the ordinary reader.** The new reader passed three of twelve requests on substance. So did the fresh ordinary and whole-input runs. The new reader passed only the three papers, where it never split a passage. It missed a coding answer that both ordinary runs and an earlier whole-input run got right. There is no evidence here of matching whole-input quality across tasks.

[Open the 448 calls on this Mac](http://127.0.0.1:47878/#summary) · [Compare votes and coverage](deeper-results.csv) · [Read the plan](deeper.md)

## Answers

Two independent AI reviewers per request saw the original sources, request, reference and anonymous answers. Both had to agree. Complete means correct including presentation. Substance also allows a presentation mistake. The three earlier answers per request came from [Reading in Pairs](revision-results.md) and were graded again alongside the fresh answers. All attempts below count against the same twelve tasks.

| Method | New calls | Complete | Substance | Passed on substance |
|---|---:|---:|---:|---|
| W · whole input | 20 | 1 | 3 | P1 P2 P3 |
| O · ordinary | 133 | 3 | 3 | C2 P2 P3 |
| S · smaller pieces | 295 | 3 | 3 | P1 P2 P3 |
| U · earlier whole | — | 1 | 3 | P1 P2 P3 |
| V · earlier whole repeat | — | 4 | 4 | C2 P1 P2 P3 |
| B · earlier ordinary | — | 4 | 4 | C2 P1 P2 P3 |

The second table excluding any run that requested over 1,024 output tokens has exactly the same scores and passes. B1-W, C3-W and C3-V dropped out, all failures. All 36 fresh answers were present. Earlier C3-B was missing and counted as a failure. All requests were gradable. With both sets of limits, S lost C2, had no gain over both ordinary runs, and had no qualifying new evidence path. The fresh reviewers split on B1-O and C1-U. Earlier reviews both accepted C1-U. On P1, U received two presentation-only votes and V two passes, following split votes in the [last comparison](handoff-results.md). The plan counts the losses on B1-O and C1-U against advancement even though the fresh reviewers split. The CSV records both fresh votes, P for pass, T for presentation only, F for failure.

## What happened in the calls

- **Both pieces of a correction were present.** The [page plan](http://127.0.0.1:47878/#call/260) placed the example on pages 8–9. A [later message](http://127.0.0.1:47878/#call/267) swapped that section with the one on 4–5. [Ordinary](http://127.0.0.1:47878/#call/245), [smaller pieces](http://127.0.0.1:47878/#call/275) and [whole](http://127.0.0.1:47878/#call/276) all received both passages and all printed 8–9.
- **A correct explanation can be undone by an extra example.** [Ordinary Qwen](http://127.0.0.1:47878/#call/226) explained the unfinished job. [The new writer](http://127.0.0.1:47878/#call/240) also explained it but supplied a tuple of arguments and expanded it as keyword arguments. The suggested worker would fail before finishing the job.
- **The same input gave different replies.** The first requests for all 42 top-level readings were byte-for-byte identical across O and S, including temperature zero and seed 7. All 42 pairs differed in reply text. Compare [241](http://127.0.0.1:47878/#call/241) and [246](http://127.0.0.1:47878/#call/246). Text differences need not change the meaning. The two methods sent different final messages on every request. One paired run cannot separate the effect of subdivision from changes in generation.

## What the writer could see

S divided groups 65 times, adding 130 readings and 732 observations to its original 42 readings and 204 observations. The deepest path was three levels below the top. Of 107 final pieces, 52 still filled all six slots. No observations were suppressed for having over four matches. Most observations quote just a few words. We compared their exact locations with 112 author-marked passages across nine non-paper requests. The notebook's raw and usable counts matched.

| Stage | Complete | Partial | Missing |
|---|---:|---:|---:|
| S · top-level quotations | 3 | 46 | 63 |
| S · including children | 11 | 66 | 35 |
| O · text in writer prompt | 83 | 4 | 25 |
| S · text in writer prompt | 82 | 0 | 30 |

Quotations count the union of matching bytes. The writer counts an entire passage in one displayed range or recovered instruction slice. Only five of the eight newly covered quotations reached the writer in full. Four of those five were already visible to the ordinary writer. Excerpts include surrounding text and other selections, so they can supply a whole passage even when no observation quotes it. Relative to O, S gained ten complete passages and lost eleven. The separate process reviewers found no case meeting the evidence rule.

## Three published paper questions

These three pasted requests used the same QASPER training questions as the earlier comparison. This tiny subset cannot establish benchmark performance. The native answer and evidence scores are mean F1, each from zero to one. Text-only and full scores matched, as did both output-limit tables. W and U had two malformed replies apiece that scored zero. V, O, B and S had none.

| Method | Answer | Evidence |
|---|---:|---:|
| W | 0.1111 | 0.3333 |
| O | 0.3400 | 0.5000 |
| S | 0.3310 | 0.5238 |
| U | 0.1111 | 0.3333 |
| V | 0.2977 | 0.7500 |
| B | 0.3497 | 0.5619 |

The local Qwen service ran from 01:13:58 to 06:35:27 UTC on 31 December 2026. There were 745,934 input tokens, 136,090 output tokens and 48 length stops. The model was the same Ollama tag `qwen4:35b-a3b-dflash2-nvfp4` (reported metadata 57.2B) throughout. All 36 independent runs completed. The supervisor replayed the recordings and checked histories, evidence and requests before inspection. The first offline rehearsal was superseded before launch to tighten the test of duplicate selection routes. No intervention or other model supplied information during generation. See [how to reopen and check the local recordings](README.md#local-recordings).
