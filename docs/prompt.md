# Use Myrmia like a model

Call `myrmia.ask` to get a checked answer as a string. Myrmia can divide the work and review the results. Open the run on the board to see each step.

## Get your first answer

[Install Myrmia](install.md) and start a [local chat model](workers.md#find-local-models).

**Automatic download.** On supported macOS and Linux systems with local Ollama, the first eligible planning request can download [OpenJev Flash 9B](routing.md#openjev-flash) (5.6 GB, [CC BY-NC 4.0](https://huggingface.co/openjev/OpenJev-Flash-9B-GGUF)). It helps with planning and leaves your chat worker unchanged. To opt out, run `export MYRMIA_OPENJEV=off` before starting Myrmia.

Try a question with a known answer.

```sh
myrmia ask "Return only the uppercase initials of Botanical Atlas. Omit punctuation."
```

The expected output is `BA`. Try the same request in Python.

```python
from myrmia import ask

answer = ask("Return only the uppercase initials of Botanical Atlas. Omit punctuation.")
assert answer.strip() == "BA", answer
```

[Choose a default local model](workers.md#how-myrmia-chooses-a-worker), pass a saved ID as `worker=` or [use a router](routing.md) to choose by prompt. For a remote worker, also set `allow_cloud=True` to authorize sharing data and possible charges.

## Give it a file

Use `Client.ask` inside an existing client. The same client can serve the board while you call it. Here the two files use different units. Check the conversion independently.

```python
from myrmia import Client

with Client() as client:
    answer = client.ask(
        "Which site responded faster and by how many milliseconds?",
        files={"north.txt": "North: 1.5 s", "south.txt": "South: 950 ms"},
        check="State the faster site and the gap in milliseconds. Show the conversion.",
    )
    print(answer)
    assert "south" in answer.lower() and "550" in answer
```

North took 1,500 ms. South was 550 ms faster. Change the second measurement and verify the result again. [Large inputs](document-processing.md) use the same reading tree as jobs on the board. Supply text by basename. Reserve `response.txt` for the answer, `index.html` for a page and `child-` prefixes for handoffs.

## Request an interactive result

[Install the browser extra](checks.md#check-an-interactive-page). Give the reviewer a short sequence of actions with a result you can verify by hand. For example, doubling a recipe should double the ingredient quantities. Returning to the original serving count should restore every quantity.

```python
from pathlib import Path
from myrmia import ask

page = ask(
    "Build a single HTML page for scaling pancake batter. Start with 2 servings, "
    "150 g flour and 200 ml milk. Include Double and Reset buttons. "
    "Use inline CSS and JavaScript. Fit phone screens.",
    check=(
        "Click Double. Confirm 4 servings, 300 g flour and 400 ml milk. "
        "Click Double again. Confirm 8 servings, 600 g flour and 800 ml milk. "
        "Click Reset and confirm the original quantities for 2 servings."
    ),
)
with Path("pancakes.html").open("x", encoding="utf-8") as file:
    file.write(page)
```

Inspect the generated code before opening `pancakes.html`. Try the same sequence yourself and check the layout on a phone. The file is created only if it doesn't already exist. If review stops, the next section explains how to find the saved run.

Asking for a **single HTML page** or **single HTML file** selects the browser path. You can also set `format="html"` explicitly. Set `format="text"` to request source code as plain text without launching Chromium.

### How a page gets built

With the default budget and no attachments, Myrmia looks for calculations it can assign separately. One author may handle the recipe. A music app might need separate workers for sound generation and WAV export.

Each worker uses the selected model in a separate conversation. The planner defines what each function takes and returns. A reviewer checks the code. Myrmia then combines the functions with the page and tests it in Chromium. A failed test can trigger [targeted repairs](checks.md#keep-working-behavior-during-repairs).

With fewer than 12 calls or with attachments, Myrmia requests design and behavior notes if the budget allows. Otherwise one author builds the page. `plan=False` skips the split and keeps browser testing.

### Use a dataset in the page

Pass `page_data` when the browser needs a complete dataset and the model only needs its shape. Describe field order, units and any known answers in the prompt. For example, pass `page_data={"measurements": [[0, 15], [1, 18]]}` and ask for an interactive plot of `window.measurements` with rows of day number and temperature in Celsius. See the [earthquake example](gallery.md#try-automatic-planning) for a full experiment.

Use up to 16 JavaScript identifiers and 8 MB of serialized JSON. Avoid browser globals and names starting with `_` or `on`. Use this option without `files`. The client records the data in local state and embeds it in every HTML version. Planning, generation and repair prompts receive the variable names. **Review can expose values** to the selected worker through page text, browser observations and download previews. Share a page only if you can share all of its inputs.

## Handle limits and failures

By default, you have 16 calls and 10 minutes. Flash and text planning calls count toward the limit and run before the timer starts. Text requires at least two calls and a browser test at least three. Allow more for long documents, tools and repairs. Set `max_calls=None` or `deadline=None` to remove a limit.

If a plan is unreadable, Myrmia can try the original task with review. A failed planning request or invalid input can raise `ValueError` before a run starts. If review stops without an accepted answer, catch `myrmia.PromptError`. Use `error.status` to inspect the outcome and `client.run(error.run_id)` to [reopen the job](python.md).

Only one process can manage a state directory. If the board is running separately, stop it or use another `state_dir`. Keep stored prompts, files and results private.

## Plug into an existing chat client

Start `myrmia chat-server` in a terminal. Use the base URL `http://127.0.0.1:8378/v1` and model ID `myrmia` in a local client. Try this in a second terminal.

```sh
curl -s http://127.0.0.1:8378/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"myrmia","messages":[{"role":"user","content":"Return only the uppercase initials of Botanical Atlas. Omit punctuation."}]}'
```

Read `choices[0].message.content`. The client should allow time for several calls. The endpoint supports `GET /v1/models` and a small subset of Chat Completions. Send text messages in order with the final user message last. A multi-turn conversation is rendered into one text prompt. Its role labels are context, without separate system-message enforcement. The rendered prompt must fit 16,000 characters. The service accepts `stream=false` and rejects unsupported parameters, tools, media and streaming. Send the complete history with each request. A failed review returns HTTP 502 with the run ID.

Use this unauthenticated loopback endpoint on a trusted computer. Any local process can submit requests. Only the server operator can choose the worker and allow paid calls. The limits apply per request. Use Ctrl+C to stop serving.
