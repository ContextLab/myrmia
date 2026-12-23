# Can the prompt keep both the passage and its paragraph ID?

**Yes, on 184 of 186 missing associations in these saved reviews.** A separate line-to-ID list left the source excerpts intact. Putting labels back inside the original text allowance would have displaced 18 passages. This is an offline measurement. Default requests still use their existing prompts. See [delivery through the client](#delivery-through-the-client) for the subsequent opt-in experiment. We have no evidence yet that a model uses the additional IDs correctly.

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

## Delivery through the client

[Plan and review amendment](delivery.md) · [Results by call](delivery.json) · [Client option](../../../docs/prompt.md#keep-paragraph-ids-with-excerpts)

**The new list reached the simulated service on 24 of 143 requests.** These were all 13 root writer sends, one root repair and ten reviewer sends. The other 119 calls covered planning and intermediate work. Two runs ended before the root writer. No Qwen inference ran in this test. Both settings reproduced all 12 original caller errors. Holding the responses fixed makes this a check of delivery and bookkeeping. It cannot tell us whether Qwen uses labels correctly.

We repeated each Myrmia assignment in the [six-paper study](../format-trial/README.md) twice through `Client.ask`, with labels off and on. We used the same goals, attachments, worker identity, context size, planning settings and limits. A simulated service returned the original replies and usage in order. We compared the requests it received with the saved submission events and the original provider payloads. Only the generated run ID in child filenames needed normalization. All 143 controls matched. Removing exactly the reported label spans restored all 143 original payloads in the opt-in arm. The recorded task per call, final status, draft contents and empty delivery also matched. The replay uses the original training questions, selected for earlier studies. It adds no benchmark observations.

The 24 lists consumed 6,294 additional UTF-8 bytes. Of 212 line-to-ID entries counting repeated sends, 27 already appeared together in another excerpt for the same locator. A total of 28 IDs including those 27 already appeared in brackets somewhere in the original messages. That leaves **185 newly explicit associations** counting repeats. The earlier 184/186 figure measures missing labels per fragment across two collections of selected drafts. The two counts have different denominators. Neither measures citation accuracy.

On the collection machine open `.benchmarks/paragraph-runtime/walkthrough.html#5-A/13`. Follow the original writer, local JSON rejection, repair and reviewer with **Next**. Beneath each affected call, expand **Separate offline test** to inspect the list and the exact request received by the simulated service. The original prompts, responses and effects stay separate. The private HTML includes the complete papers. The separate scripted test uses a synthetic file and a scripted approval to exercise a successful delivery and reopen the saved state.

Run `python -m unittest tests.test_passage_links tests.test_paragraph_delivery` without any model. With the private format-trial archives, run `python -m benchmarks.long_papers.passage_replay` and compare stdout to `delivery.json`. This also builds the private walkthrough. Run `python -m tests.passage_replay_browser` with Playwright and Chromium. Keep the previous stopped reviewer series closed. A new live comparison requires fresh prompts and an isolated service.
