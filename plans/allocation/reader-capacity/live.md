# Does reducing the number of handoffs help on a long paper?

## Fixed before generation

Use only the training assignment selected by reader_capacity.target. Its key is 1806.11322, question 7426a6e800d6c11795941616fc4a243e75716a10. The previous five long-paper series reserved positions 1–30, including incomplete and unstarted cases. The next case has 79,164 bytes. We inspected the question and scripted the delivery path. Keep references and prior model outputs out of the prompts. Do not consult answer annotations until blind support decisions have been recorded. No validation data. No outcome-dependent changes to the plan.

Run in order **A, W, D, S, P**. This alternates ordinary and shared assignments within each size and puts the direct comparison in the middle. Retain cache counts when available. One service can reuse cached prefixes. Neither speed nor quality differences on one question establish a general effect.

| Key | Section bytes | Pool | Route |
| --- | ---: | --- | --- |
| A | 12,000 | Off | Ordinary tree |
| W | 96,000 | On | Large sections and pooled instructions |
| D | Whole paper inline | None | One direct Qwen request |
| S | 96,000 | Off | Large sections |
| P | 12,000 | On | Ordinary sections and pooled instructions |

For A, W, S and P submit the unchanged goal and paper.txt via Client.ask with the measured local worker, sole_model enabled and paragraph_labels disabled, reasoning auto, default planning, 16 calls and ten minutes each. Set only shared_pool and DocumentOptions(section_bytes=...) according to the table. No answer hints, operator tools, manual splits, repairs or caller responses. All nodes remain automatic. Pool settings also affect prompts and planning. For D use the pinned direct payload, same goal plus blank line plus paper, 4096 generated tokens, 180 seconds, no help. Record only public replies and usage. For every call require the selected Qwen4 model, reasoning effort none and the pinned service.

## Observation

Freeze the clean commit, plan and input digests before inference. One new directory under .benchmarks/reader-capacity, single use. Follow the private [startup and stopping plan](../isolated-worker/smoke.md) unchanged. One preload. Keep the same owned listener alive for all five settings. Fresh client state for each Myrmia submission. Check memory, available disk, service version, digest, 262144 context, listening owner, connections and leases before and after each assignment. Verify and close the process group, listener and temporary model store. Observe chat payloads, endpoints, matching public replies, usage and metadata checks as in the [five-call example](README.md). Check the direct arm separately using the previous direct observer redirected only to the dedicated endpoint. Stop the series on a service, observation, accounting or resource failure. Preserve the partial evidence and failed or unstarted assignments. Never retry an arm. A settled caller error with a verified trace is a result. No provider charge. At most 65 model calls plus preload. The request deadlines sum to 43 minutes, excluding service startup, checks and cleanup. Previous 14-call requests took about a minute. Allow several minutes overall.

Rehearse the collector offline with simulated service responses. Verify changes to options, original inputs, mismatches and partial evidence are detected. After each verified arm seal digests of the observed JSON files. Record the service closure and final manifest separately. Recheck before analysis. Keep raw papers, outputs and traces private. The observed receipts and archived walkthrough remain the ground truth. Rebuild a private step-by-step guide with accurate labels and compare with the saved records. Include outcome errors and failed commands.

## Evaluate once

For each completed arm report caller text availability, parsing, native text and full answer and evidence F1 from the pinned evaluator, and support. Only caller deliveries and eligible direct replies qualify. Use the existing strict JSON parser and native missing-prediction handling. No draft substitutions, Markdown stripping, replacing IDs or manual fixes. No grade for an excluded or unstarted assignment. No aggregate over missing arms.

Before computing native scores, give two fresh independent reviewers the original question, paper and each distinct gradeable response without arm labels or gold answers. Require citations to exist and jointly support the complete answer, no material unsupported claims, and an adequate response to the whole question. For Unanswerable require no evidence IDs and no answer in the paper. Require both to agree for supported credit. Keep disagreements unresolved. Save blind decisions privately. Report the effects on reading and follow-up calls, merged evidence, drafts and verdicts, spending, provider usage and elapsed time. Inspect the internal calls and results with fresh reviewers. Update docs, test the packages and push after clean review. The observation can motivate a larger study, never a default change on its own.

## Review safeguards

Retain the earlier paper observer alongside the private endpoint observer. Match response flags to actual calls and use observe.accepted on the publishing attempt. A flagged terminal reply, tool turn or incomplete finish remains ineligible even when delivered. Keep the caller count distinct. A clean subsequent repair can qualify. Exercise both before running. Before native grading, isolate only this question using grade.selected to avoid evaluating other annotations on the paper. Bind the question and rendered file hashes to the frozen manifest.


## Before the first live call

The rehearsal revealed that passage_links.prepare excludes shared_pool. The first draft of this protocol requested paragraph labels everywhere. That would enable extra labels only on the two fixed routes. Disable this experimental overlay for all four submissions and verify its absence on every send. Preserve all original IDs in the paper, the communication instructions of each setting and the earlier synthetic control. This change precedes any live assignment. Neither this study nor the synthetic control estimates the effect of adding labels.
