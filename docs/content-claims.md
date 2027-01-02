# Checking a draft against the originals

Imagine a conversation that starts with a Friday deadline. Later the user moves it to Saturday. A draft still says Friday. Can Myrmia find the correction, put it in front of the writer and change the answer? This experiment separates those three steps. It is optional. Matching the same model with the whole input remains an open question.

## What happened

[Try a two-book request](http://127.0.0.1:47884/#case/b3) on the recording Mac. [Follow both readers](http://127.0.0.1:47884/#call/394) to see where the clues disappeared. On [another book request](http://127.0.0.1:47884/#call/68), the checker copied the right words but reported the seventh excerpt as source seven. There were only two books.

On twelve new requests Myrmia met 65.3% of required parts, the same as checking only existing excerpts. The same model with the whole input met 69.8%. The planner returned an empty list ten times. Only one full-tree answer was rewritten. [Read the results and inspect the votes](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/checking-claims-results.md).

## Try it

Use the [local model and tokenizer](content-relationships.md#run-the-navigator) and a new database. Replace the two example paths with a file and a user message. For an existing conversation, reopen the database and skip the file import.

```python
from myrmia import ContentReader, ContentTree, LocalChat
from myrmia.content_claims import ClaimNavigator
from myrmia.content_reader import ollama_tokenizer

model = "qwen4:35b-a3b-dflash2-nvfp4"

def observe(event):
    if event["action"] in {"plan", "finding", "pack", "delivery"}:
        print(event)

with ContentTree("checks.db") as tree:
    with open("background.txt", "rb") as source:
        tree.append("file", "background.txt", source)
    reader = ContentReader(tree, LocalChat(model), profile=model,
                           window=4096, record=observe)
    worker = ClaimNavigator(reader, ollama_tokenizer(model))
    with open("message.txt", "rb") as message:
        answer = worker.turn_stream(message)
    print(answer)
```

Use `worker.turn("Which deadline applies?")` for a follow-up. Serialize turns in the same database. The [ordinary rules for saving messages](content-stream.md#what-the-code-accepts) still apply. A trace may include private source text, model prompts and replies. Keep it where you would keep the originals.

## What to look for

If the ordinary navigator can fit the full input directly, it answers once. Otherwise it reads the inputs, selects excerpts and writes a draft. The same model gets the same writing prompt again without the first reply. It then proposes up to six questions about the answer. When space is tight it sees fewer drafts. No one supplies a list of facts to check.

For each question Myrmia searches the original entries again. The checker sees the job, the proposed question and alternatives, and a limited set of excerpts in source order. It can return exact quotes or leave the question open. Myrmia accepts a finding only if every quote occurs exactly once in the displayed text of its stated entry. It records UTF-8 byte offsets. An excerpt header shows the last included byte. The saved range ends just after it.

| Event | What happened |
| --- | --- |
| `work`, `alternate` | First and second drafts, including any discarded attempts |
| `questions`, `plan` | Planner's reply and the questions that passed the format check |
| `ranges`, `investigate` | Exact text locations and the call that checks a point |
| `finding` | Whether the quoted words could be located |
| `pack` | Whether the entire finding fit in the final message |
| `compose`, `delivery` | Writer's reply and whether Myrmia returned the first draft instead |

Only the delivered answer enters conversation history. A failure to produce the first answer remains a failure. If planning yields nothing usable, no complete finding fits or the rewrite is incomplete, Myrmia keeps the first draft. Transport and storage errors propagate.

A located quote can still be misleading. A previous assistant reply establishes what was said. When all quotes for a point come from replies, the writer sees the quotations without the checker's inference. The reader can miss a correction or select the wrong part of a long message. The writer can ignore good evidence.

For a comparison, `ClaimNavigator(reader, counter, reopen=False)` searches only the ordinary writer's excerpts, including when computing word frequencies. This restriction starts after planning. The [study design](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/checking-claims.md) also holds the initial calls fixed between branches.

## Two ways to use the first reading

[See the corrected bookmark route](http://127.0.0.1:47885/#call/1770) or [trace the mistaken attribution](http://127.0.0.1:47885/#call/1692) in the paired study. On twelve development requests explicit checks scored 71.5% of required parts, compared with 70.1% for the whole input and 70.8% for checking only the original writer excerpts. All of the improvement in required parts over the first draft came on one conversation. Both methods still struggled to connect facts across books. [Inspect the grades and limitations](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/source-decisions-results.md).

The [paired comparison](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/source-decisions.md) tests two other optional readers. To try one, replace the worker assignment in the example above. Use a separate database for each comparison. Both still answer directly when the input fits.

```python
from myrmia.content_collected import CollectedNavigator

worker = CollectedNavigator(reader, ollama_tokenizer(model))
```

This reader keeps the words marked directly relevant during the first reading. It groups excerpts by original entry and shows missing text with ellipses. The matches are approximate. The writer sees original text, including up to four bytes of adjacent punctuation on each side. The order follows the stored entries, including corrections. Setting `include_direct=False` uses the same layout with just the ordinary excerpts.

Add `"collect"` and `"ranges"` to the example's event filter. The `collect` event records selection order, exact direct spans, adjacent characters, skipped intervals and actual byte losses. `ranges` with path `collected` identifies the final writer input. If the full set of matches fits only by dropping some ordinary excerpts, the missing words could matter. When even the direct matches alone overflow, the writer gets the grouped ordinary excerpts. If those are already too large, the reader follows the ordinary writing path. The model window stays fixed but sizing the combined message can use memory proportional to all marked text.

```python
from myrmia.content_verified import QuoteNavigator

worker = QuoteNavigator(reader, ollama_tokenizer(model))
```

This reader asks for at least one question even when both drafts agree. The checker copies the words it used. Myrmia looks for one exact occurrence in all excerpts shown in that call. If two files contain the same words, the checker needs a longer distinctive quote. A repeated or missing quotation invalidates the whole finding. The checker can also say it lacks enough evidence. As with `ClaimNavigator`, `reopen=False` restricts checking to the earlier excerpts. Both methods retain the same byte addresses for reopening the originals and save only the delivered answer.

## Read each source separately

Suppose one book describes a visit and another retells it. Can a reader keep track of which book says what? This [experiment](https://github.com/ContextLab/myrmia/blob/dev/content-hierarchy/plans/content-evaluation/separate-sources.md) starts from the same excerpts as `CollectedNavigator`. Replace the worker in the example above.

```python
from myrmia.content_separate import SeparateNavigator

worker = SeparateNavigator(reader, ollama_tokenizer(model))
```

On the long input path, each reader sees the task and excerpts from one entry. A long entry can take several calls. A pasted message counts as one entry even if it contains several works. Set `interleaved=True` to spread the same excerpts across the same number of calls for comparison. With short inputs that fit, Myrmia answers directly.

Each reader can return up to four statements with supporting quotes. Myrmia checks that each quote occurs once across the selected excerpts, in material the reader saw. It records the original entry and byte offsets and removes the interpretation of any quoted assistant reply. The writer sees accepted quotes in source order. A real quote can still be interpreted incorrectly, and the selection can miss a relevant sentence.

Add `"grouping"`, `"ranges"`, `"study_group"`, `"observations"`, `"combine"`, and `"work"` to the event filter. Follow a quote from the raw reply through validation and into the writer’s actual message. A rejected quote leaves its priority slot empty. When space runs out, each reader gets its first choice considered before anyone’s second. If no record fits or an excerpt is too long for a reader, the writer receives the grouped excerpts directly. If those already exceed the window, `skip_groups` records the return to the ordinary writer. A failed writer adds no reply to history.
