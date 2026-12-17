# Evidence reading

On the board, open **Reader**. Choose **Evidence · short answer** to ask a question or **Evidence · sectioned report** to summarize a collection. Preview stays offline. Start authorizes local processing and on-demand installation of missing model weights (about 2 GB) and runtime packages. The model sees the task and source data locally. Downloads use network access. The base package has no additional dependencies. No token billing is involved. Keep the private state directory and its controller keys together.

The reader uses Llama 3.2 3B Instruct on CPU. It reuses the matching local Ollama blob or MYRMIA_GGUF path and checks its SHA-256. A missing blob is fetched into the Myrmia cache on demand. The tested backend uses a pinned macOS arm64 LM Studio library. A separate portable backend can build llama-cpp-python into a private cache on demand and needs a working toolchain. We have yet to validate that installation on a clean machine. An installation or model error pauses the reading. No documents are sent to another service for inference.

```python
from myrmia import Client, ledger
from io import BytesIO

with Client("evidence-demo", max_workers=1) as client:
    reader = client.complete_reader
    preview = reader.stage([
        ("photo.txt", BytesIO(b"The photograph's owner is Mira.")),
        ("bio.txt", BytesIO(b"The city of birth of Mira is Helsinki.")),
    ], worker="native", operation="evidence", format="answer",
       goal="In which city was the owner of the photograph born?",
       context=1024, slots=1, max_calls=60)
    reader.start(preview["id"])
    result = reader.wait(preview["id"])
    print(result["status"], result["answer"], result["diagnostic"], result["error"])
    if result["status"] in ("complete", "unresolved"):
        print(ledger.replay(reader, preview["id"]))
```

## Follow an answer to the original

Green means that the model processed the input. In a completed reading, an
amber **!** marks a preliminary reply whose wording suggests a refusal or
missing context. The count covers the visible branch. Select the node to
inspect the original reply. A flag can match a quotation and can miss a
paraphrase. An unmarked node can still be wrong. The published answer has
its own evidence checks. **Exchanges** flags the same wording on individual
scratchpad replies. **Requests** shows the final reply for each request
after publication. A single request can trigger many replies. The tree count
excludes those calls.

Choose a file to see its covered ranges. In the tree, select any node to read its finding, follow its children or open an additional source link. **Inspect the evidence ledger** shows individual turns, input links, receipts and source ranges. A completed answer has links from its assertions to decisions, checks and original passages. Use the browser view for rendered Markdown and download `answer.md` for the same answer with its citations. The separate `manifest.json` maps assertions to decisions and source ranges. Each citation includes a document number and a half-open UTF-8 byte range. Two copies of a file keep different numbers.

The board updates as calls finish. During a reading the model's drafts are private. If a required link is missing or disputed, an **unresolved** result supplies a separate diagnostic and withholds the answer. A **paused** result can mean a resource limit, a model error or an indivisible step that exceeds the context. Raising the call limit cannot make a larger prompt fit. You can resume accepted work only while the original attested model process is available. A changed process or source requires a new reading.

## How the work is divided

For a question about explicit mappings, a long record may be too large to
copy into a note. A reader can acknowledge the entire mapping with its
source letter. Where all children identify complete mapping or endpoint
records, the controller proposes counts by type and a merge instance checks
them against the child notes. It can accept the counts, abstain or request
help. These preliminary counts include unrelated records and duplicates.
They do not establish which links belong to the answer. Follow the decision
and its source links for the separate path check.

* Each occurrence, including an empty file, receives its own reading assignment. Large files split into more assignments. The fraction, context, actual prompt size and response reserve bound each call. A new context receives the next range or a group of earlier findings. All the findings, including explicit reports of no relevant information, contribute to the root. One slot runs these calls in sequence. More slots can process independent pages in the same stage together.
* The scratchpad accepts questions about the sealed documents (`ASK`), literal searches (`FIND`) and requests for a finished node's finding (`NOTE`). Identical requests share their replies. A whole-collection question can cost another full read. The controller prices pending requests, batches replies to fit the context and records which branches consumed them. A helper can request another search. A cycle needs an independent finding in an eligible original and a separate check. Otherwise it stays unresolved. A request for an unfinished note reopens its original passages. Literal searches also join matches that cross a cut within one file and include nearby text from both sides. Only checked original passages can support a citation.

  Open **Requests** in the ledger for each request’s status and the node it came from. **Exchanges** shows replies and the calls that used them. A pause may require more calls than the displayed minimum because each resume runs a new preflight and later checks may request more information.
