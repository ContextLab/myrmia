# Make verification robust to spacing

## Quick review

Start with the [two clip approvals](recheck-results/clock02.html). Both checkers justified $104. One blank line stopped delivery. In the [last study](recheck-results/README.md), three of four correct revisions were lost this way. Neither a timeout nor a lack of earlier drafts explains those three stops. The checker's recorded judgment and what the caller received are separate outcomes.

Implement step 1 here. Accept blank separators only between complete records of an otherwise valid scoped approval. Preserve every original message. Prove on the saved public replies that the decision changes only when the existing checks pass. The later steps below describe the matched evaluation, practical tasks and resource work in order. Do not advance the delivery or allocation gates on replay evidence. Keep the [practical requirements](../practical-implementation.md) and the user's requests authoritative.

## Protocol choice

| Approach | Decision and evidence needed |
| --- | --- |
| Tolerant reader | Use now. The three recorded approvals already contain the required evidence, verdict and exact excerpts. Removing only internal empty rows in a private parsing view should be sufficient. |
| Structured model output | Retain one typed record per line and JSON-encoded excerpts. Parse into a definite ordered sequence with a separate pass/fail/no-verdict decision. Keep the prompt and transport identical to `e9a8b75` for a controlled comparison. A second model-facing JSON schema would change prompts, need provider support or another text parser, and must coexist with file and note commands. Test it separately only if substantial structural failures remain. Require exactly one variant, no duplicate or extra fields, and the same semantic checks. |
| Automatic clarification | Keep the explicit user question route and normal repairs of genuine failures. A new model turn on malformed text could reverse the judgment, spend a reserved call or hide a failure. None of the three losses needs one. Leave unresolved approvals unpublished. Consider a separate capped experiment only with measured residual need, full original context, a single paid-from-budget attempt, no new evidence or decision, and both replies retained. |

## Step 1 implementation and checks

1. Review this plan against the user prompts, previous evidence and implementation with fresh readers. Address issues including earlier gaps and repeat to clean before code. Start with failing tests. Review the implementation and results in fresh rounds through clean.
2. Version new scoped linked final-text contracts as 4. Keep discovery of eligible quantitative requests, writer and checker prompts, planner isolation, tools, scratchpad, file access, source versions, task ownership, reasoning limits and costs unchanged. Preserve 1–3, unversioned receipts and all unscoped, child, exact, document, browser, command and scripted paths. Apply all version 3 safeguards to 4, including the checked answer digest at binding and settlement and the prior-draft rules. Unknown versions must stop.
3. For a v4 approval beginning with BASIS or CASES, inspect physical LF or CRLF lines. Only a complete internal line containing zero or more ASCII spaces or tabs may be skipped. Preserve existing outer trimming. Never join fragments, trim nonempty lines, rewrite JSON, extract from prose or drop nonblank material. Reject unexpected control separators. Require the evidence pair, then PASS with a single exact quote on initial checks, or PASS alone and one ordered numbered FIXED or DISMISSED quote per applicable earlier failure on rechecks. Check all records to the end. Keep mixed, duplicate, missing and malformed directives blocked without repair. Do not normalize FAIL or FAIL ASSUMPTION. Preserve legitimate multiline feedback.
4. Both live and restart settlement must judge against the actual answer, applicable instructions and delivered sources. Preserve numeric boundaries, distinct cases, labels, evidence authorization, bare-rate guard, full-answer shape and all failure paths. Whitespace cannot turn an invalid compact approval into a pass. Unsupported, contradictory or wrong answers remain a risk even with structurally valid evidence. A parser cannot establish entailment. Keep independent grading.
5. Keep the raw checker receipt, public reply, original check evidence on success and returned artifact unchanged. Expose version, review identifier, number of ignored separator lines and parser outcome without duplicating message bodies. Keep a spacing decision distinct from publication. No extra calls, retries, generated verdicts or changes to the user's requested format. Preserve accounting and normal repair when a valid review uncovers a bad answer shape.
6. Test initial and repaired BASIS and CASES, multiple objections, LF/CRLF, whitespace-only gaps, quoted escapes, duplicate and conflicting verdicts in both orders, missing quotes and numbering, stale evidence, altered drafts, output shape, multiline failures, unsupported sources and obsolete contracts. Include restart with a charged review and no new send. Exercise the actual public client with mocked replies. Reuse all eight recorded attempts from the last study across old and new rules, changing no replies. Verify every changed decision, artifact and charge, and keep the older malformed seed and pottery replies blocked. Separately compare compact and spaced forms for positive and negative controls. Report all outcomes including exceptions, limitations and any changed failures. Leave original walkthroughs and observations untouched.
7. Run focused and broad offline suites, browser smoke, lint, strict documentation build, portable evidence audit and package checks including the replay tests in the source archive. Update checks documentation, navigation and handoff. Keep raw state and caches outside version control.

