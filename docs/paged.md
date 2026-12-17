# When the evidence spans many prompts

Imagine two decisions in parts 1 and 2 of a report. Both depend on rules in parts 3–7. Parts 6 and 7 use a term defined in part 8. If a reader summarizes the early parts before learning that definition, the summary may erase exactly the distinction that matters.

Myrmia has an **experimental paged reader** integrated with the scheduler, the Python API and the project board. Try it offline with **New run → Trace a shipment**. A separate arithmetic experiment tests exact evaluation on deeper inputs. Below, the design explains which guarantees depend on the task.

## Try the reader

Run this example with no credentials or model downloads.

```python
from myrmia import Client

with Client(".shipment-demo") as client:
    for category in ("A", "B"):
        run = client.freight(category).wait()
        print(run.artifacts()[0].read_text())
        print(run.scan("Chilled food is class")["rows"])
        print(run.trace(consumer=run.snapshot()["run"]["root_task_id"])["rows"])
```

The offline reader uses Python rules for this particular report. The first five parts establish the decisions and prerequisites. Parts 6 and 7 say East accepts only class A and West accepts only class B. Part 8 classifies the cargo. Only that last clause changes between runs. The expected decisions are East and West, respectively.

For your own question, pass `DocumentOptions` with an evidence fraction. Here `worker` is an enabled worker ID on the client. This example assumes a local llama-server serving the same model through its chat, template and tokenizer endpoints.

```python
from myrmia import DocumentOptions, Job

job = Job(
    goal="Which shipments need a waiver? Cite the clauses and flag missing evidence.",
    worker=worker,
    check="Verify every named shipment against the policy and any exceptions.",
    files=reports,  # A mapping from filenames to UTF-8 strings.
    documents=DocumentOptions(evidence_fraction=0.60, tokenizer="llama.cpp"),
    max_calls=40,
)
print(client.preview(job))
run = client.submit(job).wait()
```

For a worker without that local tokenizer, set a known active window, for example `DocumentOptions(context=8192, evidence_fraction=0.60)`. The byte estimate assumes at most one token per UTF-8 byte plus framing allowances. Use it only when this is conservative for the worker. The server-backed option counts the rendered template and rechecks the active window before each round. Both reserve 512 tokens for generation and a 128-token margin. A changed worker or an oversized request stops with an error. A different context requires replanning. The default [document reader](document-processing.md) remains available by omitting the fraction.

### What runs today

* The board and Python jobs accept up to 12 MB of text. The original files are copied into the run. SQLite holds a separate immutable index of UTF-8 pages, including whitespace. The scheduler still holds the task plan in memory. The page index lets jobs read and search without loading a whole file per request.
* If the labeled evidence fits, the owner reads it directly. Otherwise Myrmia packs source ranges across file boundaries, extracts findings, merges them in order, rereads each batch with the first combined findings, then merges again. The owner receives the revised findings and selected original passages. Preview counts the minimum calls including checks. Optional lookups and repairs cost extra.
* On rereading, a bounded recursive query follows explicit references to numbered parts, sections, articles and chapters. It recognizes numeric headings and references on the first 768 bytes of the heading line. Duplicated headings remain candidates. Cycles stop at an already visited key. The final lookup ranks original excerpts by words in the question and findings, including terms that indicate definitions or exceptions.
* A task records the spans and summary versions it was given. The board shows these records, search hits and misses, and each attempt's initial evidence allowance. They establish what the worker could see. They cannot prove which fact caused its answer. A short summary can still be wrong. A worker can flag an open question, miss an implicit dependency or overlook a contradiction.
* The two passes give later definitions a chance to change earlier conclusions. Automatic iteration to a semantic fixed point, a proof that every open question was resolved, selective processing of edited source files across jobs, and crash recovery inside a model call are still open. Submit changed files as a new job. Within a job, guidance can reopen a task and its dependent tasks.

### Local model results

Which depot can ship chilled food? Change only part 8 from class B to class A. A reader that understands the dependency should switch from West to East. For a second kind of task, two excerpts from *The Wonderful Wizard of Oz* ask for the shoe color at the beginning and the number of heel clicks at the end.

