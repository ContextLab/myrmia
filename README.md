<img src="https://raw.githubusercontent.com/ContextLab/myrmia/main/myrmia/static/myrmia.svg" width="104" height="104" alt="Myrmia logo">

# Myrmia

Myrmia helps small models tackle bigger jobs. Give it a goal and a way to check the answer. It can divide the work among agents, use Python for exact calculations and retry a failed step. Follow each task on the live board or run everything from Python.

**Python 3.10+** · macOS or Linux · Offline examples need no API keys

## Get started

[Try the board offline](#try-the-board) or [install Myrmia](https://github.com/ContextLab/myrmia/blob/main/docs/install.md) and connect a worker.

| Where to run | Setup |
| --- | --- |
| Your computer | [LM Studio or Ollama](https://github.com/ContextLab/myrmia/blob/main/docs/workers.md#find-local-models) |
| Hosted API | [OpenAI, Anthropic, Gemini, OpenRouter or Hugging Face](https://github.com/ContextLab/myrmia/blob/main/docs/workers.md#connect-a-cloud-model) |
| Your server | [SSH](https://github.com/ContextLab/myrmia/blob/main/docs/workers.md#connect-over-ssh) or a [Hugging Face endpoint](https://github.com/ContextLab/myrmia/blob/main/docs/workers.md#dedicated-hugging-face-endpoint) |

## Ask Myrmia

With a local model running, try `myrmia ask "Why does the Moon have phases?"` or use `import myrmia` and call `myrmia.ask("Why does the Moon have phases?")` in Python. Myrmia checks the answer before returning it. The default limit is 16 calls and 10 minutes. With local Ollama, [planning can download OpenJev Flash](https://github.com/ContextLab/myrmia/blob/main/docs/routing.md#openjev-flash) (5.6 GB, CC BY-NC 4.0). Set `MYRMIA_OPENJEV=off` to opt out.

[Choose a default model](https://github.com/ContextLab/myrmia/blob/main/docs/workers.md#how-myrmia-chooses-a-worker), [connect a chat client](https://github.com/ContextLab/myrmia/blob/main/docs/prompt.md#plug-into-an-existing-chat-client) or [compare five apps built from the same prompts with and without a team](https://github.com/ContextLab/myrmia/blob/main/docs/gallery.md).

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

Run `myrmia demo feedback` to save this analysis locally. Add `--workers ollama` or `--workers lmstudio` to let a local model classify the comments. Python still counts users and checks the answer. [Follow the steps](https://github.com/ContextLab/myrmia/blob/main/docs/harness.md#task-harness).

## Read a collection of books

In [The Wonderful Wizard of Oz](https://www.gutenberg.org/ebooks/55), the Tin Woodman thinks a Munchkin girl is still waiting for him. Who was she, and whom did she actually marry? The answer is in [The Tin Woodman of Oz](https://www.gutenberg.org/ebooks/960), eleven books later.

Run [`python examples/books.py`](https://github.com/ContextLab/myrmia/blob/main/examples/books.py) to follow the clues through both novels. Add `--full` to search all [14 books](https://github.com/ContextLab/myrmia/blob/main/examples/oz/README.md) offline. Myrmia [splits long text into overlapping sections](https://github.com/ContextLab/myrmia/blob/main/docs/harness.md#document-harness) and combines summaries in stages. Workers can reopen the original passages to check details.

**When does splitting help?** With Python finding passages and adding citations, Llama 3B answered [14 of 16 Oz questions](docs/oz-results.md) with supporting evidence. On [HotpotQA](docs/benchmark.md#a-harder-test-with-hotpotqa), splitting the articles among readers cost Qwen 14 exact answers on 64 questions. [Compare accuracy and token use](docs/frontier.md) or [train a router](docs/routing.md) to choose a worker for each request.

## Use your own agents and inputs

- [Register a model from Python](https://github.com/ContextLab/myrmia/blob/main/docs/workers.md#register-from-python) or [use a Python function or command-line program](https://github.com/ContextLab/myrmia/blob/main/docs/workers.md#run-your-own-code).
- [Draft a plan on the board](https://github.com/ContextLab/myrmia/blob/main/docs/board.md), [submit a job in Python](https://github.com/ContextLab/myrmia/blob/main/docs/python.md) or [use the CLI](https://github.com/ContextLab/myrmia/blob/main/docs/cli.md).
- [Explore the examples](https://github.com/ContextLab/myrmia/tree/main/examples), [choose a check](https://github.com/ContextLab/myrmia/blob/main/docs/checks.md) or [resume a stopped run](https://github.com/ContextLab/myrmia/blob/main/examples/resume.py).

## Documentation and contributing

See [installation and upgrades](https://github.com/ContextLab/myrmia/blob/main/docs/install.md), [building the full documentation](https://github.com/ContextLab/myrmia/blob/main/docs/development.md) and the [contributor guide](https://github.com/ContextLab/myrmia/blob/main/CONTRIBUTING.md). Myrmia is licensed under the [MIT License](https://github.com/ContextLab/myrmia/blob/main/LICENSE). The bundled Outfit font uses the [SIL Open Font License](https://github.com/ContextLab/myrmia/blob/main/myrmia/static/fonts/OFL.txt).
