# Content experiments

[Reading each source separately](separate-sources.md) tests whether Qwen can keep facts attached to the right source when comparing several documents. Both methods use exactly the same excerpts. [Try the optional reader](../../docs/content-claims.md#read-each-source-separately).

[Checking the drafts again](source-decisions-results.md) improved one conversation. It brought required parts to 71.5%, compared with 70.1% for the same model given everything and 70.8% for checking only what the writer already saw. The book results still fall short. [Follow the corrected route](http://127.0.0.1:47885/#call/1770) or [see what went wrong in Oz](http://127.0.0.1:47885/#call/1692).

[Checking individual claims](checking-claims-results.md) kept the first draft on eleven of twelve requests. Reopening the tree and checking only the original excerpts both earned 65.3% of required parts. Whole input averaged 69.8%. [Trace two clues across Oz books](http://127.0.0.1:47884/#call/394) or [try the optional reader](../../docs/content-claims.md).

[Could Qwen tell which answer to keep?](choice-results.md) It earned 62.5% on required parts against 63.75% keeping the first reply. [Inspect all 82 votes](http://127.0.0.1:47883/#summary).

[Was a better answer available?](complement-results.md) A perfect choice among four ordinary answers would reach 84.58% on required parts. Eight requirements failed in all four attempts. The model has no access to those grades.

[Did the extra quotations improve answers?](keep-writing-results.md) Required parts stayed at 60% in the 30 pairs with added text. All the overall gain came from identical messages. [Step through the calls](http://127.0.0.1:47882/#summary) or [check the plan](keep-writing.md).

[Keeping the comparison’s choices](keep-clues-results.md) recovered all 31 missing selected quotations on two offline replays without losing earlier writer evidence. Nine more marks fit in full. This measures delivery.

[Did a second reader spot what the draft missed?](draft-check-results.md) Only three of 58 missing or partial marks received a quotation reaching unseen text. [Step through the 499 calls](http://127.0.0.1:47881/#summary). No draft changed.

[Which originals should a second reader reopen?](second-reading-results.md) Preparing a second reading of all the text restored 58 missing or partial passages. Even then, 22 of 98 requirements had supporting material split across messages. This checks delivery only.

[Longer inputs and new questions](fresh-results.md) compared the same Qwen on twenty requests, five attempts each. Myrmia answered 12/40 completely and whole input 14/60. Myrmia met 66.25% of requirements on average against 69.44% with whole input. Neither solved a book request completely. [Follow the recorded steps](http://127.0.0.1:47880/#summary) or [read the plan](fresh.md).

[Did searching for repeated phrases help?](recurrence-results.md) Replaying two sets of ordinary readings reduced full passage coverage from 82 to 80 and from 83 to 78 out of 112. Both still missed the second scene in the Oz comparison. We kept ordinary selection.

[Which parts survived?](retention-results.md) The two earlier whole-input answers shared 14 successes across 37 requirements. A third whole attempt kept 12. Ordinary Myrmia kept 12 and 14, but both short attempts missed a connection between two Oz chapters. [Inspect one question](http://127.0.0.1:47878/#parts/b3) or [see all the votes](retention-results.csv).

[Checking one change](local-edit-results.md) preserved the same 12 substantive successes in 44 requests. Neither pass rescued a failed answer. [Inspect the two votes](http://127.0.0.1:47879/#call/3) or [compare all grades](local-edit-results.csv).

[Rereading crowded passages](deeper-results.md) added 732 observations. All three fresh methods passed three of twelve requests on substance. The new reader lost a coding answer and gained a paper where there was no subdivision. [Compare the 448 recorded calls](http://127.0.0.1:47878/#summary) or [inspect the counts](deeper-results.csv).

[Following phrases to other entries](connections.md) recovered the filename behind a reader note. Fitting all the extra matches into the same window lost 18 complete reference passages and gained one. [Compare the coverage](connections.csv).

[Keeping all matched phrases](handoff-results.md) restored the missing locations. None of the three alternatives preserved the earlier successes. [Follow the reader notes and 69 new calls](http://127.0.0.1:47877/#summary) or [inspect the votes](handoff-results.csv).

The [replay of 44 ordinary readings](findings.md) reopened 960 reader observations in the original text. The writer received at least one whole matching span for 679. [Inspect the counts by case](findings.csv).

[Revising while reading](revision-results.md) lost the one answer that passed on the first reading. [Inspect the calls](http://127.0.0.1:47876/#summary) or [compare all votes](revision-results.csv). The ordinary Myrmia reader has not changed.

[Focused readings](focus.md#what-happened) tested whether dividing one request helps when all the readers share exactly the same original excerpts. The planner split only three requests. [See the calls](http://127.0.0.1:47875/#summary), [compare the grades](focus-results.csv) or [inspect the earlier evidence check](sufficiency.csv).

[Read the results and open the recordings](../../docs/content-stream.md#can-different-excerpts-or-instructions-fix-the-answer). The extra writing methods remain experimental. The [grade table](writer-grades.csv) preserves the two readers' decisions per case. P means complete, T means presentation only and F means failed. The four short columns use the earlier method, shorter instructions, more matches and both changes. The whole column uses the whole source. The last two columns preserve all six grades of each control across the three rounds, most recent first. Only the first five columns describe the latest independent reading. The [selection code](selection.py) shows how excerpts and assignment wording changed.

## Searching the choices

The [LongBench v2 protocol](longbench.md) and [lookup code](lookup.py) predate the experiment. [Results and examples](../../docs/content-stream.md#did-searching-the-possible-answers-help) explain why the new method failed. In the [case table](decision-results.csv), 1 means yes, 0 means no. Call numbers link cases to the local recordings. Reader columns count agreement with the key and judgments of sufficiency for each view, out of two. They are blank for cases outside the blind review. A view can suffice to support a different answer from the key.

Compared with searching by question, searching the choices changed the candidate order or membership on 51 items and changed the ranges and actual message on 49. No search returned an empty block. There were up to 160 proposals instead of 32. This changes several things at once. The ordered counts in each comparison below are both correct, new search alone correct, comparison alone correct, both wrong.

| Group | Against empty | Against question search | Against whole |
| --- | --- | --- | --- |
| Literature | 2 / 1 / 0 / 3 | 3 / 0 / 2 / 1 | 2 / 1 / 1 / 2 |
| Manuals | 3 / 3 / 2 / 4 | 5 / 1 / 2 / 4 | 6 / 0 / 3 / 3 |
| News | 5 / 2 / 2 / 5 | 5 / 2 / 1 / 6 | 7 / 0 / 2 / 5 |
| Games | 1 / 2 / 4 / 13 | 2 / 1 / 5 / 12 | 2 / 1 / 5 / 12 |
| Total | 11 / 8 / 8 / 25 | 15 / 4 / 10 / 23 | 17 / 2 / 11 / 22 |

Counting just the first occurrence of each original removes question 33, which repeats 10's source and failed all four ways. Subtract one from each final count in the total row. One-sided exact paired sign tests for improvement on those 51 sources give p = 0.598, 0.971 and 0.998 respectively. Similar questions can share failure modes. These numbers describe the study and cannot establish equivalence.

The choice search missed whole-source successes 1, 2, 3, 10, 20, 28, 38, 39, 43, 45 and 51. Only whole succeeded on 1, 2, 10, 20 and 39. In the 20 games the question search missed the entire array of round records 19 times and the choice search 12 times. Neither delivered more than 23.34% of that array by byte length. Other logs can repeat the same facts. In [case 2](http://127.0.0.1:47874/#case/2/choices) a separate inspection found that a selected excerpt ended before a warning about who benefited. These are observations about missing coverage. They cannot establish why Qwen chose an answer.

Empty input succeeded on 19 questions, including 13, 16, 21 and 23 where all three other methods failed. [Call 83](http://127.0.0.1:47874/#call/83) is instructive. Questions 29 and 42 have different game records and keys but share a single identical empty-source request, so its answer is correct on only one. Correctness alone cannot show that an answer was grounded.

Two interrupted attempts are excluded. Of 178 identical requests on Ollama 0.40.26, 108 returned identical message text and 156 the same letter. Of 11 requests on the earlier 0.40.25, 8 returned identical text and 10 the same letter. The request sets overlap. Only the completed 0.40.26 run was graded. It used the same local Qwen files, no thinking, seed 7, temperature zero, 1,930,822 input tokens and 1,487 output tokens. All 204 requests succeeded on the first try. Replaying them confirmed the provider counted exactly 23 more input tokens per call than the local measurement. Almost 18 hours and 7 minutes of the 19 hours and 41 minutes elapsed were spent waiting for local capacity. The calls took about 58 minutes of provider time.

## Local recordings

The [handoff](../../HANDOFF.md) describes the local archive. To serve it on this Mac, from the checkout run the following commands. The browser check uses Playwright and Chromium with a temporary feedback database and a simulated answer to a visitor question. Set CHROMIUM to an installed executable when necessary.

```sh
export PYTHONPATH="$PWD"
study=.benchmarks/content-lab/relationships/longwait
python3 plans/content-evaluation/report/check.py "$study"
python3 plans/content-evaluation/report/study.py "$study"
```

[Open the report](http://127.0.0.1:47874/#summary). The viewer checks the study manifests, original ranges, user messages, reply bodies and grades at startup. The recordings are read-only. Feedback goes under the study's feedback directory. Only asking a question sends a new request to local Qwen. The tracked report does not include the dataset, private records or machine-specific launcher.

The writing comparison uses a separate local archive and the same feedback controls. The viewer also reproduces the messages and handoffs from recorded replies before serving them. For the earlier parity study it checks the original source files inside the sealed protocol archive against their individual hashes. Later edits to benchmark scripts in the checkout can then coexist with those recorded versions. It still checks the archive itself, local inputs, recordings and reviews on disk. Run `python3 plans/content-evaluation/report/test_writing.py` to test these checks on a disposable archive.

```sh
export PYTHONPATH="$PWD"
study=.benchmarks/content-lab/relationships/focusboot
python3 plans/content-evaluation/report/check_writing.py "$study"
python3 plans/content-evaluation/report/writing.py "$study"
```

For the [revision report](http://127.0.0.1:47876/#summary), choose a user request or open a call. The jump list labels revisions that kept the same text and lets you skip ahead to the next change. The earlier first-pass answer is available even when a later step failed. Use the two commands below with the same Python environment and browser settings.

```sh
export PYTHONPATH="$PWD"
study=.benchmarks/content-lab/relationships/revision
python3 plans/content-evaluation/report/check_revision.py "$study"
python3 plans/content-evaluation/report/revision.py "$study"
```

For [Reader to writer](http://127.0.0.1:47877/#summary) choose a call and open **Trace the evidence**. Each observation links back to its original reading on the revision server. Keep that server available as well. On the recording Mac `Open Reader to Writer.command` starts both. Each keeps feedback in its own directory.

```sh
export PYTHONPATH="$PWD"
study=.benchmarks/content-lab/relationships/findings
python3 plans/content-evaluation/report/check_handoff.py "$study"
python3 plans/content-evaluation/report/handoff_view.py "$study"
```

For [Reading smaller pieces](http://127.0.0.1:47878/#summary) use `Open Smaller Pieces.command` on the recording Mac. Keep Reading in Pairs available for the earlier controls. Each reader can open the smaller readings beneath it, compare identical requests in the two runs and jump to the final writer. Each call has its own feedback link. To reproduce the counts, check the browser or run the server independently, use the corresponding command below.

```sh
export PYTHONPATH="$PWD"
study=.benchmarks/content-lab/relationships/deeper
python3 plans/content-evaluation/report/deeper_counts.py "$study" | diff - plans/content-evaluation/deeper-results.csv
python3 plans/content-evaluation/report/check_deeper.py "$study"
python3 plans/content-evaluation/report/deeper.py "$study"
```

On this Mac, **Check each part of an answer** opens the later comparison. It needs the separately sealed `retention` review alongside the two earlier studies. To test the recorded view use `python3 plans/content-evaluation/report/check_parts.py "$study"`. The public pair table and arithmetic checks work without any private archive.

```sh
export PYTHONPATH="$PWD"
python3 plans/content-evaluation/report/test_retention.py
python3 plans/content-evaluation/report/retention.py plans/content-evaluation/retention-results.csv | diff - plans/content-evaluation/retention-pairs.csv
```

For [Checking one change](http://127.0.0.1:47879/#summary) use `Open Local Changes.command` on the recording Mac. Each example links the exact assignment and draft to two independent attempts. Expand the wire records for the actual requests and replies. Use **Note or question** at any call. The browser test uses a temporary notebook and a simulated reply to the visitor. It makes no model calls.

```sh
export PYTHONPATH="$PWD"
study=.benchmarks/content-lab/relationships/localedit
python3 plans/content-evaluation/report/edit_counts.py "$study" | diff - plans/content-evaluation/local-edit-results.csv
python3 plans/content-evaluation/report/check_edits.py "$study"
python3 plans/content-evaluation/report/edit_view.py "$study"
```
