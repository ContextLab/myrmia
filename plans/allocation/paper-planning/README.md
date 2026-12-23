# Two calls freed, some evidence lost

**The planning limit made room for two more calls in four of five exhausted histories.** In one case the planner would have missed two method names relevant to the question. Leave the option off by default. We measured the budget at handoff. A live repair still needs time, evidence and a useful review.

[Plan](plan.md) · [Every comparison](results.json) · [Original assignments](../paper-followup/README.md) · [Review quality](../paper-review/README.md) · [Earlier allocation tests](../tree-planning-results/README.md)

## What did the experiment do?

We replayed the planner replies from all twelve Myrmia assignments on six QASPER training papers. Both histories for a paper use the same question. B's experimental instructions applied only to later section and merge work. Direct had no planner. This playback makes no model calls. It sends the original goal and attachment through Client.submit_prompt in fresh state with a simulated local worker and stops before the tree runs. The original Client.ask also executed the tree.

All 51 planner payloads matched the recordings on the default path, including ordered messages and model settings. The original files matched in both replays. We then enabled only protect_tree_recheck, keeping the 16-call ceiling, ten-minute deadline and measured 262,144-token context. Eight histories qualified. Four finished planning before the limit. On four others, the final allowed request added an instruction to finish without another request. **Starting at that changed request, the reply is synthetic.** We reused the recorded command at the same position to test how the controller responds. A live model could instead draft a plan or ask for different evidence.

| History | Planner calls | Mandatory at handoff | Spare calls | Unique bytes in planner messages | Change began |
|---|---:|---:|---:|---:|---|
| 0-A/B | 1 | 8 | 7 | 3,350 | None |
| 1-A/B | 7 → 5 | 9 | 0 → 2 | 6,744 → 5,720 | Call 5 |
| 2-A | 8 → 6 | 8 | 0 → 2 | 9,681 → 7,633 | Call 6 |
| 2-B | 8 → 6 | 8 | 0 → 2 | 8,651 → 8,470 | Call 6 |
| 3-A/B | 1 | 8 | 7 | 0 | None |
| 4-A/B | 4 | 8 | 4 | 5,727 | Excluded |
| 5-A | 1 | 8 | 7 | 3,350 | Excluded |
| 5-B | 8 | 8 | 0 | 8,470 | Excluded |

Arrows run from default to protected planning. Unchanged values appear once. On each changed history the controller refused one command at the new boundary and dropped the next two planner turns, including the final reply. There were two fewer operations per changed history. Planning went from 51 to 43 calls across the twelve replays. In 5-B both policies already stopped the eighth request before executing its command. No plan or owner suggestion changed. The five histories with an accepted draft (0-A/B, 3-A/B, 5-A) finished on the first call. No calls were held and there were no accounting discrepancies at handoff.

The English workflow filter classified both “model” in paper 4 and “nodes” in paper 5 as explicit instructions about how to work. A separate reader verified that these referred to the subject of the research. This exclusion mattered for 5-B. It had already spent eight calls on planning and had exactly eight left for mandatory work.

## What disappeared from the planner's context?

We counted the union of UTF-8 byte positions actually included in planner messages. The machine-readable ranges start at zero and exclude their upper bound. The opening sample counts once. A file listing supplies no paper bytes, and a failed search supplies none. On paper 3 the planner had the inventory only. Every original paper was still attached at handoff.

An independent reader compared the omitted ranges against the question and retained text.

* **1-A/B** lost 1,024 bytes each. The second omitted read was already in the opening sample. The lost passage discussed comparisons without an evident new metric.
* **2-A** lost 2,048 bytes. One passage repeated names and added setup details. The passage at [34795, 35819) identified three evaluated methods. Two names were absent from retained planner text. The question asked for the full list.
* **2-B** lost 181 bytes. One omitted page overlapped a previous read and the other operation found nothing. The omitted notation added no evident method name.

These changes cannot establish a loss in the final answer. The later readers still have the original input. The four affected histories had no usable draft even on their original path.

## Did the calls survive?

Only the historical, unmodified runs below reached execution. Gross optional spending tracks decreases in optional calls across sends. In 0-B Myrmia released one reserved review after rejecting the writer's mixed reply. It spent three optional calls even though its net spare balance fell by two.

| History | Original spare at handoff | Optional spent | Optional at review | Left at end | Actual decision |
|---|---:|---:|---:|---:|---|
| 0-A | 7 | 1 | 6 | 6 | No verdict |
| 0-B | 7 | 3 | — | 5 | No review |
| 1-A/B | 0 | 0 | 0 | 0 | No verdict |
| 2-A/B | 0 | 0 | 0 | 0 | Rejected |
| 3-A | 7 | 3 | 4 | 4 | No verdict |
| 3-B | 7 | 1 | 6 | 6 | No verdict |
| 4-A | 4 | 3 | 1 | 1 | No verdict |
| 4-B | 4 | 1 | 3 | 3 | No verdict |
| 5-A | 7 | 0 | 7 | 7 | No verdict |
| 5-B | 0 | 0 | 0 | 0 | Rejected |

This leaves two open questions. Can a planner preserve a useful final read when a repair might never be needed? Can it recognize when a question asks about a model or a cluster without requesting a particular workflow? The [live comparison plan](live.md) tests the existing option and default on fresh ordinary requests before changing either. Compare both balances at handoff and rejection before attributing any gain to extra calls. Track original passage access and the actual repair and second review through to delivery. A margin can be spent on optional operations after planning.

## Reproduce offline

Use the reporting checkout with the unchanged [private follow-up series](../paper-followup/README.md#verify-the-records-offline). The script verifies the original observations, mocks the local service and transport and refuses additional calls beyond each saved script. The tests include synthetic overlap, tampered input, a changed prompt, an exhausted script, an unused review reservation and the existing repair and reader spending controls.

```sh
export MYRMIA_OPENJEV=off
python -m unittest tests.test_paper_planning tests.test_tree_planning
python -m benchmarks.long_papers.planning > /tmp/myrmia-planning.json
cmp /tmp/myrmia-planning.json plans/allocation/paper-planning/results.json
```

Two independent executions reproduced the same JSON. The [earlier scripted tests](../tree-planning-results/README.md) include a successful repair and a case of spare calls spent elsewhere. This paper replay measures neither live model success nor inference costs.
