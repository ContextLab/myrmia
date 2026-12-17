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
