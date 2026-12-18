# When does the worker need help?

These are public development examples. The practical question is whether
a small worker can handle a useful part of a job after it fails the whole
thing. [Try the Python API](../../docs/small-workers.md) or see the
[research handoff](../../HANDOFF.md). Nothing here estimates performance
on unseen tasks. The formal checks concern the specified inputs and rules.

[Ten more questions](ten/README.md) extend the four paths below. They
include the original and revised prompts, complete call histories, workspace
responses and an independent check of every handoff and cited source.

## Change the worker, wording and layout independently

Ask four questions. In the directory, Ada has two mentors in edition 1.
Their editors are Finn in edition 1, or Dee and Eve in edition 2. In the
second example Jet visits Hill and Lake. Following the specified link
in edition 3 reaches Park twice and the set answer contains it once. In
edition 4 no outgoing link matches, so the correct answer is empty. These
four expected answers were fixed in code and checked against the formal
solver before inference.

Each model saw each question in four formats. Brief instructions name
the steps. Detailed instructions explain set replacement, direction,
branching and how to handle missing matches. The same facts appear as
four-column rows or as sentences. The order of conditions rotates across
questions. A JSON grammar constrains the output to a list of strings.
Score only the first call, including exact order and duplicates.

| Local worker | Brief rows | Detailed rows | Brief sentences | Detailed sentences | Total correct | Input / output tokens | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Llama 3B | 0/4 | 0/4 | 0/4 | 0/4 | 0/16 | 3,832 / 500 | 38.3 |
| OpenJev 9B | 1/4 | 1/4 | 2/4 | 1/4 | 5/16 | 3,544 / 156 | 78.5 |
| Qwen4 35B A3B | 3/4 | 2/4 | 3/4 | 3/4 | 11/16 | 3,720 / 125 | 65.1 |

The 3B model often listed nearly every name. OpenJev sometimes included
an editor from the other edition. Qwen missed the empty answer in all four
formats. Changing just the instructions for Qwen on the older directory
in rows changed a correct answer into the two intermediate names.
Longer prompts did not consistently improve the result. These are repeated
measurements of four examples, with different model families, training,
tokenizers and quantization. The observations cannot isolate parameter count.
[All 48 prompts and replies](direct.jsonl) are included.

## What the harness contributes

A separate run uses detailed rows, a workspace, and an output grammar that
also allows a context request. It starts with the whole task where it fits.
On failure it supplies a single step, the checked prior subjects, evidence
and the exact local operation. The controller checks each proposal and
recomputes any missing or wrong step. The final derivation is checked again.
A correct final answer is possible even if every model reply fails.

The [first workspace run](workspace-first.jsonl) exposed a problem with the
interface. Llama mixed commands and facts into the same object. Qwen asked
for the start of file 1 twelve times on **each** question. It spent all
48 calls on the same read and supplied zero answers. OpenJev got one whole
answer and two steps right in ten calls. We kept these results and revised
the example wording, constrained the decoder to one command or an answer,
and stopped repeated commands within an assignment. These changes were
tested together. The [second run](harness.jsonl) uses the same questions.
This is an exploratory comparison after seeing failures.

| Worker | Whole correct | Correct steps / attempted | Tasks needing no exact repair | Repaired steps | Final correct | Calls | Input / output tokens | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Llama 3B | 0/4 | 1/8 | 0/4 | 7 | 4/4 | 21 | 8,447 / 261 | 49.5 |
| OpenJev 9B | 1/4 | 3/6 | 2/4 | 3 | 4/4 | 10 | 3,574 / 97 | 60.8 |
| Qwen4 35B A3B | 3/4 | 1/2 | 3/4 | 1 | 4/4 | 7 | 2,592 / 41 | 49.0 |
| Exact Python | — | — | — | — | 4/4 | 0 | 0 / 0 | 0.081 |

