# Inspect a task and its inputs

A task describes what to do. An object holds material to work on. An input link connects them. For example, one instruction and two copies of a document have three distinct source addresses, even when both copies have the same name and bytes.

## Preserve a request

Staging writes local state without loading a model. It accepts paths or pairs of a label and UTF-8 bytes or a seekable binary stream. Give the request as text. Each submission creates a new run. Keep its ID and the project name to reopen it.

```python
from tempfile import TemporaryDirectory
from myrmia import Client

with TemporaryDirectory() as folder:
    with Client(folder) as client:
        graph = client.stage_task(
            "Find each occurrence of café.",
            [("note", b"caf\xc3\xa9"), ("note", b"caf\xc3\xa9"), ("empty", b"")],
            project="example",
            block_size=4,
        )
        run_id = graph.id
        assert graph.coverage()["accepted"] == 0

    with Client(folder) as client:
        graph = client.task_graph(run_id, project="example")
        request, first, second, empty = graph.sources()
        assert first != second
        assert b"".join(graph.stream(first)).decode() == "café"
        assert b"".join(graph.stream(empty)) == b""
        assert graph.page(graph.root, role="input").edges[0].target == graph.objects
        print(graph.audit())
```

The request is always first. The original input follows in occurrence order. Every source has one or more fragments, including a marker for an empty file. A single fragment can end inside a character. Reassemble bytes before decoding or use an incremental UTF-8 decoder. For large sources, consume the stream to the end to verify the original digest. Changing a local file after submission leaves the staged bytes unchanged.

## Follow a reference

Use `graph.get(ref)` to inspect a node. Start at `graph.objects` and follow `part` links to reach the leaves, or use `graph.leaves(source)`. The defaults are 4,096 bytes per fragment for documents and instructions and up to 32 children per group. Adjust `block_size`, `request_block` and `fanout` independently. These are storage boundaries. A worker's actual input still needs to fit its tokenizer and context budget.

`graph.page(ref, role="part", limit=32)` returns edges and a continuation cursor. Repeat the same query with `cursor=page.cursor` until that value is `None`. Use `reverse=True` to find incoming links. Leave out the role to include every active connection. A new commit invalidates the cursor. Restart from the first page to obtain a consistent view. References include the project, run, kind, logical number, revision, scope and digest. A revised result invalidates references to the old value and results that consumed it.

## What can be verified

`graph.audit()` rereads the entire append-only journal and checks its chain against a separate controller catalog. A trusted local controller owns both files. Keep the entire state directory together. The check detects a changed or rolled-back journal relative to the catalog. A party that controls both files can replace both. Project names separate local runs and convey no independent authentication.

`graph.coverage()` distinguishes stored fragments from those credited by authenticated calls. It includes the request. Empty occurrences require receipts even though they contribute zero bytes. The counters report how many fragments and bytes the controller has credited. The live worker adapter has yet to be connected to these counters. A receipt cannot establish understanding or a correct answer. Staging alone performs no analysis and provides no answer. The [complete reader](instances.md) remains available for existing reading runs.

For a long collection, supply a generator of paths or labelled byte inputs. Each yield is a separate submission boundary and the controller can release earlier input buffers. A list or tuple instead fixes the collection before reading any stream. The controller synchronizes trusted buffered writers before taking file metadata, then verifies stream lengths and fingerprints. If a provider exposes a callable `flush`, Myrmia calls it before the snapshot. It must synchronize only its own pending bytes. A flush error stops submission. Use stable, seekable binary inputs and keep them unchanged through staging. As with the complete reader, input providers running Python in the controller are trusted local code.

## Check a formal question

Suppose you already know the relationships in a collection and want to follow two of them. Give the controller one JSON array per document. Each fact is an ordered array of scope, subject, relation and target. The caller is responsible for grounding those facts and choosing the formal question. An identifier is nonblank text or an unsigned integer below 2²⁵⁶. The integer 1 and the string "1" name different things.

```python
from tempfile import TemporaryDirectory
from myrmia import Client
from myrmia.task_logic import Goal, plan

with TemporaryDirectory() as folder, Client(folder) as client:
    request = Goal("Ada", ("path", ("edge", 1, "write"), ("edge", 1, "edit")))
    graph = client.stage_query(
        request,
        [("first", b'[[1,"Ada","write","Ben"]]'),
         ("second", b'[[1,"Ben","edit","Cal"],[2,"Ben","edit","Dee"]]')],
        project="example",
    )
    answer = graph.evaluate(plan(request, "left"))
    assert answer.answer == ("Cal",)
    assert graph.verified_result() == answer
```