### Decisions from plan review

* The original reference used v2 and candidate used v3. Never upgrade their receipts. In separate fresh mocked runs use all eight captured public sequences under the strict `e9a8b75` v3 rules and under v4. Compare first outcomes through `Client.ask`. Expect exactly three newly returned answers, six correct v4 returns reopened byte for byte and two unchanged question exceptions, with 30 sends per set. Compare each against the independently graded key. These are controlled replays of public replies, not new live results. Exercise actual restart under stored v2, v3 and v4 rules separately.
* Version 3 treats duplicate FAIL lines and numbered FIXED or DISMISSED directives inside a failure as repair instructions. Version 4 must block those directives on their own lines in either case, including after blank lines, without consuming a repair. Keep ordinary multiline feedback with words such as “cases” intact. Never apply spacing recovery to a failure.
* Record the parser information with the check or make it idempotent per review. Simulate a crash between verdict processing and publishing the check. Require one settled decision per review, four total calls on the two-writer recovery path and no extra dispatch or charges.

## Step 2 matched evaluation

Before any tuning on new outputs, freeze the two commits, settings, independent tasks, scoring criteria, scripts, file hashes, order and analysis. Use at least 20 fresh requests. Include six multi-step calculations with different units and rounding, four ambiguity or explicit-rule counterparts, four attached-source tasks including conflicting or long inputs, two exact-format transformations, two code or data tasks and two multi-source summaries. Record actual scoped coverage and which rechecks occur naturally. No forced failures. Do not replace uninformative cases.

Use one local Qwen4-35B file and record its actual identifier and metadata. Compare a direct single call, ordinary Myrmia at `e9a8b75` and the reviewed build. Send identical user requests and attachments. For direct calls supply the complete files verbatim with names and boundaries when they fit. Record overflow rather than hand-select excerpts. No harness suggestions, tools or repairs on direct calls. Use the same writer settings and record actual model limits. Use the public Client with `sole_model=True`, otherwise default planning and limits and automatic reasoning, one worker, fresh state per arm, separate servers, no competing inference or prompt cache. Rotate arm order across matched blocks to reduce load bias. Do not intervene, answer questions, substitute prompts, execute generated code on the host or retry. Retain blocked starts.

For 20 cases allow at most 660 sends (20 direct plus 40 × 16), ten minutes per start, up to ten hours of request windows plus setup and counting. The last eight harness starts used about 512 seconds, so forty similar starts alone would take about 43 minutes. Direct calls and longer inputs add time. Recheck disk and server availability before launch. Local inference fees are $0. Estimate separate fees and obtain authorization before any paid evaluation.

Confirm the returned model identity on each call. Count each exception or missing identity. Distinguish the fixed-model condition from the as-shipped experience. A one-call baseline is diagnostic only. Treat overflow as ineligible for that paired diagnostic and keep it in the start ledger. Require the [equal-budget direct workflow](../practical-evaluation.md) with matched tools, permissions, file access and multiple calls before making a claim of comparative advantage.

Two independent graders score subjective outputs blind to condition before reading process traces. Record disagreements and resolution. Both inspect original requests, files, all internal calls and reopened outputs against withheld keys. Preserve first user outcomes, useful questions and user effort separately. Count correct deliveries per start, wrong publications, unsupported approvals per approval, incorrect objections per check, lost correct drafts by reason, actual exposures to rechecks, timeouts, steps, elapsed time, input and generated tokens, reasoning when known and cost. Compare matched wins and losses and report per-route coverage. Direct results cannot isolate model ability from prompt and compute differences. Use fixed-reply replay to isolate the parser. Publish prompt-first interactive traces, exact model-visible messages and public replies, review decisions, optional commentary and downloads. Check links, keyboard and mobile layouts. Repeat independent reviews. Investigate any new unsupported publication or regression before advancing.

