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