The planner can group adjacent steps into balanced, left or right branches. It can also check a supplied plan. The right branch runs on every intermediate witness, including paths that end without an answer. An intersection `("both", a, b)` keeps occurrences from a that also occur in b for that same start. A union `("union", a, b)` concatenates the results. A filter `("filter", ("Cal",), a)` retains only the listed targets. Two contradictory assertions remain separate observations. Interpretation of conflicting sources is a separate obligation.

By default the answer contains distinct targets in increasing order with integers first. Choose `mode="ordered"` or `"count"` to preserve or count duplicate paths. For `"rank"` and `"maximum"`, give a tuple of (target, integer score) pairs in `scores` covering every candidate. Ranking uses descending score then increasing target. A maximum includes all tied targets. An empty maximum gives `None`. For `"every_some"` and `"some_every"`, supply a nonempty tuple of distinct starting points in `domain` in place of the single start. The first asks whether each has any target. The second requires a single target shared by all. The unit and output binder are fixed labels. No conversion is implicit.

`graph.check(answer)` checks a proposed derivation. `graph.verified_result()` also reconstructs all committed handoffs. `graph.proof()` asks for a Lean kernel check and returns the source and ordered symbol table. Only explicit proof requests may provision the pinned checker. Pass `install=False` for offline use. The theorem proves equivalence of the two relation trees for every fact list, reconstruction of this ordered list from its pages, membership for every start and target, and the published projection. The trusted Python adapter binds the request, identifiers, source identities, handoffs and presentation to this theorem. It regenerates the entire source before checking a supplied proof. The relational interpreter materializes scoped facts, intermediate lists and witnesses. Large joins can exhaust memory or exceed kernel limits. A resource failure provides no certificate.

## Resume a split expression

Use `graph = client.stage_expression([("a", b"7-(3+("), ("b", b"29))")], project="example")`. Bytes concatenate with no separator. Call `graph.fold(limit=1)` to commit one fragment. A return value of `None` means there is work left. Reopen by run ID and call `graph.fold()` to finish. This example gives −25. Read the result again with `graph.verified_fold()` to replay from the originals.

The parser accepts unsigned decimal literals, parentheses, ASCII whitespace and binary addition, subtraction and multiplication. It carries unfinished numbers and an on-disk stack across fragments and files. Limits default to 4,096 magnitude bits per intermediate and one GiB of active stack. The append-only history uses additional disk. Syntax and overflow errors provide no answer. The second streaming parser verifies the integer independently. This result is a deterministic check. It has no Lean theorem. Neither formal operation runs a model or credits a fragment as read by a model.

A correct final number can hide an incorrect intermediate step. Replay checks each saved continuation against the independent parser, including unfinished digits, arithmetic, stack pages and input links. A later annotation can use a mention. It cannot extend a verified result's evidence.

## Coordinate checked jobs

A queue can run a fixed library of jobs over staged inputs. The local application defines named jobs and a versioned checker. A worker receives a copy of its current frame and returns an envelope with the same ticket. Its proposal has no authority on its own.

```python
from tempfile import TemporaryDirectory
from myrmia import Client
from myrmia.task_work import Job, Decision, Envelope, Limits

class Check:
    name = "example.length.1"

    def check(self, frame, reply):
        if type(reply) is int and reply == len(frame["text"]):
            return Decision("accept", reply)
        return Decision("retry", "wrong length")

def propose(frame):
    return Envelope(frame["ticket"], len(frame["text"]))

with TemporaryDirectory() as folder, Client(folder) as client:
    graph = client.stage_task("Count characters", [("line", b"abc")], project="work")
    fragment = next(graph.leaves(list(graph.sources())[1]))
    jobs = (Job("count", "length", source=fragment),)
    queue = graph.start_work(jobs, ("count",), Check(), limits=Limits(slots=1))
    assert queue.run(propose).answers == {"count": 3}
    assert graph.work(Check()).inspect().calls == 1
```

