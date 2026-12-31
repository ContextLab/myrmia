# One tree for files and conversations

Myrmia can keep the original words of every message and file, even when a model sees only a small part at once. Each addition produces a new root. Reopen an old root to see what was available before a correction. A model can write guides to help decide where to look, but every original remains available independently of the guides.

[Read a long message from a stream](content-stream.md) to combine files, pasted text and later questions in a single history.

This is an opt-in Python interface. The existing board and job controller retain their previous document handling.

## Try exact recovery without a model

Run the following from a checkout. The example deliberately uses small pages. The phrase spans a page boundary.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from myrmia import ContentTree

with TemporaryDirectory() as folder:
    path = Path(folder) / "history.db"
    with ContentTree(path, page_bytes=8) as tree:
        monday = tree.append("prompt", "Monday", "I left the spare key in the blue mug.")
        friday = tree.append("tool", "Friday", "Everything in the mug moved to the tin.")

    with ContentTree(path) as tree:
        assert tree.root == friday
        assert tree.snapshot(1) == monday
        assert list(tree.find(friday, "spare key")) == [(0, 11)]
        original = tree.source(friday, 0)
        assert tree.read(original.key, 11, 20) == b"spare key"
        assert tree.read(monday) == tree.read(original.key)
```

A source can be a `file`, `prompt`, `response`, `tool` or `binary`. Pass text, bytes or an open binary stream to `append`. Text must be valid UTF-8. Binary originals can be read back exactly. The model reader skips binary sources. It does not extract text from images or PDFs.

The first source has index zero. Byte ranges include the start and exclude the end. Use `chunks` for large ranges. Use `sources` to keep boundaries between distinct inputs. Reading a whole root concatenates their bytes without separators. Literal search returns every overlapping match within each original, including across pages. It does not decide whether a match is relevant.

## Give a worker access to one snapshot

Create the lookup in the host program. Give the worker the commands and their results. Keep the tree and the choice of root in the host. For example, inside the second `with` block above, the worker can search Monday.

```python
from myrmia import ContentLookup

lookup = ContentLookup(tree, monday)
assert lookup("list")["count"] == 1
match = lookup("find", text="spare key")["items"][0]
assert (match["source"], match["match_start"], match["match_end"]) == (1, 11, 20)
assert lookup("read", source=1, offset=11)["items"][0]["text"] == "spare key in the blue mug."
```

Here source **1** is the first occurrence, matching the numbers in the reader’s excerpts. The lower-level `tree.source` uses index **0**. Positions still count UTF-8 bytes starting at zero, with the end excluded. Each command returns `count`, `items` and `next`. When `next` is present and non-null, pass it to `lookup(**result["next"])` for more.

- `list` shows up to six source names, kinds and sizes starting at `source` (default 1). Names over 160 bytes are shortened for display. Use the number to distinguish duplicates.
- `read` returns up to 1,024 bytes from `offset` (default 0) in that source. It includes the full character containing the offset. At the end it returns empty text. Binary content returns `unavailable="binary"`.
- `find` looks for 1 to 128 bytes of literal case-sensitive text from that position through later text sources. It returns up to three matches, each with up to 240 bytes on either side. Matches can overlap and cross pages within a source. The next command starts at the first unseen match.

A stored response records what the assistant said. It can still be wrong. Selecting Monday here keeps Friday out of reach even after a restart. This command interface does not change the default reader. Run `python3 -m examples.content.stress --lookup` to compare its results with a direct scan.

### Follow a guide to a page

The host can also give the worker access to existing summaries. Use the profile of the reader that built the index. The host sets `lookup = ContentLookup(tree, root, reader.profile)` after `reader.index(root)`. Calling `lookup` never generates a summary. Without a profile, or where the guide is missing, the same paths still work and `summary` is `None`.

Here is a worker opening the first page under a nonempty text source. The first path is always `1`. For another child add a dot and its number, starting at one. The root can itself be a single source.

```python
path = "1"
while True:
    result = lookup("branch", path=path)
    node = result["items"][0]
    print(path, node["kind"], node["summary"])
    if not node["children"]:
        break
    path += ".1"

