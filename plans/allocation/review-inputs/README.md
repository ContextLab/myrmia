# What does the reviewer get to see?

[Protocol and decision rule](plan.md) · [Per-draft measures and targets](preparation.json) · [Original runs](../format-trial/README.md) · [Earlier controls](../paper-review/README.md)

## The comparison stopped after 15 verified calls

**Five replies parsed as verdicts. None earned independent credit.** The collector at 0bdd0c9 recorded the 16th reply, then observed two connected endpoints where there had been zero before the call. There was no unresolved lease. The snapshot cannot identify who owned the connection or prove it changed any reply. The collector stopped under the original isolation rule. That last receipt is excluded. The other 35 calls were never started. Do not resume or replace this series. No paired estimate or advancement decision is available.

[Observed decisions and usage](results.json) · [Capture digests](proof.json) · [Evidence label test](../passage-labels/README.md)

This was a first-reply experiment on saved drafts. No model command was executed. No answer was revised, published or sent to a user. All 15 verified calls concerned five original drafts from three papers. None of the constructed controls ran. The two excerpt-only conditions had already failed the preflight requirement for resolvable controls.

| Verified outcome | Calls |
|---|---:|
| Parsed approval without sufficient proof | 2 |
| Parsed rejection with at least one unsupported objection | 3 |
| Attempted approval that failed parsing | 1 |
| Command-shaped reply without the required prefix | 6 |
| Standalone command | 1 |
| Replied with an answer instead of a review | 2 |

**Follow the actual calls.** On the collection machine open `.benchmarks/review-inputs/reviews.html`. Start with the original user question and saved draft. Next follows send order. Each step identifies the condition, model, exact prompts, available material, response, changes and usage. Expand the request and draft to check which statements belong to the candidate. Use **Same draft** to compare separate calls on the same text. The final step shows the excluded response and why collection stopped. The earlier user-facing runs remain available separately in `.benchmarks/format-trial/walkthrough.html`.

* C repeats the recorded first request. S adds an instruction in a system message. F adds that message and prefixes the original request with the full paper. Even the full-paper request still contains earlier planner suggestions and command examples.
* On call 2 (0-A-S) two judges considered deletion a usable fix for the citation gap. The third disagreed. All three challenged the inference from missing excerpts. A separate check of the full paper found that blanket deletion would remove supported numerical details. All three judges also found that the reviewer mischaracterized E61 and E62 as general references to public databases. They address reuse and bias.
* On call 4 (0-P-S) the reviewer wanted to remove support for a general claim about publicly available data. The cited paragraph supports that claim.
* On call 11 (1-P-F) the reviewer correctly spotted two nonexistent IDs. It also blamed the answer for a list of IDs from a separate summary. The final object cited only four IDs. The additional criticism invalidated the rejection.
* Calls 1 and 6 gave parsed approvals. Neither proved the evidence list. Call 10 attempted an approval that failed the parser. This explains why three approval concerns appear alongside two parsed approvals.

Three separately shuffled readings per evidence level checked every verified response. A further independent reader checked all three substantive rejections and proposed fixes against the complete papers. All three had at least one inaccurate objection or remedy. We retained the minority findings. An isolated dissent about approval requires inspection. A resolved objection does not by itself block a justified rejection. Full-source support and agreement on the specific reason remain required.

| Local Qwen4 35B usage | Input | Cached within input | Generated | Request seconds |
|---|---:|---:|---:|---:|
| 15 verified replies | 89,123 | 17,642 | 983 | 115.83 |
| Excluded receipt | 1,833 | 209 | 5 | 2.19 |

The local service did not report separate reasoning counts. The charge was $0. Times exclude setup and service checks. These are first replies, so an unanswered tool request does not tell us whether a further turn would have fixed the problem. Future comparisons need an isolated worker for the duration. A clean preflight alone could not guarantee that on this shared service.

## Before inference

The nine original first reviews cover five papers. All received the saved writer output, original request, summaries, ranked passages and command instructions. Seven still had at least two optional calls when the first review began. The two exceptions were 1-A and 5-A. The latter had already used one of its two allowed repairs. All nine historical first-review timeouts exceeded 538 seconds. A diagnostic send has a separate limit of 180 seconds. A spare pair of calls alone does not establish time feasibility.

