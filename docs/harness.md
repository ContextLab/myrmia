# How the harness works

A model can recognize that two complaints describe the same bug. Python can count exactly how many people reported it. The **task harness** coordinates those jobs and checks the result. The **document harness** breaks long inputs into smaller reading assignments and lets workers follow clues across them.

Select any box or arrow to explore a decision. Each walkthrough follows one example from start to finish. Expand the files to see the inputs and outputs produced when this guide was built.

## Task harness

**Which bug should we fix first?** Customers of a notes app report problems with sync, search and exports. All three problems appear in four comments each. Counting comments gives a three-way tie.

```{raw} html
<button hidden data-walk="goal">Walk through Feedback triage →</button>
<div data-harness="task" role="group" aria-label="Task harness flowchart"></div>
```

The [live board](board.md#inside-feedback-triage) runs the same example. Each comment represents a distinct group of users. The two analysts interpret the comments independently. The owner combines the labels with group sizes.

| Step | What changes hands | Calls |
| --- | --- | ---: |
| Read three weeks of feedback | Six overlapping sections yield records with an ID, a quote and a count. | 6 |
| Build one shared digest | The same eight users appear twice as R2. Grouping by ID keeps them once in the shared digest. | 5 |
| Classify reviews and tickets | Each analyst assigns six labels. The harness checks each file against its own answer key. | 2 |
| Rank and check | The owner adds the counts for each label and writes `priorities.txt`. A separate check compares the whole report. | 1 |

**Fix sync first.** Stale notes and missing edits affect 18 + 12 reviewers and 16 + 14 support users. That’s 60 of 120 people, compared with 36 for search and 24 for exports.

Run `myrmia demo feedback` for a reproducible offline analysis using Python workers. With [LM Studio](workers.md) connected, `myrmia demo feedback --workers lmstudio` hands the two classification tasks to a model. Python still handles deduplication and arithmetic. A retry can use extra calls and see the expected labels. This is a walkthrough with synthetic data and known answers.

For your own dataset, [ask a model to propose assignments](tutorials.md#3-let-a-model-propose-the-tasks), review the split or [write a nested plan](python.md#task-trees-and-callbacks). A useful check for customer feedback is to require every original ID exactly once, verify that totals reconcile and independently review a sample of classifications.

## Document harness

**Did the Tin Woodman’s sweetheart wait for him?** In Chapter 5 of [The Wonderful Wizard of Oz](https://www.gutenberg.org/ebooks/55), he thinks she’s still waiting. He never gives her name in that scene. Eleven books later, [The Tin Woodman of Oz](https://www.gutenberg.org/ebooks/960) lets her tell her side of the story.

**Who made the decisions?** For this walkthrough we chose books 1 and 12. Python recognizes chapter headings, splits the 48 chapters and pairs summaries. We wrote rules for this particular story, including phrases such as “waiting for me to come” and “Your husband!” The rules extract the names from the text. A separate check already knows the names and chapters. Even the optional model gets three passages that Python picked for it.

Use this diagram to see how a detail survives a merge. To see what a reader can discover without those clues, [start with the question and all 14 books](discovery.md). To watch sections move between workers, [open Reading Oz](board.md#watch-three-books-being-read).

```{raw} html
<button hidden data-walk="inputs">Walk through the Tin Woodman’s story →</button>
<div data-harness="document" role="group" aria-label="Document harness flowchart"></div>
```

### How a small window covers 14 novels

**Work down the tree.** Identify the books, then their numbered chapters. Split any chapter that exceeds the 2,000-byte passage allowance into overlapping sections. The first book’s Chapter 5 takes seven sections. A reader needs only its own passage and assignment.

**Work back up.** Take two sets of notes, remove repeated clues and write one summary of at most 400 bytes. An unpaired child advances unchanged. Repeat this operation at every scale.

| What the workers combine | Summaries remaining after each round |
| --- | --- |
| Passages in Book 1, Chapter 5 | 7 → 4 → 2 → 1 |
| Chapters of Book 1 | 24 → 12 → 6 → 3 → 2 → 1 |
| Books in the full collection | 14 → 7 → 4 → 2 → 1 |

The two-book walkthrough uses 285 readers, 284 mergers and one final worker. The full collection has **341 chapters** and takes **13 merge levels** on its longest branch. Its 2,149 readers, 2,148 mergers and final worker make 4,298 Python calls with a 4,096-token planning window. Time, storage, call limits and the 12 MB submission limit still apply.

### Explore the actual reading tree

Start with **The wait** and follow all four shortcuts. Each opens a branch of the two-book run. You can also expand any of its 285 sections to read the source text.

```{raw} html
<div id="reading-tree"></div>
```

### Follow the clues across books

The collection digest keeps just “Munchkin girl”. The [example reader](tutorials.md#9-trace-a-relationship-across-the-oz-novels) deliberately saves different details at different levels. Its Python rules make each decision reproducible.

1. **The wait.** A chapter summary in Book 1 connects the Munchkin girl to the Woodman’s belief that she is still waiting.
2. **Her name.** Searching for “Munchkin girl named” finds **Nimmie Amee** in Book 12, Chapter 18. That gives the worker a name to search for.
3. **The reunion.** Chapter 22 mentions Nimmie’s husband, but the summary omits his name.
4. **Her answer.** Searching the originals for “I married” also finds the Tin Woodman wondering whether he would marry her. Restricting the evidence to Nimmie’s chapter reveals her own answer. She married **Chopfyt**.

The final check covers both names and all three chapter references. See [how to search sources and summaries](document-processing.md#follow-evidence-across-branches) and [how two agents share a digest](tutorials.md#5-answer-two-questions-from-one-digest).

## Spend where it helps

For four numbers, use the [direct counter](tutorials.md#1-start-with-a-direct-solution). Separating readers makes sense when they need different tools, can run independently or must handle different formats. A split also adds work. Count planning, repeated inputs, integration, checks, repairs and any fallback.

Suppose you pay by the call. A direct verified answer costs 10¢. A cheaper attempt and check cost 3¢ together, and a failed attempt still needs the full 10¢ fallback.

- If the first attempt passes correctly half the time, the average is 3¢ + 0.5 × 10¢ = **8¢**.
- At a 20% success rate, the same strategy averages **11¢**.
- A single job can still cost **13¢**. A 10¢ cap cannot guarantee that fallback.

This assumes the reviewer catches every wrong result. To compare real approaches, run the same held-out cases with the same independent final check. Divide total spend across all attempts by the number of verified completions. Record false approvals, delays and local compute time separately. See [how Myrmia accounts for calls and costs](checks.md) before enabling a paid worker.

## When a check fails

The [instrument demo](tutorials.md#6-catch-a-mistake-between-agents) shows why the owner needs its own check. Both readers pass. The merge introduces a unit error. The failed report becomes input to a repair task and the owner tries the original check again. Completed readers keep their results. If the allowance runs out, you can inspect the failed version and [continue](tutorials.md#7-reuse-work-after-a-stop) with more guidance.

To use a different worker for a repair, [name it in your plan](python.md#task-trees-and-callbacks). [Worker tiers](workers.md#how-myrmia-chooses-a-worker) set priority. A failed check alone never switches models.
