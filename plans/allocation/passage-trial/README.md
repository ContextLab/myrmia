# Testing paragraph labels on fresh papers

[Study design](../passage-labels/live.md) · [Earlier replay with fixed answers](../passage-labels/README.md#delivery-through-the-client) · [Preparing the evaluation data](../long-papers/README.md#how-to-reproduce-the-comparison)

The independent unit is a paper. A is the ordinary client. L requests paragraph labels. D is direct Qwen with the whole paper. Only A and L have a task tree. Each assignment uses a fresh profile. This comparison uses QASPER training questions.

## Reproducing the collection

At the measured collection revision, from a clean checkout with the verified training file and evaluator, run the offline checks first. Use Python 3.12 and a private state directory.

```sh
python -m unittest tests.test_passage_links tests.test_paragraph_delivery tests.test_passage_trial tests.test_format_trial tests.test_live_planning
python -m benchmarks.long_papers.control
python -m benchmarks.long_papers.run rehearse --passage-trial
```

For an independent new collection only, require the pinned, idle service in the plan. Run `python -m benchmarks.long_papers.run series --passage-trial` once. Never reuse a started series. Observe the terminal record, then run `python -m benchmarks.long_papers.grade --passage-trial` once before changing tracked files. Private captures, grading keys and blind answer packets stay under `.benchmarks/passage-trial`. A terminal stop permits descriptive results for verified cases only. No paid services. The ceiling is 198 calls and 138 minutes of assignments plus setup.

The observer records a digest of the complete request before and after the label check. Each observation belongs to a worker attempt and its preparation order. Removing the recorded span must restore the exact digest. Verify the actual request against the transport receipt and the paragraph associations against the paper. A request prepared before a confirmed budget or forecast stop gets a separate unsent record. A canceled send earns no exposure. A heading copied by a model can reappear in a later prompt. The audit tracks these separately from the list inserted by Myrmia.

Native metrics and verification of the observed requests run before independent grading. A caller error, an answer with invalid references and a correct draft that the reviewer declined to release are different outcomes. Only a supported caller return can count as a success.
