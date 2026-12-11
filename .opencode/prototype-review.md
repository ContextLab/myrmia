## Milestone Verdict: **Passes**, with caveats worth documenting

All 19 acceptance tests pass, and the four core invariants the issue prescribes — atomic budget reservation, idempotent charge-once, halt prevents merge of late results, and crash-replay converges to the same spend as the happy path — are demonstrated. The demo harness is fit to serve as the "first experiment with zero provider credits" milestone. What follows separates what the tests actually prove from what they don't.

---

### What the tests prove (reproducible, covered)

| Invariant | Mechanism in `sippy_demo.py` | Test that checks it |
|---|---|---|
| Budget exhaustion stops repair | `_reserve` returns `False` when `amount > available`; budget scenario sets total to 2, so the third reservation for `repair-001` fails | `test_budget_no_repair_charged` confirms only 2 charges land |
| Halt blocks late merge | `_run_scenario_halt` stores the receipt but does **not** write `report-v2.csv`; a `late_return` event is logged instead | `test_halt_retains_v1_no_v2`, `test_halt_logs_late_return` |
| Charge-once / idempotent replay | `_charge` is a no-op when `charged > 0`; every scenario short-circuits on a marker file if artifacts already exist | `test_restart_no_double_charge`, all `*_idempotent` tests |
| Crash-replay converges | Restart scenario closes the DB after storing a receipt but before charging; on reopen, the receipt is found and the same attempt is charged once | `test_restart_same_charges_as_repair`, `test_repair_restart_same_spend` |

These are not cosmetic. They exercise the control-flow promises from the design review: that the harness "keeps its promises" about budgets, cancellation, and reconciliation without any provider credits.

---

### Reproducible defects (bugs in the current code, not future work)

**1. Unconditional budget reset in the budget scenario.**
`_run_scenario_budget` executes `UPDATE ledger SET total_reserved = 0, total_charged = 0` and deletes all prior rows. This is a test convenience that happens to pass, but it means the budget scenario's idempotency guard (`budget-exhausted-marker.txt`) is the *only* thing preventing a second run from silently re-charging. The repair and restart scenarios use artifact-existence guards instead, which are honest. If someone reuses the `_reserve` logic without the marker file, the unconditional reset is a latent double-spend. This should be gated the same way the other scenarios are.

**2. No foreign-key or uniqueness constraint linking attempts to their reservation.**
`_reserve` inserts into `attempts` with `INSERT OR REPLACE`, so a second call for the same `attempt_id` silently overwrites the row — including its `status` and `reserved` amount. If the controller ever dispatched the same attempt ID twice (e.g., a retry bug), the ledger would lose the first reservation without releasing it, creating a permanent budget leak. The demo never triggers this, but the real harness will.

**3. `_charge` hardcodes cost 1 instead of reading from the attempt's reserved amount.**
The function decrements `total_reserved` by 1 and increments `total_charged` by 1, ignoring the actual `reserved` value stored in the `attempts` row. This works because every attempt in the demo costs exactly 1, but it will silently under-charge or over-charge the moment costs vary (e.g., a cloud call costs 10 units). This is a correctness bug waiting to happen, not a design limitation.

**4. The halt scenario doesn't verify that `_release` actually frees the reservation.**
`_release` is called on `repair-001`, but no test asserts the ledger's `total_reserved` dropped. The halt tests check that `report-v2.csv` doesn't exist and that a `late_return` event was logged, but not that the budget was correctly returned. If `_release` were a no-op, all halt tests would still pass.

---

### What the demo does not test (future work, not defects)

These are acknowledged gaps between the demo and the full product:

- **Concurrent siblings drawing from one budget.** The demo is strictly sequential. The atomic-reservation promise ("reserve spending atomically across siblings, including final verification") needs a concurrency test with real contention.
- **Worker adapters.** No actual LM Studio, Ollama, or Hugging Face calls. The simulated workers are deterministic Python functions. Real adapter testing is the next milestone.
- **The advice/escalation sequence.** The issue describes search, brainstorm, peer-copy, and tier-escalation paths. None of these are exercised.
- **Routing decisions.** The demo hardcodes which worker does what. The scheduler filtering by tools, context, data destination, and past performance is untested.
- **Web board / SSE / guidance notes / human halt during a live run.** The board is described in the README but not implemented.
- **Deadline enforcement.** The `--deadline` flag in the proposed CLI has no implementation.

---

### Summary

The scripted CSV milestone passes. The four scenarios exercise the control flow correctly for a sequential, single-user, zero-credit demo. The three concrete code defects (unconditional budget reset, silent `INSERT OR REPLACE`, hardcoded charge of 1) are real but don't affect the current test outcomes — they are latent correctness bugs that will bite when costs vary or when the demo is extended. The halt and budget scenarios' idempotency relies on different guard strategies (marker file vs. artifact existence), which should be unified. None of these invalidate the milestone; they are things to fix before the demo is reused as the basis for the next milestone.
