# Can the prompt keep both the passage and its paragraph ID?

**Yes, on 184 of 186 missing associations in these saved reviews.** A separate line-to-ID list left the source excerpts intact. Putting labels back inside the original text allowance would have displaced 18 passages. This is an offline measurement. The ordinary client still uses its existing prompts. We have no evidence yet that a model uses the additional IDs correctly.

[Protocol](plan.md) · [Per-request measurements](results.json) · [Why this matters in review](../review-inputs/README.md)

## What changed in the copies

The source had separate numbers for lines and paragraphs. On one paper, the list of methods on line 185 came from paragraph E78. The proposed list supplies that relationship. It cannot establish that E185 is absent from the rest of the paper. The reader, writer and reviewer may still make mistakes.

For each selected draft we rebuilt the original excerpt selection byte for byte, matched the recorded reviewer payload and identified the corresponding writer attempt. We tested all their recorded sends, including continuations, in memory. We kept the remaining messages, original passages, command guidance, tools and maximum output unchanged. No operation ran on the original states. A scripted local service also received the modified writer and reviewer messages through a test wrapper on the ordinary client. No paid or live inference was used here.

| Measurement | Recent reviews | Earlier reviews |
|---|---:|---:|
| Review contexts including repeats | 9 | 11 |
| Distinct files / source lines / passages | 5 / 83 / 90 | 6 / 98 / 110 |
| Ranked passages including repeats | 162 | 201 |
| From lines with paragraph labels | 159 | 189 |
| Missing label associations restored | 86/86 | 98/100 |
| Restored on distinct missing lines | 47/47 | 47/48 |
| Restored counting each distinct context once | 49/49 | 54/55 |
| Passages lost to inline insertion under 3,200 bytes | 9 | 9 |
| Passages lost to separate list | 0 | 0 |
| Writer sends / added bytes | 12 / 3,020 | 12 / 2,844 |
| Reviewer sends / added bytes | 10 / 2,648 | 11 / 2,602 |

A passage here is a source file, line locator and fragment. A missing association means the fragment omitted its own line's label, even if another excerpt carried it. The two skips were one line in two runs (4-A and 4-B). A mathematical expression used vertical bars, which the conservative filter treats as possible table syntax. Six earlier excerpts combined text across lines. None required relabeling. Every added association matched the original source. Repeated sends cost additional space each time. The before and after sizes in the JSON use Myrmia’s request byte estimate including framing. They are neither provider token counts nor elapsed time.

## Limits and next decision

The prototype scans already authorized plain text or Markdown only, up to 128 file entries and 1 MiB of matching input. It skips uncertain locators, conflicting IDs, fenced material, table-like rows, structured record selections and exact-command tasks. It accepts short bracketed IDs beginning with a letter and containing a digit. It requires the excerpt to occur within the original line's prose. These conservative checks can miss useful references. It leaves quote verification and stored evidence unchanged. The list can use up to 512 additional bytes above 3,200, bounded by a quarter of the context window. It is omitted if the prepared request would lose reply capacity.

Both cohorts cleared the 90% coverage threshold without a false association in these papers. The next decision is how to test an opt-in version on actual deliveries, including citation validity, answer quality, time and context pressure. Keep production behavior unchanged until that comparison.

Run the synthetic tests with `python -m unittest tests.test_passage_links`. On the collection machine with both private paper archives, run `python -m benchmarks.long_papers.passage_audit` and compare stdout to `results.json`. This uses earlier captures independent of any subsequent reviewer experiment.
