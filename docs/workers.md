# Choose a worker

A **worker** is a saved connection to a model or program. One model can plan, write and review in separate calls. [Install Myrmia](install.md), run `myrmia serve` and open [Workers](http://127.0.0.1:8377/#workers), or [register from Python](#register-from-python). Already have several models? [Set their priority](#how-myrmia-chooses-a-worker).

| Where the model runs | Board action | Python selection |
| --- | --- | --- |
| [This computer](#find-local-models) | **Local model** | `endpoint=LM_STUDIO` or `endpoint=OLLAMA` |
| [Provider API](#connect-a-cloud-model) | **Add cloud worker** | `provider=` from the table below |
| [Dedicated Hugging Face deployment](#dedicated-hugging-face-endpoint) | **External server** | `provider="hf-endpoint"` and its URL |
| [Your server or VM](#connect-over-ssh) | **External server** | `provider="ssh"` and its served endpoint |
| [Your own program](#run-your-own-code) | Use a Python plan | `scripted` or `add_cli_worker` |

## Find local models

1. Start [LM Studio](https://lmstudio.ai/docs/developer/core/server) under **Developer → Start server** or open [Ollama](https://docs.ollama.com/cli). If Ollama is installed without the app, run `ollama serve`.
2. Choose **Workers → Local model**, select your server and choose **Show installed models**.
3. To install another model, choose **Find models to download**. Search for a family or size like `8b`. An empty search shows popular releases. Check the size, confirm **Download model**, then refresh the installed list.
4. Select a chat model. Choose **Add worker**, then **Test · $0**. [Try a question with a known answer](install.md#verify-a-model).

| Model to try | When to try it |
| --- | --- |
| [Ollama `llama3.2:3b`](https://ollama.com/library/llama3.2:3b) | Start small with a 2 GB download. Try the [customer feedback demo](board.md#inside-feedback-triage). |
| [Ollama `qwen3:8b`](https://ollama.com/library/qwen3:8b) or [LM Studio Qwen3 8B](https://lmstudio.ai/models/qwen/qwen3-8b) | Compare the same task with a larger model. The Ollama download is 5.2 GB. |
| [Ollama `qwen3.8:27b`](https://ollama.com/library/qwen3.8:27b) | Reproduce the [review classification example](routing.md#which-answers-need-a-second-opinion) if you have room for an 18 GB download. |
| [LM Studio Qwen4 35B A3B](https://lmstudio.ai/models/qwen/qwen4-35b-a3b) | For the [gallery experiments](gallery.md#run-the-experiment), use the model ID from your server and a 32,768-token context. |

Download sizes exclude working memory. For Ollama, try `ollama pull llama3.2:3b`, then refresh **Show installed models**. LM Studio may serve a different ID from the catalog name.

**Optional planning helper.** Ordinary prompts use installed weights only. With local Ollama, `myrmia openjev install` can download [OpenJev Flash 9B](routing.md#openjev-flash) (5.6 GB, [CC BY-NC 4.0](https://huggingface.co/openjev/OpenJev-Flash-9B-GGUF)). It helps with planning and leaves your chat worker unchanged. To opt out, run `export MYRMIA_OPENJEV=off` before starting Myrmia.

LM Studio usually listens at `http://127.0.0.1:1234/v1` and Ollama at `http://127.0.0.1:11434/v1`. Another local server needs a loopback HTTP URL with a port and an unauthenticated `/v1/models` list. Search and download use the standard ports only. Check that your server runs locally. Myrmia treats loopback models as free, even if your server forwards requests elsewhere.

### What fits on this machine?

Myrmia searches [GGUF files on Hugging Face](https://huggingface.co/docs/hub/gguf) for LM Studio or the [Ollama library](https://ollama.com/library). Each search checks up to 12 repositories or 10 model families. Narrow the query to see more variants.

For memory, allow the weight size plus 10% and 4 GiB. Myrmia checks available system memory or free memory across visible NVIDIA GPUs. For disk, allow an extra 3 GiB or 10 GiB for a new remote runtime. Setup rechecks capacity. A long context, disk quota or other running job can still prevent a load.

## Connect a cloud model

Create a key with access to a chat model. Check billing and quotas first. The model links below show provider examples. Use **Discover models** to check what your account can access.

| Provider ID | Example chat model | Create a key | Environment variable | Shared Keychain service |
| --- | --- | --- | --- | --- |
| `openai` | [`gpt-4.1-mini`](https://developers.openai.com/api/docs/models/gpt-4.1-mini) | [OpenAI](https://platform.openai.com/api-keys) | `OPENAI_API_KEY` | `openai-api-key` |
| `anthropic` | [`claude-haiku-5-5`](https://platform.claude.com/docs/en/models/overview) | [Anthropic](https://platform.claude.com/settings/keys) | `ANTHROPIC_API_KEY` | `anthropic-api-key` |
| `gemini` | [`gemini-4-hydrogen`](https://ai.google.dev/gemini-api/docs/openai) | [Google](https://ai.google.dev/gemini-api/docs/api-key) | `GEMINI_API_KEY` | `gemini-api-key` |
| `openrouter` | [`openai/gpt-oss-20b`](https://openrouter.ai/openai/gpt-oss-20b) | [OpenRouter](https://openrouter.ai/settings/keys) | `OPENROUTER_API_KEY` | `openrouter-api-key` |
| `huggingface` | [`reflection/Beam-1.0-501B-A23B:baseten`](https://huggingface.co/docs/inference-providers/en/tasks/chat-completion) | [Hugging Face](https://huggingface.co/settings/tokens) | `HF_TOKEN` | `huggingface-token` |

OpenAI uses Chat Completions. Anthropic uses Messages. For Hugging Face, enable Inference Providers on the token. A suffix such as `:baseten` chooses a specific host. Check where your data will go before submitting.

### Supply the credential

- **macOS Keychain.** In **Workers → Add cloud worker**, choose the provider and an existing **API key source**, or choose **Add a key… → Save to Keychain**. Myrmia creates a generic password under account `myrmia` with service `myrmia.<provider>`. **Replace Myrmia key…** rotates that item for all workers using it. Shared items in the table are read-only.
- **Environment variable on macOS or Linux.** Supply the variable in the process that launches Myrmia. For example, stop the board and run the following in Bash. Substitute your variable from the table in both places. The prompt hides the key and the subshell drops it when the board stops.

```bash
(
  read -r -s -p 'API key: ' OPENAI_API_KEY
  printf '\n'
  export OPENAI_API_KEY
  myrmia serve
)
```

For a Python script, replace `myrmia serve` with `python your_script.py` in the same subshell. Keep keys out of source code, model names, task inputs and command arguments.

### Select and verify a model

1. In **Workers → Add cloud worker**, choose the provider and key source. Use **Discover models** or enter the exact **Chat model ID**. Discovery contacts the provider. A listed model may support a different API. For file tools, choose a model with tool support.
2. Choose **Add worker**. Saving the connection sends no generation prompt. **Test · cloud** sends a short prompt after confirmation.
3. In **Project board → New run**, select the worker and confirm sharing and billing. [Check a known answer](install.md#verify-a-model) before sending your own data.

## Dedicated Hugging Face endpoint

1. [Create an endpoint](https://huggingface.co/docs/inference-endpoints/en/guides/create_endpoint) or request access to one that supports OpenAI-compatible chat. Check the cost and scaling settings.
2. Copy its [HTTPS URL](https://huggingface.co/docs/inference-endpoints/en/guides/test_endpoint). Use a host under `*.endpoints.huggingface.cloud`, optionally ending in `/v1`.
3. Choose **Workers → External server → Hugging Face Inference Endpoint**. Paste the URL and select your Hugging Face token source.
4. Choose **Show served models** or enter the deployed ID. Add the worker and run **Test · cloud**. Discovery can wake an idle endpoint. Manage deployment and shutdown on Hugging Face.

## Connect over SSH

Use this path for an existing machine, including a cloud VM. Myrmia rechecks the deadline after opening the tunnel and before sending a model request. A local timeout cannot confirm that remote work has stopped. You need SSH access, remote Python 3.6+ and permission to use the host’s compute resources. Check any unfamiliar host fingerprint with the administrator before trusting it in [OpenSSH](https://man.openbsd.org/ssh.1).

1. Choose **Workers → External server → SSH tunnel**. Enter `username@hostname` or an SSH alias. Leave off the port. Choose **Connect** for a read-only inventory.
2. Myrmia tries SSH keys and matching local aliases for the same host, user and login port. If prompted, enter the password in the board. The password is not saved. The shared SSH session can persist until process exit. For MFA, configure a compatible OpenSSH login separately.
3. Under **Ready on this server**, choose a served model. Cached weights are listed separately and may be incomplete. Choose **Add worker**, confirm **Test · SSH**, then [verify a model](install.md#verify-a-model).

Myrmia checks saved and common model ports. To target a different model service use `user@host:1234`. That suffix is the **model port**. Configure a nonstandard SSH login port in your local SSH config. Requests travel through SSH to the server’s loopback interface.

### Set up a model over SSH

1. If you need a runtime, choose **Set up server**. Myrmia reuses its running Ollama service or selects an available model port and starts one. This step does not download model weights. Other users on the host can reach an unauthenticated loopback service.
2. Under **Set up a model on this server**, search for a family, tag or parameter count. The search uses the remote machine’s memory, GPU and disk measurements. A port occupied by a different service blocks installation.
3. Select a variant and confirm **Set up & test**. Setup skips weights already present and verifies an `OK` reply through the SSH tunnel. Choose **Add worker** after the test passes.

Automatic runtime installation requires x86-64 Linux, `curl`, `tar` and either `zstd` or `uv`. The latter may download Python 3.12 and a pinned decompressor. Myrmia checks the Ollama archive against a pinned SHA-256 digest, installs under `~/.local/share/myrmia/ollama` and starts a user process. It sets an 8,192-token context, disables Ollama cloud and sets idle model retention to one minute. Existing services keep their settings. No sudo or boot service is required. Rerun setup after a reboot. To stop the process, inspect `server.log` and the port’s PID file in that directory, verify the PID still belongs to the intended service, then send SIGTERM.

## Register from Python

Stop `myrmia serve` before opening the same directory in Python. Run this once per model. For hosted models the script reads the environment variable. On macOS, change `source` to `"keychain"` for a Myrmia key or `"existing"` for a shared key.

```python
from getpass import getpass
from myrmia import Client, LM_STUDIO, OLLAMA

route = input("lmstudio, ollama, ssh, hf-endpoint or a cloud provider ID: ").strip()
source = "env"
with Client() as client:
    try:
        if route == "ssh":
            host = input("SSH login: ").strip()
            server = client.connect(host)
            if server.get("password_required"):
                server = client.connect(host, password=getpass("SSH password: "))
            if not server.get("served"):
                raise SystemExit("No served models. Check the login or set up the server.")
            for i, row in enumerate(server["served"]):
                print(i, row["model"], row["endpoint"])
            row = server["served"][int(input("Row number: "))]
            worker = client.add_worker(row["model"], provider="ssh", endpoint=row["endpoint"])
        else:
            if route in ("lmstudio", "ollama"):
                target = {"endpoint": LM_STUDIO if route == "lmstudio" else OLLAMA}
            else:
                target = {"provider": route, "source": source}
                if route == "hf-endpoint":
                    target["endpoint"] = input("Deployment URL: ").strip()
            print(client.discover(**target))
            worker = client.add_worker(input("Chat model ID: ").strip(), **target)
        print("Worker ID:", worker)
        remote = route not in ("lmstudio", "ollama")
        if not remote or input("Send a remote test and accept possible charges? [y/N] ") == "y":
            result = client.test_worker(worker, allow_cloud=remote)
            print("Passed" if result["ok"] else result["error"])
    finally:
        if route == "ssh":
            client.disconnect()
```

Keep the worker ID for your [first reviewed prompt](install.md#try-the-same-check-in-python). It stays registered. For password-only SSH, ask inside the connected session or reconnect first. `disconnect()` closes all password-based SSH sessions in this Python process.

### Use a separate local Ollama service

If you already run a dedicated Ollama process, register its exact loaded model and loopback port once. For example, with one model loaded at port 21434, use the following Python code.

```python
from myrmia import Client

with Client() as client:
    worker = client.add_worker(
        "qwen4:35b-a3b-dflash2-nvfp4",
        endpoint="http://127.0.0.1:21434/v1",
        ollama=True,
    )
    print(worker)
```

On later calls pass that ID as `worker` and set `sole_model=True` in `client.ask` to keep planning, writing and checking on the same model. The worker ID and service choice persist in the state directory. Registration does not start a server, reserve a port, load a model or prevent other clients from using it.

Use the exact URL form above. The ordinary Ollama port 11434 needs no flag. Port 1234 is reserved for LM Studio. Other local ports retain their generic behavior unless explicitly registered with `ollama=True`. Choose an unpriced chat model with automatic reasoning, no credentials and no GGUF filename. Use byte accounting. The llama.cpp token counters and special medium file review modes are unavailable on this route.

Myrmia checks the dedicated service's `/api/ps` when sizing inputs and again before each send. Exactly one loaded model must match the registered name and report a positive integer context length. A missing model, an extra model, unavailable metadata or a context smaller than the prepared request's window stops dispatch. Restore the intended service before starting a new request. In a submission trace, look for `ollama: true` on the selected worker. The same physical endpoint still shares a service lane.

## How Myrmia chooses a worker

**Tier 1 goes first.** Pick a number from 1 to 99. A tier sets priority. It says nothing about accuracy, price or size. On the board, new local workers start at 1 and remote workers at 3. Python and CLI registration default to 3.

For short labels, try Llama 3.2 3B at tier 1 and Qwen 3.8 27B at tier 2. A plain `ask()` uses Llama, even on difficult questions. If you mostly write software and Qwen passes more of your checks, reverse the priorities. You can always select a worker by ID.

A failed check alone never switches models. For a team with different models handling different steps, [choose workers by task](python.md#task-trees-and-callbacks). To choose by the wording of each request, [use a router](routing.md).

| How you start work | Which worker runs it |
| --- | --- |
| `ask()` or `myrmia ask` | An explicit `worker` ID wins over tiers. In Python you can instead [use a router](routing.md) to pick one ID from the prompt. Supplying both raises an error. |
| No ID or router | Choose an enabled local chat worker by lowest tier, then name, then ID. If none qualifies, query LM Studio, then Ollama. Register the first eligible model in server order. Skip disabled model IDs and names containing `openjev`, `embed`, `:cloud` or `-cloud`. |
| `myrmia chat-server` | Same local default or `--worker ID`. The server chooses once at startup. |
| **New run** or Python `Job` | Use the selected ID for the job, its subtasks and model reviews. The board lists enabled local models before remote ones, then sorts each group by tier and name. |
| [Explicit plan](python.md#task-trees-and-callbacks) | Set `worker` on each task, including the root. A child does not inherit the root’s choice. An unknown or disabled ID blocks the task. |
| A plan task without an ID, or plain `myrmia submit` without `--worker` | Eligible local models, callbacks and commands compete by tier, then lower estimated cost per call, then name. A finite budget excludes unknown costs. Pin an ID if these values tie. When a plain CLI job with `--check` selects a chat worker, Myrmia records that worker at submission and applies the same review and budget checks as an explicitly selected worker. |

Remote tests and runs require consent even at tier 1. For Python, select a remote ID directly or through a configured route and pass `allow_cloud=True`. The CLI uses `--worker ID --allow-cloud` for prompts and jobs. A remote continuation needs fresh consent. Use `Job` for remote work with subtasks. `submit_plan` and CLI `--plan` exclude provider workers, including SSH.

### Set a priority

On **Workers**, select the **Tier** button beside the model. Choose **Disable** to keep a connection out of new jobs. To set a tier from Python, stop the board first and use the printed **worker ID**. The model ID identifies the model on a server. The worker ID identifies the saved connection in Myrmia.

```python
from myrmia import Client

with Client() as client:
    for row in client.workers():
        print(row["id"], row["name"], row["tier"], row["enabled"])
    worker = input("Worker ID to make tier 1: ").strip()
    client.configure_worker(worker, tier=1)
```

Give other local models a higher number if you want a unique first choice. Changing priority leaves saved assignments intact. If a pinned worker is disabled, re-enable it before continuing the run.

### Configure and manage workers

| Task | Python API |
| --- | --- |
| See credentials without displaying secrets | `client.providers()` lists source names. On macOS use `client.save_key("openai", getpass())` to create a dedicated item. |
| Change priority or availability | `client.configure_worker(worker, tier=2, enabled=True)`. |
| List installed or served IDs | `client.discover()` defaults to Ollama. Pass `endpoint=LM_STUDIO` for LM Studio. |
| Prepare an SSH runtime with permission | `server = client.connect(host, setup=True)`. Use `server["endpoint"]` for setup and a served row’s endpoint for registration. |
| Search by capacity | `client.search("8b", endpoint=OLLAMA)["available"]`. Substitute `LM_STUDIO` or the SSH setup endpoint. |
| Download a selected variant | `client.install(model, endpoint=endpoint, confirm=True)`. For SSH, `test_only=True` tests an installed model. For asynchronous LM Studio downloads, pass the returned `job` to `client.download_status(job)`. |

## Run your own code

- **Python.** Register `client.scripted(name, responder)` in each session. See the [offline counting tutorial](tutorials.md#1-start-with-a-direct-solution).
- **Command line.** Register `client.add_cli_worker(name, command, cost_per_call=...)` with a [command template](cli.md). Supply the maximum cost per call. Use zero only for a free program.

Choose trusted code. Programs inherit your environment and permissions and manage their own billing. Assign them to steps in a [Python plan](python.md#task-trees-and-callbacks). The board and `ask()` require chat workers.

## Costs and privacy

- **Remote work requires consent.** Hosted APIs, dedicated endpoints and SSH all count as remote. On the board, clicking **Draft run · paid call** or **Draft run · SSH** sends the goal immediately. Registration and discovery do not generate answers.
- **There is no dollar cap for remote models.** Reviews, retries and tool rounds use calls. A call can have a different cost each time. Check the provider’s usage controls. A VM or deployed service may keep running after Myrmia stops. An SSH disconnect leaves a provisioned server running.
- **Know what leaves the machine.** The selected worker can receive prompts, files, outputs, review criteria, guidance and browser observations, including visible text and download previews. Locally generated pages can contain embedded input data. Review a file before sharing it. Myrmia stores credential-source names and resolves credentials when needed. Protect the [local run history](install.md#state-and-upgrades).

## Check a connection

| Symptom | What to check |
| --- | --- |
| No local models | Start the correct server and verify its port. Download or load a chat model, then refresh **Show installed models**. |
| Key missing or HTTP 401/403 | Check the selected source, restart Myrmia after changing its environment and confirm the key has model access. |
| Discovery fails or a model rejects requests | Confirm the exact chat model ID, endpoint API and tool support. The board accepts a manually entered hosted ID. |
| Server connected but no served models | Check the cached list. Start a compatible service or use **Set up server** and **Set up & test**. |
| Already registered | Reuse the ID from `myrmia workers list`. Re-enable the worker if needed. |
| Test passed but the task failed | Inspect the failed task’s review, input size, remaining calls and deadline. A short `OK` checks connectivity only. See [troubleshooting](troubleshooting.md). |
