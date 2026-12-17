# Review record for evidence integration

[Implementation plan](evidence-integration.md) · [Complete reader acceptance criteria](../docs/instances.md)

Each round used a new GPT-6.3 Astra reviewer with no inherited conversation or earlier review instructions. The reviewer read the plan in this checkout and reported findings without editing. Hashes identify the text reviewed. This process evaluates the design. Code review, real model tests and release gates follow separately.

## Round 1

Reviewed SHA-256 `98c4b0cbffd8662be85aabf3e8b6395102d029f8cbb615d3ab74348897eeacdb`. Revisions required.

| Finding | Change in the plan |
|---|---|
| A complete read can be disconnected from the answer | Trace actual consumed prompt slices back from the candidate and separately audit the cited subset. Test deletion of an uncited page. |
| Same model path can hide a reload or tokenizer change | Bind the trusted load epoch, weights, settings and probe. Test same-path replacement. No preview traffic. |
| Extra journal activity can keep inquiries running indefinitely | Split request identity from substantive evidence changes. Replay unchanged searches, invalidate misses, detect cycles and test reason-only changes. |
| A waiting caller can stall its own barrier or occupy a slot after a timeout | Persist yields, pre-admit work in a fixed order, quarantine physical leases and reconcile uncertain calls before retry. |
| Benchmark scoring and replay can drift | Preserve v1 answer scoring on citation errors. Freeze the span adapter, durable per-arm ledger, balanced order and prompt control. |
| General quality checks omitted existing concrete criteria | Reinstate freight counterfactuals and abstentions, live UI gates and all fourteen books in the blinded Oz audit. |

## Round 2

Reviewed SHA-256 `01bc5987844f4fcb210991a3a727587f168ae27684c0c93741a859d57e0f6e12`. Revisions required.

| Finding | Change in the plan |
|---|---|
| A simpler prompt change could outperform the new reader and still lose the default decision | Make the matched no-example legacy comparison primary and require passing all three cheaper baseline gates. |
| Version counters could hide an A → B → A cycle | Use separate write fences, reuse keys and semantic cycle detection with remaining work. Test real oscillation and ongoing pagination. |
| The verifier cannot score its own unsupported-answer rate fairly | Prespecify an independent blind paired support audit, exact rubric, adjudication, denominators and a release gate. |

## Round 3

Reviewed SHA-256 `ddc26e5515849c23832039762ab1e3140802f6234d270a752ae7d01178ea8283`. Revisions required.

| Finding | Change in the plan |
|---|---|
| A one-word citation might receive sentence-level credit twice | Preserve the benchmark mapping. Independently audit only the exact visible spans. Test omitted negation, accidental overlap and a guessed citation beyond a truncated input. |
| Unmappable gold labels could abort the whole panel | Confirmed one sentence 902 reference into a five-sentence article. Use it as an excluded regression fixture. Flag defects without deleting any selected cases or altering official scoring denominators. |

## Round 4

Reviewed SHA-256 `3bcfad116ce844775e103ac5bc920a41d05cf3ba15f9fb7892800d023e2619fc`. Revisions required.

| Finding | Change in the plan |
|---|---|
| The eight operative clauses might fit together | Add a real model gate using more than 1,024 tokens of essential route labels, counterfactuals, abstentions and verified consumption of checked intermediate bindings. |
| Title context could be excluded even for an explicit citation | Use an occurrence-bound, visible title only to establish identity. Test ambiguous antecedents and unseen titles. |
| Rejected alternatives had no defined closure rule | Make the controller accountable for requiredness, independent rejection and relevance checks, blocking rivals and transitive reopening. |

## Round 5

Reviewed SHA-256 `608f3f50abfef1b74199e06a2b16ed7628d34809d1ce404cc9798c53965a8bd2`. Revision required.

A missing response could pass a negative test by accident. Require verified full delivery and an audited diagnostic identifying the missing or contradictory binding. The oracle must establish that the alternatives lead to different destinations. Infrastructure and budget failures fail every case.

## Rounds 6 and 7

Both reviewed SHA-256 `8d739a28ea5b065ce77faa963e515a02aa96a02da4574ae46155cebc4e127f0b`. Round 6 was clean. A separate confirmation in round 7 raised two issues.

| Finding | Change in the plan |
|---|---|
| Echo and counts can hide a wrong processed ID | Start with a trusted adapter recording evaluated batches. Test wrong IDs with an unchanged echo, count and server identity. |
| A verifier can use uncited surrounding context to rescue an answer | Separate the positive check on cited evidence from the broader challenge pass. Any needed antecedent must be cited and checked again. |

## Rounds 8 and 9

Both independent reviews returned **clean at plan level** on the unchanged SHA-256 `6acb46747e3e63a9003117af9dcbd418be7990fb9857bba7983db76fdbec8072`.

The open empirical questions are whether the local backend can prove which tokens it evaluated, and whether a small model can meet the evidence and quality gates within a practical budget. No inference or production change is part of this review.
