# TrustGraph integration plan review

16 December 2026. Each round used a new Astra reviewer with an independent context. Reviews covered [the plan](trustgraph-integration.md), not an implemented system. Development, inference and benchmark dispatch were paused throughout the reviews.

## Round 1

* Moved every comparative exercise, including the small scheduling study and solver comparison, after the full correctness gate and separate study approval. Specified direct, queued, resumed and legacy dispatch checks, a no-gain fallback and recertification.
* Kept the short cases at 64 calls. Separated museum, freight, arithmetic and report budgets. Added resource accounting, feasibility checks, the real prefill gate and stop conditions.
* Replaced generic insufficiency with a witnessed missing dependency. Distinguished an unsupported judgment from a checked conflict and named the source labels the model must see. Added controls for changed instructions, repeated votes and real counterevidence.
* Defined equal page packing, complete path delivery, negative witnesses, extraction drift, scoring, tie handling and separate offline and live study decisions.

## Round 2

* Added a versioned predicate registry, endpoint and direction rules, explicit handling of unknown types, and replay tests for reversed or ill-typed facts.
* Separated field coverage from individual claim support. The new test matrix includes both grounded-but-incomplete and complete-looking-but-unsupported responses.
* Removed any dependency on benchmark outcomes in the first correctness gate. Required a positive simulated dispatch test with a green correctness matrix and a named approval.

## Round 3

* Required opposing polarity to refer to the same grounded object and proposition under matching conditions. Added cross-page polarity controls and witness-substitution tests.
* Extended authorization to offline data access, ranking, score export and resume. Added mock counters, positive and negative scorer controls and a binding between offline evidence and subsequent live approval.
* Specified the independent zero-inference proposal stream, candidate ordering, fairness, page costs and mandatory rival witnesses. Restricted arm equality to the common pre-scheduling boundary.

## Round 4 · Clean

The fourth independent Astra reviewer found no unresolved issue requiring a plan change. The reviewed [plan](trustgraph-integration.md) has SHA-256
`fc403c735f0e1e79f378d6e365884fdefb43fe252fcd65bde4e7e6d7f71253e9`.

This is a design review only. Implementation, test execution, fixture freezing, measured feasibility, independent verification of the resulting build and any later study approvals remain separate decisions. No TrustGraph installation or benchmark was started during planning.
