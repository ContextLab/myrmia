# Keep a completed reader out of the remaining cost

## Decision

One of 2,520 discovered tests on 777fd94 failed during the parallel regression run. A sibling lost the last authorized lookup in the seven-call two-chapter test. Protect that call without enlarging any allowance. This is a separate scheduler correction from the [review experiment](verifier/README.md). It affects the shared view of work while workers are active.

## Evidence

The [narrow follow-up](../../tests/test_library.py) failed in the second reader with “Tool loop stopped by run limits”. The independent investigator saw 100 unforced successes. In a controlled interleaving the second worker replied after the first charge committed while the first worker was still waiting to change its task state. Four calls remained. The store counted four outstanding calls instead of three. The second worker could no longer use a lookup it had been offered.

The first worker disappeared from active attempts when charged but its task still read running. Store.unfinished inserted the same task as a future production call. An in-memory experiment grouped the two changes and replayed that ordering at the charge notification. It showed checking, three outstanding calls and one spare. Five separate probes found a phantom production entry on all three document charges before grouping and none after. No live inference contributed to these probes.

## Review changed the design

Grouping the two writes widens the window where a process exit loses an actual cost and startup substitutes the estimate. If claiming raises an ordinary exception, rolling back the charge can also allow the failure handler to retry a successful paid call. Charging separately on the exceptional path exposes the race again. Keep both writes and startup behavior unchanged. Correct the outstanding work projection where the phantom call originates.

## Implementation and checks

1. While holding the existing lock for the task snapshot in Store.unfinished, inspect only running document tasks with no active attempts. Use Store.current_producer to identify the latest non-review reservation since the most recent task status event. Suppress synthetic production only if that producer is charged with a stored receipt. Do not modify the task, claim anything or preempt the real checks. Keep outstanding verification and browser work, pending plans, reopened tasks, changed inputs, prior generations and reserved reviews independent. Do not query the ledger per ordinary row. Make no change to file access, workers, costs, crash recovery, retry policy or deadlines.
2. Subscribe before the ordinary seven-call test and record the remaining graph at each committed document producer charge. Assert outside the callback since callback exceptions are isolated. Observe all three document producers. Confirm no phantom production, both exact evidence lookups, completed work and original cap. Demonstrate failure first. Check an explicit reopen and changed input still require production. Check that a running task without its own current charged receipt still needs funding even with a previously charged producer. Exercise an outstanding review and a charged attempt without a receipt. Keep the parallel zero, one and two spare-call controls.
3. Run repeated scripted reader checks with two slots, controller, settlement and recovery tests including interruption before review and exact checking, followed by the offline suite and optional checks on the assembled revision. Record failures as well as successes. Use fresh plan and code reviews until clean. This corrects a demonstrated race. It does not prove that shared allocation improves task quality.

## Results

The first run had one failure among 2,520 discovered tests. The 28 optional tests passed separately. The two new assertions both failed on the original code. All three charged document tasks reappeared as production work. With the read-side change, the seven-call test passed 50 consecutive repetitions. The controller and library checks plus two interruption controls passed all 34 tests. A fresh reviewer separately held the first charge notification open until the other leaf sent its follow-up. The graph counted the other active reader, merge, owner and owner check. The owner had four calls available, three unfunded obligations and one spare. The job finished in seven calls. These were scripted workers.