The clearest example of recovery is OpenJev on the empty answer. It first
returned Hill and Lake. The harness asked which places Jet visited. The
model returned Hill and Lake, both checked. Asked for their destinations
in edition 4 it returned an empty list, also checked. This time the model
provided both pieces after missing the combined question. Qwen requested
the same file list twice on that question. The controller stopped the loop
and split. The model got the first step right and returned Hill in error on
the second. Python supplied the empty set. Either route requires a verifier.

Exact Python already has the information needed to solve these examples.
It is the practical choice when the inputs are already formalized. Its
time includes graph creation and reopening with a fresh handle. The model
run checks the saved result on the original handle. Small differences in
the benchmark wrappers and system load make these rough timings.

## Eight documents and two related questions

In freight and astronomy, the program receives unordered clauses. It must
identify the tests, follow each chain, share the classification from the
requested edition, compare destinations and decide eligibility. The
[64 runs](decisions.jsonl) cross two domains, eight variants, two file
orders, and one or two queue slots. All agreed with the independent
reference after reopening. The 64 conditions include repeated cases.
One missing classification, contradictory classifications, and a failed
required test call for different reports. The controller supplies a
grammar, an exact solver and a source-line check. Both calculations rely on
the same vocabulary. This is a development subset of the original experiment.

The [3B join trial](joins.jsonl) tests the first positive case in each
domain. Every model call sees the original two questions, its operation,
the parent and the names, revisions and values of its dependencies.
The model proposed 14 correct joins out of 24. Five proposals were wrong
and five exchanges ended in error. Python supplied 10 repairs. Both
final decisions matched the reference. The 47 calls included 28 requests
for named jobs, of which 23 led to a follow-up prompt. There were 15,733
input and 404 output tokens, taking 105.2 seconds. Python also handled
the long table walks. This experiment does not show that the model can
infer the task from the raw files, or that its requests improved accuracy.

## Exceed one context window

The [larger directory](scale.jsonl) has 96 rows divided equally between two
files. The four necessary rows are at opposite ends of the two files. Start
from Ada, follow both mentors and return Dee and Eve. The harness checks
each partial set before combining the branches and reopens the final result.
The full prompt already exceeds the context before reserving output space.
A single-call answer is ineligible. The controller keeps the parsed rows in
memory while the model sees bounded batches.

| Worker | Whole prompt tokens | Calls | Input / output tokens | Seconds | Batch results |
| --- | ---: | ---: | ---: | ---: | --- |
| Llama 3B | 1,206 | 6 | 5,204 / 36 | 31.0 | 0 accepted, 4 computed directly |
| Qwen4 35B A3B | 1,359 | 13 | 8,518 / 71 | 153.5 | 4 accepted, 4 computed directly |
| Llama 3B with deeper retries | 1,206 | 16 | 7,796 / 246 | 57.8 | 1 accepted, 8 computed directly |
| Exact Python | — | 0 | 0 / 0 | 0.057 | All rows checked |

All returned Dee and Eve. Qwen supplied Ben, Cal, Eve and Dee in the
correct batches. All four remaining batches required empty sets. It gave
one wrong answer and got stuck in three context exchanges. The initial
Llama run asked for file lists until the exchange could no longer continue.

For the [exploratory retry](recursive.jsonl) we let the controller shrink
list pages, keep recent context replies and split again after an incorrect
local prediction. The 3B model eventually selected Ben correctly in a
one-row batch. It spent its entire 16-call budget during step one and left
the rest to Python. The number of batches depends on the model and routing.
Extra splitting in this example cost time without eliminating any need
for an exact solver. Replanning after a miss remains optional.

## Earlier comparisons