* For a question, a separate instance plans a search. The controller reopens every original, expands terms and named dependencies, and compares candidate relationships. A ranking determines which evidence to try first. A fresh instance checks the proposed claim against its cited sources or checked premises. An independent challenge scans the collection. A later answer cannot clear an earlier objection just because the challenger fell silent. Reconsideration requires new grounds and explicit checks against the earlier passages.
* Explicit mappings, numbered prerequisites and simple eligibility rules have separate checks. For example, in a sequence of statements of the form `A maps to B.` and `B ends at West.`, the reader can pass a checked selection to the next instance. The controller checks keys and reopens original bindings. Explicit comparisons can also use calendar intervals and exact unit conversions. For instance, “Mira was born in 1999” and “Iris was born on 1999-05-01” leave their order undecided. The exact path syntax expects a complete mapping per line. The eligibility shortcut requires explicit named options, one compared attribute and a uniquely named applicant. An unresolved record boundary can prevent a typed decision. The grammar has limits. Complex tables, nested numbering, exceptions, aliases and implicit links can defeat extraction or lead to a wrong judgment.

### Writing a report

Set the number of sections on the board or pass `format="report", sections=14` for fourteen books in order. When the count equals the document count, each section covers one document. Otherwise sections divide the ordered source units into contiguous groups. Supply at least two sections and at least one unit per section. With automatic sizing, collections with at least six documents or 16,000 bytes use the sectioned path, usually one section per document. Smaller collections use a short model-generated outline of two to five questions.

For assigned sections, each passage gets an event note and an independent source check. When a chapter spans multiple assignments, the reader combines its parts before grouping chapters. When the notes exceed the context, further instances merge and check them in order. A writer produces a short paragraph. Separate calls pick supporting events, check the paragraph against the selected notes and inspect every passage in its section for contradictions. Further calls check continuity and cumulative task coverage. Older paragraphs can be condensed into a checkpoint. Each paragraph has its own citation map. A rejected event must change before reconsideration. An abstention or placeholder cannot support a section. A failed section prevents publication of a partial report.

In a published sectioned report, open **Inspect the evidence ledger** and use **Find events**. You can search a name, phrase or document title. Each result links to its original byte range, the event note, the source check and the reading tree. The event index includes checked material omitted from the final text. Use the assertion links for the narrower set that supported the published paragraph. The controller checks the exact downloaded Markdown, citation manifest or diagnostic before sending the first byte.

## What the checks establish

The local worker records token IDs from successful native prompt evaluation. The controller compares them with the submitted IDs, authenticates the result and replays the original byte ranges, parent inputs, checks and decisions before serving a result. Offline replay needs the original private state. This assumes a trusted host, local controller, model runtime, tokenizer and storage. See the [native API](https://github.com/ggml-org/llama.cpp/blob/master/include/llama.h) and [portable Python declarations](https://github.com/abetlen/llama-cpp-python/blob/v0.3.16/llama_cpp/llama_cpp.py).

Choose [Lean verification](formal-verification.md) for an additional structural check of delivery, closure or an unresolved diagnostic. The default local replay needs no Lean installation. An explicit formal request provisions the matching toolchain on demand after Start. An unavailable or failed check blocks the requested outcome.

A completed reading establishes delivery under those assumptions. The model can still misunderstand a passage, miss an alias, fail to integrate two facts or endorse a false conclusion. Read the [evaluation protocol and measurements](hotpot-v2.md) before interpreting a result. Use [exact search](paged.md) for literal queries. Use the [complete reader](instances.md) for custom writing instructions and dedicated model servers.