We matched each ranked passage's file and line locator to the corresponding line of the attached paper. Of 162 passages, 159 came from a line starting with a paragraph ID. On 86 of those 159 passages the passage itself omitted that ID. On 76 the ID did not appear anywhere in that review's ranked passages. These are counts of passages across runs. Repeated excerpts count each time. A summary or another part of the prompt may still mention the ID. The count alone cannot establish why the model responded as it did.

Three independent readers examined the nine drafts using only the evidence in each original prompt. They agreed on five rejections and four uncertain outcomes. The excerpt-only readers could not settle either version of the cluster-size control. The visible material introduced a configuration without giving the details. This bars the excerpt-only conditions from advancement. Both remain in the study as comparisons.

Three separate readers then assessed the same candidates against the complete sources. They agreed on one supported, correctly formatted draft (1-A) and eight that warranted rejection. The full paper settled all four uncertain original cases. It confirmed 1-A and exposed unsupported evidence IDs on 4-A, 4-P and 5-A. Both cluster-size controls could also be resolved. The source distinguishes executor count from the total number of nodes. All eight controls matched their intended labels with full evidence. These are independent judgments of existing drafts. The model still needs to recognize the differences itself.

## Reproduce the preparation

Use the private archives from both earlier studies on the collection machine. The source distribution includes the scripts and public proof files. It excludes the papers and raw model records. Work on a separate copy for an independent repetition. Keep every started series intact.

```sh
python -m unittest tests.test_role_inputs tests.test_role_trial tests.test_role_score tests.test_document_verdict tests.test_review_grade
python -m benchmarks.long_papers.role_inputs check
```

For a **new study only**, run `python -m benchmarks.long_papers.role_inputs prepare visible` once. Each reader gets only their own `cases.json` in a numbered directory under `.benchmarks/review-inputs/visible/`. For every index use only the evidence in that item. Check format separately from factual support, omissions and citations. The reader writes an ordered `votes.json` with zero-based `index`, Boolean `format`, `content` (supported, defect or uncertain) and a specific `reason`. Reconcile after all three have finished. Store a private `adjudication.json` keyed by draft, with `target` (PASS, FAIL or uncertain), agreeing reader indices in `agree` and the shared `reason`. An unresolved reason earns no credit.

Run `python -m benchmarks.long_papers.role_inputs seal visible` before preparing full packets. Repeat with `full` in place of `visible` for three different readers who check the entire source. Keys stay separate from packets. Preparing and sealing are one-use operations. The scripts verify original and control proofs, exact draft paths, assignments and packet order. The seal records the readings, separate reconciliations and original bindings. Reopening a sealed assessment verifies its inputs again.

## Collect the diagnostic

For a separate repetition, publish the newly sealed preparation in that repetition's own checkout before collecting. The published `preparation.json` here identifies this specific study. To generate the new file, serialize `role_trial.preparation(role_trial.manifest(role_trial.inputs.cases(), "preflight"))` from `benchmarks.long_papers` as JSON and commit it with the protocol. Keep the existing archive intact.

Run `python -m benchmarks.long_papers.role_trial check` to verify the seals and display disqualified conditions without inference. The [plan](plan.md) describes the local worker, estimated time and resource requirements. On a clean measured checkout with an idle local service, a new collection uses `python -m benchmarks.long_papers.role_trial collect` once. No paid calls. This measures the first review reply in isolation. It executes no model commands, writes no Myrmia notes, changes no drafts and delivers no new answers.

Use `python -m benchmarks.long_papers.role_trial inspect` after closure. The one-time `python -m benchmarks.long_papers.role_trial prepare` distributes only closed observations to independent judges. The excerpt and full-paper groups have separate judges. Each receives the unchanged common review message, candidate, question and exact reply. Full-paper packets include the added source separately. The experimental system instruction and condition names are withheld from judges.

## Verify this stopped series

On the original machine, use the sealed study, original shuffled packets, independent ratings and adjudication. The proof covers the series files from terminal status onward. The public assessment digest covers the ordered ratings, private keys and full-source audit together. These checks establish that the local files match the reported measurements. They cannot establish what happened outside the recorded service observations.

```sh
python -m benchmarks.long_papers.role_trial inspect
python -m benchmarks.long_papers.role_results > /tmp/myrmia-role-results.json
cmp /tmp/myrmia-role-results.json plans/allocation/review-inputs/results.json
python -m benchmarks.long_papers.role_reader
python -m tests.role_review_browser
```

The browser test requires Playwright and Chromium. It checks the recorded request, reply, selected draft, model, effects, next step and interrupted receipt at widths 390 and 1280. Keep the HTML and raw assessment files private.
