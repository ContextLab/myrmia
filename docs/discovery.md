# Can a reader find the answer across 14 books?

> Who was the Munchkin girl the Tin Woodman thought was waiting for him? Whom did she ultimately marry? Identify the chapters with the original account and her own words.

One search found **Nimmie Amee**. It even reached the right chapter, but stopped before her answer. With two chances to search again, the same model found **Chopfyt** and quoted her explanation. You can open every passage it saw below.

## Who chose what to read?

We supplied the question above and [all 14 Oz novels](editions.md). No book numbers, search phrases, character names from the answer or answer key went into the prompt.

1. **Python divides the work.** Four local threads take files from the collection. Python recognizes 341 chapter headings, cuts long chapters into overlapping passages of up to 900 bytes and records their original positions. All 4,804 passages enter one searchable index.
2. **Myrmia ranks the passages.** It looks for uncommon words and pairs of words from the question. The first 17 matches sent to the model came from books 1, 8 and 12. Every book was searched. Most contributed no passages to that call.
3. **Qwen chooses new searches.** It tries “Nimmie Amee married Captain Fyter”. The guess is wrong, but the passage that mentions both names also contains her answer. Now the model can look for her actual words. Myrmia mixes the top results from each search to keep earlier clues available.
4. **Qwen answers from the excerpts.** In book 1, chapter 5 the Woodman thinks she’s “waiting for me to come after her”. In book 12, chapter 22 she says “I married Chopfyt a long time ago, because my other two sweethearts had deserted me.”

```{raw} html
<section class="experiment" id="oz-reading" hidden aria-label="Replay the Oz searches"></section>
```

**Could the model just remember the novel?** We repeated the question after changing the two names throughout the collection. One call found only Tavira Lune. The first follow-up retrieved a passage containing both replacement names. The next request for searches returned draft answers, so it added no passages. Qwen correctly named Veldrin as her husband. It omitted the marriage chapter and called the opening account chapter 1 even though its own source says chapter 5. This control supports the use of the supplied text. It cannot rule out prior knowledge of the plot.

