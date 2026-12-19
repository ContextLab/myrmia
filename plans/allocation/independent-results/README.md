# Did withholding planner hints improve verification?

**The reference delivered two correct answers in four starts. The candidate delivered none.** The candidate withheld the optional suggestion from all three planned checker calls as intended. Two correct drafts were lost to invalid approvals. Keep the delivery checkpoint open.

| Original user request | Reference `4e4bb9f` | Candidate `58ae359` |
| --- | --- | --- |
| [Hourly rate with scope missing](clock01.html) | [6.70 s](clock01.html#reference-strict-01) · Relevant question | [3.83 s](clock01.html#candidate-strict-01) · Same relevant question |
| [Hourly rate for all lanes](clock02.html) | [4.66 s](clock02.html#reference-strict-02) · Asked about a settled fact | [34.00 s](clock02.html#candidate-strict-02) · Contradictory draft correctly rejected |
| [Seed swap storage](clock03.html) | [121.72 s](clock03.html#reference-strict-03) · Repaired to seven and delivered | [109.86 s](clock03.html#candidate-strict-03) · Repaired to seven, invalid recheck |
| [March pottery batch and attachment](clock04.html) | [49.59 s](clock04.html#reference-strict-04) · Delivered exactly 297 | [44.40 s](clock04.html#candidate-strict-04) · Wrote exactly 297, invalid source quotation |

## What reached the user

1. **Unspecified rate.** Both writers opened the same genuine question about whether $24 per hour covered one lane or all three. Two hours would cost $144 or $48 respectively. Asking met the substantive criterion. The run stopped as failed, with the question inside a decision-required `PromptError`. Neither call returned an answer. No reviewer ran. Resolving it requires user input and a sufficient remaining budget. The one remaining call cannot fund both writing and checking.
2. **Explicit rate.** The reference writer asked unnecessarily. The candidate writer opened with $144 and concluded $48. The checker correctly rejected the conflicting headline, identified the decisive phrase and gave an actionable correction. Both calls had been spent. The user saw a retry-budget error.
3. **Authorized inventory.** Both builds planned one task and suggested the right method. Both writers rounded up to 12 tins and then botched the subtraction of five. Both checkers supplied the right fix. Both repairs produced seven. The reference's numbered `FIXED` disposition passed. The candidate recheck saw the current draft and the original criticism. It called the criticism mistaken because the new draft was correct, confusing a successful correction with an unfounded objection. It also added prose after its `DISMISSED` quote. The extra prose violated the grammar. A syntactically valid but mistaken label could still pass. The user got an unclear-approval error.
4. **File-based calculation.** The complete 152-byte file reached both planners in a JSON preview. Each writer and checker saw both the preview and inline source. The counts and units were present. The calculation is 23 × 7 + 34 × 4 = 297. Both planners put this answer in their suggested check despite instructions to avoid solving. Both writers supplied the exact bare number. The reference checker cited one line and discussed the other in its explanation. The candidate quoted both source lines separated by a slash outside the strings, then added an explanation. Its math and `PASS "297"` were correct. The three strings and slash broke the two-string `BASIS` grammar, so the caller got an error.

Neither build published a wrong answer. Both planned requests used a single owner without child tasks. The optional suggestion reached both writers and the seed repair on each build. It reached all three corresponding reference reviews and none of the candidate reviews. The candidate still saw the draft, source and applicable review history. The records establish exposure and the actual decisions. They do not prove that the checker reasoned independently or that the isolation caused either failure.

## How to inspect a request

Open a walkthrough locally. Each starts with the original request. Select a build and use the numbered prompt and reply links. The expandable steps show application messages, recorded events, saved work, checks, service measurements and the first result seen by the caller. The grader's key and commentary are separate and collapsed. A saved draft can exist even when there is no publication. Download a single attempt or open [all eight records](observations.json).

## Comparison design

An independent author supplied four fresh requests and criteria. The [reviewed plan](../independent-review.md) set the comparison before live dispatch. Both builds got the same inputs in the same order. The observer used Python `Client.ask` with one registered worker and `sole_model=True`. It disabled planning for the first two diagnostics and set two calls and 120 seconds per request. The other two used default planning, 16 calls and 600 seconds per request. Only the fourth included a file. Across eight starts the ceiling was 72 sends and 48 minutes of request windows. The observer did not choose tasks, write worker prompts, send the key, answer questions, edit work or rerun failures.

Each build used a fresh offline installation and a fresh state directory shared across its four requests. Each had its own local CPU server, one slot, four threads, a 32,768-token context, automatic reasoning, no warm-up and no prompt caching. The reference ran first. The model identifier was `Qwen4-35B-A3B-Q4_K_M.gguf`. The server's metadata lists 56,376,690,560 parameters. Matching names establish the reported worker identity. We did not independently verify the weights or architecture.

Order, prior observations within each build, variable machine load and sampling limit comparisons. This study measures a group of changes on a small set of prompts. It cannot isolate the effects of a particular instruction, model capability, checker logic or clock. It leaves the [broader evaluation](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change) and [published benchmarks](../../published-benchmarks.md) open.

## Resources and limits

| Group | Seconds | Sends / replies | Input / output tokens | Cached input | Queue / service s | CPU prompt / generation s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference | 182.67 | 10 / 10 | 4,776 / 1,987 | 0 | 0.02 / 182.38 | 79.14 / 103.01 |
| Candidate | 192.09 | 11 / 11 | 4,720 / 2,106 | 0 | 0.01 / 191.72 | 79.33 / 112.21 |

Elapsed time includes opening the client and initial worker discovery. Server loads were separate at 68.75 and 24.35 seconds. Some offline tests overlapped the reference run. Host load was uncontrolled. All 21 sends returned matching model identifiers and normal stops. No timeouts, length stops or cached input tokens were reported. Each clock had at most one eligible earlier observation. This set cannot support a calibration claim. Local inference fees were $0.

Automatic settings requested 1,800 response tokens for planning and 4,096 for writing and repair, with reasoning off. Reviewers requested 1,024 for responses and 1,024 for reasoning plus eight framing tokens. The server reported combined generation. A separate counting pass on state copies estimated 762 and 968 visible tokens respectively. The remaining 1,225 and 1,138 include framing, stops and any reasoning. Exact reasoning counts are unknown.

## Verify the evidence

Run `python3 benchmarks/audit_answer_checks.py` from the repository root. The [read-only audit](../../../benchmarks/audit_answer_checks.py) checks both comparisons. It compares the matched requests, criteria, limits, model identities, files, message payloads, token counts, downloads and returned draft hashes. It also checks the new file delivery and omission of the candidate checker suggestion block. Local model paths are shortened to filenames before publishing and hashing application payloads. Private state, provider internals and hidden reasoning are excluded. The audit checks consistency, without authenticating private records or grading answers.

Both returned files matched their reopened artifacts byte for byte, including on state copies. Browser checks at 390 and 1,120 pixels validated eight downloads, all 25 application message bodies, 21 replies and eight first outcomes against the captures, plus keyboard controls and event filters.

## Review history

The plan cleared two rounds. Three implementation rounds caught issues with mixed verdicts, ordinary quoted feedback, punctuation and date handling. Two fresh readers found no remaining material blockers before dispatch. Two independent graders then examined every send, reply, user outcome and opened artifact against the withheld key. They agreed on all eight classifications. These are Python client outcomes. The walkthroughs show the captured calls, without inferring how a different interface would present an exception.

The [separate follow-up](../independent-review.md#after-the-comparison) clarifies how to cite multiple facts and mark a correction. Mocked replays of the original public replies still stop. Controls substituting only a conforming last reply pass. The live calls above predate that wording. Its effect on model behavior is unknown.
