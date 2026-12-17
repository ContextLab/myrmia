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
