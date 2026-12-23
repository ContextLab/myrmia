# Does Myrmia deliver a supported answer on six more papers?

One larger pooled run and direct Qwen both delivered on the [last question](../reader-capacity/results.md). Two callers got errors and the fourth Myrmia attempt failed service verification. A [deadline adjustment](../reader-deadlines/README.md) and [turn estimates](../pool-messages/README.md) then passed offline tests. Compare current routes on new content. This cannot isolate either change from the old build. It tests delivery, time, handoffs and evidence quality.

## Freeze before inference

Reserve positions 32–37 in the 54-paper QASPER training sequence, including any stopped or unstarted cases. Follow study.papers with offset 31. Positions 1–31 remain reserved. We saw the questions, titles and sizes and checked the route with a scripted plan and replies. We have no outcomes on these assignments. Use the minimum ranked question and exact rendered text and JSON instructions. Keep answer annotations closed until two independent support readings are saved. No validation data, retries, operator answers, extra guidance or route corrections.

| Paper | Bytes | Section and merge counts in scripted 12 KB control | Order |
| --- | ---: | --- | --- |
| 1902.07285 | 53,085 | 5 and 1 | AWDSP |
| 1808.05902 | 58,384 | 6 and 1 | PSDWA |
| 1711.10124 | 56,953 | 6 and 1 | SPADW |
| 1909.00338 | 48,679 | 5 and 1 | WDAPS |
| 1807.09671 | 50,457 | 5 and 1 | DWPSA |
| 1705.03151 | 48,180 | 5 and 1 | ASPWD |

Each ordering has a reverse, balancing pairwise precedence. Each of the larger scripted controls used one section and no merge. The model can still choose an unusable plan or exhaust its resources. Preserve the ordinary execution path.

Use the [five original routes and settings](../reader-capacity/live.md) on the same question and paper within each group. A and P use 12,000-byte sections, S and W use 96,000. Only P and W enable the shared pool. Each uses Client.ask with 16 calls and ten minutes, sole model, planning, no extra paragraph labels. D sends the original goal and paper inline in one direct call with 4,096 generated tokens allowed and 180 seconds. One local qwen4:35b-a3b-dflash2-nvfp4, context 262144, effective reasoning none. Compare A with P and S with W for pooled behavior, A with S and P with W for size. Pooling includes changed instructions and planning. D has a different call and time ceiling. Report cache reuse. Do not infer compute savings from a prompt count.

## Collection

Use one single-use series directory under .benchmarks/paper-series. Freeze every assignment and hash, route order and settings, clean committed revision, protocol and pinned model before any generation. Use a fresh private [isolated worker](../isolated-worker/smoke.md) and one preload per paper with the existing cold and loaded checks. Each Myrmia assignment gets separate client state. Preserve the private store, lane, disk, memory and service checks and all independent wire observations from the earlier collector. No contact with a shared service or changes to earlier reservations. The installed manifests and 1,564 blobs passed the inventory check. Local provider cost is zero. At most 390 chat sends and six preloads. Deadline ceilings total 258 minutes plus setup. Based on the earlier one-paper timings, expect roughly 20–30 minutes, with considerable uncertainty.

Stop the entire sequence on a service, resource, identity, transport, provenance or accounting failure. No restart. Preserve the attempted prefix and any sealed outcomes. An ordinary PromptError with complete checks counts as a closed outcome. A send without the required post-checks is unscored. Seal each arm, the paper completion or failure and the ordered series. Require exact membership and input/receipt agreement offline. Keep papers, prompts, raw replies and local logs private. Rehearse all orders, a first failure, an interruption after a closed prefix, changed manifests and captures, and replay of the earlier series. Use successive fresh reviews of the protocol, code and evidence until clean.

## Assessment

Primary diagnostic per method is the number of caller deliveries with support confirmed by both independent readers. Show delivery, eligibility, malformed outputs, missing predictions and excluded assignments separately. Use the [previous blind packet rules](../reader-capacity/analysis.md) per question, including direct returns. Compare the untouched caller outputs with the pinned evaluator on the single selected question in full and text-only modes. Report answer and evidence F1, including the evaluator's zeros for missing predictions. Separate closed denominators from all assigned cases and compare paired results only where both arms closed. Small training sample, no leaderboard or default change.

Inspect actual dispatch balances, resource stops, reader time extensions and whether the old ceiling would have covered the observed duration, including the measured dispatch loss. Treat timeouts as censored. Separate ordinary answers from cached, tool and incomplete turns. Audit summary and merge transfer, writer excerpts, review commands and returns. Record totals for time, tokens including cached counts, cost and optional turns. Rebuild a private walkthrough per paper, check every closed call and download against the original on phone and desktop. Require independent reviews of the internal calls and results after blind scoring. Document the observations and remaining product gaps, check installed builds, and verify the clean pushed branch.

## Review checks

Parameterize execution, stopping and replay together by the actual frozen paper order. Reconstruct this order from the protocol when verifying. A first-arm failure may leave no verified observations for a paper. Preserve and verify every earlier paper even then. Exercise this boundary on a later paper as well as the first. Keep the old single-paper defaults for its archived reader. Before running, require the current product to match commit 642bab1 and verify protocol version 9 for shared calls. Capture both preflight and attempted prefixes. A timeout must not release or erase any prior reservation.

## Reporting decisions

Show confirmed deliveries over six assigned cases for each route, with closed-case counts and exclusions beside that lower bound. Use text-only Evidence F1 as the primary native evidence measure. Also show full Evidence F1, both Answer F1 scores, unavailable-media counts and missing predictions for closed observations. For each of the four paired route contrasts above and each route versus D, report paired mean differences in confirmed delivery, text-only answer and evidence F1 and elapsed seconds over jointly closed papers. With at least four paired papers enumerate every equally likely bootstrap resample of those papers with replacement. Take nearest-rank 2.5% and 97.5% percentiles. Show the individual differences and sample size even with fewer pairs. Intervals with so few papers are descriptive, may collapse to a point, and do not justify significance or generalization claims. Direct comparisons with different budgets remain training diagnostics.
