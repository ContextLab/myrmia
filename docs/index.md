# Myrmia

Myrmia helps small models tackle bigger jobs. Give it a goal and a way to check the answer. It can divide the work among agents, check each result and retry just the part that failed. For long documents, it splits the reading too.

- **[Try the board](install.md)** with a customer feedback demo. No account or model required.
- **[Ask a question](prompt.md)** using a [local or remote model](workers.md).
- <a href="_static/walkthrough.html#theater/0/start"><strong>Follow a real request</strong></a> from the user’s prompt through two file writes, review and delivery. Click **Next** to see one part of a call at a time.
- **[Read a collection](evidence.md)** and trace each assertion to the original passages.
- **[Explore the gallery](gallery.md)** to compare five apps made with and without a team. Try each version in your browser, then see how it was built.

## Two ways to make a problem smaller

Select a diagram to see what each agent received, produced and checked.

```{raw} html
<div class="harness-flow">
  <a href="harness.html#task-harness">
    <strong>Divide the work</strong>
    <span>12 customer complaints</span><span aria-hidden="true">↓</span>
    <span class="branches"><b>App reviews</b><b>Support tickets</b></span>
    <span aria-hidden="true">↓</span><span>Check the classifications</span>
    <span aria-hidden="true">↓</span><strong>Rank fixes by users affected</strong>
  </a>
  <a href="harness.html#document-harness">
    <strong>Divide the input</strong>
    <span>14 Oz novels</span><span aria-hidden="true">↓</span>
    <span class="branches"><b>Overlapping sections</b></span>
    <span aria-hidden="true">↓</span><span>Merge summaries in stages</span>
    <span aria-hidden="true">↓</span><strong>Follow a clue across books</strong>
  </a>
</div>
```

## Who decides how to split the work?

By default, Myrmia asks a model whether to split your request. You can [edit a model’s plan](board.md#draft-a-run) or [choose a worker for each step](python.md#task-trees-and-callbacks). For long documents, Python recognizes chapters and divides the text by size. Workers combine summaries in stages. For a specific question, [see how the model chose its own searches across 14 novels](discovery.md). [Try all ten tutorials offline](tutorials.md).

## Which product issue affects the most users?

In the [board demo](board.md), sync, search and export problems each appear in four comments. Each comment represents a different number of users. Open **Rank product fixes** to see which fix would help the most people.

![The feedback board showing two workers classifying reviews and tickets](assets/board.png)

**When is a team worth it?** [Compare local and paid models](frontier.md), [see how often a small model needs help](scale.md) or [train a router](routing.md) to choose a worker for each request.

```{toctree}
:hidden:
:caption: Getting started

install
workers
prompt
gallery
harness
tutorials
board
```

```{toctree}
:hidden:
:caption: Working with Myrmia

python
routing
frontier
methods
content
worker-prompts
content-manager
content-relationships
content-papers
content-directions
content-stream
content-claims
document-processing
task-graphs
small-workers
paged
instances
evidence
hotpot-v2
formal-verification
formal-replay
benchmark
passage
discovery
oz-results
scale
checks
troubleshooting
```

```{toctree}
:hidden:
:caption: Reference

api
cli
editions
development
```