Both local servers used an 8,192-token context. With a 60% allowance the whole input fit in one request. Reducing the allowance to 15% forced two extractions, one merge, two rereadings, a second merge and one final answer. This tests splitting on a question we can also ask directly. It does not simulate a larger model's reasoning ability.

| Local model and allowance | Class B | Class A | Oz | Calls per question | Total tokens for three questions |
|---|---|---|---|---:|---:|
| Llama 3.2 3B, 60% | East ✗ | East ✓ | silver, three ✓ | 1 | Unrecorded |
| Llama 3.2 3B, 15% | East plus extra text ✗ | East plus extra text ✗ | silver, three ✓ | 7 | Unrecorded |
| Qwen4-35B-A3B, 60% | West ✓ | East ✓ | silver, three ✓ | 1 | 4,451 |
| Qwen4-35B-A3B, 15% | West ✓ | East ✓ | silver, three ✓ | 7 | 16,117 |

The exact check ran with repairs disabled. The smaller model chose East even when the definition changed. It also missed the single-word format in both split freight runs. Qwen gave the right answers either way. Splitting used 3.62 times as many prompt and completion tokens in total. Use a direct call when the evidence fits. Three examples cannot estimate general accuracy.

These initial trials preceded automatic traversal of numbered references. With traversal enabled, Qwen again chose West and East using seven calls each, totaling 4,677 and 5,374 tokens respectively. For class B, the first extraction flagged parts 6 and 7 as missing. Its second reading included the original acceptance rules in 6 and 7 and the class definition in 8. The reader could then check them against the prerequisites in parts 3–5. The result alone cannot tell us which of the supplied excerpts the model relied on.

To repeat with a local llama-server, set its alias to match the model argument, point the command at its loopback endpoint and use a fresh state directory. This runs the current reader including reference traversal. Call counts can change if a model requests more evidence.

```sh
python -m benchmarks.paged_reader --state .trial --model Qwen4-35B-A3B --endpoint http://127.0.0.1:18195/v1
python -m myrmia --state-dir .trial serve
```

## What exact retrieval guarantees

Use **Search files** on the project board or **Find exact text** in a reading trace. The controller scans every selected file locally and reports the full count with 20 excerpts at a time. On a saved run, follow the match to the extraction task covering its byte range. File searches stream separately from job submission and do not store an extra copy. The job attachment limit still applies to model runs.

For a literal or a structured value, skip inference entirely.

```python
from myrmia import find_exact, extract_value

for hit in find_exact(["report.txt", "appendix.txt"], "Permit number = "):
    print(hit["file"], hit["start"], hit["end"], hit["text"])

# Require one occurrence across both files and a closing newline.
permit = extract_value(["report.txt", "appendix.txt"], "Permit number = ")
```

```sh
myrmia find 'Permit number = ' report.txt appendix.txt
myrmia find --value --until ']' '[permit=' report.txt appendix.txt
```

Given finite, unchanged, readable UTF-8 inputs and a nonempty literal, iterating to completion returns **every matching byte range exactly once** in input order, including overlaps. A file boundary ends the search for a partial match. Comparison is case sensitive with no Unicode normalization. The Python search also accepts `ignore_ascii_case=True`. Byte offsets are zero-based, with the end excluded. A match has a short excerpt, even if its containing line is enormous. The value extractor returns the entire text between a unique marker and the first following delimiter. It raises an error for a missing or repeated marker or missing delimiter.

The scanner tests a starting position once enough bytes are available to compare the whole literal and return the excerpt. It retains every undecided start across reads, advances one byte after a match and checks the remaining candidates at end of file. These disjoint sets cover all possible start positions. Working memory for a streaming file search scales with the block and query size, independent of document length. Returning a whole value additionally requires memory for that value. No model, ranking cutoff or context window participates in this guarantee.

Use `run.find_exact("literal")` to exhaustively search a saved run. When a split paged job asks about a double-quoted phrase, the final reader also scans the originals for that phrase with ASCII case ignored. It prioritizes these excerpts ahead of ranked passages. **Evidence history** records how many were found and how many fit. A model can still misread the surrounding prose or miss an implicit relationship. Search for an explicit string and answering an arbitrary question about it are different tasks.

The individual correctness tests run with `python -m unittest tests.test_exact tests.test_exact_scale`. The legacy study launcher is disabled pending study approval.

