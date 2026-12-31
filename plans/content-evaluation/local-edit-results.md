# Can Qwen correct one mistake without losing the rest?

**Leave the writer unchanged.** Neither attempt turned a failed reply into a passing one. Each pass rejected one proposal that cost a draft its unanimous passing grade. Either vote alone would have rejected it. Reviewers still flagged five of eight accepted changes on the first pass and seven of eleven on the repeat for weak or uncertain support, lost details or a new error.

[Step through 212 calls](http://127.0.0.1:47879/#summary) · [Read the original plan](local-edit.md) · [Examine the votes and edit checks](local-edit-results.csv)

## What happened

| Answer | Complete | Correct on substance |
|---|---:|---:|
| Original Myrmia draft | 11 | 12 |
| First proposal before checking | 10 | 11 |
| First checked answer | 11 | 12 |
| Repeat proposal before checking | 10 | 11 |
| Repeat checked answer | 11 | 12 |
| Earlier whole input | 7 | 12 |

All 44 requests counted. **The equal totals hide four differences.** On substance, only the whole input passed [the spell](http://127.0.0.1:47879/#case/ab6) and [the museum](http://127.0.0.1:47879/#case/ah6). Ordinary and checked Myrmia both beat whole input on [the piglet](http://127.0.0.1:47879/#case/bb1) and [the queue](http://127.0.0.1:47879/#case/bc2). In the earlier 32 requests, Myrmia passed 8 against 10 with everything. In the later 12 those counts were 4 against 2. The same model weights produced all three sets of answers. These reused requests and four disagreements do not establish equal quality. Earlier grades still stand.

In the 14 initially failed requests where two earlier reviewers found enough evidence, Myrmia passed zero, even with the proposed changes. The whole answers passed two. Both passes proposed 12 valid edits in this group. Four and five were accepted respectively.

- [The pipe](http://127.0.0.1:47879/#call/91) shows why an accurate fix may leave a failed answer. Qwen corrected what happens when a pipe cannot rewind. Elsewhere the answer still promised a return value for the operation that raises an exception. [The repeat](http://127.0.0.1:47879/#call/120) had the same problem.
- [The theater cue](http://127.0.0.1:47879/#call/4) moved an erroneous extra cue from “knows” to the first “like.” The draft already included the correct cue on the second “like.” Qwen favored this wrong change in both orders and [did it again](http://127.0.0.1:47879/#call/211).
- [The page swap](http://127.0.0.1:47879/#call/15) moved an example from 8–9 to 4–5. Both proposals instead chose 6–7. The first check changed preferences when the alternatives switched places. The repeat preferred the draft in both orders. Qwen kept 8–9 both times.
- [The citation](http://127.0.0.1:47879/#call/40) is one case where the safeguard helped. Both passes tried to add an irrelevant citation to a correct paper answer. Both rejected the change. One grader would have failed each proposal. This was the sole loss of a fresh consensus pass before checking.

## Where did checking help?

Each row covers eleven requests. Scores give complete passes followed by passes on substance. Both rounds had identical scores within each family. Proposals before checking lost AP8 in both attempts. The checks prevented that loss and kept all other consensus passes. Neither proposals nor checked answers had any paired gains on either measure.

| Input | Original and checked | Proposal | Earlier whole |
|---|---:|---:|---:|
| Books | 1 / 1 | 1 / 1 | 1 / 1 |
| Code | 2 / 2 | 2 / 2 | 1 / 1 |
| History | 0 / 0 | 0 / 0 | 1 / 1 |
| Pasted papers | 8 / 9 | 7 / 8 | 4 / 9 |

**Every accepted change to a conversation answer raised concerns.** Here each pair gives the first pass followed by the repeat. Some proposals and defects recur across passes.

| Input | Valid | Abstained | Used | Flagged and used | Flagged and rejected |
|---|---:|---:|---:|---:|---:|
| Books | 10 / 10 | 7 / 5 | 1 / 3 | 0 / 2 | 3 / 4 |
| Code | 5 / 8 | 2 / 3 | 2 / 3 | 0 / 1 | 3 / 4 |
| History | 10 / 10 | 1 / 4 | 5 / 4 | 5 / 4 | 5 / 6 |
| Pasted papers | 5 / 5 | 1 / 0 | 0 / 1 | 0 / 0 | 2 / 3 |

## Which changes made it through?

| Outcome | First | Repeat |
|---|---:|---:|
| Missing draft | 1 | 1 |
| No change requested | 9 | 6 |
| Invalid change or no unique location | 4 | 4 |
| Valid changes put to both votes | 30 | 33 |
| At least one abstention | 11 | 12 |
| Preference changed with order | 7 | 6 |
| Original preferred twice | 4 | 4 |
| Change preferred twice and used | 8 | 11 |
| Flagged among valid proposals | 18 | 24 |
| Flagged and rejected | 13 | 17 |
| Flagged and accepted | 5 | 7 |

Fourteen ordinary drafts had at least one positive complete grade and fifteen had a positive substantive grade across reviews. Both checks avoided changing three protected replies to versions lacking consensus (AB5, AP8 and BP1). All checked answers kept every original consensus pass. This does not mean every change was sound. On [BB1](http://127.0.0.1:47879/#call/131), both graders passed the revised answer. A different reader found the broader claim about Dorothy’s reaction ambiguous. The [plan](local-edit.md) treats that uncertainty as a reason to reject the procedure after the run. It did not affect Qwen’s votes.

The two fresh readers split on BP1 in every method, on AP8 in both proposals and on AB8 in the repeated proposal and its checked answer. Including earlier votes, ordinary judgments have varied on AB4, AB5, AP7, BB1 and BP1. All requests were gradable. The two passes kept identical final text for 34 of the 43 drafts. No non-paper repair met all requirements for a newly passing answer on either pass.

## Reading the evidence

Each case starts with A for the earlier 32 requests or B for the later 12. The second letter means Oz books, code, conversation history or a paper (B, C, H or P). Both started from the original draft. No edits carried over. Each change had to locate one unique span, fit the limits and win two comparisons with the order reversed.

In the [table](local-edit-results.csv), O and W are earlier ordinary and whole answers. E is the proposal applied without the vote. C is the answer after both votes. E keeps every valid proposal, including one rejected by the vote. C keeps the draft after a rejection. Both keep the draft when there was no valid proposal. For AC7 no draft existed. Both passes recorded a failure without calling Qwen. Two fresh AI readers saw every unique answer once under shuffled labels with the full originals. P means complete, T means only a formatting mistake, F means a substantive failure or missing reply. Earlier grades never raise the totals. One earlier or fresh positive vote protects an ordinary answer against being silently replaced with a failing one. Grades on different earlier ordinary replies can rule out claims of a new repair.

After locking those grades we gave the 53 distinct edits in 34 requests to a separate set of reviewers. Each saw just the exact writer message, draft and possible changes. Reviewers checked support, lost details, new mistakes and specific repairs without seeing Qwen’s choices or the grades. A change can fix one error while leaving another in place. Conversely a correct statement found elsewhere in the book can lack support in the message actually sent. A blank review field means no eligible edit. The fraction of the original replaced uses the two character counts, including whitespace. The same-defect field compares two *different* edits. Identical edits share one review.

## Recording

Local Qwen ran unattended with a 4,096-token limit, temperature zero, seed 7 and thinking off. All 212 calls finished, including 86 proposals and 126 comparisons. The server reported 680,556 input and 4,590 generated tokens. The run took 68 minutes 58 seconds including waits. All requests and responses replayed offline. The earlier 32 pairs of controls used Ollama 0.40.25. The later 12 and both new passes used 0.40.26. The Qwen tag says 35B. Ollama reports 57.2B. These are development cases and reused controls.

The 43 proposal requests matched byte for byte across passes. In 28 pairs the reply text differed. Of 20 identical pairs of comparison requests, 10 produced different text. Another 86 comparison calls had no exact repeat. Text differences can leave the decision unchanged. A single win or loss does not separate the effect of the procedure from variation in Qwen.

[Reopen the recording and check the table](README.md#local-recordings). Recordings and visitor feedback stay on the study Mac.
