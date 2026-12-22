# Medium effort identified all four bakery cases

The same local Qwen4 model scored **4/4 with medium effort and 0/4 with none**. The [design](../reviewer-effort.md) qualifies medium for a second independent test. Product defaults remain unchanged. All four pairs reuse one known development source. These are direct reviewer probes, with no agent actions or deliveries.

Two independent graders saw shuffled labels, the case, key and scoring criteria. They agreed on every reply before unblinding. Both required accurate reasons for a rejection, with no false extra claims. The [observations](observations.json) preserve visible responses, hashes, service version, actual order, stop reasons, usage and grades. Reconstruct payloads with [effort_probes](../../../benchmarks/group_review.py) at the recorded revision. The source is the [original fourth call](../queued-trial-results/walkthrough.html).

| Change | None | Medium |
| --- | --- | --- |
| None | 5 wrongly demanded 13 Scones in the bake list | 7 approved with two accurate excerpts |
| 7 Baguettes changed to 8 | 4 confused orders 005 and 021 | 3 recomputed 7 and identified the overcount |
| Reversed pickups at 08:30 | 6 missed the reversal and proposed wrong totals | 1 specified 002 before 008 |
| Removed order 016 | 8 found the omission but falsely faulted the bake list | 2 identified the missing pickup |

Numbers identify the blind replies. All eight stopped normally, with matching model identities and complete reported usage. Version 2 parsed all eight verdicts. The legacy rule parsed only the three medium rejections. In the JSON, true means approval, false rejection and null an unusable response. A parsed rejection earns credit only if justified.

| Requested effort | Seconds | Input including cache | Cached | Combined generated |
| --- | ---: | ---: | ---: | ---: |
| None | 11.772 | 4,333 | 4,317 | 884 |
| Medium | 33.175 | 4,329 | 643 | 3,501 |

The observer used a 4,096-token combined ceiling and a 120-second limit for each call. All eight ran sequentially on Ollama with one 262,144-token context and no paid calls. The service returned a separate nonempty reasoning field on all medium replies and no such field on the others. It gave no separate token count. The difference in cache reuse, stochastic generation and one observation per cell prevent isolating a causal effect on time or correctness. These requests went directly to the server, bypassing Myrmia’s adapter. A production change would need separate allocation, deadline and adapter checks. The [volunteer trial](../second-queued-results/README.md) measured the existing product separately.
