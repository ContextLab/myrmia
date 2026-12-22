# The new parser missed every requested file on fresh wording

**Keep the existing runtime.** The proposed change recovered 12 development requests and two old controls. On 26 new requests it made exactly the same decisions as the old parser. Both missed all 13 requested files and proposed one unwanted file. The [predeclared minimum](README.md) was four more exact positive lists with no new errors. The candidate earned zero.

The problem came from a real submission. [Step through the lunch request](../single-return/walkthrough.html#A2/0) and compare the user's filename with the [file Myrmia returned](../single-return/walkthrough.html#A2/5). From GitHub, download the HTML and open it locally. Select A2 and use **Next** to read the calls in order. All four original lunch attempts remain closed. This experiment used no model calls. It measured which names reach the harness before planning. The live delivery checkpoint remains open.

## What changed

Candidate `4971be5eacbaff7d36349084f9f5ce89fff36f9f` expanded the document words and short recipient phrases allowed before “in FILE”. It recognized draft, compose and prepare in that construction. It also tried to keep later sources separate from additional outputs and to enforce conflicting directions. The baseline was `2d0f36b3cbda10cf46c56023614be3e6340b9f3b`. The [freeze](freeze.json) identifies the candidate and scorer. The runtime has been restored to the baseline. The candidate code and its scripted tests remain in Git.

The exact score requires the whole ordered list, including an empty list when appropriate. Misses and extras count individual paths. Time measures one pass over each group inside each archived Python process, excluding setup. The baseline ran first. A single observation cannot establish a speed difference. Older groups overlap, so there is no pooled score.

| Requests | Exact before → after | Missing paths | Extra paths | Milliseconds before → after |
| --- | ---: | ---: | ---: | ---: |
| Development, 26 | 14 → 26 | 12 → 0 | 0 → 0 | 3.05 → 3.67 |
| Public, 70 | 41 → 43 | 37 → 35 | 0 → 0 | 5.88 → 7.15 |
| Prior, 24 | 10 → 10 | 10 → 10 | 5 → 5 | 2.42 → 2.86 |
| Earlier independent, 40 | 20 → 20 | 22 → 22 | 4 → 4 | 3.62 → 4.56 |
| Fresh, 26 | 12 → 12 | 13 → 13 | 1 → 1 | 1.87 → 2.35 |

Every changed decision is accounted for. Development examples 0–11 went from no path to `out.md`. Public control06 gained `update.md` for a short note. Control08 gained `guide.md` for a how-to. Neither added a referenced file. No group lost a previously correct path or exact list, or added an incorrect path. [All rows](comparison.json) include the original request, supplied paths, answer, predictions, misses, extras and timings. The [probe](../../../benchmarks/file_wording_probe.py) reproduces the earlier 14, 9, 23 and 26 exact development lists for the four exploratory rules.

## What the independent check found

A separate author prepared [26 questions](questions.json) and a [key](key.json) before implementation. The author knew the construction under study. After a clean review and Git freeze, [independent reviewer one](reader1.json) and [independent reviewer two](reader2.json) received only the questions. Both agreed with the key on every row. The published files let you check agreement. They cannot independently establish what each reviewer saw. The archived parsers received only the original text and input names. This small, deliberately balanced set tests transfer to different wording. It does not estimate how often users request files.

| Cases | What the request asked for | What both parsers did |
| --- | --- | --- |
| 01, 05, 07, 14, 15, 21, 24 | Create `crew-welcome.md`, `returns.md`, `kiln-sign.txt`, `spring-thanks.txt`, `quote.md`, `weaving.txt`, `regatta.txt` respectively | Missed each. Even “Write a race recap in regatta.txt” fell outside the vocabulary. |
| 04, 09, 11, 17, 20, 26 | Create `shift-brief.txt`, `park-feedback.md`, `speakers.txt`, `minutes.md`, `tonight.md`, `sampler.md` respectively | Missed each. Examples put the name first, separated it from the verb or referred to the output as “it”. |
| 03 | Say a sentence mentioning `gallery-2.txt` | Treated the mention as a destination. No file was actually written in this experiment. |
| 02, 06, 08, 10, 12, 13, 16, 18, 19, 22, 23, 25 | No new file | Correctly returned no destination. |

**Exploratory check after scoring.** The existing literal scan found all 13 requested paths but proposed eight extra paths, for 19/26 exact lists. The earlier [Qwen choice builder](../name-independent/README.md) offered all 13 correct paths plus 65 distinct unwanted options counted within requests. No model chose among them here. On the earlier independent 40 it offered only 20 of 30 requested paths. Merely listing mentions cannot establish permission to create a file. These calculations did not affect the decision.

## What passed with scripted replies

The candidate's queued Client tests used the original lunch wording and files with simulated HTTP replies. They checked the full text at planning, writing and review, the writer's save instruction, the labeled draft, a PASS, the retrieved bytes and retrieval after reopening. The opt-in setting reached its assigned medium review. A separate explicit FAIL produced no publication. Other tests exercised short budgets, unsupported combinations, path collisions, linked sources, negative directions and later guidance. These fixtures test routing and recovery. They provide no new evidence of Qwen's judgment or end-to-end success.

## Reproduce

Use Python 3.12 with the repository test dependencies. From the checkout root, run the following offline commands. Git replay needs both archived revisions. It compares path lists without replacing measured times. The stored comparison should print `passed False`. A successful replay means the failed result could be reproduced.

```sh
python -m benchmarks.file_wording
python -m benchmarks.file_wording --replay
python -m benchmarks.file_wording_report
python -m benchmarks.file_wording_probe
python -m benchmarks.name_report --replay
python -m unittest tests.test_file_wording_report tests.test_name_report
```

The older name report now scores the stored baseline predictions and verifies the unchanged record digest. Its optional replay reruns the original parser at `b1c23354` on all 94 requests. This keeps later code changes from moving an earlier baseline. For the candidate's scripted tests, use an isolated checkout of `4971be5` with the same dependencies and run `python -m unittest tests.test_file_wording`.

## Decision for the next phase

Retire these 26 cases as a decision set. Keep them as diagnostics. Another expansion of the word list has little support. Test whether the ordinary planner can state the requested deliverables using exact spans from the original prompt, with evidence for why each is a new output. Inspect missing choices separately from mistaken selections. Compare against the current parser and existing planner on fresh tasks before adopting a change. Preserve the existing validation and publication checks. An extra model call needs separate evidence of benefit and a budget.

The [live follow-up](README.md) depends on a qualified change. It remains pending. Carry forward the unsupported timing claims, notice clarification and operation failures, review effort, shared budgets and actual user retrieval as separate open problems. No reasoning default changed.
