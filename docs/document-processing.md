# Read a document that’s too long for one prompt

A reader can find a character’s name in one chapter, use that name to locate another scene and check the original dialogue there. Myrmia keeps the passages and summaries at each level available for these searches.

For a model reading with receipts for every input byte, use the [complete reader](instances.md).

**Choose the kind of reading you need.** For a specific question, [search all 14 books or a Python package](discovery.md) and let a model ask for more evidence. To summarize every section, use the reading plan below. [Watch the project board](board.md#watch-three-books-being-read) as sections become summaries.

[Explore the scripted Oz example](harness.md#document-harness) or run `python examples/books.py --full` from a checkout. The example uses the chapter texts of all 14 Oz novels by L. Frank Baum, with [editions from Project Gutenberg](editions.md). The Python workers run offline.

## Plan from the collection down

A model can read only so much text in one call. This limit is its **context window**. If the files fit, Myrmia sends them directly to the worker. Otherwise it builds a reading plan.

1. **Estimate space.** Use the model’s reported input window, or 4,096 tokens if unknown. Allow one UTF-8 byte per token and reserve space for instructions, checks and output.
2. **Find chapters.** Supply one UTF-8 file per book in order. Myrmia recognizes headings like `Chapter 1` and `## Chapter IV`, preserves front matter and skips headings in code blocks. It can split unmarked text or many short chapters into ordinary sections.
3. **Split long chapters.** Prefer paragraph, line or word breaks. Keep whole characters. Neighboring sections overlap by up to 10% of the passage limit, capped at 512 bytes by default. Each keeps its filename and byte range.
4. **Group summaries.** Combine neighboring sections, then chapters, then books. Repeat until one summary remains. A lone summary moves ahead unchanged.

The board and `Job` accept up to 12 MB of text. Myrmia reads it into memory and limits the plan to 32,768 tasks. Preview estimates the minimum calls. Allow extra for repairs, searches and tools.

To pack across files by context fraction, reread early passages with later definitions, or scan every literal match, try the [experimental paged reader](paged.md).

A supplied context size sets a ceiling. When a matching service reports a smaller active window, Myrmia uses the smaller value. It checks again for each worker, including the checker. A window that shrinks after planning can stop the run. Without a matching measurement, the explicit value still applies.

## When a reader sends a command instead of a summary

A document reader or merge worker can request more evidence. A bare workspace object such as `{"list":0}` can also appear where Myrmia expects summary text. In an ordinary submission, the worker adapter keeps this reply in the trace with `summary_command` set to true and marks the service turn incomplete. It does not execute the object or send it to the parent as evidence.

If the attempt still has its optional lookup call, Myrmia can use that call to ask the same worker for plain text. Both calls count against the project budget, including when you run locally without a provider fee. An earlier lookup can consume that allowance. If the worker repeats the command or there is no room to correct it, the document task can stop with calls left for other work. The opt-in shared pool keeps its own continuation rules. A quoted example in prose and a user's final JSON answer are separate from this check. Literal command objects intended as internal summaries can trigger it.

[Follow a recorded long attachment](https://github.com/ContextLab/myrmia/blob/task-object-verification/plans/allocation/attachment-delivery/README.md) from before the correction. The interactive report shows section bytes, child summaries, other excerpts, the writer's prompt and the caller's result.

## Merge from the sections up

When space allows, merge prompts ask workers to retain matches from every child. A later passage with no match cannot establish that an earlier record is missing. Merges can still lose details. Inspect the actual messages in the submission trace when accuracy matters.

If your question names record IDs such as `AB-123`, Myrmia also looks for matching original rows across attachments. It can include short CSV or TSV records with column headers, prose updates and the rows they amend in the writer and checker prompts. Myrmia uses column names from selected tables to find related instructions in prose. It can still miss rules, especially when they use different terminology. The surrounding instructions ask both workers to resolve explicit corrections and flag conflicts. This selection uses the existing excerpt budget, at most 3,200 UTF-8 bytes. Under pressure it favors corrections and can omit other records. A partial coverage warning means some requested evidence could not be included.

This is a heuristic for short identifiers with letters and digits. It cannot infer every reference, read an entire spreadsheet from a few rows or verify that a correction is true. Exact-command requests, inline attachments and the paged reader keep their own handling.

Without overrides, Myrmia plans for up to 12,000 bytes per section, 1,152 bytes per summary and six children per merge. A smaller context can lower all three. The [book tutorial](tutorials.md#9-trace-a-relationship-across-the-oz-novels) uses tighter bounds. Pass this configuration as `Job(documents=options, ...)`.

```python
from myrmia import DocumentOptions

options = DocumentOptions(
    context=4096, section_bytes=2000, overlap_bytes=200,
    summary_bytes=400, fanout=2,
)
```

For a five-section chapter, two workers merge 1–2 and 3–4. The fifth summary waits. Another worker combines 1–2 with 3–4, then the last worker combines 1–4 with 5. That chapter summary becomes an input to the same process one level higher. Other branches can proceed at their own pace.

Readers and mergers start with just their passage or ordered summaries and the assignment. File tools are disabled during these calls. Checks reject empty, heading-only or oversized notes. A failed dependency blocks publication. [Multiple tasks can share the final digest](tutorials.md#5-answer-two-questions-from-one-digest). The owner also retains the originals and receives selected source excerpts ranked by query terms.

## Follow evidence across branches

In the Oz example, a chapter summary names the girl the Woodman remembers, and another says she mentions her husband. To find out who he is, reopen the original dialogue. A Python worker uses `request.lookup` during a job. You can repeat the searches afterward on the [Run object](python.md). Run this block from the checkout root.

```python
from tempfile import TemporaryDirectory
from examples.books import study
from myrmia import Client

with TemporaryDirectory() as folder, Client(folder) as client:
    run = study(client)
    identity = run.lookup("Munchkin girl named", kind="summary", scope="chapter")[0]
    print(identity["text"])
    scene = run.lookup("Nimmie Amee mentions her husband", kind="summary", scope="chapter")[0]
    for row in run.lookup("I married"):
        if (row["file"], row["chapter"]) == (scene["file"], scene["chapter"]):
            print(row["file"], row["chapter"], row["bytes"], row["text"])
```

| Need | How to retrieve it |
| --- | --- |
| Whole collection | `run.lookup(kind="summary", scope="collection")` |
| A particular book | `run.lookup("Wonderful Wizard of Oz.txt", kind="summary", scope="file")` |
| Parent and child IDs | `run.lookup(kind="outline", node=scene["node"])` |
| Any intermediate merge | `run.lookup(kind="summary", node=node_id)` with an ID from the outline |
| Original text | `run.lookup("I married")` searches section text and source labels across files |

Search matches a case-insensitive phrase within one passage or label. It can miss paraphrases and phrases that straddle a boundary. Try a shorter phrase, a name or a stable ID. Overlap can return the same sentence twice. Compare filename and byte range before counting events.

Each call returns up to four matches by default. Use `limit` up to 12 and `skip` to page through matches. Text results contain up to 1,024 UTF-8 bytes each. If `next` is present and non-null, pass that value as `offset` with the same `node` and `kind` to read on. Source `bytes` are zero-based and exclude the end offset. Human-readable source labels start at one.

Search can read completed summaries and original passages immediately. When a worker uses a summary, Myrmia records its version. Changing that summary also reopens work that relied on it. A worker’s search access ends with its attempt.

## Use a model and check its sources

With room in the context and spare calls, Myrmia offers a model a read-only lookup before it commits an answer. For example, the model can reply `LOOKUP {"query":"Munchkin girl named","kind":"summary","scope":"chapter"}`. Myrmia adds bounded evidence to the prompt and charges the follow-up as another call. A reader or merger can request one lookup, and an answering task can request up to three. A model can answer without using this option. For a required search, use a Python worker like the one in the tutorial.

On the [board](board.md#read-summaries-on-your-own-project), open a section card to read its summary and original passage. Open a merge card to compare its output with the ordered inputs. A task’s history also links to extra sources and summaries the worker looked up. Choose **Review result and sources → Compare with source excerpts** to see selected passages and download originals. The final acceptance check evaluates the deliverable. Multi-part text reviews with source excerpts require two distinct quotes from the output. Myrmia also checks some literal commands against relevant excerpts.

Evidence can be incomplete. A correct quote from a report only proves that the report contains those words. Compare important claims with the original, especially names, numbers and exceptions. For exact totals or lossless transformations, use a parser and an independent executable check.

## Allow for the final answer

Preview counts each section, each merge and the final task with its check. Optional lookups spend only spare calls. A changed assignment can require another preview. See [how the budget works](prompt.md#how-the-budget-works).
