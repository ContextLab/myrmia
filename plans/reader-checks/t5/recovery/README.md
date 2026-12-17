# Offline controls for recovering a missing relation

These controls supplement the [design](../../../relation-recovery.md). They stay outside the frozen reader build so its observed failures can still be reproduced. They use public development text and scripted replies. Run the unit tests from the repository root with assertions enabled. The baseline intentionally requires the earlier build. Use a Git checkout with history through 96f7d3a. Run `python -I -B plans/reader-checks/t5/recovery/reproduce.py` to reconstruct the earlier source tree in a temporary directory, check all 254 original file hashes and seven control files, run the 13 control tests, and reproduce the 52 observations byte for byte. The [restoration data](history/restore.json) reverses only three files that changed between the archive and the first commit. The historical stop instruction is confined to the temporary snapshot. No run cache, weights or study inputs are needed. Success means the known failure was reproduced.

```sh
MYRMIA_CPU_THREADS=4 PYTHONPATH=. python -B -m unittest discover -s plans/reader-checks/t5/recovery -v
```

## Final review

The [live revision 28 result](../radio-r28.md) passed a pooled scan check even though only intermediate claims received challenge pages. The unchanged scorer still failed that run. The [additional observer](final_review.py) takes an expected question, answer, ordered source units, page boundaries, citations and field name from an independent test fixture. A caller supplies the complete accepted calls after authentication and replay, the bound decision ID and its support turn. The check requires the exact support input, each challenge page in order, every flagged comparison against its own page and a final field judgment on that decision. A passage seen only on another decision cannot count. Comparisons may be delayed to the end of a batch. They must be completed in order before field review.

The [tests](test_final_review.py) obtain two real reader traces with scripted replies. The historical fixture uses a four-byte approximation to tokenization. It produces page ends 10, 21 and 30. These cuts are specific to the scripted test. The positive comparison test flags a later recording. The test worker calls it compatible. The composition ID and batched mutations are modeled in memory, separate from the authenticated runs. The observer accepts a valid batch of three pages with two rivals per page. Dropping, reordering or partially comparing those rivals must fail.

This first control covers an uninterrupted, single-field case in which all final support fits the review prompts. It requires explicit comparison for every flagged challenge. It cannot validate an optional omission of background, a duplicate-claim exemption, a paged final proof or a restart probe. A future adapter must give it the authenticated accepted sequence and validated publication pointer. It cannot establish the meaning of the evidence, the existence of a composition record, or the correctness of its handoffs. These require separate checks. No approval to run a model or study follows from this test.

## Frozen expectations and the failing baseline

[The inputs and expected outcomes](expectations.json) are authored in [worlds.py](worlds.py), which has no reader imports. The script sees the input question, documents, proposed value and chosen handles. The independent check receives the expected approved answer and exact required citation set. A null answer here means that the scripted evidence and proposals do not entitle the worker to publish that answer. Some questions are answerable with a better proposal. For example, the stale proposal uses the wrong sensor even though the other sensor's test is present. The script never proposes the corrected value in that control.

Run the [historical diagnostic](baseline.py) from the archived revision 28 checkout with the controls alongside it. Its default exit code is 1 when any expected outcome fails. A harness error also fails the command. A complete observation report is required to distinguish the two.

```sh
MYRMIA_CPU_THREADS=4 PYTHONPATH=. python -B plans/reader-checks/t5/recovery/baseline.py
```

Append `--check-snapshot` to verify only that the observations, including all failures, match [the recorded run](observations.json) byte for byte. The [unit tests](test_worlds.py) independently exercise the checker. A successful snapshot check or unit test run cannot clear the reader.

* A positive duration requires the exact approved claim, original file citations and byte spans, rendered text and downloaded bytes. The order of the citation set may vary. Every displayed source must follow the actual ordered decisions. The scripts assume one intact unit per document and check that assumption.
* A negative case requires an unresolved reading, no published answer and no Markdown delivery. These observations do not certify a specific missing-link or conflict explanation. The tests do not credit incomplete runs, reader errors or unattempted proposals as successful withholding.
* The ten-file inputs place the mission identity in file 1, the choice in file 6 and the durations in files 3 and 9, using one-based file numbers. Changing only file 6 changes which duration is supported. In the negative controls a later correction, rival or tentative choice invalidates the supplied conclusion. A distinct mission supplies a positive control. The baseline reached root level 4, with leaves at level 0 and a final writer at the root. The relevant passages can still fit a single writer prompt. This tests end-to-end behavior through a deep tree with a scripted selector. It cannot demonstrate reasoning across an oversized dependency chain.
* The baseline is pinned to revision 28. The scripted reviewer supplies optimistic judgments and uses approximate tokenization. Some failures reflect new presentation rules. A mismatch in spelling is distinct from a publication without support. No live model performance is measured. These checks are separate from the new version's required proof, recovery, scope, restart and resource tests.

The observed publication record includes its actual claim, ordered unit IDs and SHA-256 digests of the rendered and downloaded text even when the publication was erroneous. The baseline verifies that both forms match the approved claim and exact cited byte intervals. The fixtures contain only synthetic public text. Internal drafts remain outside this record.
