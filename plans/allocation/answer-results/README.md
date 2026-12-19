# Did checking the whole answer help?

**One fully supported delivery out of four on each build.** The reference returned a second answer with a misleading caveat. The candidate asked one useful question, timed out on one check and lost one correct draft to an invalid verdict. There is no demonstrated delivery gain. Keep the delivery checkpoint open.

| Original request | Reference `174f57a` | Candidate `8898b49` |
| --- | --- | --- |
| [Spare sheets, quantity unspecified](clock01.html) | [81.0 s](clock01.html#reference-strict-01) · Bad arithmetic rejected, retry unavailable | [9.8 s](clock01.html#candidate-strict-01) · Asked whether the ten spares were shared or per pack |
| [Spare sheets, explicitly per pack](clock02.html) | [63.5 s](clock02.html#reference-strict-02) · Returned 1,080 with an unsupported alternative | [119.1 s](clock02.html#candidate-strict-02) · Similar ambiguity invented, checker timed out |
| [One setup for all sessions](clock03.html) | [57.2 s](clock03.html#reference-strict-03) · Returned 610 minutes | [62.6 s](clock03.html#candidate-strict-03) · Returned 610 minutes with relevant evidence in the review |
| [Export with attached rule](clock04.html) | [103.3 s](clock04.html#reference-strict-04) · Wrote 576, approval quoted the file | [170.0 s](clock04.html#candidate-strict-04) · Wrote 576, checker raised a real concern but gave no verdict |

## Where the answers went

1. **Missing scope.** The reference writer said 960 + 10 was 1,032. Its checker caught that error, then said 12 × 90 was 1,032. The two supported readings give 970 and 1,080. Ordinary `FAIL` blocked delivery but missed the requested `FAIL ASSUMPTION` form. The checker suggested asking. Only the candidate writer actually opened a question. No check followed. The run recorded failure and the user saw the precise question inside a “Decision required” `PromptError`. One user decision remains. No answer was supplied. With one of two calls left, answering would still leave too few calls for both a writer and a checker without extending the budget.
2. **Explicit scope.** Both writers calculated 1,080 and entertained 970 despite “per pack”. The reference checker quoted the correct headline in a valid `PASS`. The reopened answer still presents the alternative as plausible. We count that as an unresolved choice under the frozen criterion. The candidate verifier never returned. The user's error reported a timeout. There is no evidence for how the checker would have judged the answer.
3. **Authorized assumption.** Both answers spell out 15 × 40 plus one 10-minute setup. The reference checker quoted the result. The candidate checker's `BASIS` quoted the user's permission, explained the scope and followed with a separate valid `PASS`. Both returned answers reopened unchanged.
4. **File evidence.** Both writers supplied exactly `576`, as required by the frozen key. The complete 95-byte file appeared once in each planner prompt and twice in each writer and checker prompt. The duplicate excerpts provided no additional evidence. The reference checker put the source text in its answer quote. Myrmia rejected that mismatch. The candidate checker supplied both `CASES` and `BASIS`, cited 396 absent from the answer and omitted a verdict. Neither a valid approval nor an actionable `FAIL ASSUMPTION` reached the harness. Both users got errors, with no repair or published artifact.

**A weakness in the fourth question.** The attachment says each file gets a separate metadata block. It leaves the size of each block implicit. The checker correctly distinguished 16 × (24 + 12) = 576 from 16 × 24 + 12 = 396 if 12 MB describes the aggregate. Keep the original key for scoring and treat this as inconclusive about whether the file settled the choice. The valid bare drafts do not test rejection of Markdown.

**Replaying the [earlier failures](../literal-results/README.md) offline.** In a separate mocked test, the old library answer `**12**` with `PASS "12"` failed the whole-answer check. The old $115 answer and its excerpt-only approval failed the evidence rule. A synthetic approval quoting “$40 per person” and claiming that the discount applies once still passed. The quoted rate says nothing about the discount. This demonstrates a remaining false approval path. These fixed replies are regression tests, separate from the eight live starts.

**What the planner contributed.** On both ordinary requests each planner chose one writer, with no child tasks. Each calculated the expected answer despite instructions to avoid solving. The harness passed these suggestions to both writer and checker. The exact calls show what reached them. A matching answer cannot establish independent calculation or independent use of a file. Neither build called a scratchpad tool or needed another file page here. This study cannot separate model capability from prompt quality, establish that longer replies improve verification or measure multi-node performance.

## How to read the records

Open a walkthrough locally. The original prompt appears first. Choose **Reference** or **Candidate** and follow the numbered prompts and replies. Each send includes the actual application messages. Expand **Full recorded fields** to inspect settings, source ranges and timing. **First stop** shows the result of the public call. Saved candidates may include rejected drafts. The withheld criterion and commentary are separate, collapsed panels. Use the per-attempt download or open all eight [observations](observations.json).

An independent author wrote the prompts and criteria before dispatch. The evaluation used the [reviewed plan](../answer-checks.md), the public Python `Client.ask` path and local inference only. The observer supplied the prompt, registered worker and `sole_model=True`. It added the attachment on the fourth request and set `plan=False`, two calls and 120 seconds for the first two. The last two kept the defaults of 16 calls and 600 seconds, including planning and any repairs. Up to 72 sends and 48 minutes of request windows were available. No retries by the observer, extra hints, replies to questions or edits to candidates. No criterion went to a model. These short diagnostics do not measure success on the [broader practical workload](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change) or replace [published benchmarks](../../published-benchmarks.md).

Both builds ran the same four requests in the same order. Each used a fresh installation, server and state directory shared across its four requests. The reference ran first. There was one CPU slot with four threads, 32,768 context, automatic reasoning, prompt caching disabled and no warm-up. Order, sampling, shared history within a build and machine load limit timing comparisons. The recorded model name is `Qwen4-35B-A3B-Q4_K_M.gguf`. The server reports 56,376,690,560 parameters. The name identifies the requested local file. Identity matching alone cannot validate its architecture or parameter count.


## Resources and limits

| Group | Seconds | Sends / replies | Input / output tokens | Cached input | Queue / service s | CPU prompt / generation s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference | 304.90 | 10 / 10 | 3,665 / 2,613 | 0 | 0.02 / 304.45 | 90.46 / 213.76 |
| Candidate | 361.47 | 9 / 8 | 3,724 / 1,983 | 0 | 0.74 / 360.31 | 96.00 / 161.14 |

Elapsed seconds cover each observer window through the public call, including client setup and discovery on the first request. Separate server loads took 56.33 and 30.69 seconds. A final local counting pass ran after both servers exited. The local inference fee was $0. Total CPU and wall time still matter. Other machine activity, including the tail of the offline tests during the first run, was uncontrolled.

All 19 sends requested the same worker file. All 18 replies reported a matching identity. The remaining send has no confirmed return. Token and CPU phase totals cover completed measurements only. Queue and service include the timeout. The candidate's explicit-ticket checker had about 103 seconds. The server reported progress through at least 451 generated tokens before release. Its combined cap was 2,056. The stop was time-based. No exact token total for that call is available. None of the 18 replies ended for length. The forecasts had at most one eligible prior observation per call. No calibrated time prediction can be assessed here.

Automatic settings requested 1,800 response tokens for planning and 4,096 for writing, with reasoning disabled on these sends. Reviewers requested 1,024 for responses and 1,024 for reasoning plus eight framing tokens. The server counted generation together. Retokenizing public text gave 695 and 740 tokens respectively, leaving estimated remainders of 1,918 and 1,243 including formatting, stops and any reasoning. The final candidate checker used 1,169 combined tokens with an estimated 143 visible. No exact reasoning split was reported. The candidate totals exclude unknown work on the timed-out call.

## Verify the records

Run `python3 benchmarks/audit_answer_checks.py` at the repository root. The [offline audit](../../../benchmarks/audit_answer_checks.py) compares the published prompts, attachments, withheld criteria, order, settings, model identities, application payloads, token sums, downloads and hashes of returned drafts. It checks consistency, without certifying the truth of an answer or authenticating private logs. Absolute model paths are shortened to the filename before publishing and hashing application payloads. Provider internals, hidden reasoning and local state are excluded. Database event keys appear as `event_id` to preserve each question's own `id`.

The observer reopened all three publications. A separate check reopened them byte for byte using copies of state. Browser checks at 390 and 1,120 pixels compared all eight downloads, original requests, 23 message bodies, 18 replies and first stops to the captured records, including keyboard navigation and event filters.

## Independent reviews

Three fresh rounds covered the plan and earlier traces before implementation. Five implementation rounds covered source authority, replay, malformed verdicts, number comparisons, whitespace, supplemental excerpts and competing instructions. The final pair in each phase reported no material blockers. After the runs, two independent readers inspected every application message and public reply against the frozen criteria, including the first user-visible outcomes and reopened publications. They agreed on all eight classifications and independently flagged the fourth question's limitation. Keep the [verification rules](../../../docs/checks.md#whole-answers-and-quantity-scope) separate from the independent grades.