Use a fresh open graph for each program. Give each distinct obligation a unique name, including different interpretations or scopes. A job's optional parent precedes it in the declaration. Its ordered `needs` can reference jobs anywhere, including forward references. A worker can also propose a new dependency. The checker returns `Decision("ask", job_name, continuation)` when authorized. That persists a subscription and releases the slot. Multiple subscribers share the same named job. On resumption the worker receives the exact checked values, result numbers, revisions and digests. Each source is one staged fragment. A fragment crossing a UTF-8 character boundary uses a lossless `hex` field in place of `text`.

The checker must be deterministic, handle malformed proposals and validate all required inputs. It may accept a result, ask, retry, or return `Decision("unsolved", reason)`. For a correction within the same input version, implement `change(job, prior_updates, change)` and approve only independently supported amendments. Call `queue.revise(job_name, change)` between waves. Old results, messages and attempts of affected jobs retire together. Reopen by project and run ID with the same versioned checker. Inspection independently reconstructs dispatch, subscriptions and results, running the checker again. A changed checker version is rejected. Trust in a supplied checker remains a caller assumption.

Inspect `queue.inspect().tasks` to find task references. Page through `message`, `attempt`, `requires` and `result` edges. Follow a request's `requests` edge to its target, or follow a result's `depends` links to the exact premises. The shared journal belongs to the queue. Jobs can share a run's data subject to the local checker. Scope labels disambiguate tasks and do not provide separate access control within that run.

`run(propose, waves=1)` stops after a committed batch. Finish active queues before closing the client. Reservations charge attempts before dispatch. An interrupted batch spends its reservation and resumes subject to the remaining retry, traffic and call limits. A blocked budget, an unsolved obligation and a dependency cycle have distinct reports. Workers must return within a bounded time. The scripted adapter waits for the whole wave and cannot interrupt an arbitrary Python callback. Local callback code runs in the controller's trust domain.

The scripted limits use canonical JSON bytes. Each call charges its full frame, reserved reply and one context allowance for the checked scratch message. Updates also consume traffic. The scheduler checks a lower bound for outstanding work and reprices after each wave. Calls share the controller's slot semaphore and the machine's local pool. This interface holds the active program and checked values in memory. It provides no tokenizer, model delivery credit or empirical accuracy claim.

The scheduler checks local pool availability before charging the batch. A busy pool leaves the existing queue resumable. Proposals must be JSON data with string keys and at most 64 nested containers. This is a limit on an individual message. Reference another job to carry a deeper computation across messages. A waiting worker must yield a request to the controller. It cannot recursively launch another queue while holding an inference slot.

## Run finite rules over originals

Use `myrmia.task_rules` when the calling application knows the exact fields and rules. Each field address is a triple of document index, first byte and exclusive end byte, all zero based. A field can cross fragments. The joined bytes must be valid UTF-8.

```python
from tempfile import TemporaryDirectory
from myrmia import Client, task_rules

with TemporaryDirectory() as folder, Client(folder) as client:
    documents = [("question", b"Same person?"), ("names", b"AdaAda")]
    steps = {
        "first": ("field", (1, 0, 3)),
        "second": ("field", (1, 3, 6)),
        "same": ("equal", "first", "second"),
    }
    queue = task_rules.stage(client, documents, steps, {"same": (0, 0, 12)}, project="names")
    report = queue.run(task_rules.propose)
    assert report.answers["@output:same"]["value"] is True
    assert task_rules.reopen(queue.graph).inspect() == report
```

Each output names a step and the question span it answers. The original request records the full formal program. Every result depends on a scan of all request and document fragments. The checker reassembles the exact byte ranges and verifies each intermediate value. Scripted workers receive text or lossless bytes. This provides no native delivery receipts. The formal caller is responsible for assigning the question's meaning and declaring complete tables.

* `("path", start, rows)` follows a functional relation from a starting field to a terminal. Each row is a pair of addresses. Duplicate keys and cycles along the requested path are invalid.
* `("unique", scope, rows, deferred)` reads all declared scope and value pairs. Missing, conflicting and pending results remain distinct. For a deferred row, pass its zero-based index in the list and later call `queue.revise(step_name, index)` to confirm discovery in the same original. Changing the original requires new staging.
* `("is", step, literal)` compares text exactly. `("equal", left, right)` asks for the right step through the shared journal, then resumes with both results. Boolean `all` and `any` require every named operand to be checked. `when` takes a condition and a text step. `choices` collects the selected options in order.
* Check the result's `kind` before reading `value`. A completed scan may return a specific gap. Failed tests are named in `failed`. Omit no required field. The checker cannot discover a missing declaration outside the supplied specification.