if node["kind"] == "page":
    command = dict(action="page", path=path)
    while command:
        result = lookup(**command)
        print(result["items"][0]["text"], end="")
        command = result["next"]
```

- `branch` gives the node's size, child count and inclusive first and last source numbers. Inside an original, `source` holds its label and `start` and `end` delimit this node within it. Repeated text keeps its own position. A history root freezes the originals and their order. A guide for an existing node can be added later and is shared across occurrences under the same profile.
- `page` reads a text leaf without crossing into a neighbor. Its `text_start` and `text_end` are byte positions in the original. An empty source has no pages. Binary leaves report `unavailable="binary"`.
- Both commands return at most 1,024 bytes of guide or page text at once. To finish a long guide, follow `result["next"]` as in the page loop and concatenate the `summary` fields. An explicit `offset` counts bytes within that guide or page. The returned portion includes the character at that byte. Paths refer to the chosen root and can change after appending to the history. Pre-existing UTF-16 SQLite databases require a scan of the guide for every slice to count positions in UTF-8. New histories use UTF-8.

When moving a legacy UTF-16 database between SQLite versions, check any guide that starts with a byte order mark (U+FEFF). Some older SQLite versions can omit the initial mark on a text read. Myrmia checks new guides on write, but cannot detect a missing mark in an existing guide without a reference copy. Original source bytes are stored separately.

[Open a saved Qwen guide for two books](http://127.0.0.1:47845/#oz-index/275/tree). Choose a child to follow the guide to a page. This viewer uses the saved recordings. The offline test below replays the worker commands separately, checking all 195 guides and both original books. The stress check traversed 3,568 nodes and recovered 5,406,380 bytes including 1,000 later messages.

```sh
python3 -m unittest tests.test_content_replay.RecordedWalks.test_walk_saved_guides_to_original_pages
python3 -m examples.content.stress --lookup
```

## How it works

Each page gets an address derived from its exact contents and metadata. A parent records the addresses of its children in order. Branches group pages within an original and originals within a history. The default page limit is 6,000 bytes and each branch has up to four children. Identical data can share storage. Separate occurrences keep their own positions even when the names or contents repeat.

The database stores the layout and each root. Updating one history extends its rightmost branch and reuses earlier material. An append commits as a unit. A failed read or invalid text leaves the previous root intact. Use independent connections in different threads. Serialize conversational turns so another turn cannot interleave its prompt and response. Storage grows with the history and is limited by the database and disk.

Use `node(key)` for one node and its child addresses, `walk(key)` for the complete structure and `summary(key, reader.profile)` for a saved guide. A guide is stored separately by node and profile. Change the profile if you change model versions or generation settings.

## Give a model access

This example assumes the named model is available locally in Ollama. You can substitute a callable returning a dictionary with `text`, `input_tokens`, `output_tokens` and `finish` for each prompt, output allowance and window. The caller receives only one message at a time.

```python
from myrmia import ContentReader, ContentTree, LocalChat

model = LocalChat("qwen4:35b-a3b-dflash2-nvfp4")
with ContentTree("my-history.db", page_bytes=3000) as tree:
    reader = ContentReader(tree, model, profile=model.model, window=4096,
                           record=lambda event: print(event["action"]))
    with open("notes.txt", "rb") as source:
        root = tree.append("file", "notes.txt", source)
    reader.index(root)
    print(reader.turn("Which plans changed, and when?"))
