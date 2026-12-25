<img src="https://raw.githubusercontent.com/ContextLab/myrmia/main/myrmia/static/myrmia.svg" width="104" height="104" alt="Myrmia logo">

# Myrmia

Myrmia helps small models tackle bigger jobs. Give it a goal and a way to check the answer. It can divide the work among agents, use Python for exact calculations and retry a failed step. Follow each task on the live board or run everything from Python.

**Python 3.10+** · macOS or Linux · Offline examples need no API keys

[Explore the content tree](docs/content.md) to store files and conversations together and revisit original passages. [Compare 32 requests](docs/content-stream.md#can-myrmia-match-the-same-model-given-everything) with the same model reading the whole input. Myrmia preserves the original text but still misses connections that affect its answers. You can also [trace a long message and follow-up](docs/content-stream.md) or review [ten QASPER research papers](docs/content-papers.md).

[Documentation](https://myrmia.readthedocs.io/en/latest/) · [Tutorials](https://myrmia.readthedocs.io/en/latest/tutorials.html) · [Interactive gallery](https://myrmia.readthedocs.io/en/latest/gallery.html) · [Benchmark results](https://myrmia.readthedocs.io/en/latest/frontier.html)

[An earlier paper comparison](plans/allocation/paper-series/README.md) stopped on the first question. Three Myrmia callers got errors. Two independent readers found the direct reply unsupported. The local walkthrough traces a copied summary through two nodes.

Follow [a JSON correction through review](plans/allocation/format-trial/README.md) or compare [six earlier long papers](plans/allocation/paper-followup/README.md) with direct Qwen. One writer fixed the format. No Myrmia caller received an answer. The [reviewer follow-up](plans/allocation/review-inputs/README.md) stopped after 15 verified replies. An [offline replay](plans/allocation/passage-labels/README.md#delivery-through-the-client) checks which paragraph IDs reach the writer and reviewer.

For the experimental graph API, see [how Myrmia builds worker prompts and shares files and notes](docs/small-workers.md) and [what happened with three local models](plans/small-worker/README.md).

## Get started

[Try the board offline](#try-the-board) or [install Myrmia](https://myrmia.readthedocs.io/en/latest/install.html) and connect a worker.

| Where to run | Setup |
| --- | --- |
| Your computer | [LM Studio or Ollama](https://myrmia.readthedocs.io/en/latest/workers.html#find-local-models) |
| Hosted API | [OpenAI, Anthropic, Gemini, OpenRouter or Hugging Face](https://myrmia.readthedocs.io/en/latest/workers.html#connect-a-cloud-model) |
| Your server | [SSH](https://myrmia.readthedocs.io/en/latest/workers.html#connect-over-ssh) or a [Hugging Face endpoint](https://myrmia.readthedocs.io/en/latest/workers.html#dedicated-hugging-face-endpoint) |

## Ask Myrmia

With a local model running, try `myrmia ask "Why does the Moon have phases?"` or use `import myrmia` and call `myrmia.ask("Why does the Moon have phases?")` in Python. Myrmia checks the answer before returning it. The default limit is 16 calls and 10 minutes. With local Ollama, [planning can use a locally installed OpenJev Flash](https://myrmia.readthedocs.io/en/latest/routing.html#openjev-flash) (5.6 GB, CC BY-NC 4.0). Set `MYRMIA_OPENJEV=off` to opt out.

[Choose a default model](https://myrmia.readthedocs.io/en/latest/workers.html#how-myrmia-chooses-a-worker), [connect a chat client](https://myrmia.readthedocs.io/en/latest/prompt.html#plug-into-an-existing-chat-client) or [compare five apps built from the same prompts with and without a team](https://myrmia.readthedocs.io/en/latest/gallery.html).

**[Walk through a recorded request](docs/_static/walkthrough.html#theater/0/start)**. Download the HTML file and open it in a browser. It starts in **Step by step**. Start with the user’s words. Click **Next** to see what each model received, what it sent back and what Myrmia recorded. Each call keeps the same number, model and node across all three screens. Click **What happened next** under **Changes** to open the next call or the user’s result. **Overview** shows all three parts together.

* [Theater](docs/_static/walkthrough.html#theater/0/start) shows two file writes and the later review. [Garden tour](docs/_static/walkthrough.html#e3A/0/start) follows two child tasks. [Postcard](docs/_static/walkthrough.html#r7B/0/start) shows a shared note and a rejected repeat.
* The same reader covers all 40 writer study submissions. Try [a revision](docs/_static/walkthrough.html#writer-r1A/0/start) or [an unsaved question](docs/_static/walkthrough.html#writer-h6A/0/start). [How the recordings were checked](plans/allocation/guided/README.md).
* [Compare two operators](plans/allocation/operator-return/walkthrough.html#A4/0) using individual attachments and directory sources. Follow the search steps and compare what each user received. [Results](plans/allocation/operator-return/live.md). [Follow a document through readers and merges](plans/allocation/attachment-delivery/walkthrough.html#A3/0) in the next comparison. [Results and limitations](plans/allocation/attachment-delivery/README.md).

To inspect a recorded request, open **Runs → Inspect submissions and drafts → Walk through this submission** on the board. [Follow the original prompt, model calls and saved results](docs/board.md#walk-through-a-submission) or download an offline replay and open it in your browser.

<details>
<summary>Explore the full reports and comparisons</summary>

* [See why a writer paused](plans/allocation/writer-handoff/walkthrough.html#r2B/0). Choose **r2B** to see the right answer stranded in a question. Choose **h5A** for a successful research update or **h6B** for a missing decision. [Compare all 40 submissions](plans/allocation/writer-handoff/results.md).
* [Inspect a failed review](plans/allocation/line-review/walkthrough.html#r2B/0). Choose **r2B** for a baggage display, then **Compare** to see the same correct draft delivered under the original prompt. [Read the results and limitations](plans/allocation/line-review/results.md).
* [Follow a correction step by step](plans/allocation/reopened/walkthrough.html#r1B/0). Choose **r1B** and use **Next**. Inspect Qwen’s prompt, tools and reply, then see what Myrmia saved, rejected, revised and published. Choose **r2B** for a file read or **r11A** for a shared note. [Compare all 24 submissions](plans/allocation/reopened/results.md).
* [See when a file was withheld](plans/allocation/permission/walkthrough.html#p11B/0). Choose **p11B** for an inventory question or **p5A** for a withdrawal that Myrmia missed. On **Outcome**, open a staged version to jump to its writer and reviewer. [See the results and remaining errors](plans/allocation/permission/results.md).
* [Compare two runs of the same request](plans/allocation/route-agreement/walkthrough.html#e3A/0). Choose **e3A** to follow two child tasks, **w4A** to see a file staged before approval or **s2B** to inspect the source text each model call received. **Compare** switches settings. [See all 16 pairs](plans/allocation/route-agreement/results.md).
* [Step through a two-file delivery](plans/allocation/child-assignment/walkthrough.html#theater/0). The replay opens on the original **theater** request. Use **Next** to follow Qwen through planning, two write requests, the tool replies and review. Open **Exact prompt** on any call. Download both files on **Outcome**. Switch to **garden** to see a reviewer notice the missing files and later approve the text. [Compare all seven outcomes](plans/allocation/child-assignment/results.md).
* [Trace a lunch recommendation](plans/allocation/single-return/walkthrough.html#A2/0) by choosing **Lunch recommendation → Maintainer · default**. Follow the exact prompt, rejected write, feedback and downloaded file. [See how the 12 attempts scored](plans/allocation/single-return/results.md).
* [Follow two child nodes](plans/allocation/paired-return/walkthrough.html#FO4/0) by choosing **Volunteer notes → Ordinary · Fresh**. See why the north node’s two note commands failed and the south node read an empty scratchpad.
* [Compare file review prompts](plans/allocation/body-review/walkthrough.html#08-good-B/walk/0). Only the review used a live model. Choose **Live review** to see the actual message and **Score** for the decision. [Read the matched results](plans/allocation/body-review/results.md).
* In a separate [controlled test of child reviews](plans/allocation/child-role/walkthrough.html#briefs1bad/0), choose **Fox caption · Child review · incorrect sample** to see how Qwen approved a wrong caption.
* [Compare the two seed swap plans](plans/allocation/work-order/walkthrough.html#a03/0) in a planning-only experiment. Inspect the full prompts and files, what Qwen wrote and what the parser recognized. [Read the results](plans/allocation/work-order/results.md).
* [Follow a scheduling question](plans/allocation/planner-action/walkthrough.html#c4/0) through two planner calls and see how the generated check changed the question. [Read the protocol results](plans/allocation/planner-action/results.md).

</details>

## Try the board

From a source checkout, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
myrmia serve
```

Open the [project board](http://127.0.0.1:8377/#board) and choose **Watch live demo**. The demo uses 12 synthetic comments about a note-taking app. Four mention sync problems, four mention search and four mention exports. Which fix would help the most users?

![The project board tracking the two feedback classification tasks](https://raw.githubusercontent.com/ContextLab/myrmia/main/docs/assets/board.png)

Open the review and support tasks to see how the agents classified each comment. Then open **Rank product fixes** and download `priorities.txt`. Each comment represents a group of users. Counting people breaks the three-way tie.

## Run the same analysis in Python

```python
from tempfile import TemporaryDirectory
from myrmia import Client

with TemporaryDirectory() as folder, Client(folder) as client:
    run = client.feedback().wait(timeout=30)
    assert run.status == "completed", run.snapshot()["run"]["error"]
    print(run.artifacts()[0].read_text(), end="")
```

```text
Top priority: Fix sync (60 of 120 users)
1. Fix sync: 60 users (50%)
2. Improve search: 36 users (30%)
3. Repair exports: 24 users (20%)
```

Run `myrmia demo feedback` to save this analysis locally. Add `--workers ollama` or `--workers lmstudio` to let a local model classify the comments. Python still counts users and checks the answer. [Follow the steps](https://myrmia.readthedocs.io/en/latest/harness.html#task-harness).

## Read a collection of books

In [The Wonderful Wizard of Oz](https://www.gutenberg.org/ebooks/55), the Tin Woodman thinks a Munchkin girl is still waiting for him. Who was she, and whom did she actually marry? The answer is in [The Tin Woodman of Oz](https://www.gutenberg.org/ebooks/960), eleven books later.

[Replay the model’s searches](https://myrmia.readthedocs.io/en/latest/discovery.html) across all 14 novels. See which passages it read, what it asked next and what it missed with just one call. The same search can [trace a behavior through a large codebase](https://myrmia.readthedocs.io/en/latest/discovery.html#can-it-review-a-codebase-larger-than-its-context).

For a scripted example with story-specific clues, run [`python examples/books.py`](https://github.com/ContextLab/myrmia/blob/main/examples/books.py) to follow the clues through both novels. Add `--full` to search all [14 books](https://github.com/ContextLab/myrmia/blob/main/examples/oz/README.md) offline. Myrmia [splits long text into overlapping sections](https://myrmia.readthedocs.io/en/latest/harness.html#document-harness) and combines summaries in stages. Workers can reopen the original passages to check details.

**When does splitting help?** Our [Oz test](https://myrmia.readthedocs.io/en/latest/oz-results.html) asks whether an agent can recover a detail left out of a summary and cite the right chapter. [HotpotQA](https://myrmia.readthedocs.io/en/latest/benchmark.html#a-harder-test-with-hotpotqa) tests a harder case. Can two readers working separately recognize which facts the other needs? [Compare local and paid models](https://myrmia.readthedocs.io/en/latest/frontier.html) or [choose a worker for each request](https://myrmia.readthedocs.io/en/latest/routing.html).

## Use your own agents and inputs

- [Register a model from Python](https://myrmia.readthedocs.io/en/latest/workers.html#register-from-python) or [use a Python function or command-line program](https://myrmia.readthedocs.io/en/latest/workers.html#run-your-own-code).
- [Draft a plan on the board](https://myrmia.readthedocs.io/en/latest/board.html), [submit a job in Python](https://myrmia.readthedocs.io/en/latest/python.html) or [use the CLI](https://myrmia.readthedocs.io/en/latest/cli.html).
- [Explore the examples](https://github.com/ContextLab/myrmia/tree/main/examples), [choose a check](https://myrmia.readthedocs.io/en/latest/checks.html) or [resume a stopped run](https://github.com/ContextLab/myrmia/blob/main/examples/resume.py).

## Documentation and contributing

See [installation and upgrades](https://myrmia.readthedocs.io/en/latest/install.html), [building the full documentation](https://myrmia.readthedocs.io/en/latest/development.html) and the [contributor guide](https://github.com/ContextLab/myrmia/blob/main/CONTRIBUTING.md). Myrmia is licensed under the [MIT License](https://github.com/ContextLab/myrmia/blob/main/LICENSE). The bundled Outfit font uses the [SIL Open Font License](https://github.com/ContextLab/myrmia/blob/main/myrmia/static/fonts/OFL.txt).