### Evaluate a long integer expression

```python
from myrmia import evaluate_expression

with open("calculation.txt", "rb") as source:
    value = evaluate_expression(source)

assert evaluate_expression([b"12", b"3*(9-", b"4)"]) == 615
```

The input can be a binary file or an iterable of byte blocks. A split anywhere inside a number or parenthesis group preserves the calculation. Use unsigned decimal integers, ASCII whitespace between tokens, parentheses, binary addition, subtraction and multiplication. Multiplication takes precedence. Operators of equal precedence associate to the left. Negative results are allowed. Unary signs, division, exponents, variable names and other syntax raise `ValueError`.

The evaluator retains the current number and an in-memory page of parenthesis frames. Older frames spill into a temporary file. The default limits are 4,096 magnitude bits per literal and intermediate result and 1 GiB of stack storage. Adjust `max_bits`, `scratch_bytes` and the temporary `directory` when calling. Exceeding a limit raises `OverflowError`. Read and storage errors propagate. Only a complete, valid expression yields a result.

### Scan source text or accepted summaries

```python
cursor = None
while True:
    batch = run.scan("class B", cursor=cursor, limit=8, max_pages=32)
    for hit in batch["rows"]:
        print(hit["file"], hit["start"], hit["end"], hit["text"])
    if batch["complete"]:
        break
    cursor = batch["cursor"]
```

Literal searches are case sensitive and allow up to 256 UTF-8 bytes. Each hit reports the exact half-open match range and nearby text. With an empty query, concatenate the returned page text in order by file to recover the original. An empty batch can occur before the end. With `kind="summary"`, the cursor follows the set of currently accepted summaries. A changed set invalidates the cursor. Restart the search if that happens. A complete search covers only that snapshot.

Python workers can call `request.scan` while their attempt is active. Worker cursors cannot cross attempts. A stale summary read triggers another attempt before publication. `run.trace(consumer=task_id)` lists inputs, including unsuccessful searches. `run.trace(producer=task_id)` follows uses of a result. Pass the returned `next` as `after` until it is `None`. The log includes previous attempts so a rerun does not erase its history.

## Separate storage, interpretation and presentation

A book has a stable order. The order in which its claims can be understood depends on the question. Keep both.

| Structure | What it holds | What it lets a reader do |
|---|---|---|
| Source tree | Immutable file versions, ordered ranges, child indexes and checksums | Read any range, descend from a chapter to a sentence, or scan every byte once |
| Dependency graph | Questions, definitions, claims, exceptions, unresolved references and links to specific source and result versions | Request missing evidence, reuse an answer across branches and revisit conclusions when an input changes |
| Reader view | Prose summaries with citations, status and links to inputs | Inspect the result at any level and check what the merge kept |

