# Getting started

Start with a demo that needs no model or account. Then connect a model and check its first answer.

## Install Myrmia

Use Python 3.10 or newer on macOS or Linux. [Download Myrmia](https://github.com/ContextLab/myrmia), unzip it and open a terminal in the folder containing `pyproject.toml`. If you use Git, you can get there with these commands.

```sh
git clone https://github.com/ContextLab/myrmia.git
cd myrmia
```

Install Myrmia in its own Python environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
myrmia --help
```

In a new terminal, run `. .venv/bin/activate` again. If the command is missing, try `python -m myrmia --help`.

## Choose where to run

**Try it offline.** Which bug should a team fix first? Run `myrmia demo feedback`. Two agents read the complaints, then Python counts how many users each fix would help. Look for **Fix sync (60 of 120 users)** after 14 calls.

To watch the agents work, run `myrmia serve`, open the [board](http://127.0.0.1:8377/#board) and choose **Watch live demo**. Leave that terminal open.

**Use a model.** Connect [LM Studio or Ollama](workers.md#find-local-models), [a cloud API](workers.md#connect-a-cloud-model), [an SSH server](workers.md#connect-over-ssh) or [a dedicated Hugging Face endpoint](workers.md#dedicated-hugging-face-endpoint). You can also [run your own code](workers.md#run-your-own-code).

**Automatic download.** On supported macOS and Linux systems with local Ollama, the first eligible planning request can download [OpenJev Flash 9B](routing.md#openjev-flash) (5.6 GB, [CC BY-NC 4.0](https://huggingface.co/openjev/OpenJev-Flash-9B-GGUF)). It helps with planning and leaves your chat worker unchanged. To opt out, run `export MYRMIA_OPENJEV=off` before starting Myrmia.

## Verify a model

1. Start `myrmia serve` if needed. [Add a worker](workers.md) and choose **Test**. Look for `OK`. Remote tests can incur charges.
2. Choose **Project board → New run** and select that worker. Enter `Initials` in **Title** first to skip the automatic local draft.
3. Choose **Exact file contents**. Enter `answer.txt` as the filename and `BA` as the expected text.
4. Set **Goal** to `Return only the uppercase initials of Botanical Atlas.` and **Max calls** to 1. Confirm sharing and billing for remote work.
5. Choose **Start run**. Under **Result**, download `answer.txt` and check for `BA`. [Troubleshoot a failed test](workers.md#check-a-connection).

### Try the same check in Python

Stop the board with Ctrl+C. Run `myrmia workers list` to find the worker ID. The script asks before using a remote worker. Its two calls cover the answer and review, leaving no retries.

```python
from myrmia import Client

with Client() as client:
    worker = input("Worker ID: ").strip()
    row = next((w for w in client.workers() if w["id"] == worker and w["enabled"]), None)
    if not row or row["kind"] != "openai":
        raise ValueError("Choose an enabled chat worker")
    remote = bool(row["provider"])
    if remote and input(f"Share this task with {row['endpoint']} and allow charges? [y/N] ") != "y":
        raise SystemExit("Cancelled")
    answer = client.ask(
        "Return only the uppercase initials of Botanical Atlas.",
        check="The entire answer must be BA.",
        worker=worker, allow_cloud=remote, plan=False, max_calls=2, deadline="2m",
    )
    assert answer.strip() == "BA", answer
    print(answer.strip())
```

You can omit `worker` and `allow_cloud` for a local model. See [how Myrmia chooses a worker](workers.md#how-myrmia-chooses-a-worker).

## Defaults and configuration

| Setting | Default | How to change it |
| --- | --- | --- |
| `ask()` model | The first [eligible local worker](workers.md#how-myrmia-chooses-a-worker) by priority. With none saved and enabled, Myrmia tries LM Studio, then Ollama. | Set `worker=`, [use a router](routing.md) or run `myrmia ask --worker ID`. |
| Planning and review | `ask()` considers splitting work and checks the result. | `plan=False` or `--no-plan` skips the split. Set `check=` to replace the review criteria. |
| Calls and time | `ask()` and `chat-server` allow 16 calls and 10 minutes per request. `Job` and the regular board form start at 8 calls and 10 minutes. | Set `max_calls` and `deadline` in Python or edit the board fields. `None` removes the corresponding limit. The board offers **Unlimited calls** and **No deadline**. |
| Concurrency | `Client` can dispatch four assignments at once. | Use `Client(max_workers=1)` if your server handles one request at a time. |
| Storage | Local SQLite database and files in `~/.myrmia` | Set `MYRMIA_STATE`, pass `Client(state_dir=...)`, or put `--state-dir PATH` before the CLI command. |

Flash and text planning calls in `ask()` count toward the limit and happen before the timer starts. On the board, leaving **Goal** can draft a local run. Remote drafts require a click. Board drafts and connection tests use separate calls. [Call limits cannot cap a provider bill](workers.md#costs-and-privacy).

## Optional browser agent

To test generated HTML, run these commands from the checkout. The board itself works without the browser extra.

```sh
python -m pip install '.[browser]'
python -m playwright install chromium
```

Linux also needs Chromium’s system libraries. Set `CHROMIUM` to a compatible executable to use a preinstalled browser. See [browser evidence](checks.md) for the limits of automated tests.

## State and upgrades

The state directory holds private inputs, prompts, reviews and results. Stop Myrmia and back up the folder before upgrading. Restore it to the same location because saved jobs use absolute paths.
