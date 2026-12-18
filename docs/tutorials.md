# Working with agents

Try one example or work through all ten offline. [Install Myrmia](install.md), then run the commands from the repository root. The tests run the same scripts and check the output shown here.

- [Analyze penguin measurements](#10-analyze-real-penguin-measurements) or [rank customer complaints](#8-follow-the-agents-on-the-board).
- [Compare four ways to add counts](#direct) or [share a summary between agents](#share).
- [Catch a mistake](#repair), [resume after a stop](#resume) or [trace a clue across 14 books](#books).
- With a model, [send a prompt](prompt.md), [connect a chat client](prompt.md#plug-into-an-existing-chat-client) or [build an app](gallery.md).

The first four scripts add the same observations. North logged 3 and 4, South logged 5 and 6. Watch how the number of calls changes.

| Approach | What you supply | Calls in the offline example |
| --- | --- | ---: |
| [Direct](#direct) | One worker and one exact check | 1 |
| [Delegate](#delegate) | Two readers and a worker to add their totals | 3 |
| [Draft a split](#draft) | A goal and the expected answer | 5 + 1 draft |
| [Read long logs](#reduce) | Two text files and a limit on how much to read at once | 12 |

One call can run Python or ask a model for a response. [Follow the diagrams](harness.md) to see where the extra calls go.

(direct)=
## 1. Start with a direct solution

Run `python examples/custom_worker.py`. One Python worker adds the counts and writes `counts.txt`. Myrmia compares the file with the answer you supplied.

```{literalinclude} ../examples/custom_worker.py
:language: python
```

```text
1 call
North=7, South=11, Total=18
```

(delegate)=
## 2. Delegate the site counts

Run `python examples/tree.py`. Each reader gets one site log and returns a subtotal. The final worker, called the owner, sees only the two checked results.

```{literalinclude} ../examples/tree.py
:language: python
```

```text
2 reader calls + 1 owner call
North=7, South=11, Total=18
```

Change North’s expected subtotal to 8. The check fails, so the owner cannot publish a total. Restore 7 before running the tests.

(draft)=
## 3. Let a model propose the tasks

Run `python examples/local_chat.py`. A local test server plays the part of a model. Inspect the two assignments from `client.draft` and see how the script replaces the proposed final check with a known answer.

Each counter needs one call to write its answer and one for review. The owner takes a fifth call. The draft uses one more call from the same allowance.

### Try a real local model

[Start LM Studio or Ollama](workers.md) and choose a locally served chat model. Replace `MODEL_ID` with its ID and run one of these commands.

```sh
python examples/local_chat.py --lm-studio MODEL_ID
python examples/local_chat.py --ollama MODEL_ID
```

Check that the proposed tasks cover each site once. Choose `draft` to run them with a 16-call limit. Choose `fixed` to let each model count one site and have Python add the results within six calls.

If the model returns an unusable draft, enter `y` to try the fixed plan. Compare both answers with the expected file below.

### Run the complete example offline

The script includes a test server that replies with a plan, two subtotals, two reviews and a final report.

```{literalinclude} ../examples/local_chat.py
:language: python
```

```text
2 proposed subtasks
6 minimum calls including drafting
5 run calls + 1 draft
North=7, South=11, Total=18
```

(reduce)=
## 4. Read a log that’s too long for one prompt

Run `python examples/documents.py`. This time the four counts are buried in two long logs. Myrmia splits each log into overlapping sections and combines the summaries in stages.

One observation appears twice because the sections overlap. Each time Python combines two summaries, it removes repeated IDs. The owner checks that all four IDs appear once.

```{literalinclude} ../examples/documents.py
:language: python
```

```text
6 sections, 5 merges, 3 merge levels
12 calls including the owner
North=7, South=11, Total=18
```

Change `fanout=2` to `fanout=3`. Combining three summaries at a time saves two calls here. Compare `client.preview(job)` with the actual call count. [The model’s input limit](document-processing.md) can force smaller groups.

(share)=
## 5. Answer two questions from one digest

Run `python examples/shared_digest.py`. One agent needs the total. Another needs the busiest day. Both read the same summary of daily counts.

Sharing the summary saves seven calls for four readers and three merges.

```{literalinclude} ../examples/shared_digest.py
:language: python
```

```text
4 readers and 3 merges shared by both tasks
Peak day 2, Total 18
```

(repair)=
## 6. Catch a mistake between agents

Run `python examples/first_run.py`. Both readers get the numbers right, but the owner mixes up the units. Myrmia saves the failed report, runs the repair and checks again. B at 1,500 milliseconds should precede A at 2 seconds.

```{literalinclude} ../examples/first_run.py
:language: python
```

```text
Both readers passed
Owner checks [False, True]
5 calls including repair
event,time_ms
B,1500
A,2000
```

(resume)=
## 7. Reuse work after a stop

Run `python examples/resume.py`. Three calls get you to the failed merge. The script reopens the job and allows two more calls to fix it. Neither reader has to repeat its work.

```{literalinclude} ../examples/resume.py
:language: python
```

```text
failed 3
completed 5
```

## 8. Follow the agents on the board

Run `python examples/board.py`. It starts a [local board](board.md), verifies that both agents used the same feedback summary, prints the top priority and closes the board.

To watch the analysis in a browser, run `myrmia serve` and choose **Watch live demo**. Follow the two classification tasks into **Rank product fixes** and download `priorities.txt`.

```{literalinclude} ../examples/board.py
:language: python
```

```text
Top priority: Fix sync (60 of 120 users)
14 tasks done
```

(books)=
## 9. Trace a relationship across the Oz novels

In [The Wonderful Wizard of Oz](https://www.gutenberg.org/ebooks/55), the Tin Woodman thinks his former sweetheart is waiting for him. What does she say when they meet again in [The Tin Woodman of Oz](https://www.gutenberg.org/ebooks/960)?

Choose [a model-led search](discovery.md) to give the reader just the question and the books. The exercise below instead uses a **scripted search** to show how to reopen sources and check the answer.

Run `python examples/books.py` for both novels. Add `--full` for [all 14 books](editions.md).

[Follow the clues](harness.md#explore-the-actual-reading-tree). The Python reader uses rules specific to this question. Its summary records who mentions a husband. To find his name, the final worker has to reopen the original passage.

To have a model check the two names, [start a local chat model](workers.md) with at least an 8,192-token window. Replace `MODEL_ID` with its ID and choose one command.

```sh
python examples/books.py --lm-studio MODEL_ID
python examples/books.py --ollama MODEL_ID
```

The model reads three passages in one call. It must return `Nimmie Amee, Chopfyt` to pass.

```{literalinclude} ../examples/books.py
:language: python
```

```text
01 The Wonderful Wizard of Oz.txt · Chapter 5
12 The Tin Woodman of Oz.txt · Chapter 18
12 The Tin Woodman of Oz.txt · Chapter 22
The Munchkin girl was Nimmie Amee. She married Chopfyt.
```

## 10. Analyze real penguin measurements

Which species has the highest mean body mass? Run `python examples/penguins.py` on the [Palmer penguins data](https://allisonhorst.github.io/palmerpenguins/). Each worker sums the masses for one species and counts birds with a recorded mass. Two of 344 birds have no measurement.

The owner divides each sum by its count and ranks the means. Change the expected Gentoo count to 124. The check should block the final report. Restore 123 before continuing.

```{literalinclude} ../examples/penguins.py
:language: python
```

```text
Gentoo: 5076.0 g (n=123)
Chinstrap: 3733.1 g (n=68)
Adelie: 3700.7 g (n=151)
```

Check that the counts add up to 342. These averages describe groups of birds, so they cannot tell you which of two individual birds is heavier.
