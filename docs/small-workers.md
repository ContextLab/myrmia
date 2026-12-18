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

## Start with an English question

For a short question about the endpoints of an exact number of forward
moves, use `answer_question` on a fresh unassigned graph. It asks a model
to choose a starting name and ordered links using the question and the
relation names found in the files. The first call consumes part of the
same budget as the later path workers.

```python
from myrmia.task_prompts import PathWorker

def ask(client, files, predict, fits):
    question = "Starting at Quay, which stops can I reach after exactly four tram rides?"
    graph = client.stage_query(question, files, project="tram")
    worker = PathWorker(predict, fits=fits, max_calls=12)
    result = graph.answer_question(worker=worker, install=False)
    if result.clarification:
        print(result.clarification)
    for reading in result.readings:
        print(reading.edition, reading.request, reading.answer)
    return result
```

Use JSON arrays of `[edition, source, relation, target]` rows with positive
integer editions. The first reply should be a JSON object with a string
`start` and an ordered array of strings `moves`. The transport in
`benchmarks/tram_trace.py` switches to the workspace schema for later calls.
Inspect `result.prompt` and `result.reply` to review the translation.

The controller checks for a single named start, known links and a matching
move count after “exactly” (digits up to 32 or words one through twelve).
Names in the path must be alphanumeric and start with a letter. A question
can specify one edition. Otherwise Myrmia reports each available edition
separately, up to eight. Each reading has a separate `graph_id` that can be
reopened with `client.task_graph`. The original question stays unassigned.

The model can still choose the wrong link or miss a condition. Inspect
each generated request before relying on its meaning. Lean checks the
answer against that request and the supplied records. The
{download}`interactive tram run <../plans/small-worker/ten/tram.html>`
shows the actual translation, model calls and Python fallback steps.

## Let the harness write each prompt

The user provides the original request and input files once. Choose a worker
when starting a fresh graph. Myrmia composes the child prompts and connects
each reply to its parent. The callback is the model transport. It receives
a complete string and returns the model's reply. No person has to coordinate
the children. A worker here is a logical assignment. Several assignments
can use the same loaded model.

```python
from myrmia.task_prompts import PathWorker, RuleWorker

def solve_path(graph, predict, fits):
    worker = PathWorker(predict, fits=fits, max_calls=12)
    result = graph.evaluate(worker=worker)
    assert result == graph.verified_result()
    return result, worker.events, dict(worker.stats)

def solve_policy(run, predict, fits):
    worker = RuleWorker(predict, fits=fits, max_calls=24)
    return run.solve(worker=worker), dict(worker.stats)
```

Use the graph from the directory example before its first evaluation. The
policy example below produces a decision run. Each worker has one call
budget. Reuse a transport freely and create a new worker for a new graph.
Define `fits(text)` using the actual model tokenizer, chat wrapper and reply
reserve. Limit output tokens and elapsed time in the transport. If using
structured decoding, allow workspace requests as well as answers. See
`benchmarks/small_worker.py` for the local benchmark transport.

**Following a path.** For a request for all endpoints, Myrmia tries one
prompt if the facts and instructions fit. It describes the starting set,
the directed relation and edition at each step, the treatment of missing
and repeated values, and the output type. If the answer fails the check
or the task is too large, Myrmia asks for one step at a time. Each child
receives the broader goal or a reference to it, its position in the path,
the checked subjects from the preceding step, the file range, the local
facts and the rule for combining replies. Local matches become a set union.
A missing branch can change the answer, so every batch is checked, including
empty results. Whole files split first, followed by rows within one file
or separate groups of subjects. An indivisible item that cannot fit goes
to the exact solver. The controller still holds the parsed tables in memory.
Set `replan=True` on `PathWorker` to divide a failed step again, even
when its prompt fit. The remaining budget bounds the number of attempts.
The default uses the exact computation after one failed local attempt.

A child stops after its assigned step, even when a later link appears in
the same input. With `scope_rows=True`, Python first restricts each batch
to the assigned edition and relation. Each remaining fact comes with a
file number (starting at one) and row index (starting at zero). A child
still needs to select the right sources. The check uses the unfiltered
batch. An empty scope counts as Python work in both `empty_scope` and
`exact`. The default sends the original rows.

