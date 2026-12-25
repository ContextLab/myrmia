# Finding connections across long inputs

[Follow a change of plan in a long message](content-directions.md) to see the speaker check at work. [Compare ten research papers at 4K and 16K](content-papers.md) for a published benchmark, including a case where the writer reversed a comparison it could see.

[Open the recorded comparison](http://127.0.0.1:47849/#relate-questions/5/oz). Choose **User request** to see what started a turn. **Read** opens the actual model input and response. **Follow clues** shows the searches the model proposed. **Selected text** shows which originals made it through. **Final call** shows what the answering model actually received. Move through the steps with **Next step**. Use **Notes** to leave feedback on a specific step. Questions are answered separately by the local model and can be wrong.

## How it works

Myrmia stores the original message alongside the earlier files and conversation. It sends the whole text when the direct preview and the measured prompt both fit. See [streamed messages](content-stream.md) for the preview limit. Otherwise the same model reads overlapping parts of the history. A reader can suggest both a quote and a connection even if it sees only half the story. Myrmia looks for those words, compares the findings across readers and reopens the original text. The later worker can see only what is in its message. The full tree remains available to the program for future questions.

Three things can go wrong independently. The reader might miss something. Myrmia might leave it out of the final selection. The answering model might contradict it even when it was right there. To tell them apart, compare the original words, the selected text and the final call.

## Experiments

The live comparisons used the local model `qwen4:35b-a3b-dflash2-nvfp4` with thinking off, temperature zero, seed 7 and automatic truncation disabled. A short input takes one call when it finishes within its allowance. In the original comparisons the smaller window requests 16,384 tokens per call, reserves 256 for the chat template and leaves room for a 1,200-token response or one retry at 2,400. It measures prompts with this model’s own tokenizer. Total computation can greatly exceed that of the full-context comparison.

Each batch ran unattended with inputs, code, model identifier and independent keys fixed before the run. Keys stayed outside the runner. Inspection started only after the batch ended. The original two-book requests are known development examples. Independent authors wrote the other three tasks and a follow-up before the initial comparison. After that comparison these too became development examples. The first comparison used two independent reviewers and shuffled answer labels. A factual score counts all requested facts for a question and is separate from accuracy of extra statements or compliance with the requested format.

| Method | First four Oz questions | Next four | Reference passages in answering input |
| --- | ---: | ---: | ---: |
| Entire novels | 4 | 4 | 24/24 |
| Ordinary excerpt ranking | 0 | 1 | 12/24 |
| First attempt to follow relationships | 0 | 2 | 14/24 |
| Revised reading instructions and selection | 3 | 3 | 22/24 |

The table covers the same two complete novels in each row. Reference passages count full strings after collapsing whitespace. A partial passage can be sufficient, and equivalent evidence may exist elsewhere. The first reader returned empty answers on 22 of its 24 reading calls. The revision put the question after the material, used smaller reading segments, asked for the nearest evidence even for weak matches and changed the final instructions. All 20 revised reads returned candidates. These changes were tested together, so the results do not isolate a single cause. The revised answering model still contradicted a sentence that explicitly named the passenger. The original and revised requests and answers remain available for comparison.

The long prompt exposed an additional problem. A reader invented a detail about whistles when rewriting the user's request. The revised version accepts only verbatim excerpts from the user message and retains original text at both ends. The reader can still overlook an instruction, or mistake dialogue inside the material for an instruction.

The second turn in the gallery example was written before any answers existed. Each live conversation closed the database and reopened it with that method's own previous answer. The question concerned material from an earlier, superseded plan. It tested whether the system could find the old scene while leaving the new plan in place.

## Scope

The storage tests in [One tree for files and conversations](content.md) exercise much larger inputs independently of retrieval and reasoning. Exact storage, complete reading and correct answers are separate claims. This interface is for text. It does not run external tools or understand the contents of stored binary data. The content manager and the job board remain separate interfaces. No finite comparison establishes equal quality on every future request.

## Integrated validation

[See the integrated results](http://127.0.0.1:47849/#relate-questions/5/oz). These are fresh calls from the stored user requests. Each answering model was allowed 16,384 tokens including its output. Across 15 turns the navigator made 112 model calls. Its largest reported input was 13,495 tokens. Two separate comparisons on previously unseen technical material added six model runs including the two integrated ones.

- For oversized prose, the reader now looks for the words of the proposed relationship within the same section independently of the quoted words. It reserves space for recent short user messages. Separate model calls make a checklist from reopened text and answer from that text with the checklist labeled as fallible.
- For multiple files, Myrmia samples the first 16,000 bytes of each. If at least 90 percent of the sampled lines in each file use pipe or tab separators and it finds an identifier linking sources, it uses linked rows. A mixed-format file with a long tabular opening could be misclassified. The three linked-record answers had the required facts, including the one-line playoff message.
- The first four cross-book answers recovered the required facts. In the next set the worker missed the exact insect and contradicted itself about the passenger. The Beast answer used an alternative description of its construction but omitted requested support from the feast. The 24 reference passages are convenient evidence samples, not unique possible proof.
- The original conversation, late decisions and follow-up survived reopening. The reader retained the needed caption instructions. The answer embellished the captions. For an oversized nonfiction prompt the answering model honored the browser-only correction despite the initial recovery step missing it. A separate technical handoff failed on both ceilings with every approach, including full input.

The comparison includes 50 recordings across four batches. Twelve are isolated diagnostics with a fixed selection. Those calls used the same original excerpts on both sides, including an identical earlier answer on the follow-up. They test the effect of an extra checklist call and writing instructions. They cannot measure whether a new reading would find the same material. Both approaches recovered the main facts on all eight cross-book questions in that diagnostic, with errors in additional statements. The next live run did worse. This is why the viewer keeps the failures alongside the successes.

## Replay without inference

Choose an unused folder. The commands restore the original sources and run records and check the mechanical evidence. They do not require a model. Notes stay in the playback directory.

```sh
python3 -m examples.content.replay .benchmarks/relations-view --relationships
python3 -m examples.content.audit_relationships .benchmarks/relations-view
python3 -m examples.content.serve .benchmarks/relations-view --port 47849
```

The audit checks model requests, original ranges, matching words, prompt reconstruction, the saved response, and the restart used for the second turn. It checks complete scan coverage separately from the linked-row shortcut. For the saved-excerpt diagnostics it checks the paired inputs, checklist, answers and snapshot. It cannot decide whether an inference is true. The grader and the viewer stay separate from the live runner. Questions asked from the viewer start a new model call and do not enter the recording.

## Run the navigator

The navigator works with a callable and a counter for that model. The following example uses the same local model as the experiments. Install the optional tokenizer with `python3 -m pip install tokenizers`. The helper reads the model’s local Ollama manifest and requires its `tokenizer-compat/tokenizer.json` layer. With other models, supply a function that counts tokens in a string. Omitting the counter uses conservative UTF-8 byte accounting. A wrong count can change which inputs fit.

```python
from myrmia import ContentNavigator, ContentReader, ContentTree, LocalChat
from myrmia.content_reader import ollama_tokenizer

MODEL = "qwen4:35b-a3b-dflash2-nvfp4"

with ContentTree("project.db") as tree:
    tree.append("file", "Notes", "The library closes at 6 on Fridays.")
    reader = ContentReader(tree, LocalChat(MODEL), profile=MODEL, window=16384)
    worker = ContentNavigator(reader, ollama_tokenizer(MODEL))
    print(worker.turn("What time does the library close on Fridays?"))
```

Call `worker.turn(...)` again to continue. To resume later, reopen the same database and create a reader and navigator on that tree. Append a file only when adding it to the history. Each completed turn appends the original prompt and returned response automatically. The optional `record` argument to `ContentReader` takes a callback for saving individual events. It can include private prompts and file contents. The example web viewers use their own isolated recordings.

To repeat the integrated batch run `python3 -m examples.content.relationships .benchmarks/relations-repeat --controls new`. This starts new model calls, including both controls on the two nonfiction requests. Omit the option to run all controls. Repeated calls can differ. The published reviews apply only to their recorded event streams.

## Review one question at a time

[Compare each draft with its checked answer](http://127.0.0.1:47850/#parts-questions/5/oz). The held-out case uses two other novels, *The Emerald City of Oz* and *The Magic of Oz*. All three small-window readings began from empty histories. The full-input and ranked controls were run afresh for the new case. The other controls are the earlier recorded runs of the same questions.

The optional `ContentReview` worker adds a check after the draft. When it recognizes separate numbered questions and corresponding answers, it searches again for each question. It uses recent short user messages, earlier clues, terms from the question and terms from the draft. Reviewers see that question's draft labeled separately from the original excerpts. Myrmia numbers the returned answers and joins them in order. Ambiguous numbering, signs of dependence, some shared format instructions or an incomplete review leave the original draft intact. These are heuristics. Use the ordinary navigator for tasks that should stay together.

A diagnostic with 15 saved requests had previously shown that retrieving more relevant material could still produce worse answers. In a second diagnostic the reviewer received only the relevant question and shared requirements for each numbered item. Letting it see the corresponding draft helped on the two-book comparisons. That motivated the fresh test. The two rounds of isolated rechecks under `.benchmarks/content-lab/relationships/refine/` reused the saved snapshot and are distinct from the fresh browser results.

The live test made 42 smaller-window model calls and checked all 11 items. Two independent graders reviewed the shuffled answers after the batch. Both credited 7 of 11 core answers in the drafts and 9 after review, counting a self-correction that left a contradictory opening. Full input recovered 10. The number of complete reference passages in the relevant original excerpts rose from 36 to 42 of 44. It was still possible to quote the right line and assign the action to the wrong person.

```sh
python3 -m examples.content.replay .benchmarks/questions-view --checks
python3 -m examples.content.audit_relationships .benchmarks/questions-view
python3 -m examples.content.serve .benchmarks/questions-view --port 47850
```

For a new model run use `python3 -m examples.content.relationships .benchmarks/questions-repeat --parts --controls new`. The historical check uses the measured 16K configuration. For windows from 3,656 through 6,143 tokens, the navigator sets the initial answer allowance to an eighth of the window. Its base class rejects smaller windows. The last section describes a separate 4K experiment.

## Files, a long message and a surprise follow-up

[Walk through the six recorded conversations](http://127.0.0.1:47851/#verify-manual/15/oz). Start with **User request**. In the pasted version, the three onboarding questions follow the full text of seven guides. The same words went into the file version. Each method wrote its own answer to its own database. The runner closed the database, reopened it and asked an independently written question about misleading search results and how to page through one source.

| Complete reference passages in the answering model’s excerpts | Files | Pasted message |
| --- | ---: | ---: |
| First request | 12 / 12 | 12 / 12 |
| Future question, before it was asked | 2 / 4 | 0 / 4 |
| Future question, after restart | 4 / 4 | 4 / 4 |

Both 16,384-token methods produced these counts. The largest reported small-window input was 13,250 tokens. Full input ranged from 22,983 to 23,702. The six conversations contain 60 calls and 289 events. Replaying the saved model replies reproduced the other decisions and the original prompts. All seven original files, the combined message, all later messages and the saved replies were checked byte for byte.

Two independent reviewers graded shuffled answers. Four of the six initial replies omitted starting a new board run and choosing a worker despite receiving that instruction. All six follow-ups gave the right paging call. Several made unsupported claims about which search result comes first. The wording of the guide says a search can *also* find the wrong speaker.

The experimental source check asks for supporting words and looks them up in each supplied range. It only starts after the question splitter succeeds. The first two replies in that arm contained numbered procedures inside numbered answers. The follow-ups were single questions. All four attempts kept the draft without running the check. It earned no credit for verification. Differences from the ordinary navigator show variation between model calls.

```sh
python3 -m examples.content.replay .benchmarks/manual-view --manual
python3 -m examples.content.audit_relationships .benchmarks/manual-view
python3 -m examples.content.serve .benchmarks/manual-view --port 47851
```

To make fresh calls use `python3 -m examples.content.relationships .benchmarks/manual-repeat --manual` with the same model and tokenizer. The prompts use the guides as captured in the example, even if the current documentation changes.

## A conversation that outgrows the window

[Open the side-by-side comparison](http://127.0.0.1:47852/#retained-history/21/oz). Under turn 2, expand **Compare the two assignments**. The user put a layout change in the first paragraph and the question in the second. The old reader trimmed the opening at the first blank line. Only one of three reading calls happened to get the question in its assigned source. The model connecting the clues never saw the full question. The writer eventually saw it inside an excerpt.

The repair keeps the two outer paragraphs and the instructions already recovered from the middle. It then extends the beginning and end within the same space limit. No chapter names, questions or expected answers enter that rule. In an offline comparison using eight saved sets of extraction replies, all the earlier selected spans were retained. The live rerun started from a new database. All three readers and the call connecting clues received the complete question. This is a development test on a known problem.

| Original text delivered for each turn | Full input | Navigator before | Separate source check before | Navigator after |
| --- | ---: | ---: | ---: | ---: |
| Two raids | 7 / 7 | 7 / 7 | 7 / 7 | 7 / 7 |
| The fight in the forest | 13 / 13 | 12 / 13 | 9 / 13 | 13 / 13 |
| The parents’ routes | 14 / 14 | 14 / 14 | 13 / 14 | 14 / 14 |

The columns count whole reference passages inside the answering model’s input, ignoring whitespace differences. Five of the fourteen passages for the last question had been absent or incomplete in the repaired second selection. All five came back on the third turn. The input to the final full-context call had 26,406 tokens. The largest input in the repaired conversation had 12,991. It took 19 calls in total.

The author supplied all three messages and an independent key in advance. The messages were 8,525, 16,971 and 43 tokens. Each method saved its own responses and reopened after each turn. A 131,072-token control sent the entire conversation in one call per turn. The first turn fit even in the smaller window. There was no supervision during execution. Two fresh reviewers graded shuffled answers after each batch. None of the answers fully satisfied both the factual and editorial requirements. Even full context confused the powers of two pearls. The repaired answer got the powers right but overstated how much credit belonged to the pearls and missed the short paragraph requirement. On the map it quoted the departure and then stopped the route too early.

The separate source check was an experiment before the repair. It asked another call to answer the complete request from the same selection without the earlier draft or checklist. For each proposed supporting phrase, the harness located the words in the indicated user, file or tool entry. Case, punctuation and whitespace could differ. An unsupported phrase would keep the initial draft. Both checks passed this mechanical test. The model still mislabeled a chapter. The viewer shows the draft, exact response and locations. The ordinary navigator does not enable this experiment.

The four histories contain 62 model calls and 268 events. Each batch was reproduced offline with its saved responses and the version of the code used for that batch. The following commands restore and audit the entire comparison, including the historical failures.

```sh
python3 -m examples.content.replay .benchmarks/history-view --history
python3 -m examples.content.audit_relationships .benchmarks/history-view
python3 -m examples.content.serve .benchmarks/history-view --port 47852
```

Run `python3 -m examples.content.relationships .benchmarks/history-repeat --history` to start three independent conversations using today’s code. Add `--controls none` to run only the current navigator. These are new measurements. No new conversation is assigned a historical grade.

## A 4K window and a 5,580-token user message

[Inspect this run and its full-input comparison](http://127.0.0.1:47853/#relate-small/1/oz). The user asks how to reopen a failed Python job, read its error, and list saved versions separately from accepted files. The complete Python guide follows the question in one message. There are no attachments.

An offline check had found that keeping 2,200 bytes of boundary text could leave insufficient space for original evidence. With byte-based sizing at 4K, this could prevent an answer altogether. At 8K a reader could find the middle clue and still lose it to the boundary text. The repair sizes the boundaries, repeated request, clue context and fallback excerpts according to the remaining room. Both end-to-end regression tests pass.

The new independent example used the model tokenizer. Both started with 512 answer tokens. A length limit can trigger another attempt at twice the allowance, provided it fits and stays within 2,400 tokens. The observed retries each used a limit of 1,024. With 4,096 tokens Myrmia read all 24,980 bytes in three reading calls. Its largest input was 2,345 tokens. It made 18 calls including twelve to identify instructions, and used 21,691 tokens in total. The full comparison used a 16,384-token window, two calls and 12,560 total tokens. The smaller comparison of clues and the full answer each retried after reaching their first limit. Neither retry was initiated by an operator.

The final excerpts at 4K held four of five reference passages and an equivalent instruction for reopening the run. Two independent reviewers credited both methods with all requested operations. A separate check on a temporary failed job confirmed one saved candidate, no accepted files and the recorded error when calling the methods inside the open client. **Both answers had extra code that could fail.** In the small-window answer, accessing `event["kind"]` on a Run event raised `KeyError`. These events have `type` and `detail`. In the full answer, taking a snapshot after leaving the client context raised `ProgrammingError`. The walkthrough leaves both replies unchanged.

```sh
python3 -m examples.content.replay .benchmarks/compact-view --small
python3 -m examples.content.audit_relationships .benchmarks/compact-view
python3 -m examples.content.serve .benchmarks/compact-view --port 47853
```

For a fresh paired experiment run `python3 -m examples.content.relationships .benchmarks/compact-repeat --small`.

### When a name or reading note takes too much space

The number beside a file distinguishes it from other entries even if two names start the same way. Myrmia keeps the full name in the tree. Excerpts use the first 96 characters and shorten the displayed name further with an ellipsis if quoting it takes more than 240 bytes. If a single clue and its reading note exceed the comparison window, Myrmia records the skip. The original can still be selected for the final call.

An offline check used 17 request lengths, five windows from 3,656 to 8,192 and three labels, including emoji and characters that expand when quoted. Before the fix, 170 of 255 cases stopped during reading. Afterward all 255 finished within their call limits. The automated tests also check for gaps between reading calls and verify that skipping a comparison preserves the remaining clue numbers. These tests used scripted replies. Replaying the recorded 4K and repaired conversation runs with their saved replies produced the same calls and results as before.

## Does thinking mode fix the answers?

Expand **Separate experiment · Thinking off and on** in either [the conversation](http://127.0.0.1:47852/#retained-history/21/oz) or [the Python guide](http://127.0.0.1:47853/#relate-small/1/oz). This experiment reused the final answering prompt from each of the three repaired turns and the technical question, plus the full-context counterpart of each. The inputs included the earlier replies exactly as recorded. The diagnostic preserved each input and requested window and used the same Qwen model. Each pair had a fresh, equal allowance of 3,000 output tokens for a reading note or 1,600 for the Python answer. Thinking counted toward that allowance. The runner alternated which setting went first. It never retried an incomplete answer or added the diagnostic responses to a conversation.

All eight calls with thinking disabled finished. Six of eight with thinking enabled finished. Both incomplete attempts used full context. The two independent graders saw shuffled answers and counted both incomplete attempts as failures. They found improvements on some reading tasks and errors on others. In particular the smaller model window still produced the wrong event fields in the Python example. The graders disagreed on whether one answer met every requirement. Testing against the actual API confirmed the event field error. These fixed-input comparisons do not establish that changing the setting would improve a fresh conversation. The default is unchanged.