By default an incorrect JSON proposal is replaced with a checked computation. Set `complete=False` to leave that obligation unsolved instead. Transport faults consume the queue retry allowance. Large fields, tables or programs must fit the chosen queue budgets. This API does not parse natural language.

The default finite-rule limits allow 8,192 bytes per scripted frame, including a 2,048-byte reply. These are byte limits for the local queue. A 320-byte fragment can require up to 1,920 bytes of JSON escaping plus the enclosing message. Increase these allowances for larger fields. Questions must contain non-whitespace text. A deferred assignment outside the requested scope has no effect and cannot be used to reopen the answer.

When the register changes, the finite solver wakes ready subscribers before running their parents. Each checked result must fit the configured reply bound even if the checker computed it itself. If a large list of conflicting values exceeds that bound, inspect the queue's `oversized` gap and restage with an adequate budget.

When multiple inputs are missing or contradictory, an `unresolved` result lists the distinct gaps in first-use order. The dependency links still preserve every use. A stale continuation consumes its retry before any parent in the next wave starts.

Finite-rule submission validates and registers the program in the same transaction as the originals. If a field is outside its document or the program is invalid, the submission rolls back. Previously completed runs stay available.

If submission is interrupted just after the transaction commits, use `client.complete_reader.task_runs(project="names")` to find the committed run, then open it using `task_rules.reopen(client.task_graph(run_id, project="names"))`.

Choose nonblank text names for steps and outputs. Numeric-looking strings are fine. Python numeric keys would change under JSON serialization and are rejected before submission.

The built-in checker binds its fallback policy and limits to the program. Start a new run to use different settings. If the worker's first request has a stale ticket, the finite scheduler gives its retry the same priority as an interrupted renewal.

## Interpreting an edition query

The edition language defines an exact path over scoped facts. To inspect a request without giving the interpreter any document facts or candidate answers, pass its UTF-8 blocks in order.

```python
from myrmia.task_intent import discover

request = b"Use either edition 1 or edition 2. Start at Ada. Follow writing then editing and return every endpoint."
pending = discover([request])
assert pending.status == "ambiguous"
assert pending.goal is None
print(pending.question)
for reading in pending.readings:
    print(reading)
defined = discover([request, b" The selected edition is 2."])
assert defined.goal == pending.readings[1]
```

Choose one query. Each returns the set of all final endpoints. Each intermediate target becomes the next source. Replace `Ada`, `writing`, and `editing` with case-sensitive identifiers beginning with a letter and containing only Unicode letters and alphanumeric characters. Use one or more steps separated by ` then `. The first two forms set a default for the whole path. The third requires an explicit edition at every step.

* `Return everyone reached from Ada by writing then editing in edition 1`
* `In edition 1, from Ada follow writing then editing and return every endpoint`
* `From Ada follow writing in edition 1 then editing in edition 2 and return every endpoint`
* `From Ada follow writing then editing and return every endpoint`
* `Follow writing then editing and return every endpoint` with a separate `Start at Ada` definition

Separate clauses with periods in any order. A final period is optional. Use the exact spelling and spacing within clauses. Surrounding ASCII whitespace is ignored. Edition and step numbers start at one, in ASCII decimal with at most 76 digits and no leading zeros.

* Supply a missing default with `Use edition 3` or give every step an edition with clauses like `For step 2 use edition 4`. A step definition takes precedence over a default. It must agree with explicit per-step editions. A default cannot accompany an explicitly scoped path.
* To name two possible defaults, use `Use either edition 1 or edition 2` in place of a single default. This requires at least one step that uses the default. The two ordered alternatives persist when a separate `The selected edition is 2` resolves them. Only a selection within the pair counts. The solver cannot use a lucky match in the fact table to resolve the choice.
* The interpreter preserves the request digest, all parsed clauses with half-open byte ranges, and any open question. Unassigned text, missing definitions and conflicting instructions block evaluation. Matching declarations can repeat. Each interpretation test uses invented facts to show where an alternative scope changes the result. Without an explicit choice the control changes the last edition. A choice keeps both readings in the original order even after selection. Each comparison in `defined.contrasts` provides a full simple path and `.local()` yields the smallest test for each disputed step in isolation. Each local test uses one fact. The full path needs one fact per step to keep all endpoints distinct. If cycles are allowed, a smaller full example may exist.

