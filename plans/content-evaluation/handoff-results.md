# Did keeping every located phrase improve the answer?

**No version beat both ordinary answers on substance.** [Step through the 69 calls](http://127.0.0.1:47877/#summary) or [compare the votes](handoff-results.csv). I, N and X received all 201 locations for 200 observations. D repeated the ordinary prompt with matches for 167. They still missed two code tasks that had a correct answer in at least one whole-input run. Every new pass was on a paper. None of the changes passed the [predeclared checks](handoff.md). The ordinary navigator remains unchanged.

| Writer | Complete | Correct on substance | Substantive passes |
|---|---:|---:|---|
| Earlier ordinary (O) | 4 | 4 | C2, P1, P2, P3 |
| Identical prompt repeated (D) | 2 | 2 | P1, P2 |
| All located phrases (I) | 2 | 3 | P1, P2, P3 |
| Same phrases plus reader interpretations (N) | 2 | 2 | P2, P3 |
| Wider excerpts in place of notes (X) | 2 | 3 | P1, P2, P3 |
| Earlier whole input (W) | 2 | 3 | C1, P2, P3 |
| Earlier whole repeat (W2) | 3 | 3 | C2, P2, P3 |

Each row covers the same 12 requests. For complete answers I and X tied D on P1 and P2, losing C2 and P3 against O. N traded P1 for P3 against D and lost P1 and C2 against O. I and X passed P3 on substance where the reviewers split on D. Both lost C2 to O. N passed P3 and split on P1. No method passed a book or conversation task. No non-paper gain qualified. Under the 1,024-token ceiling only C3-W2 was excluded, already a failure. C3-O had no answer. Neither counts as a gain for any method. In the CSV, letters are the two independent AI judgments. P is a full pass, T a presentation error only and F a failure. The last call numbers refer to the new recording.

## Three places to look

**The missing filename.** [Reader 403](http://127.0.0.1:47876/#call/403) saw the filenames in message 5 and a correction in message 7. One note named the right file, but its quoted phrase pointed only to 7. [Writer 45](http://127.0.0.1:47877/#call/45) received original text from 7, 14 and 15. It invented a filename. [Writer 46](http://127.0.0.1:47877/#call/46) received those same excerpts plus the notes. It gave the correct filename but had no way to verify it from the excerpts. It still missed the requested page numbers. Neither earlier whole answer got the page numbers right either.

**A repeat lost a correct answer.** [Earlier call 399](http://127.0.0.1:47876/#call/399) explained why a failed submission printed an exception. [Call 39](http://127.0.0.1:47877/#call/39) omitted that explanation on the same input. [Call 41](http://127.0.0.1:47877/#call/41) restored the explanation and added an unsupported assertion about a second job. [Call 43](http://127.0.0.1:47877/#call/43) assigned a serialization thread to the wrong queue.

**One detail improved.** [Call 32](http://127.0.0.1:47877/#call/32) named the dark well water and recognized the preparations to leave. The reviewer traced this to newly visible original text. Both graders still rejected the answer, which misidentified a character and treated an intention as a completed act.

## Check the reading before the writing

In the [11 conversation histories from both studies](read-coverage.csv), 17 of 32 reading groups contained more than six entries. Qwen could return at most six observations per group and used all six slots 30 times. Quotes matched text in 73 of 208 prior entries. Of the 104 earlier user messages, 54 had no match. Other selection steps brought 37 otherwise unmatched entries to the ordinary writer, including 23 user messages. A match need not be useful, and some entries need no mention. These counts show where an observation-only approach risks losing original evidence. Run [read_coverage.py](read_coverage.py) with the same recording directory as the [original audit](findings.md).

## What was measured

This writing-only experiment used 12 previously studied requests. Each new prompt was fixed before inference, using the earlier reading and no earlier final answer. The run was unattended. All 48 new writers completed. The 69 physical calls included 21 length retries. No new request exceeded 3,856 tokens including its requested output allowance. The provider reported 175,239 input tokens and 31,192 generated tokens. Of about 74 minutes elapsed, model time was about 11 minutes and capacity waits about 49 minutes. The model files and settings matched the earlier study. All exchanges replayed exactly.

The 12 readings produced 210 observations. Ten had no location and one had two, giving 201 possible locations for the 200 located observations. The ordinary excerpts contained at least one full match for 167. The three alternatives contained all 201 locations. N also included the 200 interpretations. I and X had identical prompts on H2 and H3 because expansion reached the chosen radius limit. Those replies still differed. Both the earlier whole repeats and the O/D pair produced identical final text only on P2. A difference on one repeat cannot establish the cause.

Two fresh graders per request saw all distinct replies in random order with the originals and references. They judged identical replies once. Independent process reviews then examined the sources without grades. P1 split on both whole replies and N. One reviewer accepted the explanations while another required further evidence for specific claims. This changed both whole scores from four substantive passes in the [prior assessment](revision-results.md) to three here. D also split on P3. Both earlier and current votes are preserved. The decision protects successes from either assessment.

QASPER training scores use the published evaluator with all evidence. Means include three questions, with unparseable answers scored as missing.

| Method | Answer F1 | Evidence F1 | Missing |
|---|---:|---:|---:|
| O | 0.350 | 0.562 | 0 |
| D | 0.341 | 0.562 | 0 |
| I | 0.244 | 0.394 | 1 |
| N | 0.241 | 0.562 | 0 |
| X | 0.245 | 0.444 | 1 |
| W | 0.111 | 0.333 | 2 |
| W2 | 0.298 | 0.750 | 0 |