By default a proposal must also meet the output format exactly. For these
endpoint sets only, `normalize_sets=True` lets Python sort and deduplicate
a reply before checking it again. A match after formatting counts as
`normalized`, separately from `accepted`. Missing or extra names, changed
capitalization and incorrect types still fail. Neither option changes
the direct comparison in the experiments.

**Combining decisions.** Myrmia generates a separate assignment for each
supported comparison, Boolean combination, conditional choice or list of
destinations. It supplies the original questions, job name, parent, checked
input names, revisions, values and the operation. Python extracts fields,
follows the long chains, resolves register entries and deals with missing
or conflicting evidence. The queue checks the handoffs and the answer is
also recomputed from the original text. Use `lookup=` instead of `worker=`
to test just the register lookup.

**Reading the counters.** `calls` counts model invocations including
follow-ups. `requests` counts attempted context commands. `accepted`
counts model proposals that matched the independent calculation. `wrong`
counts disagreements. Malformed replies and interrupted exchanges appear
as `invalid` or `error`. A repeated request ends that exchange and adds to
`repeated`. Failed exchanges close their workspace nodes with a reason.
For example, `failure_budget` counts exchanges that used their last call
on a request and `failure_repeated` counts stopped repetitions.
A wrong whole answer triggers a split. `exact` counts batches
or decision joins completed directly after splitting, rejection or exhaustion.
All runs also pay for an exact reference calculation. Even zero repairs
does not mean zero Python work.

## How workers get more context

Choose which files to stage before connecting a transport. Each worker
can ask about every staged input in this graph, including the request.
The live workspace is shared by workers on **the same graph handle**.
A worker can send one of the following objects in place of its answer.
The controller puts the response and the original assignment in the next
prompt, checks the combined size, and charges another call. A later assignment
can repeat an earlier read. Nodes store assignments and outcomes. They
do not include the history of workspace requests. Counts in the header
reflect the start of the assignment. Myrmia retains recent responses that still fit alongside
the latest response and assignment. Keep shared observations short.

| Request | Meaning |
| --- | --- |
| `{"files":0}` | List up to four file occurrences. File 0 is the original or compiled request. Documents start at 1. Repeated labels have separate numbers. |
| `{"parts":[17,0]}` | List children of an object ID obtained from the file list or a previous page. Follow groups down to fragments. |
| `{"read":[2,128]}` | Read file 2 starting at byte 128. A read can cross any number of fragments. If the offset falls inside a UTF-8 character, the returned start moves back to include it. |
| `{"node":[1,0]}` | Read a prior worker assignment and its recorded outcome, starting at byte zero. Numbers start at 1. |
| `{"jobs":0}` | List compiled queue jobs when available. |
| `{"job":["conditions",0]}` | Read a named job and its current checked value and revision if available. |
| `{"note":"The later edition may matter"}` | Share an unverified hint of up to 256 UTF-8 bytes, attributed to this worker. |
| `{"notes":0}` | Read two hints, starting at offset zero. |

Use the returned `next` value as the next offset. A null value ends the
page sequence. Fragment ends are exclusive. Text windows start at 192 bytes
and can shrink when space is tight. The assignment survives each exchange.
An invalid request, a repeated command, an exhausted budget or an answer
that cannot be checked leaves the controller responsible for the work.

The shared scratchpad is temporary. Reopening a graph retains its originals,
checked results and dependencies. Informal hints and individual model replies
are absent from the saved derivation. A hint cannot supply a missing premise.
A file lookup does not grant delivery credit or establish that the worker
read the whole source. Controls that test basic ability run separately from
the task workspace. These APIs apply to the graph workers shown here. The
ordinary chat, reading and board workflows keep their own routing.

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

## What the experiments showed

On four small paths crossed with four prompt formats, Llama 3B answered
0 of 16 single calls correctly, OpenJev 9B answered 5, and Qwen4 35B A3B
answered 11. In a separate run with workspace access, checked steps and
repairs, every final answer was correct. Llama required a repair on all
four tasks, OpenJev on two and Qwen on one. The exact solver alone was
faster on every example. These are examples for debugging the harness.
They are too few to estimate an error rate for future tasks.

The [development report](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/small-worker/README.md)
includes every prompt from those trials, model replies, the eight-document
decision results, an oversized two-file example, costs and reproduction steps.

The [ten additional questions](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/small-worker/ten/README.md)
test one to four steps, cycles, exact spelling, missing links and duplicate
file names. The report separates direct answers, successful children, Python
repairs and calls spent navigating the workspace.
