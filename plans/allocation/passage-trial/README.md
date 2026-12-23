# Testing paragraph labels on fresh papers

[Study design](../passage-labels/live.md) · [Earlier replay with fixed answers](../passage-labels/README.md#delivery-through-the-client) · [Preparing the evaluation data](../long-papers/README.md#how-to-reproduce-the-comparison)

The independent unit is a paper. A is the ordinary client. L requests paragraph labels. D is direct Qwen with the whole paper. Only A and L have a task tree. Each assignment uses a fresh profile. This comparison uses QASPER training questions.

## Stopped after one direct call

**No Myrmia request ran.** The service had only the pinned Qwen loaded before the direct request. The post-call check saw both Qwen and Llama 3.2 3B. The snapshots do not establish who loaded Llama, whether it ran during the call or whether it affected Qwen. The direct receipt names Qwen. The second loaded model violated the single-model condition and the collector stopped. All service connections were idle at both checks.

[Coverage by assignment](results.json) · [Excluded usage](stop.json) · [Archive digests](proof.json)

| Route | Closed | Excluded | Never started |
|---|---:|---:|---:|
| Default Myrmia | 0 | 0 | 6 |
| Paragraph labels enabled | 0 | 0 | 6 |
| Direct Qwen | 0 | 1 | 5 |

The excluded direct receipt reports 12,408 input tokens, zero cached input tokens and 265 generated tokens over 22.60 seconds. The service did not report separate reasoning usage. Local provider charge was $0. The grader produced no predictions, scores, differences or blind assessment items. This run provides no evidence about actual model use of the paragraph list.

The existing lanes coordinate Myrmia clients. A different application can still use the same service. A previous reviewer study also [stopped after a service check](../review-inputs/README.md). Before reserving more questions, test a dedicated local worker with no shared endpoint and verify that it preserves the context checks and local model settings. Leave other applications and loaded models alone. Keep both studies closed.

## Replaying the stop

On the collection machine, run `python -m benchmarks.long_papers.passage_stop` and compare stdout with `stop.json`. This checks the pinned assignments, service snapshots, failed isolation check, recorded direct request, usage and absence of scores. It rebuilds `.benchmarks/passage-trial/walkthrough.html`. Only status is available for each assignment because none closed. Check the page with `python -m tests.passage_stop_browser`. For a complete example, see [the earlier walkthrough with a separate offline comparison](../passage-labels/README.md#delivery-through-the-client).

## Reproducing the collection

At the measured collection revision `8010969`, from a clean checkout with the verified training file and evaluator, run the offline checks first. Use Python 3.12 and a private state directory.

```sh
python -m unittest tests.test_passage_links tests.test_paragraph_delivery tests.test_passage_trial tests.test_format_trial tests.test_live_planning
python -m benchmarks.long_papers.control
python -m benchmarks.long_papers.run rehearse --passage-trial
```

For an independent new collection only, require the pinned, idle service in the plan. Run `python -m benchmarks.long_papers.run series --passage-trial` once. Never reuse a started series. Observe the terminal record, then run `python -m benchmarks.long_papers.grade --passage-trial` once before changing tracked files. Private captures, grading keys and blind answer packets stay under `.benchmarks/passage-trial`. A terminal stop permits descriptive results for verified cases only. No paid services. The ceiling is 198 calls and 138 minutes of assignments plus setup.

The observer records a digest of the complete request before and after the label check. Each observation belongs to a worker attempt and its preparation order. Removing the recorded span must restore the exact digest. Verify the actual request against the transport receipt and the paragraph associations against the paper. A request prepared before a confirmed budget or forecast stop gets a separate unsent record. A canceled send earns no exposure. A heading copied by a model can reappear in a later prompt. The audit tracks these separately from the list inserted by Myrmia.

Native metrics and verification of the observed requests run before independent grading. A caller error, an answer with invalid references and a correct draft that the reviewer declined to release are different outcomes. Only a supported caller return can count as a success.