The initial two-directory comparison tried a terse prompt, then enforced
list syntax, then changed both layout and wording. Every model got 0/2
on the first two versions. The guided scores were [0/2 for Llama](guided3.jsonl),
[2/2 for OpenJev](guided9.jsonl) and [1/2 for Qwen](guided35.jsonl).
That design could not separate wording from layout. It motivated the
four-format experiment above. [Llama's list-only run](json3.jsonl) was
recorded separately.

The original lookup adapter asked for matching row positions, tested the
operation on short controls, and dropped to comparisons if needed. These
two directory questions used the controlled language with Lean. The exact
baseline took 2.9 to 3.5 seconds including Lean. All checked routes reached
the right answer. The native operations differed across workers.

| Earlier route | Calls including controls | Input / output tokens | Seconds | Target replies |
| --- | ---: | ---: | ---: | --- |
| [Llama](llama3b.jsonl) | 44 | 3,494 / 188 | 26.7 | 36/36 pair comparisons correct |
| [OpenJev](openjev9b.jsonl) | 18 | 1,728 / 72 | 66.5 | 7/12 grouped lookups correct |
| [Qwen](qwen35b.jsonl) | 44 | 3,094 / 102 | 64.1 | 36/36 pair comparisons correct |
| [OpenJev after a miss](replan9.jsonl) | 46 | 3,028 / 116 | 117.9 | 32/34 mixed operations correct |

For the eight-file task the earlier Llama and OpenJev runs also tried the
register lookup on 12 conditions each. All decisions agreed with the
reference, including two cases per model without a register prediction.
No complete input fit in one call. The shell wrapper for the first Llama
run reported a shell variable error after writing the records. The file
has the header and 62 expected conditions. It is retained as exploratory
output. The newer runs have independent process completion checks.

## Reproduce the measurements

From the repository root with Python 3.12, recompute the summary from the
saved calls or repeat the synthetic decision test without a model.

```sh
python3.12 -B -m benchmarks.worker_summary
python3.12 -B -m benchmarks.check_decisions
python3.12 -B -m unittest tests.test_task_context tests.test_task_prompts tests.test_small_worker
```

For local inference, see the filenames in `benchmarks/small_worker.py` and
the model roots in `benchmarks/prompt_quality.py`. The scripts use existing
weights and start a single llama-server on 127.0.0.1 port 18543. Override
the executable with `--server`. All inference here ran on CPU with four
threads, one slot, a 1,024-token context, reasoning mode off, temperature
zero and seed 42. The harness allowed 896 tokens before chat wrapping and
reserved 48 for output, checking recorded token counts afterward. Model
load and checksumming are excluded. Token totals include follow-ups and
failed outputs and have different meanings across tokenizers. No hosted
model charges were incurred. Wall times include other activity on the Mac.

```sh
python3.12 -B -m benchmarks.prompt_quality --stage direct llama3b openjev9b qwen35b
python3.12 -B -m benchmarks.prompt_quality --stage harness llama3b openjev9b qwen35b
python3.12 -B -m benchmarks.prompt_quality --stage joins llama3b
python3.12 -B -m benchmarks.worker_scale llama3b qwen35b
python3.12 -B -m benchmarks.worker_scale --replan llama3b
```

The JSON Lines files include model and source fingerprints. Use commit
`9e5ece4` for the original direct comparison, `bad09a8` for the first
workspace trial, `2fc6db7` for the revised harness and joins, `e6b4f82`
for the large directory and `602aba0` for its retry. Since then the
lookup adapter has gained file and batch instructions. Repeating a prompt
on another runtime can produce different answers. Historical measurements
apply to their recorded configuration. The first lookup experiments use
`python3.12 -B -m benchmarks.small_worker MODEL --paths single json guided exact split replan`
with the matching server running and the pinned Lean toolchain installed.

## What remains open

Neither a successful practice example nor agreement between two models
establishes a reliability bound. The program can check the controlled
relations and finite policies because their semantics are explicit.
It cannot certify that an arbitrary natural-language decomposition covers
every intention, establish the truth of the inputs, or guarantee a good
open-ended answer. No held-out benchmark, release gate or population claim
is covered by this report.
