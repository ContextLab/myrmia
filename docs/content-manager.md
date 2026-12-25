# Test the content manager

For the later experiments on long prose and corrections, see [Finding connections across long inputs](content-relationships.md).

The same user message can lead to a direct answer or to a set of smaller jobs. In this experiment, Myrmia decides what to ask each worker and what that worker should check. A local model handles every call. Only the user request and available material enter the experiment. The answer keys and review stay separate.

**Start with the [recorded comparison](http://127.0.0.1:47848/#focused-dispatch/10/oz).** The most informative pair is the [court lookup with extra excerpts](http://127.0.0.1:47848/#linked-playoffs/12/walk) and the [same lookup with just the linked rows](http://127.0.0.1:47848/#focused-playoffs/12/walk). The original court record appears in both prompts. Qwen denied seeing it in the first call and gave the correct gym and entrance in the second.

## Try a conversation

The manager uses the same persistent history as the [content tree](content.md). It is an optional Python interface, separate from the board. Call it serially on one conversation at a time.

```python
from myrmia import ContentReader, ContentTree, LocalChat
from myrmia.content_manager import ContentManager

chat = LocalChat("qwen4:35b-a3b-dflash2-nvfp4")
with ContentTree("trip.db") as tree:
    tree.append("file", "Timetable", "Trains leave at 08:30, 09:15 and 11:10.")
    reader = ContentReader(tree, chat, profile=chat.model, window=16384)
    manager = ContentManager(reader)
    print(manager.turn("We reach the station at 8. Which train can we take first?"))
    print(manager.turn("Allow an hour for breakfast before departure. What changes?"))
```

## Follow one turn

1. The tree stores the user message. Earlier messages, tool outputs and files keep their original positions. If the new request is very long, Myrmia asks readers to recover the instructions and keeps the original available for reading.
2. A parent model writes one to six assignments. Each has a deliverable, a check and optional search phrases. A program validates these fields. It cannot tell whether the plan is good.
3. Small inputs go directly to the workers. For larger inputs, readers cover the original text in order, with some overlap. They write short notes. The harness separately ranks original excerpts using word rarity, terms in each assignment, matching phrases and quoted text. It uses the tree to reopen the chosen byte ranges. Notes remain labeled as such. The reading calls can cover every byte even when a later worker misses a crucial detail.
4. Each assignment gets a fresh model call. Another call receives the draft, the parent's check and available inputs. For a large history, Myrmia searches the originals again using the draft as an additional clue. That can also reinforce a mistaken assumption.
5. A single checked contribution becomes the response. Several contributions go back to the parent for combination. Myrmia stores the final response as the next entry. Intermediate work stays in the run log when recording is enabled. Subsequent turns can use the original conversation without treating every draft as a new message from the user.

The checker produces a revised deliverable. Its acceptance is a model judgment. It has no external tools, cannot run code or experiments, and can introduce new errors. Binary input is stored but excluded from the text reader. This experiment tests one level of delegation. It does not automatically retry a wrong final answer.

## Replay and audit

Run these commands from the checkout. Use a new directory for each replay.

```sh
python3 -m examples.content.replay .benchmarks/manager-playback --management
python3 -m examples.content.audit .benchmarks/manager-playback
python3 -m examples.content.serve .benchmarks/manager-playback --port 47848
```

Open the [results](http://127.0.0.1:47848/#team-workshop/1/oz). Inspect the user request, assignments and each draft or check. For a large input, open a reading step to see the exact text supplied. In **Explore tree** follow the source back to the original. **Notes** saves local feedback. **Ask a question** makes a separate local call to explain the selected step. That explanation can be wrong and is stored separately.

The audit compares every stored input to the supplied text, checks the messages and token counts reported by the adapter, follows drafts to checks and verifies that each published response matches the last completed call. It checks range coverage separately from whether the answers were correct. It does not certify what a model understood.

## Repeat with a local model

```sh
python3 -m examples.content.trials .benchmarks/direct-repeat single
python3 -m examples.content.trials .benchmarks/managed-repeat team
```

These commands start new, potentially lengthy inference runs. The direct version sizes the window to include the originals. The managed version requests 16,384 tokens per call and conservatively counts bytes when fitting the input. Both use the same local model, temperature zero, seed 7 and thinking off. The same 1,200-token answer allowance can double once on an incomplete response when space permits. The manager gets more calls and usually more aggregate tokens, so the comparison measures the two complete approaches. Repetition may produce different answers.

The recorder writes each history and every call to the chosen folder. It exits with a failure status after the batch if a request failed. A new recording does not inherit an old review. Published assessments are displayed only for matching histories of recorded events.

## Test the content layer on its own

The first experiment combined retrieval with assignments, checking and final assembly. The checker could reverse a fact. The final call could discard a correct calculation. The largest input in those runs used 4,025 tokens even though the requested limit was 16,384. A byte is a conservative estimate of one token, particularly for English.

The next experiment kept the original worker prompt when everything fit. For a longer input it used the local model's own tokenizer to fit more original text. Myrmia reserved 256 tokens for message formatting and 2,400 for an answer including one possible retry. The local count plus 23 matched the reported input on all 227 initial calls. This offset is specific to that model and chat template. A counter must match the model used to answer. The adapter checks returned token counts as well.

```python
from myrmia.content_window import ContentWindow
from examples.content.window import tokenizer
from examples.content.record import MODEL
from myrmia import ContentReader, ContentTree, LocalChat

with ContentTree("history.db") as tree:
    reader = ContentReader(tree, LocalChat(MODEL), profile=MODEL, window=16384)
    worker = ContentWindow(reader, tokenizer(MODEL), follow_links=True, fill=False)
    print(worker.turn("Which delivery instructions changed?"))
```

`ContentWindow` can take any suitable token counter. Without one it estimates conservatively in bytes. The local example uses the optional `tokenizers==0.22.2` package and the tokenizer file in the installed Ollama library model. The recorder uses the Qwen model named in `examples/content/record.py`. Another model may store its vocabulary differently.

For long inputs the program ranks overlapping ranges using words and word pairs in the request, giving more weight to uncommon words. It lets different parts of a request take turns picking ranges. Overlapping ranges merge before reading. The last message includes original text in source order, with the type, ordinal, name and byte offsets. The system logs retained ranges. Comparing them with the source sizes reveals the gaps. It also reserves space for the first and last parts of a long prompt and uses model calls to recover the request within it. A whole input larger than eight times the token window in bytes can trigger selection even if it is unusually compressible.

The optional `follow_links` setting searches original lines across sources for distinctive phrases and shared identifiers. It starts with quoted text, identifiers or phrases up to six words that occur on at most four rows. Candidate identifiers contain at least three characters including a digit or a separator. An identifier that occurs on two to eight rows across sources can lead to another row. The search follows these links until exhausted, prioritizing the longest matches. It includes the first line of a matched source as a possible header. It spends remaining space on ordinary excerpts. Each match is a clue. The same number can mean different things in different sources. Inspect the retained links to see whether the necessary connections actually reached the final message.

```sh
python3 -m examples.content.window .benchmarks/window-repeat
python3 -m examples.content.links .benchmarks/link-repeat
python3 -m examples.content.links .benchmarks/focus-repeat --focus
```

The first command records three new full-input controls plus the excerpt method on those requests and the original fourteen. The second records two further full-input controls, the ordinary excerpts for those two, and linked excerpts on both and the earlier dispatch request. The viewer keeps runs from earlier experiments separate even when their user requests are identical. Short questions can produce different replies to identical messages under the same model tag, seed and settings.

The third command repeats those three linked cases with `fill=False`. After finding a cross-source link this option stops adding unrelated ranked excerpts. Without a cross-source link it keeps the usual ranked search. It is most useful for records that share identifiers. It can omit other information, including a correction without an identifier.

## What we can establish

The [storage stress test](content.md) reopens a 51,511,296-byte prompt followed by 10,000 entries and verifies the full text, every subsequent item and 250 random ranges. Those checks test storage. They do not score inference.

The first comparison recorded 15 direct calls and 212 managed calls, counting built-in retries. The direct path used 350,584 tokens and the manager used 518,561. The manager wrote 35 jobs, each with its own check. The reading calls covered every original byte on the two long single tasks and both two-book requests. The manager produced the correct workshop schedule but reversed the shoes in the reading guide. It recovered the key facts on four of eight cross-book questions compared with seven for direct Qwen. The excerpt method got the shoes right but lost important relationships across the novels and recovered three of eight. Extra unsupported claims remain possible even when the requested facts score as correct.

A split rating means reviewers differed about whether the answer satisfied every requirement. The two sets of four Oz questions count requested facts separately from incorrect extra detail. Every step remains visible including incomplete first attempts. Only one trial per approach and request was made within each comparison. The observed results cannot establish equal quality across arbitrary conversations.

### Results on linked records

| Request | Full input tokens | Linked rows with extra excerpts | Linked rows only | What the smaller input accomplished |
| --- | ---: | ---: | ---: | --- |
| Dispatch slip | 34,753 | 11,187 | 559 | Retrieved the superseded and current instructions |
| Warehouse recount | 44,626 | 11,111 | 530 | Applied the recount and converted packs to units |
| Playoff announcement | 35,742 | 11,487 | 1,629 | Recovered all five facts, then added unwanted commentary |

All three ordinary excerpt attempts missed required facts. The first link test fixed two of them. The last diagnostic used the same original inputs, model options and 47 linked rows including headers across the three pairs. All three answers then contained the facts. Two complied fully with the requests. Direct Qwen also gave all three sets of facts and added extra words to the one-line request. The dispatch failure was known before the first link test. The other two examples were new at that point. All three were known for the final diagnostic, which received independent review after it finished.

The 58 recorded attempts cover 19 requests, with different comparisons for different questions. The first comparisons were graded in shuffled order against separate rubrics. The final focused diagnostic was reviewed against the paired recordings. All ten compact input messages were identical between direct and measured runs, yet none of those ten replies was identical. A change in a single run is weak evidence of a general improvement.