**Which approach should I use?** If you want to answer a particular question, this search can save you from paying a model to summarize thousands of passages. It can also miss a connection when the words differ. For coverage of every section, use the [recursive summary tree](document-processing.md). The [two-book walkthrough](harness.md#document-harness) teaches that tree with hand-written rules for this story. The [live board demo](board.md#watch-three-books-being-read) counts mentions in three opening excerpts. Neither provides the evidence for the search above.

## Can it review a codebase larger than its context?

A useful test is to follow a behavior across files, locate the exact lines and check the claim by running code. We gave the same reader two focused questions. It searched Python source as text, using filenames and giving extra weight to full identifiers and branches that check a value. It had no terminal or test runner. We checked its findings separately.

### Where do ZIP timestamps come from?

We asked how to add reproducible timestamps to `shutil.make_archive` for both files and directories. Our CPython 3.12.11 library contained **584 Python files, 10,122,168 bytes and 14,016 passages** after the exclusions below. Only 17 or 18 passages went into any one call.

**One search** found the archive dispatcher and guessed the timestamp came from file metadata. It lacked the code proving that. **Two follow-ups** included `zipfile write getmtime st_mtime` and `zipfile ZipFile write from_file`. They recovered the chain below.

| Step | What the source shows |
| --- | --- |
| [Choose ZIP](https://github.com/python/cpython/blob/v3.12.11/Lib/shutil.py#L1041-L1068) | The format table selects `_make_zipfile`. |
| [Write entries](https://github.com/python/cpython/blob/v3.12.11/Lib/shutil.py#L1010-L1041) | The helper uses `zf.write` while walking the tree. |
| [Build metadata](https://github.com/python/cpython/blob/v3.12.11/Lib/zipfile/__init__.py#L1842-L1866) | `ZipFile.write` calls `ZipInfo.from_file`. |
| [Get the time](https://github.com/python/cpython/blob/v3.12.11/Lib/zipfile/__init__.py#L546-L582) | `time.localtime(st.st_mtime)` converts the modification time for the ZIP entry. |

**What still needs work?** Qwen suggested an optional timestamp but left out how to pass it through `ZipFile.write`. It did not see the whole directory loop. Its proposed test had no executable checks. Our [executable check](https://github.com/ContextLab/myrmia/blob/main/benchmarks/discovery.py) changes timestamps, builds two archives and checks both the file and directory entries. It verifies the current behavior. A complete change would also need to keep the defaults intact and pass tests for both kinds of entry.

### Can it find a real bug?

We asked the reader to compare how the board and Python validate `max_calls` before saving a run. We picked that setting because we suspected an inconsistency. The question did not say which input failed. The reader searched **36 files and 594 passages** in a [fixed snapshot of Myrmia](https://github.com/ContextLab/myrmia/tree/d6251b6282240e85d0d71be6dd7159e8b651b345/myrmia).

- **One search** incorrectly suggested that zero would pass validation.
- **With follow-ups**, Qwen identified `True`. The [board parser](https://github.com/ContextLab/myrmia/blob/d6251b6282240e85d0d71be6dd7159e8b651b345/myrmia/board.py#L78-L85) converted it to 1. The [Python job](https://github.com/ContextLab/myrmia/blob/d6251b6282240e85d0d71be6dd7159e8b651b345/myrmia/api.py#L51-L53) and [store](https://github.com/ContextLab/myrmia/blob/d6251b6282240e85d0d71be6dd7159e8b651b345/myrmia/store.py#L335-L339) require an integer. We reproduced the mismatch and added a [regression test](https://github.com/ContextLab/myrmia/blob/main/tests/test_api.py).
- **The review itself needed checking.** Myrmia flagged two passage IDs absent from the final prompt. Both approaches saw the decisive lines in P00049 and P00463. The follow-ups changed how Qwen interpreted them. Qwen’s proposed fix would also reject ordinary form values such as `"8"`. The board accepts whole-number strings and rejects booleans and floats.

These are targeted investigations. They do not measure how many bugs an unprompted repository audit would find. For that, we would need a set of unseen bugs, a way to follow definitions and callers across files, and tests that fail before each repair and pass afterward.

## Compare the cost

All four pairs used Qwen4-35B-A3B served locally with an 8,192-token window, temperature zero and up to 650 output tokens per call. Each call allowed up to 16,000 **bytes** of prompt text. The largest recorded prompt used 4,324 **tokens**. This is a test of the configured window. A worker with a larger window could make different choices.

Both approaches use Myrmia’s index. One call gets a single ranked search. Three calls give the reader two opportunities to request other passages before answering. Neither sees the entire collection in a prompt. Counts include input and output tokens across all model calls and exclude Python indexing.

| Question | One call ↓ | Three calls ↓ | What did the extra work recover? |
| --- | ---: | ---: | --- |
| Oz | 4,346 | 13,019 | The marriage and the passage that confirms it |
| Oz with names changed | 4,366 | 13,011 | The replacement name, with one incorrect chapter |
| Call limits | 4,367 | 12,492 | A reproducible bug, with two invalid citations |
| ZIP timestamps | 4,668 | 13,165 | The call chain down to the filesystem timestamp |

**Follow-ups cost about three times as many tokens.** These examples illustrate what they can buy. We refined the search using the Oz and call-limit questions. Two preliminary pairs of Oz runs missed the marriage. An additional code attempt hit the output limit before producing a saved response. We then tested the same settings on the renamed books and ZIP question. For a larger comparison, [see the 64-question benchmark](passage.md).

Download the {download}`eight recorded runs <assets/discovery.jsonl>` or the {download}`preliminary responses <assets/discovery-trials.jsonl>`. Each completed run includes the model’s exact replies, the source ranges sent at each step, prompt hashes and usage. Check citations against the original text. A real passage ID alone does not establish that a claim is true.

## Try a question

From a checkout, [load a model in LM Studio](workers.md). Replace `MODEL_ID` with the loaded model. Only selected passages go to the local endpoint. For private code, review the file list first.

```python
from examples.books import novels
from myrmia import PassageIndex, WorkerRequest
from myrmia.workers import OpenAICompatWorker

reader = OpenAICompatWorker("local", model="MODEL_ID")

def complete(prompt):
    reply = reader.run(WorkerRequest(
        prompt=prompt, temperature=0, max_output_tokens=650, timeout_s=240
    ))
    if not reply.ok:
        raise RuntimeError(reply.error)
    return reply.content

index = PassageIndex(novels(True))
question = (
    "Who was the Munchkin girl the Tin Woodman thought was waiting for him? "
    "Whom did she ultimately marry? Identify the chapters with the original account and her own words."
)
result = index.investigate(question, complete, rounds=2, prompt_bytes=16000)
print(result.answer)
print(result.searches, result.unknown_ids)
for passage in result.citations:
    print(passage.file, passage.heading, passage.line, passage.text)
```

You can also supply a dictionary of filenames and text, or use `run.passage_index()` to search the originals of a saved document run. This creates a separate in-memory index. The callback runs outside the board’s call limits and billing controls. Set `rounds=0` for just one answer call. Set a smaller byte budget for smaller contexts. A byte cap is not a token count.

### Repeat the comparisons

To verify the Oz prompts, source ranges and citations offline, run `python -m benchmarks.discovery --replay docs/assets/discovery.jsonl` from a checkout. Add `--rename` to check the changed names. Replay uses the saved replies, so it verifies what the reader was shown, without asking a model to generate the answers again.

For fresh inference, each command writes a new file. The ZIP check runs on the interpreter executing the command. Use its own library for the search, as shown below. The library example skips tests, bundled installers, GUI tools, third-party packages and generated build settings. Library contents and passage IDs vary by Python installation.

```sh
python -m benchmarks.discovery --model MODEL_ID --output oz.jsonl
python -m benchmarks.discovery --model MODEL_ID --rename --output renamed.jsonl
mkdir -p .benchmarks/snapshot
git archive d6251b6 myrmia | tar -x -C .benchmarks/snapshot
python -m benchmarks.discovery --model MODEL_ID --code .benchmarks/snapshot/myrmia --output code.jsonl
python -m benchmarks.discovery --model MODEL_ID --stdlib "$(python -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')" --output zip.jsonl
```
