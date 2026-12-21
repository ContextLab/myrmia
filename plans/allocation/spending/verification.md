# How the allocation experiment was verified

[Results](README.md) · [Measurements](observations.json) · [Offline schedules](pressure.json) · [Ledger tests](../../../tests/test_spending.py)

## What changed

Before this change the scheduler already protected review and document work, used measured history when available and searched alternative schedules. The current [scheduler tests](../../../tests/test_resources.py) still reproduce these outcomes. We claim no timing gain from them.

* In 130 seconds with ten for saving, equal shares end at 40, 80 and 120. Floors of 30, 30 and zero give 50, 100 and 120. A per-call adapter cap still applies. Two live no-file drafts hit 90 seconds even with about 200 available for planning.
* The historical strict [tram request](../tram.html#candidate-strict-10) actually used a direct solve and check. On a separate three-child fixture, solves of 75 and checks of 50 plus ten seconds to save require 510 seconds on one slot. Two slots finish in 385. At 464 seconds remaining only the latter fits the specified split. Direct takes 135 when independently qualified and allowed. The saved trace does not demonstrate a three-child run.
* For 3, 3, 2, 2, 2 the first packing takes seven units. Search finds six on two slots. The independent oracle covers all 56 five-operation multisets with integer durations 1–4. A cycle is invalid. A bounded search miss is not proof of impossibility.
* On unit-duration copies of the observed 15-call trees plus one save step, serial takes 16 units. The [exhaustive oracle](../../../benchmarks/spending/pressure.py) finds ten on two slots, scheduling the ten readers in five rounds, then both first merges, the final merge, writing, checking and saving. The current bounded search reports exhaustion with an 11-unit candidate. The one-unit gap is open. The hypothetical plus/minus one-call and deadline cases in the measurements use only the corresponding initial graph or proposed route, without actual future timings. A conservative serial chain for a proposed route is distinct from the assigned tree.

The tested build adds the opt-in planning decision, records the call balance before transport and joins planning with execution. A held review is already included in the reserved counter. Subtracting it twice would withhold a legitimate continuation. A release is allowed only for a matching unsent turn. A timeout still consumes its call. Settlement records preserve uncertain prices, and a finite budget rejects an unpriced reservation. These are controls for the registered price model. They are not a hard spending guarantee for metered providers. Paid execution was excluded.

## What bound in practice

The 37 completed observations include 24 planning sends and 79 execution sends. Of 103 sends, 92 finished normally with matching identity, and 11 timed out without token receipts. The known subtotal was 74,311 input and 42,649 combined generation tokens. The service did not separate hidden reasoning. Local charges were zero. Missing token counts remain unknown. Three unused review reservations were released. All recorded call ceilings reconciled.

| Role | Sends | Missing replies | Measured service seconds | Queue seconds |
| --- | ---: | ---: | ---: | ---: |
| Plan | 24 | 3 | 1,211.4 | 0.058 |
| First reader | 4 | 4 | 243.2 | 0.018 |
| Write | 32 | 3 | 1,573.6 | 7.725 |
| Repair | 7 | 0 | 268.6 | 0.006 |
| Check | 36 | 1 | 3,996.3 | 0.038 |

No role had enough comparable history to issue a calibrated phase prediction. There are zero eligible signed errors or calibrated misses. These were freshly loaded, serial CPU sessions with no history shared between submissions. The phase counts on rechecks never exceeded one. Timeouts bound service from below at about 90, 90 and 200 seconds for planning, 61 seconds each for reading, 165, 252 and 253 for writing, and 503 for checking. Two writer starts waited about 3.0 and 4.7 seconds after timed-out planning attempts. No useful parallel overlap was observed. There was no demonstrated avoidable refusal under the parent witness requirement.

There were 29 complete first writer candidates. Five were fully supported and reached the user directly. All seven repairs followed flawed candidates. Four revisions were fully supported, three were delivered and the laundry recheck timed out. The other three fixed the main calculation but included unsupported claims. Of the 22 published answers, three were wrong and eleven contained unsupported assertions. Among the four checks without verdicts, three returned unusable text and one timed out. Review used over half of ordinary service time. A change that merely increases call count will not fix false approvals.

Measured ordinary Client windows used 121.7 minutes. Loading took 16.1 more minutes and the remaining startup, capture and cleanup overhead took about 1.2 minutes. The largest child-process high-water reading was 42.2 GiB on a 96 GiB host. It is cumulative within the launcher, not per-model residency or concurrent peak memory. Captured ordinary records used about 15 MiB excluding report copies, weights and auxiliary data. The release of temporary storage, cache and all concurrent host allocations was not individually measured. No hard RAM or storage guarantee follows. The fixed measurements used 103 ordinary, 16 checker and three access sends, 122 of the 1,104 ceiling. No paper calls. Human grading effort was not metered.

## Review and limits

The first independent pass examined all submitted requests, decisions, calls, work versions, control outcomes and artifacts. The 88 attached file instances matched the originals. All 22 published responses reopened in fresh Client copies with the captured bytes. There were no published files for the other 15 submissions. The interface review caught truncated reviewer text inside two exceptions and a tool result buried in the event log. The report now labels exceptions before the raw message and exposes separate tool and scratch panels. Reviewers also flagged conflicts between a correct core answer and added claims. The outcome assessment resolves them against the original sources and preserves individual judgments. Initial internal reviewers gave more credit to the conditional market amounts and the gym calculation. The final whole-response assessment governs.

**After the live freeze**, independent code reviews identified an extra metadata probe on the four-call path, stale clock and adapter assumptions, explicit workflow requests reaching the experimental decision, legacy holds and unknown prices, stale refunds, cancellation and rollback issues, and missing links from trace to ledger. The follow-up code reuses the draft measurement, refreshes timing, excludes special accounting paths, screens workflow cues, links durable turns and settlement receipts, and tests upgrade and failure cases offline. The workflow screen is conservative and heuristic. It cannot infer arbitrary natural-language requirements. Further regression checks covered malformed and suppressed responses, classifier cancellation, use of the scratchpad, and an upgrade from a store that had refunded a non-call reservation. The old observer could consume extra time. Both paired arms shared it, but a short-deadline mock demonstrated interference. Treat the live comparison as diagnostic and withhold causal claims. No new live batch was authorized. The repaired code has no fresh live evidence.

This phase leaves the two-slot schedule gap, cold-start policy, calibrated estimates on this hardware, complete hard capacity accounting, verified capability for external work and a successful live reasoning split open. The [Stage 1 matrix](../../practical-implementation.md) and [published benchmark plan](../../published-benchmarks.md) retain their original requirements. Do not change defaults, replace lost starts or infer a release decision from these measurements.