This grammar gives words a declared meaning. The parser and its vocabulary remain trusted. It cannot establish that arbitrary English expresses the user's intent. The original request can span many model windows. The controller stores the clauses and contrasts in memory and buffers one clause during parsing.

## Solve a controlled query and check its proof

Pass an edition instruction as text to `Client.stage_query`. Use the JSON arrays described under [Check a formal question](#check-a-formal-question). Editions are integers. The request has its own source object. Staging and `interpret()` work offline without Lean. For this text interface, the first `evaluate()` requests a kernel check and can provision Lean on demand. Once the solution is committed, `evaluate()` replays it with the chosen plan and saved kernel record, without invoking Lean again. An explicit different plan requires a new run. Use `install=False` on the evaluation and proof methods to require an existing installation.

```python
from tempfile import TemporaryDirectory
from myrmia import Client

with TemporaryDirectory() as folder, Client(folder) as client:
    graph = client.stage_query(
        "Return everyone reached from Ada by writing then editing in edition 1",
        [("first", b'[[1,"Ada","writing","Ben"]]'),
         ("second", b'[[1,"Ben","editing","Cal"],[2,"Ben","editing","Dee"]]')],
        project="editions",
    )
    assert graph.interpret().status == "defined"
    assert graph.evaluate().answer == ("Cal",)
    assert graph.check_proof(graph.proof())
    revised = graph.revise_query(
        "From Ada follow writing in edition 1 then editing in edition 2 and return every endpoint"
    )
    assert revised.evaluate().answer == ("Dee",)
```

For an unresolved instruction, inspect `graph.interpret().question` and the alternatives before asking for an evaluation. Only the caller can issue a changed request through `revise_query`. Supply the whole replacement instruction including any new definition. Revision copies the original documents in order into a new run and starts with zero delivery credits. Keep the returned graph and its new ID. A successful revision makes older handles and results unavailable and removes superseded runs from `task_runs`. The original files remain in the local state directory. A failed staging transaction leaves the previous version current.

The controller commits the instruction, readings, synthetic predictions, assessment and route before attempting a solution. This route uses a finite relation evaluator and requires a proof. By default it makes zero model calls. An [optional worker](small-workers.md) can propose row matches. The assessment records applicability and leaves worker confidence unset. The Python adapter checks the exact original wording against the parsed declarations. It collapses repeated equality constraints while retaining every source occurrence, ordered path step and fact. Lean resolves the declarations, checks the binding to the solved contract and verifies its answer. The `delivered` theorem connects the two checks. Trust still includes controlled vocabulary, byte parsing, symbol assignment, grounded facts, the local controller and pinned toolchain.

`graph.check(answer)` checks a proposed derivation in Python. `graph.verified_result()` replays the published derivation and checks the reconstructed proof against the committed kernel record. `graph.proof()` and `graph.check_proof(proof)` rerun Lean. The checker executes only regenerated source. Even a correct proof for another version is rejected. A kernel error or resource limit blocks publication. Keep the exact inputs and the controller catalog with the proof. Both evaluation and revision may need memory proportional to the full input, and large proof terms can exceed checker limits.

## Interpret a worker assessment

`myrmia.task_ability` provides controller calculations for a checked route. The controller supplies a frozen `Profile`, trusted measurements, local probe inputs, estimates of operation difficulty and the actual prompt cost in tokens. A profile identifies the model including quantization, runtime, tokenizer, protocol, policy, generator, operation, language, difficulty, depth, alternatives, context, output reserve and maximum calibrated load. The load plus reserve must leave eight tokens of additional room. `split` distinguishes work beyond the difficulty limit from an oversized object. The two conditions can hold together. Each `Demand` binds the local target digest to its profile, difficulty and actual prompt cost. A prompt that fits the physical window but exceeds the calibrated load can still use a checked method. Its reliability estimate is unknown.

`assess` compares the worker's local predictions with independent labels. The controls must be bound to the same task version and include distinct prompts, two different answers and an abstention. Any failed prediction vetoes a worker attempt on that route. A passing result alone leaves reliability unknown. `resolve` accepts an answer only with an independent check. It keeps the first raw prediction, gives the model credit only when that prediction supplies the checked answer, and records an independently computed correction as a tool result. With no established answer the outcome is unresolved.

For a fixed profile, `measure` takes 300 labelled calibration trials and 300 separate evaluation trials. Give one record per independent world. `()` means unrouted, `("ABSTAIN",)` is an explicit abstention and `(None,)` records an invalid response. A valid no-match label is an answer. Use `prediction` on the raw adapter reply. Malformed Unicode is counted as a malformed response. A wrong raw response still counts against the model after a successful correction. The conditional error limit remains unknown unless both groups have at least 299 answered trials with zero errors. For each qualifying group the one-sided 95% upper endpoint is `1 - 0.05 ** (1 / answered)`. The reported limit uses the larger endpoint. It concerns the first raw prediction among answered worlds in the sampled population. It cannot establish an individual answer's correctness or the risk of a larger task. A changed profile cannot inherit the limit.

Only a trusted independent observer can supply trial labels and identities, establish disjointness and verify representative sampling and a fixed decision policy. Receipt hashes support replay against an independently retained record. Hashes alone cannot authenticate an author or make fabricated measurements valid. The calculations accept trusted inputs and provide no measured model results on their own.

## Run a checked worker route

Use `myrmia.task_dispatch.stage(client, request, documents, adapter, project=...)` to stage a task with a trusted operation adapter. This API is for a controller author who can specify how to check or compute the answer. The adapter implements the following operations.

* `name` identifies a fixed version of the task semantics, checker and token pricing. `load(request, documents)` takes the original request and ordered byte strings and returns the root problem. These inputs are materialized in controller memory.
* `describe(problem)` returns a `Card` with the capability profile, interpretation, alternatives, local prompt, independent (prompt, label) controls, difficulty, method availability and number of evidence tokens. Use distinct controls including an explicit `ABSTAIN` case. Provide truthful costs via `price(profile, prompt)` including wrappers and `response_tokens(profile, text)` for replies. The controller uses the physical context, output reserve, eight extra tokens and a 60% evidence limit. The separate queue budgets are in bytes and logical dispatches.
* `divide(problem, axis)` returns ordered parts along the requested `task` or `object` axis, or the empty tuple for an indivisible problem. Lower the difficulty first, then prompt cost, then evidence size in lexicographic order. The controller checks for progress and limits the total number of nodes. `combine(problem, axis, parts, values)` implements the checked reconstruction rule with the original child order. `exact(problem)` supplies an independently established leaf answer. Return a nonblank UTF-8 string for success or `None` for an unresolved obligation. The exact string `ABSTAIN` is reserved. A checker returning it or malformed text leaves the obligation unverified. The adapter is responsible for validating these rules against its original problem and preserving every required dependency. Generic dispatch alone cannot prove an arbitrary adapter correct.

Pass the staged queue a trusted local worker adapter via `queue.run(worker)`. Set its `identity` to the active profile digest. For multiple profiles, pass a dictionary from those digests to workers. Each call receives only its local prompt and reserve. Use fresh inference contexts. Worker predictions are untrusted. A failed probe, interrupted prediction, changed identity or invalid response can lead to exact recovery. An unchecked worker answer never wins by agreement. Only a matching first prediction can receive credit. Inspect `report.answers["root"]` on completion and `report.gaps` on failure. A composition carries no worker reliability bound.

Use `queue.inspect()` for a replay, or `task_dispatch.reopen(graph, adapter)` after restarting. Preserve the adapter version and token pricing for replay. To remove authority from an observer receipt supplied via `receipts=(receipt,)`, call `queue.revoke(receipt.identity)` between waves and inspect again. This invalidates dependent claims in this queue. Previously returned objects are snapshots. Use a fresh replay before displaying anything. Re-run the queue for checked recovery. An actual instruction or source change needs a new submission. This is a local execution interface. It does not confer native delivery credit or establish real calibration.

The dispatcher checks the full cost of each control against the evidence allowance, a conservative upper bound on control evidence. If any control exceeds the calibrated load, the local estimate is unknown. The same text cannot be both a control and a target anywhere in one program. When both axes are needed, an unavailable task split allows the controller to try an object split. The scheduler reserves enough traffic for each pending calibration revocation. It can withdraw a result even when there is no budget left to produce a replacement.

Treat queue reports and the work journal as private diagnostics. Use `queue.export()` for an answer with provenance for each node and no rejected text. Call `queue.verify_export(snapshot)` to compare with a freshly reconstructed result. Use `queue.revise(new_request)` between runs to supersede a request while keeping the source documents. It returns a new queue, retires the old run and starts without the prior answers, probe results, exposure credits or capability receipts. An input document change requires new staging.

When both divisions apply, the planner can register both sets of children within `max_nodes`. The first set runs immediately. If any child lacks a result or the combination cannot be verified, the queue requests the alternative set on demand. Only the successful branch contributes values and appears in the export. The private journal retains the failed attempts and their costs. Search is bounded by the node, context, traffic and call budgets. A resource stop can leave a solvable task unfinished.

You can also revoke a receipt reserved for an alternative before it first runs. After restarting with an outstanding reservation, revocation first records abandonment and keeps the charge. A stopped run reports the affected child names and their missing obligations under `gaps`. The controller can then distinguish an unavailable method from a missing verification.

The controller reserves the whole primary tree first. A dormant alternative enters the plan only when all of its required descendants fit. If the primary tree itself exceeds the node limit, staging fails before publication. After losing a reservation, the dispatcher keeps its charge, records a missing prediction and can still check the result exactly or try another branch with zero retries. Controller-only steps can be reconstructed from the reserved inputs. An adapter answer may contain at most 4,096 UTF-8 bytes and must fit the serialized scratch message with its provenance. Oversized results can leave the obligation unresolved. Large intermediate objects need splitting or a checked reference.

If a worker goes offline before the call, the private record distinguishes the missing call from a failed attempt. Both can still be recovered by an independent method. The scheduler tests the size of a proposed combination together with its provenance before selecting it. It can try another split when that message would overflow.

If the primary route fails and a fallback was omitted because of the node cap, the report has status `budget`. The affected node names the skipped axis and limit. Every accepted receipt can be withdrawn, even if none of its nodes could call a worker.

Control prompts are priced by the tokenizer, even when the UTF-8 form is larger than 4,096 bytes. An over-budget probe selects the checked fallback. If admission fails before the worker runs, the call reservation remains charged to the queue while the prediction counts as unrouted. An interrupted worker of unknown status gets no credit.

A missing verification does not erase an attempted answer. The private child result retains its first prediction even when the controller tries another branch. Rejected text stays out of the public export.

If the pricing function fails to return a valid cost for a worker reply, the run records `unknown response cost` for that job. Such a run cannot supply a verified answer or calibration evidence. The reserved attempt is still charged.

A failed or inconsistent live price recheck halts the entire run. Restart and receipt withdrawal preserve that stop. If the price of a committed prediction changes during replay, verification fails. Start a new run with a working, consistent price source.

If worker slot cleanup fails after a reply, the controller preserves the observation and stops the run. It cannot turn a known non-call or unknown price into a scored error. For oversized replies the controller confirms the cost before discarding the text. That private text cannot be independently retokenized from the journal afterward.

Confirmed costs for rejected replies use a compact record. If that record would also exceed the byte budget the run halts. A failure releasing the outer driver lease after a committed wave propagates to the caller. The committed wave can then be replayed without repeating the prediction.

If a worker changes identity during a call, valid returned text is measured twice with the assigned tokenizer before discard. This accounts for the text at the configured rate. It cannot establish how much compute the changed worker used, and the response earns no credit.

## Checking the review of a published short answer

For the three registered prose controls in both schedules, the development observer checks the decision selected for publication. It verifies the request, answer, ordered citations and original text used for support. Each page of the challenge scan must name that decision, cover the next original passages in order, and receive a comparison for every flagged group. The final field review must judge that same answer. A page reviewed for another draft cannot fill a gap.

The procedural check and the independent answer key have separate verdicts. A judge can still agree to an incorrect answer. These direct checks require one final field, intact original paragraphs, explicit comparisons and full evidence in the review prompts. An unsupported review format receives no credit. These checks run in the correctness harness and do not establish factual reliability for ordinary user requests.

For those controls the observer also compares the recorded schedule, task, run, context, evidence fraction and worker slots with the planned settings. Every source and parent handle must be an integer. A direct writer must depend on the exact root writing turn.
