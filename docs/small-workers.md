# Can a small worker help?

Suppose Ada has two mentors. The question asks for their editors, using an
older directory for the mentors and a newer one for the editors. A model can
get the names right and still use the wrong edition. Myrmia can split the
question at the shared person and divide a large table into smaller pages.
It checks the rows used for each step and the way those steps fit together.

## Solve a question and inspect the steps

This example needs no model. The controlled wording uses the pinned Lean
checker. With the toolchain already installed, pass `install=False` to
`evaluate` to prevent installation.

```python
from tempfile import TemporaryDirectory
from myrmia import Client

facts = [
    ("mentors", b'[[1,"Ada","mentor","Ben"],[1,"Ada","mentor","Cal"]]'),
    ("editors", b'[[2,"Ben","editor","Dee"],[2,"Cal","editor","Eve"],[1,"Cal","editor","Finn"]]'),
]
question = (
    "From Ada follow mentor in edition 1 then editor in edition 2 "
    "and return every endpoint."
)

with TemporaryDirectory() as folder, Client(folder) as client:
    graph = client.stage_query(question, facts, project="directory")
    assert graph.interpret().status == "defined"
    assert graph.evaluate().answer == ("Dee", "Eve")
    print(graph.explain())
```

1. Myrmia resolves the subject, order and edition of each step before it reads
   a proposed answer. If two interpretations remain possible, inspect
   `graph.interpret().question` and the alternatives. The answer cannot choose
   the question.
2. The first step gives Ben and Cal. Each becomes the subject of a separate
   lookup. Cal's older editor Finn is ineligible. Changing just the second
   edition to 1 would instead return Finn alone.
3. The verifier checks the plan against the original request, replays every
   source match and checks the outgoing and incoming values at each join.
   Lean checks the controlled declarations and the formal result. The
   explanation numbers documents, rows and steps starting at one.
4. For an already formal question, `Client.stage_query` also takes a
   [Goal](task-graphs.md#check-a-formal-question). Its operators include
   shared witnesses, unions, filters, quantifiers, counts and extrema.
   A formal goal uses Python verification by default. Request its Lean
   certificate explicitly with `graph.proof()`.

## Let a model attempt a bounded part

Pass a function that accepts a prompt string and returns a string. Provide
`fits` to check the actual tokenizer, chat wrapper and output reserve before
a call. Set decoding limits and timeouts in the caller. Only send material
the selected model is permitted to read. The callback runs in this process.

```python
from myrmia.task_lookup import Lookup

def try_worker(graph, predict, fits):
    lookup = Lookup(predict, fits=fits, max_rows=3, max_calls=32, replan=True)
    answer = graph.evaluate(lookup=lookup)
    return answer, dict(lookup.stats)
```

Use a fresh graph for each comparison. A completed graph reopens its answer
without invoking a new worker. Use a fresh lookup when changing model,
settings or task. A lookup shares its budget and practice results by key
width for its lifetime. Its counters are in memory. The graph stores the
checked derivation. It cannot reconstruct a model's raw replies.

**Dividing the data.** Each source table splits recursively until a group
fits the row, byte and optional tokenizer limits. A single oversize row goes
to Python. Joining local row positions in order preserves repeated facts.
The 2,048-byte default applies to text sent and replies accepted by this
adapter. A byte limit alone gives no token guarantee. The controller still
holds the parsed input in memory.

**Dividing the work.** Before asking for a set of matches, try three short
examples with known answers, including an empty set. A failed control can
turn the set operation into smaller comparisons with their own controls.
With `replan=True`, a wrong actual set prediction also switches the rest of
that width to comparisons. Without this option the checker repairs the
individual error. The controller always checks each proposal and can
compute an exact answer when a route fails or runs out of calls.

**Reading the counts.** `calls` includes `probes` and `targets`.
`accepted` counts correct target replies, `wrong` counts rejected target
replies, and `repaired` counts direct corrections. A `demotions` event
changes the operation after a real error. `tool` counts exact operations
without a prediction. One set reply may cover multiple rows. Practice
success gives no numerical confidence estimate. For these operations Python
alone is usually cheaper because it already knows how to verify every row.

## Combine questions across separate documents

This second interface uses a deliberately small controlled language.
The question names the number of tests, the edition of a register, and the
rule for combining the tests. Every test and destination has its own table
of links. File order is immaterial. Here the terms and number of tests differ
from the eight-part freight example.

```python
from tempfile import TemporaryDirectory
from myrmia import Client
from myrmia.task_decision import open_decision

parts = [
    "Use edition 7. All two tests must pass. Which shelf is authorized for the book? "
    "A destination must accept its class. Cite all tests and both acceptance rules.",
    "Is the book eligible under these same conditions? Justify each result.",
    "Test binding starts at a.\na leads to b.\nb leads to passed.",
    "Test cover starts at c.\nc leads to passed.",
    "Front accepts only the class at d.\nd leads to art.",
    "Back accepts only the class at e.\ne leads to science.",
    "Class register. Edition 7 classifies the book as art.",
]

with TemporaryDirectory() as folder, Client(folder) as client:
    run = client.stage_decision(parts, project="shelves")
    result = run.solve()
    assert result.destinations == ("Front",) and result.eligible
    saved = open_decision(client.task_graph(run.graph.id, project="shelves"))
    assert saved.result() == result
    print(saved.explain())
```

Myrmia identifies the two questions, follows each required chain using
[finite rules](task-graphs.md#run-finite-rules-over-originals), shares one
classification between destinations and combines the results. Pass
`lookup=...` to `run.solve` to let a worker select the relevant register
rows. Python follows the long chains. A second calculation follows the
original lines directly and compares the decision before returning it.
The two calculations share the grammar. This path has no Lean translation.

Use the exact ASCII sentence forms above, with one question, test or
destination per string and at most one register. Names are single words.
Use a positive decimal test count or one through six in words. Replace
`All` with `At least one of` to accept any passing test. Use `both` with
two destinations or `all` for the complete supplied set. Use one link per
line. Test endpoints are `passed` and `failed`. Other endpoints are class
labels beginning with a letter. Multiple entries may follow `Class register.`
using the same sentence format and subject.

Missing and conflicting classifications both leave eligibility undetermined.
A failed prerequisite gives an ineligible decision. Unknown wording, duplicate
labels within a group, incomplete test inventories and invalid paths raise
an error. These restrictions matter. Free prose can express conditions
outside this grammar. The formal checks cannot prove that a translation
captures an unstated intention or that a supplied fact is true.