The source tree borrows the idea of indirection from [filesystem indexes](https://www.kernel.org/doc/html/latest/filesystems/ext4/ifork.html). If a list of child IDs is too big for one page, build an index over those pages. Keep arrows between claims in a separately indexed table, searchable in either direction. A worker gets a handle and a cursor. It can retrieve a page, request a filtered join, or ask the system to scan to the end. A million references should never have to appear in one prompt.

### What a complete scan means

Ingest each file incrementally. Preserve every byte, including blank runs. Give each byte one owner in a sequence of adjacent, half-open ranges `[start, end)`. Chapter headings and sentences can point into those ranges. They can cross storage boundaries. Readers can request extra context on either side.

Pin a scan to an immutable snapshot of the files and accepted result versions. Use the same rules for source ranges, child lists, incoming and outgoing edges, and intermediate results.

* **Resume by key.** Save the snapshot, scope, operation and its version, last processed key and any unfinished scanner state. Seek to the next key through an index. For source text, order by file and byte offset. For edges, include both endpoints and a unique tie breaker. A page request should never rebuild the full list or reread all skipped pages.
* **Carry state across pages.** For a phrase search, carry the UTF-8 decoder, partial match and original byte positions. Reset at file boundaries. Emit every occurrence, including overlapping matches, once by its original span. Assign each match to the range containing its first byte, even when a later page completes it. Longer state can live on disk behind a handle.
* **Distinguish completion from interruption.** Commit each batch of results and its checkpoint together. Only reaching the end of the pinned scope and finishing pending matches establishes completion. Return a continuation and a reason when a limit interrupts a scan, even if it found nothing. Reject expired snapshots or mismatched cursors. Restart explicitly on a new snapshot.

The default reader is useful for looking up passages. Its planner reads whole files, skips blank sections and limits the number of nodes. Its lookup enumerates nodes and finds the first matching position per section. A phrase can straddle two sections. Repeated calls with `skip` can rescan earlier sections. The paged reader provides a separate indexed scan for literal occurrences.

### When a cut changes the meaning

One call reads “All shipments are covered except for” and the next reads “class B.” The scanner can account for every byte while the reader still gets the rule wrong. Keep a separate record of what remains unresolved for the question.

1. At each cut, check both sides for continuations that matter to the task. Here the first worker records the source span, the unfinished exception, the question “Which shipments are excluded?” and the tentative rule it affects. The second worker can also flag a fragment whose subject is missing.
2. Reopen both spans together and expand outward as needed. If the exception is a list too long for one call, keep the qualifying clause and stream the list into a table of exclusions with citations. Look up each requested shipment against that table. A fixed overlap cannot handle every list length.
3. Close the question only when the evidence ties the rule to its exception. Link both spans and any definitions used to the decision. If the relation remains ambiguous or no reliable decomposition fits, show the open question and withhold a definitive answer. Finishing the byte scan alone cannot close it.

## Decide how much to read on each call

For each worker and task, start with its active context window in tokens. Choose a fraction for evidence, then enforce the actual space remaining after rendering the instructions, question, tools, history and prior results. Reserve room for reasoning, the answer and a safety margin. Count each token once, including reasoning in the output allowance if the server already does so.

```text
evidence ceiling = min(floor(fraction × active window),
                       active window − fixed input − generation reserve − margin)
```

At an illustrative 60%, a 50,000-token window allows up to 30,000 evidence tokens and a million-token window allows up to 600,000. A simple lookup may require only one paragraph. Clamp the ceiling to zero if the reserves consume the window. Also respect separate provider input and output limits.

Calculate this **after selecting the worker and before every provider call**, including retries, tool results and follow-up lookups. Count prior evidence still in the prompt toward the evidence limit. Include message framing, tool schemas, labels and citations when checking the final rendered request. Verify the combined input and reserved generation against the configured serving window. Use the serving tokenizer and template, or a verified conservative upper bound for that worker. If the active window or a safe count is unknown, route to a known worker or stop with an explicit limit error.

For example, a retry might move from a 50,000-token worker to a 4,000-token worker. With 1,000 fixed input tokens, 1,200 reserved for generation and a 200-token margin, only 1,600 evidence tokens fit on the retry. Another 400 tokens of tool instructions leave 1,200. Repack from saved spans, retaining a cursor for any deferred evidence. If a required premise cannot fit, split the question into verifiable steps or report the gap. Silently dropping the premise would change the task.

Storage pages stay the same when workers change. Split an oversized span into smaller addressable ranges. Tune the fraction by worker and operation using checked results. [Liu and colleagues](https://aclanthology.org/2024.tacl-1.9/) found that the position of information in a long input can affect accuracy. The byte budgets and merge limits of the default reader remain planning heuristics.

## Resolve the eight parts

1. **Start with the requested decisions.** Record what would establish each answer, including any conditions that could reverse it. Extract tentative claims and unresolved questions from parts 1 and 2.
2. **Discover dependencies.** Store a separate edge from each decision to each required claim in 3–7. Resolve independent claims in 3–5. If 6 and 7 both need the same definition in 8, resolve it once for the same question, scope and source version.
3. **Reinterpret the evidence.** Reopen the relevant spans of 6 and 7 with the definition from 8. If an exception changes an earlier interpretation, propagate that change to both decisions. Preserve independent claims in 3–5 unless new evidence also affects them.
4. **Combine in bounded steps.** If no call can hold all five inputs, compute smaller subclaims with explicit conditions. For example, join the entities covered by a rule to the entities named in an exception, then retrieve the exact clauses for each disputed case. Page large intermediate sets just like source text.
5. **Check before publishing.** Require evidence for each necessary premise, test contradictions and track uncovered ranges when the task requires full coverage. If facts conflict, an essential reference is missing, or the budget runs out, return a partial result with those gaps. A pair of claims that cite only each other provides no independent support.

### What if nobody knew to look in part 8?

Suppose the original report contains no exceptions. An editor appends a clause to part 8 that reverses both decisions without repeating the wording of parts 1 and 2. Following existing links alone will miss it.

Record **what was searched** alongside what was found. A decision that depends on the absence of exceptions must depend on a search over the entire relevant scope, even when the search returned zero hits. Save the scope definition, membership, source versions, question, search method and version, covered ranges and outstanding work. When the task calls for every exception, examine every range for applicability and preserve uncertain candidates for review. Phrase search can prove absence of a literal phrase under specified matching rules. It cannot establish absence of a differently worded exception.

Record the definitions and assumptions used to decide relevance, including for passages the reader dismissed. For example, part 4 excludes “class B.” An initial search finds no exception for refrigerated goods because the glossary in part 8 places them in class A. If the glossary moves them into class B, repeat that search over the unchanged text of part 4. The search depends on the glossary even when it found nothing. If the glossary was missing, mark the classification unresolved and revisit it when a definition arrives.

When a file is added, removed or edited, invalidate searches whose scope or inputs could change, including previously empty searches. Recheck affected boundaries as well. If the system cannot establish which ranges are safe to reuse, rescan the scope. Follow reverse links from those searches and any changed claims to their consumers. Reopen the original passages, revise the answers and record any new dependencies. Stop when no required work remains, or mark the result partial if a cycle lacks independent support, a state repeats or a limit intervenes.

### What if part 8 is still running?

A worker searches accepted summaries and finds no exceptions. Before the decision is published, part 8 publishes its first summary. Every summary the worker inspected is still current. The set it searched has changed.

Give each searchable collection of files, accepted results or graph edges a revision number. In the same transaction as an addition, removal or replacement, advance the affected collection revisions. Capture those revisions with the search snapshot, including for empty results. Keep track of expected inputs separately. If a required part is still running, the search cannot establish its absence.

At publication, atomically verify the collection revisions, individual inputs and search versions alongside the recorded outcomes for required ranges and premises. If a version changed, keep the answer attached to its historical snapshot and requeue affected work before publishing a current answer. Show unresolved premises and uncovered ranges with the prose. Even complete coverage documents what was examined, without guaranteeing that a model understood every implication.

In Myrmia, retain the current reader's restriction to the active run and worker attempt. Bind cursors to that authority and have the scheduler issue a new one from a saved checkpoint on retry. Store the historical evidence for each published result separately. The current `summary_reads` table tracks reads for rerunning tasks and clears a consumer's entries when it runs again. Readers inspecting an older decision need its original evidence, including searches with no results.

## Why some merges can be exact

A fixed-size summary cannot preserve every possible distinction in arbitrary text. Two different inputs must eventually share the same summary. A later question about the first character where they differ would require different answers. The original must remain accessible unless the operation has a proven sufficient representation.

For a single kind of parenthesis, keep two numbers per range. Let **d** be the net change in nesting depth and **m** the lowest depth reached relative to the start, including the empty prefix. Adjacent ranges A and B combine as follows.

```text
d(AB) = d(A) + d(B)
m(AB) = min(m(A), d(A) + m(B))
```

Every prefix ends either in A or in B after all of A. That proves the rule and explains why regrouping adjacent ranges gives the same result. The complete stream balances exactly when the total change is zero and the minimum never goes negative. Individual pages may start with closing parentheses. The counters need more bits as the input grows.

Those two numbers cannot evaluate arithmetic. For example, `(1+2)` and `(1*2)` have the same balance. For evaluation, a parser must remember unfinished numbers, pending operations and suspended outer expressions. One exact option is an ordered scan that hands off this state across page boundaries. The state can contain a handle to a stack on disk. Independent subexpressions can run concurrently once their inputs are known. No general rule guarantees a small, independently computable summary for every page.

## Try the experiment

Run these commands in a source checkout with Python 3.10 or later.

```sh
python -m benchmarks.paged
python -m unittest tests.test_paged
```

The examples store numbered parts as ordered SQLite pages of at most 257 ASCII characters. The scheduler scans the pages for references, schedules each part after its dependencies, then evaluates it by streaming its pages again. A repeated reference creates one scheduling edge and contributes its value each time it appears. When a definition is ready, the scheduler reads up to 256 consumer IDs at a time from a reverse index, updates their remaining dependency counts and resumes after the last ID. This batch size bounds a database read and is independent of model context. A temporary file stores suspended operations in blocks of at most 4 KiB.

| Input | Result |
|---|---|
| Part 8 wraps `2 + 3 * (17 - 5)` in a million pairs of parentheses | 38, with peak depth 1,000,001 |
| Part 6 refers to 8 using a million leading zeroes in its numeric ID, then adds one | 39 |
| Part 7 doubles part 8 | 76 |
| Parts 1 and 2 use all of parts 3–7 | 133 and −21 |
| Part 9 adds 100,000 distinct forward references, each worth one | 100,000 |
| In a separate run, 100,000 parts each add the same result to itself after a chain of 20,000 additions starting at zero | All 100,000 return 40,000 |

The examples report elapsed evaluation time including ingestion and the size of the resulting database file. File size excludes the parser stack, SQLite scratch space and journal. The scheduler can pause between consumer pages within one transaction. Its cursor lives in memory. Recovery after a crash would require committing the cursor and each page of updates together.

The tokenizer carries unfinished digits across pages. A page break causes no parser transition. The evaluator carries the same partial sum, product and stack it would have had in a continuous scan. For an acyclic graph, each referenced value is therefore available and correct when consumed, starting with the parts that have no dependencies. The tests exercise every one of the 2,048 possible partitions of `12*(@34-5)+6` with part 34 equal to 9.

The grammar supports nonnegative decimal literals, numeric part references, binary addition, subtraction, multiplication and parentheses. IDs are nonnegative. IDs, literals and intermediate results must fit signed 64 bits. Multiplication binds first and operations of equal precedence run left to right. Check each product before applying the pending addition or subtraction. In `0-4611686018427387904*2*0`, the first multiplication overflows even though multiplying by zero would bring the result back into range.

Use a fresh database per run. Malformed inputs, missing definitions, cycles and overflow roll back all the run's rows, even in SQLite autocommit mode. The empty schema can remain. The experiment assumes sufficient disk space and a producer that streams bounded pieces. It does not implement arbitrary symbolic identifiers, equation solving or automatic discovery of implicit relationships in prose.

## What to test next

These are acceptance criteria for the broader design. The arithmetic tests cover the narrower parser and scheduler.

| Test | Required outcome |
|---|---|
| Split UTF-8 characters and repeated phrases at every byte boundary, include long blank runs and overlap the displayed excerpts | Reconstruct the original bytes and match the same spans as a continuous scan, once each |
| Move the cut through “covered except for class B” and then replace class B with a list longer than the window | Cite the rule and the applicable exclusion together or report the unresolved relation. Never approve coverage on the first fragment alone |
| Change only the glossary in part 8 so refrigerated goods now belong to class B | Reconsider previously dismissed exceptions in unchanged parts 3–5 that used the old definition, including searches with zero hits |
| Page through a high-fanout graph with a small read limit, stop before the first match, then resume | Bound each read, visit each edge once and distinguish an interrupted scan from a completed empty search |
| Edit a source or replace an accepted summary between cursor pages and again before publication | Finish against the pinned version or explicitly restart. Never publish a mixed or superseded answer as current |
| Publish the first summary or incoming edge for part 8 after an empty search but before the decision is published | Detect the collection revision change, repeat the search and preserve the old search record across retries |
| Append an unlinked, differently worded exception to part 8 after an empty search, then delete it | Revisit both decisions on each change and preserve independent results whose inputs are unchanged |
| Switch workers from 50,000 to 4,000 tokens and grow the tool history with a controlled tokenizer | Inspect every outgoing request. Repack or decline before dispatch. Repeat with unknown limits and no safe token count |

Compare a direct prompt where it fits, the current summary tree, and the proposed graph on reports with known dependencies. Move or remove the decisive definition and vary page size independently of worker window. Measure whether each approach finds the dependencies, cites the decisive passages, revises affected claims and abstains when evidence is missing. Report accuracy alongside model calls, tokens, elapsed time and storage.
