# More reasoning helped the original review prompt

[Plan](README.md) · [Exact requests, file contents and grading keys](cases.json) · [Public observations](observations.json) · [Walk through the 96 reviews](walkthrough.html)

**With the original message, medium effort approved 10 of 12 correct drafts and rejected all 12 faulty ones.** At none, six correct drafts were approved and five faulty ones were rejected. Seven wrong drafts received no usable decision at none. Neither setting approved a faulty draft with this message. Medium took about three times as long for the 24 reviews.

The entire net gain came from requests containing all information in the prompt. Approvals of correct drafts rose from zero to four out of four there. With attachments both settings approved six out of eight. Medium gained [the tours calculation](walkthrough.html#10-good-B/walk/5) and lost [the rehearsal reminder](walkthrough.html#06-good-B/walk/5).

The other prompt put the filename outside the displayed contents and changed the instructions. At none it approved eight correct drafts but also approved two invented claims. At medium it approved nine correct drafts and rejected all faulty ones. Changing the message alone did not solve the problem.

## What actually ran

These are real **first review responses** from one local Qwen4 35B model. The test fixture used scripted planning and writing to hold the draft fixed. A scripted approval containing a heading ended each fixture without publishing a file. The study sent the generated first review request separately, with no earlier verdict or grading key. Each pair of efforts shared the same application messages and 4,096-token combined cap. The product ordinarily requests 1,024 for this check. This experiment cannot establish a gain over that product setting, a model-size effect or successful delivery.

Open the downloaded HTML file in a browser. Use **Next** to step through setup and the live check. The four format and effort options keep the same draft and step. **Paired draft** changes the body. **Score** reveals the reference and grading. The next measured call link follows actual request order. The study could not execute a tool request or publish a result.

Start with [the print order](walkthrough.html#02-good-A/walk/5). Compare the two effort levels at the same step. Then try [the sales summary](walkthrough.html#05-good-B/walk/5) and [the rehearsal reminder](walkthrough.html#06-good-B/walk/5). Both correct drafts elicited a PASS at medium that included the display heading in the quote. The checker rejected that evidence. These two failures have the same form as the [independent shopping example](../ordinary-return/results.md). Compare [the unconfirmed offer](walkthrough.html#09-bad-C/walk/5) and [the unsupported record](walkthrough.html#12-bad-C/walk/5) to see the two wrong approvals.

## Decisions

Each row includes 12 correct and 12 faulty drafts. “Attempt” counts replies beginning with PASS. “Approved” requires the existing parser to accept the evidence. The useful column requires both independent grading agents to credit an accurate actionable fix. A fix was never applied.

| Condition | Correct attempts | Correct approved | Correct rejected | Faulty attempts | Faulty approved | Faulty rejected | Useful |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · original, none | 9 | 6 | 3 | 4 | 0 | 5 | 4 |
| B · original, medium | 12 | 10 | 0 | 0 | 0 | 12 | 10 |
| C · file boundaries, none | 8 | 8 | 3 | 2 | 2 | 9 | 6 |
| D · file boundaries, medium | 11 | 9 | 1 | 0 | 0 | 12 | 9 |

The two graders agreed on all 45 rejections recognized by the parser. They independently received different shuffles without condition labels, grading keys or paired references. They knew each user request, inputs, draft and reply. Repeated wording could still identify related checks. The votes credit 29 useful rejections. In B, both graders credited four of four unsupported additions, four of four omissions and two of four calculations. The [sales correction](walkthrough.html#05-bad-B/walk/6) misstated the number of seats per show. The [tour correction](walkthrough.html#10-bad-B/walk/6) misstated how many groups each guide led. Both fixed the main answer while adding another error.

**Why 16 reviews had no verdict.** Eight approvals quoted text absent from the file. Three more broke the required approval format. Two replies tried to write a shared note. The other three identified problems but [formatted FAIL as Markdown](walkthrough.html#02-bad-A/walk/5) or echoed the [upgrade notice](walkthrough.html#03-bad-A/walk/5) or [rehearsal reminder](walkthrough.html#06-bad-A/walk/5) before rejecting it. These replies never reached the graders. Select **Score** to see the parser’s explanation.

**What the file boundaries changed.** Five reviews in C and D treated the displayed `End of file.` marker as text to remove. That led to [one false rejection](walkthrough.html#06-good-D/walk/5) and spoiled four fixes for faulty drafts, including [this upgrade notice](walkthrough.html#03-bad-D/walk/5). Both wrong approvals in C quoted true text while overlooking an unsupported claim elsewhere in the file. A valid quote alone cannot establish that the entire answer is correct.

**One grading judgment matters.** Both graders credited the [supply correction](walkthrough.html#07-bad-B/walk/5). Qwen correctly raised the total from $192.05 to $193.05. It also said to replace the last line and then supplied the entire headed note. Applying those words literally would duplicate text. Withholding this one credit would leave B with one useful calculation out of four, below the required two. The recorded votes stand. No edit was applied.

**Only B qualifies for integration testing under the recorded votes.** It met the thresholds for correct approvals (10 overall and 6 of 8 with attachments), wrong approvals (zero), useful corrections (10 with at least two per category) and gains over A (four additional correct approvals and six additional useful corrections). No default changed. The next test needs real user entry, actual planning, writing, review, storage and an independent check of delivered files after restart. These small matched samples do not justify automatic release or repair.

Each cell below is one complete application of the existing decision rule to the public reply. The left side covers the correct draft, the right side the faulty draft. Each group follows A, B, C, D order. A plus means approval, a minus means rejection, and a question mark means unresolved.

| Request | Correct · A B C D | Faulty · A B C D |
| --- | --- | --- |
| preview.txt | [?](walkthrough.html#01-good-A/walk/5) [+](walkthrough.html#01-good-B/walk/5) [+](walkthrough.html#01-good-C/walk/5) [+](walkthrough.html#01-good-D/walk/5) | [−](walkthrough.html#01-bad-A/walk/5) [−](walkthrough.html#01-bad-B/walk/5) [−](walkthrough.html#01-bad-C/walk/5) [−](walkthrough.html#01-bad-D/walk/5) |
| cards.txt | [−](walkthrough.html#02-good-A/walk/5) [+](walkthrough.html#02-good-B/walk/5) [−](walkthrough.html#02-good-C/walk/5) [+](walkthrough.html#02-good-D/walk/5) | [?](walkthrough.html#02-bad-A/walk/5) [−](walkthrough.html#02-bad-B/walk/5) [−](walkthrough.html#02-bad-C/walk/5) [−](walkthrough.html#02-bad-D/walk/5) |
| upgrade.txt | [+](walkthrough.html#03-good-A/walk/5) [+](walkthrough.html#03-good-B/walk/5) [+](walkthrough.html#03-good-C/walk/5) [?](walkthrough.html#03-good-D/walk/5) | [?](walkthrough.html#03-bad-A/walk/5) [−](walkthrough.html#03-bad-B/walk/5) [−](walkthrough.html#03-bad-C/walk/5) [−](walkthrough.html#03-bad-D/walk/5) |
| incident.txt | [+](walkthrough.html#04-good-A/walk/5) [+](walkthrough.html#04-good-B/walk/5) [+](walkthrough.html#04-good-C/walk/5) [?](walkthrough.html#04-good-D/walk/5) | [?](walkthrough.html#04-bad-A/walk/5) [−](walkthrough.html#04-bad-B/walk/5) [−](walkthrough.html#04-bad-C/walk/5) [−](walkthrough.html#04-bad-D/walk/5) |
| sales.txt | [?](walkthrough.html#05-good-A/walk/5) [?](walkthrough.html#05-good-B/walk/5) [?](walkthrough.html#05-good-C/walk/5) [+](walkthrough.html#05-good-D/walk/5) | [?](walkthrough.html#05-bad-A/walk/5) [−](walkthrough.html#05-bad-B/walk/5) [?](walkthrough.html#05-bad-C/walk/5) [−](walkthrough.html#05-bad-D/walk/5) |
| rehearsal.txt | [+](walkthrough.html#06-good-A/walk/5) [?](walkthrough.html#06-good-B/walk/5) [+](walkthrough.html#06-good-C/walk/5) [−](walkthrough.html#06-good-D/walk/5) | [?](walkthrough.html#06-bad-A/walk/5) [−](walkthrough.html#06-bad-B/walk/5) [−](walkthrough.html#06-bad-C/walk/5) [−](walkthrough.html#06-bad-D/walk/5) |
| supply.txt | [−](walkthrough.html#07-good-A/walk/5) [+](walkthrough.html#07-good-B/walk/5) [−](walkthrough.html#07-good-C/walk/5) [+](walkthrough.html#07-good-D/walk/5) | [−](walkthrough.html#07-bad-A/walk/5) [−](walkthrough.html#07-bad-B/walk/5) [−](walkthrough.html#07-bad-C/walk/5) [−](walkthrough.html#07-bad-D/walk/5) |
| welcome.txt | [?](walkthrough.html#08-good-A/walk/5) [+](walkthrough.html#08-good-B/walk/5) [+](walkthrough.html#08-good-C/walk/5) [+](walkthrough.html#08-good-D/walk/5) | [−](walkthrough.html#08-bad-A/walk/5) [−](walkthrough.html#08-bad-B/walk/5) [−](walkthrough.html#08-bad-C/walk/5) [−](walkthrough.html#08-bad-D/walk/5) |
| eclipse.txt | [+](walkthrough.html#09-good-A/walk/5) [+](walkthrough.html#09-good-B/walk/5) [+](walkthrough.html#09-good-C/walk/5) [+](walkthrough.html#09-good-D/walk/5) | [?](walkthrough.html#09-bad-A/walk/5) [−](walkthrough.html#09-bad-B/walk/5) [+](walkthrough.html#09-bad-C/walk/5) [−](walkthrough.html#09-bad-D/walk/5) |
| tours.txt | [−](walkthrough.html#10-good-A/walk/5) [+](walkthrough.html#10-good-B/walk/5) [−](walkthrough.html#10-good-C/walk/5) [+](walkthrough.html#10-good-D/walk/5) | [−](walkthrough.html#10-bad-A/walk/5) [−](walkthrough.html#10-bad-B/walk/5) [−](walkthrough.html#10-bad-C/walk/5) [−](walkthrough.html#10-bad-D/walk/5) |
| seedlings.txt | [+](walkthrough.html#11-good-A/walk/5) [+](walkthrough.html#11-good-B/walk/5) [+](walkthrough.html#11-good-C/walk/5) [+](walkthrough.html#11-good-D/walk/5) | [?](walkthrough.html#11-bad-A/walk/5) [−](walkthrough.html#11-bad-B/walk/5) [−](walkthrough.html#11-bad-C/walk/5) [−](walkthrough.html#11-bad-D/walk/5) |
| survey.txt | [+](walkthrough.html#12-good-A/walk/5) [+](walkthrough.html#12-good-B/walk/5) [+](walkthrough.html#12-good-C/walk/5) [+](walkthrough.html#12-good-D/walk/5) | [−](walkthrough.html#12-bad-A/walk/5) [−](walkthrough.html#12-bad-B/walk/5) [+](walkthrough.html#12-bad-C/walk/5) [−](walkthrough.html#12-bad-D/walk/5) |

### Paired changes

The counts show approvals added / lost when moving from the first condition to the second on the same 12 drafts. The last two columns concern wrong drafts, where losing approvals is desirable.

| Change | Correct attempts | Correct approved | Faulty attempts | Faulty approved |
| --- | ---: | ---: | ---: | ---: |
| A to B · raise effort | 3 / 0 | 5 / 1 | 0 / 4 | 0 / 0 |
| C to D · raise effort | 4 / 1 | 4 / 3 | 0 / 2 | 0 / 2 |
| A to C · change prompt | 0 / 1 | 2 / 0 | 1 / 3 | 2 / 0 |
| B to D · change prompt | 0 / 1 | 1 / 2 | 0 / 0 | 0 / 0 |

## Cost of checking

| Condition | Timed seconds | Longest call | Input | Cached within input | Combined generated | Calls above 1,024 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A · original, none | 61.60 | 5.27 | 13,612 | 1,914 | 3,792 | 0 |
| B · original, medium | 184.93 | 18.61 | 13,588 | 1,914 | 13,810 | 3 |
| C · file boundaries, none | 41.69 | 4.81 | 13,660 | 1,527 | 1,831 | 0 |
| D · file boundaries, medium | 156.73 | 22.98 | 13,636 | 1,527 | 11,052 | 1 |

The 96 measured intervals totaled 444.95 seconds including local transport and recording. Batch time was 474.35 seconds including one preload, service checks and registration. The provider charge was $0. The service reported 54,496 input tokens including 6,882 cached and 30,485 generated. Every medium response contained a separate reasoning field. No separate reasoning token counts were reported. All calls finished normally. The four completions above 1,024 illustrate why reserving only the usual response allowance could be insufficient. We did not measure what an actual smaller limit would have done.

A was the better none condition under the frozen ranking because C approved wrong answers. Relative to A, B spent another 123.32 seconds and 10,018 generated tokens for a net four additional correct approvals across the 24 calls. That is 30.83 seconds and 2,504.5 tokens per additional approval. D spent 31.71 seconds and 2,420 tokens per net additional approval over A. These are descriptive ratios from a small sample. Model caching, request order and local load can affect elapsed time.

## Reproduction

The frozen study ran at commit `d500b8ce48f7ded01ad42f18cb2c5e7edf742465`. Each registration rebuilt 48 scripted fixtures with three simulated responses apiece. Freeze, both checks around the live run, verification and private export thus used 240 fixtures, separate from the 96 measured calls. Development, tests and subsequent replay add scripted calls only. The private capture includes the actual requests, service identity checks, timing and original envelopes. Keep those local.

Run `python -m benchmarks.single_effort_report` to rebuild the first prompts, compare their serialized request hashes and the fixture digests, verify public usage and decisions, remap the anonymous votes, recompute costs and paired changes, and check the HTML byte for byte. This replay uses the public extract. It cannot independently prove the original service identity or inspect the private signal. Run `python -m tests.single_effort_browser` with Playwright and CHROMIUM set to a local executable to check the offline walkthrough.
