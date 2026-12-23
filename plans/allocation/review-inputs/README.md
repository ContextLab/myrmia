# What does the reviewer get to see?

[Protocol and decision rule](plan.md) · [Per-draft measures and targets](preparation.json) · [Original runs](../format-trial/README.md) · [Earlier controls](../paper-review/README.md)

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