## Steps 3 and 4

Return to [practical workloads](../practical-implementation.md) and [published evaluations](../published-benchmarks.md), including app building and interaction testing, research and experimentation, literature and citation checking, proofs and large collections. Use the existing workload-specific checks and published protocols. Compare with simpler and stronger baselines and disclose model, prompt, budget and harness failures separately. Do not count local diagnostics as benchmark scores.

Resume resource work under the [existing stage order](../planning-and-resources.md#4-implementation-order-and-acceptance-tests). Compare credible direct and split routes, reserve final verification and delivery, check context and deadline forecasts on real calls and protect file and note access. Require the existing restart, clarification, artifact and interface checks. No new threshold based solely on a small study.

## Review before implementation

The first reviewers added the historical replay boundary, duplicate directive and restart controls, blind grading and direct workflow distinction above. Two fresh readers found no remaining material blockers before implementation.

## Step 1 results

**Three previously blocked deliveries passed in offline replay.** We supplied the same 30 saved public replies in each condition. Each ran through the public Python Client with mocked transport. The strict reader returned three solutions across the eight recorded sequences. Version 4 returned six. Both surfaced the two genuine clarification questions through exceptions.

| Original saved sequence | Strict v3 replay | v4 replay | Blank lines skipped |
| --- | --- | --- | ---: |
| [Crates, reference](recheck-results/clock01.html#reference-strict-01) | Spacing error | 9 more crates | 2 |
| [Crates, candidate](recheck-results/clock01.html#candidate-strict-01) | Spacing error | 9 more crates | 2 |
| [Clips, reference](recheck-results/clock02.html#reference-strict-02) | $104 | $104 | 0 |
| [Clips, candidate](recheck-results/clock02.html#candidate-strict-02) | Spacing error | $104 | 1 |
| [Picnic, reference](recheck-results/clock03.html#reference-strict-03) | Clarification | Same question | 0 |
| [Picnic, candidate](recheck-results/clock03.html#candidate-strict-03) | Clarification | Same question | 0 |
| [Editing, reference](recheck-results/clock04.html#reference-strict-04) | 332 | 332 | 0 |
| [Editing, candidate](recheck-results/clock04.html#candidate-strict-04) | 332 | 332 | 0 |

The links show the **original live outcomes**. Each row reuses the same user prompt, any attachment, and each planner, writer and checker response in order. The replay registers the recorded model filename as a local mock with a 32,768 context. It forces only the scoped rule version for the strict control. The original v2 reference and v3 candidate records are unchanged. Call identities, budgets and times in the linked walkthroughs describe those earlier runs. Replays used no live inference.

Each pair of mocked runs sent identical application messages, model identifiers and generation limits. Each condition accounted for eight planning calls and 22 charged run attempts. Every returned file reopened byte for byte as the final writer reply. The independently graded [original criteria and judgments](recheck-results/README.md#where-the-answer-went) identify the correct revisions. The stored reviewer replies match the captured text including blank lines. Recovery after interrupting a charged recheck recorded one spacing event and no duplicate charge. The same spaced approval stayed blocked under stored v2 and v3 rules.

Run `python3 -m unittest tests.test_verdicts tests.test_rechecks tests.test_answer_checks tests.test_review_history` in a development environment. The [replay and controls](../../tests/test_verdicts.py) include invalid approvals, missing or extra records, mixed failures, unsupported sources, answer formatting and escaped strings. The earlier [seed and pottery approvals](independent-results/README.md) still stop when their original replies are replayed.

See the [protocol guide](../../docs/checks.md#evidence-in-a-recheck). The checker still sees the same compact instructions. The harness reads complete lines and preserves every other check. A well-formed approval may still be wrong. These replays measure handling of known replies only. They provide no new estimate of model accuracy, end-to-end reliability, timing or performance relative to direct calls. See the [fresh evaluation](twenty-results/README.md) for separate evidence.

## Step 2 results

[All 60 starts](twenty-results/index.html#index) finished. Each Myrmia build delivered 13 correct solutions on 20 tasks, with different successes. Direct Qwen delivered 16. No live approval used spacing recovery. Fixed-reply replay showed no decision changes in the new sample. The [analysis](twenty-results/README.md) identifies eight lost correct drafts and five wrong deliveries across both builds. Keep allocation on hold.