```

- `index` builds guides from the bottom up without the future question. Summaries can omit details or be wrong.
- `ask(root, question)` lets the model choose branches. Invalid choices open every child. An explicit request for more evidence or an empty evidence result triggers a complete reread. A confident wrong answer can still get through.
- `ask(root, question, every=True)` reads every text page. `survey(root, question)` reads whole groups when possible and combines partial answers across originals. Both can lose information during synthesis.
- `turn(prompt)` saves the request and returned answer. For a long prompt it extracts instructions from pages, tries the beginning and end together if none were found, and reads the original again for evidence. Use `ask_prompt(root, prompt_key)` for a prompt already stored. A failed extraction leaves the request intact. Splitting cannot guarantee that a model understands every instruction.
- `recheck(root, question, draft, recorded_events)` can revisit original text surrounding a quotation or a shared phrase from a previous reading. It uses the recorded page addresses and paths. It leaves the draft available. `check_quotes` checks literal double-quoted spans against original bytes. It cannot establish attribution or meaning.

Byte estimates reserve space for the prompt, template and reply. Measured input and output counts are checked on return. An incomplete generation can be retried using the measured input size for the identical prompt. A request that cannot fit, an incomplete answer or a model that fails to shorten its notes can still raise an error. Record callbacks receive actual prompts and replies. Use only material you intend to keep in local files.

### Reopen a reader's findings

An ordinary navigator may read a useful detail and omit it from the final excerpts. To keep the reader's suggestions separately, give one sequential navigator a second tree. This example assumes the file and model from above. Use a new history and a new notebook together or reopen both together.

```python
from myrmia.content_findings import ContentFindings
from myrmia.content_navigator import ContentNavigator
from myrmia.content_reader import ollama_tokenizer

with ContentTree("sources.db") as tree, ContentTree("findings.db") as notebook:
    if not tree.root:
        with open("notes.txt", "rb") as source:
            tree.append("file", "notes.txt", source)
    notes = ContentFindings(tree, notebook)
    reader = ContentReader(tree, model, profile=model.model, window=4096, record=notes)
    worker = ContentNavigator(reader, ollama_tokenizer(model.model))
    print(worker.turn("Which plans changed, and when?"))
    request = tree.snapshot(tree.node(tree.root).count - 1)
    saved = notebook.root
    for position, finding, originals in notes.for_request(saved, request):
        print(position, finding.relation, len(originals), originals)
```

Keep the two addresses `saved` and `request`. After reopening the two databases you can recreate `notes` and call `notes.open(saved, position)` to retrieve one finding and its original words. Positions begin at one. The request address is the history just after adding the prompt. The reading uses the preceding history unless the navigator recovered directions from a large prompt, in which case it includes that prompt. You can use `worker.turn_stream(stream)` for a large UTF-8 request. To keep a separate trace, pass `record=your_callback` to `ContentFindings`.

The navigator's evidence searches produce findings. A direct answer may leave the notebook empty. Findings include duplicate suggestions and the reader's unverified account of what each phrase means. Matching ignores differences in punctuation, case and spacing. Each match is confined to one of the ranges the reader saw. It has a source number, key and half-open byte offsets. Multiple matches are alternatives. Zero matches means no located support here. The notebook retains even the frequent matches the ordinary navigator suppresses. It never adds them to the conversation or changes what the writer sees. Both stores can contain private material.

To follow other words in a note, use the same open history and a finding returned by the notebook.

```python
from myrmia.content_connections import connections

for link in connections(tree, finding):
    ref = link.source
    print(ref.ordinal, tree.read(ref.key, ref.start, ref.end).decode())
```

The lookup searches only what that reader saw. It can find a name or phrase in a different original from the one the reader quoted. Each link includes UTF-8 byte offsets in the note and the original. It ignores ambiguous matches and could still find unrelated words. [See the coverage test](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/connections.md) for the limits of using all the matches at once.

### Reread a crowded passage

The reader can return at most six observations from each group. To try the experimental reader, replace the `worker =` line in the notebook example above with these two lines.

```python
    from myrmia.content_deeper import ContentDeeper
    worker = ContentDeeper(reader, ollama_tokenizer(model.model))
```

When all six slots fill or a reading fails, the navigator keeps what it found and tries smaller pieces of the same originals. Each child sees the same assignment. The notebook keeps both readings. For example, `read 2.1` is the first part of `read 2`. A `reading` record explains why the reader divided the text or stopped. The `lineage` record connects each retained quotation and search hint to its reading and row. Use the trace callback above to see these records.

Short or indivisible passages can still have missing details. Additional readings cost time and can displace useful passages during selection. [See the comparison plan](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/deeper.md).

### Try revising an answer while reading

The experimental `ContentRevision` reader gives the model two neighboring passages and its previous draft. It reads through the text in order. For a small comparison you can also set `all_pairs=True` to revisit every other pair of passages. Ten passages take nine readings in the first pass and 36 more in the second, before retries. This can be very slow. [Read the test plan](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/revision.md).

Inside the open tree in the example above, after adding the file, use the following in place of the last two lines. The token counter requires the model's local tokenizer and the optional `tokenizers` package.

```python
    from myrmia.content_reader import ollama_tokenizer
    from myrmia.content_revision import ContentRevision

    worker = ContentRevision(reader, ollama_tokenizer(model.model))
    print(worker.turn("Which plans changed, and when?"))
