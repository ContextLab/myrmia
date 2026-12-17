# Local proof run, 16 December 2026

These are standalone Lean 4.24.0 files from a single run of Llama 3.2 3B
with a 1,024-token context and one local inference slot. The runner received
formal goals and definitions. It did not translate English into mathematics.

| File | What was checked | Model calls | Seconds |
| --- | --- | ---: | ---: |
| [transitive.lean](transitive.lean) | Six linked inequalities selected from twelve premises with dead ends | 11 | 20.47 |
| [tri.lean](tri.lean) | Twice the sum of 1 through n equals n(n+1) | 1 | 2.64 |
| [odds.lean](odds.lean) | The first n positive odd numbers sum to n² | 1 | 2.60 |
| [linear.lean](linear.lean) | If a+1 ≤ b and 2b < c, then 2a+3 ≤ c | 1 | 1.15 |
| [counterexample.lean](counterexample.lean) | Three attempts to prove the false odd-sum variant failed. The harness supplied an independent refutation at zero. | 3 | 9.43 |
| [chain.lean](chain.lean) | Forty inequalities imply x₀ + 1200 ≤ x₄₀ | 79 | 93.79 |

The transitivity search used model-selected steps with backtracking. The
two induction proofs and the arithmetic proofs used syntax-specific menus of
tactic sequences. The harness computed the intermediate bounds, partitioned
the chain and wired the lemmas together. It measured 1,181 tokens for the
whole theorem statement. The tree had 40 leaves and 39 internal nodes, with
six merge levels. The controller and Lean could see the whole statement.
Each local call saw only its subproblem. Across the six cases, receipts
recorded 11,604 prompt tokens and 403 generation tokens, including end tokens.

The chain is tight. Starting at zero, set the increment at index i to
10 + i + (i mod 2). These values satisfy every premise and end at 1200.
The replay checker tests this assignment and requires a Lean type mismatch
when just the conclusion is strengthened to 1201. The earlier 32-premise
development example checked in Lean but failed the size requirement at 948
tokens. It was replaced before collecting this table.

## Recheck

From the repository root with the matching Lean installed, run these commands.

~~~sh
python -m benchmarks.check_math plans/proof-examples
python -m benchmarks.check_math
~~~

The first command reconstructs the proof requests from the fixed problems,
checks the saved replies, compares the regenerated Lean files byte for byte
and runs Lean again. It checks the propositions independently of the recorded
pass flags. The second runs a model-free arithmetic baseline. Use
`python -m benchmarks.hard_math NEW_DIRECTORY transitive tri odds linear false chain`
to make a fresh run with on-demand provisioning.

[Observed results](results.json), [request and reply records](turns.json),
[replay](checked.json) and [baseline](omega.json) are included. Authentication
was checked during generation. Detached replay establishes proof validity and
internal consistency, not authorship or elapsed time.

Lean's omega alone proved transitivity, the linear example and the same
decomposed chain. The last took 0.874 seconds in one Lean invocation. The
model-assisted timing includes separate Lean checks and worker calls. Omega
alone did not establish either induction. The run establishes no advantage
over a controller that also knows induction and simplification.
