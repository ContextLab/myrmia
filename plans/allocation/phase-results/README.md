# Can Myrmia predict the time and check a repaired answer?

**The prompt estimates were closer than the generation estimates.** In the largest miss, the writer took 10.03 seconds against a forecast of 2.05. Keep these forecasts observational. **The tram checker received the full earlier review, misclassified the correction and quoted text missing from the repair.** Myrmia withheld the answer. That protected the user from a bad approval and still left the job unfinished.

[Reviewed plan](../phase-review.md) · [Earlier attempts](../time-check/README.md) · [Observation records](observations.json) · [Timing guide](../../../docs/prompt.md#how-the-budget-works) · [Review format](../../../docs/checks.md#review-a-repaired-answer)

Open a walkthrough for the user’s exact prompt. The task index links each send to the actual messages, outputs, versions and first stop. In **Per-call budgets**, expand the forecast for each call to see the history available before sending and what the server reported afterward. Commentary is optional.

## Did the repair settle the question?

[Follow the four tram calls](tram.html). This was a fresh attempt on the previously exposed request. Both files reached all four calls. The writer’s opening list contradicted its calculation. The checker correctly rejected it but prescribed a correction that silently pooled numeric tags. Myrmia passed the full critique to both the repair writer and the next checker. The repair adopted that correction. The checker then returned

```text
PASS
1 DISMISSED "Museum, Park, Abbey, Canal"
```

That phrase appears in the earlier review. The repaired headline reads “Museum, Park, Abbey, and Canal” with an extra “and”. The quote check failed. The reviewer also dismissed advice that the repair actually followed. **No answer reached the user.** Four of 16 calls were spent in 238.69 seconds. The stop was an unclear approval, with time and calls remaining.

The four paths are valid if numbers denote lines with free transfers. The files leave the first field unlabeled. The answer assumed lines and never addressed the other reading in the frozen rubric. With edition 7 only, four rides reach Abbey, Museum and Park. Edition 6 has no outgoing Quay link. Neither checker raised that issue or asked the user. This attempt demonstrates continuity of the recorded objection. It supplies no live evidence that the checker can detect or resolve the missing assumption. The [earlier returned answer](../time-check/tram.html#repeat-strict-10) remains a separate observation.

## What did the clock predict?

These five separate timing tasks use one shared state and a sequence of independently written, 170-byte requests. The first three supply service history. No model weights were trained. The next two use earlier measurements only, including the fourth task when predicting the fifth. The solver and checker keep separate histories. All four published replies reopened byte for byte on state copies. Reopening the failed tram and van runs on copies preserved both error messages and showed no published artifacts.

| Walkthrough | Independent answer | Client result | Elapsed |
| --- | --- | --- | ---: |
| [11 · Train](clock11.html) | 14:07 | Exact | 11.56 s |
| [12 · Invitations](clock12.html) | 108 | Exact | 11.59 s |
| [13 · Room](clock13.html) | Cedar | Exact | 10.79 s |
| [14 · Average sales](clock14.html) | 18 | Exact | 8.05 s |
| [15 · Van log](clock15.html) | J23 | No answer | 30.43 s |

**Four of five** matched after trimming whitespace, including **one of the two** after the initial three. The van writer opened with K12 and corrected itself to J23 in a longer explanation. The reviewer rejected the contradiction and the violation of the code-only request. The two-call limit prevented a repair with a new check.

Each pair below shows **forecast / measured seconds**. Service includes residual transport time. The slow scenario combines sample extremes with a 25% margin. No deadline was changed.

| Call | Prior samples | Prompt | Generation | Service | Slow scenario |
| --- | ---: | ---: | ---: | ---: | ---: |
| [14 · Writer](clock14.html#timing-strict-14-cost) | 3 | 1.96 / 1.91 | 0.12 / 0.08 | 2.10 / 2.01 | 2.85 |
| [14 · Checker](clock14.html#timing-strict-14-cost) | 3 | 2.68 / 2.58 | 5.98 / 3.43 | 8.67 / 6.02 | 14.31 |
| [15 · Writer](clock15.html#timing-strict-15-cost) | 4 | 1.94 / 2.40 | 0.10 / 7.62 | 2.05 / 10.03 | 2.85 |
| [15 · Checker](clock15.html#timing-strict-15-cost) | 0 | — / 5.35 | — / 14.95 | — / 20.31 | — |

Three of four evaluation sends had forecasts. Coverage was three of ten including the initial timing calls, and zero of four on the separate tram run. Across the three predictions, mean absolute errors were 0.20 seconds for prompt processing, 3.37 for generation and 3.57 for service. Two service forecasts were high and one low. None predicted a shortfall against its actual send limit. No sends timed out. There is no estimate here of how often the policy would refuse feasible work.

The van writer generated **174 tokens against 3.5 expected** from four earlier responses of three to six tokens. Even the slow scenario missed. The longer draft pushed the checker’s prompt from the earlier 742–745 byte range to 1,101 bytes and thus a different size band. The existing scheduler’s separate whole-job estimate was 11.97 seconds with a conservative 15.83, including the save allowance. It also underestimated this attempt. A short user prompt and an instruction to reply briefly are weak guarantees about generation length.

## How to reproduce and interpret the evidence

- The frozen build was `f5a37a335a559c43cecb3d9edd219d9312f888e8` installed from a Git archive with Python 3.12. Each batch started one local CPU server with one slot, four threads, context 32,768, no warm-up, cloud disabled, automatic reasoning and `sole_model=True`. The first batch used the unchanged strict Client.ask observer, [original tram materials](../../stage-0/README.md#what-the-evaluator-supplied), fresh state and default ten minutes and 16 calls. The second server disabled prompt caching for the cold timing experiment only. Use the original requests in order with the same registered worker and state, `plan=False`, two calls and 120 seconds each. These are diagnostic settings. Neither batch represents a default installation or a benchmark score.
- Two fresh readers independently checked the six outcomes and all 14 calls against frozen criteria. They had no role in the runs. No questions were answered, prompts rewritten, candidates edited or failures retried by the evaluator. Every reply matched the single local Qwen4-35B-A3B Q4_K_M identifier. Both servers reported 56,376,690,560 parameters. Weight provenance remains unverified. All 14 sends returned paired timings with zero cached input. Other local activity included offline tests. Raw state stays local. Model directory names are omitted from the displayed payloads and their digests.
- The earlier four [server series](../time-check/observations.json) reconciled 24 completed prompt and generation timing pairs with usage, accounting for cached input. Four interruptions had no complete pair. In chronological order and keeping states separate, no earlier series had three preceding comparable uncached answers for a new prediction, even before filtering by request size. This was an offline consistency check using archived server records. It does not establish live forecast performance.
- Server startup took 31.82 seconds for tram and 22.43 for timing before the requests. Local inference fees were USD 0. Usage covers all returned generated tokens. Public-text retokenization cannot determine exact reasoning usage. Queue and service are application intervals. The server phases overlap service. The timings cannot establish compute savings or isolate the effect of the new checks.

| Batch | Elapsed | Sends / replies | Input / generated tokens | Queue / service s | Server prompt / generation s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tram | 238.69 s | 4 / 4 | 5,269 / 2,917 | <0.01 / 238.43 | 81.66 / 156.72 |
| Timing | 72.42 s | 10 / 10 | 1,746 / 1,045 | 0.01 / 72.11 | 26.52 / 45.48 |

The [delivery checkpoint](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change) remains open. Before enforcing new cutoffs, evaluate generation-length uncertainty and needless stops on disjoint realistic workloads. Assess ambiguity detection independently of reviewer format compliance.
