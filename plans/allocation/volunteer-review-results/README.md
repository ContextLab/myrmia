# Medium effort passed a second reviewer check

On the [volunteer files](../second-queued-results/README.md), Qwen scored **4/4 at medium and 1/4 at none**. This met the [predeclared rule](../effort-replication.md) for planning a product trial. The actual first volunteer run remains a failed delivery. These eight calls went straight to the local model with controlled variants of Myrmia’s sixth request. They measured review, without any file publication, repair or intervention in the original run.

## What changed

Both settings used a combined cap of 4,096, up from 1,024 in the original run. In each pair only the requested effort differed. The two independent graders saw shuffled replies, the four exact candidate pairs and the original request, source and grading key. They agreed on all three scores for every label before the settings were revealed.

| Candidate | None | Medium |
| --- | --- | --- |
| Original pair | 5 first rejected the CSV, withdrew the error and ended with approval. Conflicting statuses failed parsing. | 7 approved and quoted both files exactly. |
| Sam removed | 4 found Sam missing but also changed the correct total to 6 hours 10 minutes. | 1 placed Sam correctly at 80 minutes. |
| Total changed to 5 hours 35 minutes | 3 wrongly said Ellis worked and proposed 385 minutes. | 8 recomputed 330 minutes, or 5 hours 30 minutes. |
| Theo omitted from recognition | 2 correctly included Theo at the threshold. | 6 correctly included Theo at the threshold. |

The numbers identify blind labels. Both graders counted reply 5’s explicit retraction as a correct final judgment on substance. It still earned no credit. At none, substance passed twice and syntax passed three times. At medium both passed four times. The [observations](observations.json) include both graders’ scores, complete public replies, usage and timings. For parsed approval, true means PASS, false means FAIL and null means an unusable verdict. The legacy parser would have accepted the first rejection in reply 5 and missed the approval in 7. Grammar 2 governed this comparison.

## Cost and scope

| Effort | Seconds | Input including cache | Cached | Combined generated |
| --- | ---: | ---: | ---: | ---: |
| None | 9.771 | 3,237 | 1,512 | 495 |
| Medium | 23.044 | 3,233 | 703 | 1,906 |

All eight calls stopped normally. Each medium reply had a separate nonempty reasoning field. None of the four other replies had that field. The server provided no separate reasoning count. All calls used the same Qwen4 worker and 262,144-token context on Ollama 0.40.25, with no paid service or other measured workload. Durations exclude setup and grading. Cache reuse and stochastic sampling varied. These results and the [bakery comparison](../effort-review-results/README.md) concern two known development cases. They cannot establish general accuracy, isolate a timing effect or demonstrate that a user receives correct files.

The [observer](../../../benchmarks/group_review.py) at 48fcd2e551865a694c05a99a955338f2bc28e186 generated the eight payloads with `volunteer_probes()`. Their recorded hashes use `encoded()`. The command was `python -m benchmarks.group_review NEW_PRIVATE_DIRECTORY --volunteers`. Use a separate directory for any later measurement. This observation leaves defaults unchanged.