```

If the entire request and history fit, the worker answers directly. Otherwise the `piece` records identify the original bytes. Each `revise` record shows the model call and each `draft` shows what the next call can use. The `adjacent` record preserves the first answer before any distant pairs. Only a completed turn adds a response to history. A failed revision can leave the request without a response. Retain the trace if you want to inspect intermediate drafts. It can contain private text. Later drafts can lose correct details.

## Play the recorded examples

Run these commands in the checkout. The first command rebuilds each snapshot from the bundled recordings and Oz texts in a new directory. The viewer gets the guides from the saved events. No model or network connection is needed for playback.

```sh
python3 -m examples.content.replay .benchmarks/replay
python3 -m examples.content.serve .benchmarks/replay
```

Open [the two-book challenge](http://127.0.0.1:47845/#oz-survey/1/oz). Reveal a question's answer to follow a quotation back to the exact message Qwen received. For a simpler example, follow [the spare key](http://127.0.0.1:47845/#conversation/1/walk) through a change and a restart. To return later, run just the second command.

## What the recordings show

The storage check recovered [all 14 Oz novels](http://127.0.0.1:47845/#collection/30/walk) after a restart, matching all 3,404,273 bytes. A separate [long message](http://127.0.0.1:47845/#long-prompt/1/walk) took 6,428 input tokens in a single call. Myrmia recovered the question and answered it in 28 calls with a maximum input of 833 tokens. The earlier unsuccessful attempt is available in the example menu.

The harder test used all the narrative text of *The Wonderful Wizard of Oz* and *Ozma of Oz*. One Astra agent wrote four questions that each need facts from both books. We built guides before submitting the questions to the readers. Both Qwen runs used the same local model, thinking off, with all four questions in the same order. We checked whether each answer gave all the facts requested. Quotation accuracy is a separate check.

| Reader | Correct | What it saw |
| --- | ---: | --- |
| Qwen in one call | 3/4 | Both books and the questions in 99,654 input tokens |
| Myrmia with Qwen | 3/4 | 36 original text groups, two calls to combine notes and a final answer call. The largest input was 3,589 tokens |
| Astra with both books | 4/4 | The same message read in 14 consecutive pieces after a truncated file read. The agent reported retaining it all together |
| Astra with search | 4/4 | A separate agent searched the books using Python and read the relevant passages |

Every one of the 13 reference passages appeared in the Myrmia reading calls. The [final prompt](http://127.0.0.1:47845/#oz-survey/41/walk) still identified the private on the giant's arm. The answer made the Scarecrow jump instead. The [direct call](http://127.0.0.1:47845/#oz-direct/2/walk) got that right but compared the wrong two events in the Woodman's history. This is one small test with different mistakes and different amounts of work. It cannot establish equal performance in general.

The Qwen question runs used 127,977 tokens in Myrmia and 100,758 directly, counting inputs and outputs. Building the two books' guides took a separate 210 calls, including retries. The first book's index recording marks a restart after a code change. The two-book survey read every branch and did not use those guides to filter what it saw. The one-book comparison tests selection using guides. The viewer attaches the written review only to the original pair of Qwen runs.

## Record a new run

From the repository root, use a new directory to preserve prior runs. Recording uses local inference and can take many minutes. The first command needs no model.

```sh
python3 -m examples.content.record .benchmarks/walk --only collection
python3 -m examples.content.record .benchmarks/walk --only index chat prompt direct compare recheck context
python3 -m examples.content.oz .benchmarks/walk --only index
python3 -m examples.content.oz .benchmarks/walk --only survey
python3 -m examples.content.oz .benchmarks/walk --only direct
python3 -m examples.content.serve .benchmarks/walk
```

Open [the local walkthrough](http://127.0.0.1:47845/). Use the example menu, step list or slider. Open a complete event for the recorded request and response details. Explore the tree to compare summaries with originals. The tree shows completed guides for that snapshot. Only the walkthrough establishes which inputs an individual model call actually received.

**Notes** saves comments on this computer. **Ask a question** sends the selected step and implementation to local Ollama in a separate call. Long records can be abbreviated for that explanation. For the recorded Oz challenge the explainer also receives independent evidence and the review, explicitly labeled as added afterward. In testing, an explainer that saw only the code and final step repeated Qwen's error about the jumper. Explanations can still be wrong. Review questions, answers and feedback in the same drawer or in the recording directory's `feedback.sqlite`. No notes are added to the recorded runs. Playback and notes work when Ollama is offline.

The novel texts come from the repository's [Oz editions](editions.md). The reader receives narrative chapters. The first comparisons use one book, a single ranked keyword search or hierarchical reading. The four cross-book questions use the complete first and third novels. A separate answer key with chapter references is loaded only by the viewer. Input counts in the viewer are reported by the model server. A requested window is a ceiling, not a measurement of allocated memory. A larger window alone cannot guarantee a correct answer.

## Repeat the checks

```sh
python3 -m unittest discover -s tests -t . -p 'test_content*.py'
python3 -m unittest tests.test_relationship_audit
python3 -m examples.content.stress
python3 -m tests.content_browser
```

The browser check uses the optional Playwright environment and an isolated test recording. The replay test verifies that the messages shown match the requests sent, that the two input texts can be recovered from the survey calls in order and that the reference passages appear in the indicated chapters. The stress test generates a 51,511,296-byte prompt and 10,000 further entries. It closes and reopens the database, then checks all bytes, every later entry and 250 ranges. These checks measure recovery and call mechanics separately from answer quality.

## Compare notes with original passages

For the paired experiment we kept the same model, source snapshots, four-question request, final instructions and 16,384-token window within each pair. The first pair used the earlier questions. A separate agent wrote four new ones for the second pair. We ran notes first in the first pair and passages first in the second. We kept all completed runs.

In `reader.survey(root, question, references=True)`, a reader sees numbered excerpts from one branch. It chooses the excerpts to keep. The harness accepts only IDs from that call, keeps all choices after an invalid reply, and resolves accepted IDs to positions in the original tree. If the selected originals do not fit together the model selects again from smaller groups. The final call gets the exact original words at those positions. Every decision to select or discard a passage is fallible. The default survey still sends notes.

```sh
python3 -m examples.content.replay .benchmarks/experiment --experiment
python3 -m examples.content.serve .benchmarks/experiment --port 47847
```

Open [the paired experiment](http://127.0.0.1:47847/#oz-references/1/oz). Each selection shows both the retained passages and the ones that were dropped. The original calls are available separately from the retrospective grades. This recording also includes the [general worker](worker-prompts.md) examples.

| Questions | Notes with all requested facts | Passages with all requested facts | Original excerpts offered → kept → sent |
| --- | --- | --- | --- |
| Earlier four | 3/4 | 0/4 | 927 → 44 → 1 |
| Four new ones | 4/4 | 0/4 | 927 → 39 → 2 |

Both methods covered the same original bytes in 36 reading calls per set. Both then made two calls to combine the material and one to answer. In the earlier set, one invalid choice caused Myrmia to keep all 25 options in that group. In the new set every choice was valid. In both sets the model discarded crucial details when it chose excerpts. For example, it kept the beetle the Woodman killed but lost the ant he stepped over and Billina’s breakfast.

The notes also contained errors. In one answer the model named the right person and then gave the wrong warning. Even some answers with all the requested facts added incorrect chapter numbers or explanations. These are four runs, each answering four questions, with each method tried once per set. The result is enough to reject making selection alone the default. It cannot establish a general accuracy rate.

For new runs, use `python3 -m examples.content.oz DIRECTORY --only references` after indexing. For the second set supply `--questions examples/content/fresh.json` to both the survey and references commands in another indexed directory. Use `python3 -m unittest tests.test_content_experiment tests.test_content_work tests.test_content_references` for offline checks.
