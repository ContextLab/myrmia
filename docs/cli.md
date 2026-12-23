# Command line

Use `python3 -m myrmia` from the checkout, or install with `python3 -m pip install -e .` in a virtual environment for the `myrmia` command.

To inspect a saved submission, [walk through its calls on the board](board.md#walk-through-a-submission). Start with the original request and follow the messages, tool results and decisions in order.

```sh
python3 -m myrmia demo feedback
python3 -m myrmia status
python3 -m myrmia workers list
python3 -m myrmia submit --help
```

Run `myrmia openjev status` to check support for the [local planning helper](routing.md#openjev-flash). Use `myrmia openjev install` to download it ahead of time.

Use `myrmia ask "Your question"` to print a reviewed answer. Add `--input notes.txt` for a text file or `--project study` for an entire [project folder](prompt.md#give-it-a-project-folder). Keep the state directory outside the project. To enforce a single reported model ID, combine `--worker WORKER_ID` and `--sole-model` on `ask`. Use `myrmia trace` to list local submissions, including failed drafts. Run `myrmia trace SUBMISSION_ID` or `myrmia trace RUN_ID` to inspect the private JSON history. Use the same state directory for each command. `myrmia chat-server` runs the [local chat endpoint](prompt.md#plug-into-an-existing-chat-client). Both commands accept `--worker`, `--no-plan`, `--max-calls`, `--deadline` and `--allow-cloud`.

[Feedback triage](board.md#inside-feedback-triage) ranks fixes by the number of users affected. The 14-call offline example uses Python for every task. Add `--workers lmstudio` or `--workers ollama` to classify the reviews and tickets with the first chat model discovered on that service. Python handles extraction, merging and ranking.

Use `myrmia submit "Combine counts" --plan plan.json --wait` for a trusted task tree of your own. The [delegation example](tutorials.md#2-delegate-the-site-counts) builds the same plan structure in Python.

For cloud workers, choose `--source existing` for a shared Keychain item, `keychain` for a Myrmia item or `env` for the environment. Use `python3 -m myrmia keys set --provider openai` to enter a new key at a hidden prompt, adding `--replace` to rotate it. For example, with an existing shared item, replace MODEL_ID with a discovered chat model. The last two commands authorize provider charges.

```sh
python3 -m myrmia keys list
python3 -m myrmia workers discover --provider openai --source existing
python3 -m myrmia workers add --id cloud-chat --provider openai --source existing --model MODEL_ID
python3 -m myrmia workers test --id cloud-chat --allow-cloud
python3 -m myrmia submit "Draft a two-line welcome" --worker cloud-chat --allow-cloud \
  --check "Exactly two lines" --deadline 2m --max-calls 2 --wait
```

When a CLI worker has a fixed `--cost`, a checked submission uses that amount for each call, including review and follow-up calls. The original `--cloud-budget` stays in force when calls are extended. For instance, a worker priced at $0.01 per call needs at least $0.02 to write and review an answer. This accounting relies on the registered price. Provider billing with unknown charges still requires explicit authorization.

For a job with an executable check, replace WORKER_ID with the ID from `workers list`. In a fresh directory, create two input files and submit the job.

```sh
printf 'event,time_s\nA,2\n' > seconds.csv
printf 'event,time_ms\nB,1500\n' > milliseconds.csv
python3 -m myrmia submit "Merge both inputs into report.csv in chronological order with event,time_ms columns" \
  --worker WORKER_ID --input seconds.csv --input milliseconds.csv \
  --check-cmd "printf 'event,time_ms\\nB,1500\\nA,2000\\n' | diff - report.csv" \
  --cloud-budget 0 --deadline 10m --max-calls 8 --wait
```

For unlimited calls use `--unlimited-calls` in place of `--max-calls`. Omit `--deadline` for no deadline. A plain submission with a pinned chat worker and UTF-8 inputs uses the same automatic document planning as the board. For `ask` and reviewed chat submissions, reading the text files counts toward the deadline. Check `myrmia trace` for requests that expired before the first model call. Explicit CLI plans and shell checks retain their own workspace and input rules.

## Save one text file

Use a new state directory or an existing private one. The example assumes you have saved a local chat worker called **local** in that state. To register one, replace MODEL_ID with your installed Ollama model name in the first command. Omit that command if the worker is already saved.

```sh
myrmia --state-dir state workers add --id local --kind openai --endpoint http://127.0.0.1:11434/v1 --model MODEL_ID --cost 0
myrmia --state-dir state ask 'Save status.txt with the color blue.' --queue --worker local --sole-model
```

The second command plans the work and prints a run ID if intake succeeds. Keep the default automatic format. Blocking `ask` returns text. For sources in a directory, add `--project inputs` with just the intended files in `inputs/`.

For [individual text attachments](prompt.md#ask-for-a-named-text-file), start with the new name and use one `--input` per source. From a folder containing a UTF-8 file called `paint.txt` with the color, try

```sh
myrmia --state-dir state ask 'Write result.txt with the color from paint.txt.' --queue --worker local --sole-model --input paint.txt
```

Use `result.txt` as the expected target for this request. Large documents may require a higher `--max-calls` value for the readers and merges.

Replace RUN_ID below. Run the inspection commands even if waiting reports a stop.

```sh
myrmia --state-dir state wait RUN_ID
myrmia --state-dir state results RUN_ID
myrmia --state-dir state trace RUN_ID
```

In the results listing look for an item with the exact requested `target` and status `published`. Its `path` is the full storage reference for that version. Open the bytes in [Python](python.md#save-one-text-file) or use [the board](board.md#find-the-delivered-files). If intake failed, use the submission ID with `trace` and `results` and skip `wait`. If you lost the ID, `myrmia --state-dir state trace` lists submissions. A rejected attachment can leave a saved error without a run or any model calls.

If the board shows zero runs, open **Runs** and then **Inspect submissions and drafts** to find an intake error. A missing file can stop a request before Myrmia assigns a call limit. In that case there is no remaining count. Keep the submission ID to inspect the original error.

## Confirm delivery before planning

For the [optional delivery question](prompt.md#confirm-the-destinations-before-planning), use the same saved worker and state as above.

```sh
myrmia --state-dir state ask 'Save the color blue in Front desk.txt.' --queue --worker local --sole-model --confirm-delivery
```

Expect a nonzero exit and a question. No run exists yet. Read the original request, check the names, then substitute the displayed submission and question IDs. If a standalone board owns this state, stop it first. Choose just one reply.

```sh
myrmia --state-dir state respond SUBMISSION_ID QUESTION_ID '["Front desk.txt"]' --delivery
```

For a text answer instead, replace the JSON list with `'[]'`. To decline, use `myrmia --state-dir state respond SUBMISSION_ID QUESTION_ID "Stop here" --deny`. No run starts on denial. A valid choice consumes the question. If planning succeeds, use the printed run ID with `wait`, `results` and `trace`. If it stops during planning, read `trace SUBMISSION_ID`. An invalid path leaves the question open. The original deadline continues. Reopen a pending question with `myrmia --state-dir state trace SUBMISSION_ID`.

## Save a set of files

To request [several new text files](python.md#request-several-files), use a chat worker with native tools. For example, put `orders.csv` in `inputs/` and substitute your saved worker ID. Use the ID printed by the first command in both following commands.

```sh
myrmia ask 'Use orders.csv to calculate totals by region. Write report.md and tables/totals.csv.' --project inputs --worker WORKER_ID --queue
myrmia wait RUN_ID
myrmia results RUN_ID
```

For `ask` and linked reviewed jobs, use `myrmia results RUN_ID` to see the current publication. Use the submission ID printed on an intake failure if no run exists. Explicit plans, shell checks such as the one above, offline demos and some older runs have no linked submission. Use `myrmia artifacts RUN_ID` for their full file inventory. This can include incomplete work.

`submit` queues work. With `--wait` it also drives the controller if no server is running. Use `status RUN_ID`, `artifacts RUN_ID`, `guide RUN_ID --note "…"` or `halt RUN_ID`. Both guide and halt accept `--task TASK_ID`. Guidance goes into the next prompt and can reopen completed local work within its original limits. On linked runs, the CLI and board both check root guidance against the requested output. If a revision and its checks cannot fit, Myrmia leaves the publication in place. Scripted workers acknowledge notes but follow their fixed script. Halt blocks further dispatch and publication. Already running calls may finish and incur charges.

When `submit --wait` drives its own local controller, it waits for finished workers to release their calls before reporting success. A cleanup timeout can leave a completed result. Use the printed run ID to inspect status and files before submitting anything again. The wait limit covers the controller loop and cleanup wait. A scheduler step and executor shutdown can take longer. A separate running server handles its own workers.

## Answer a stopped run

Read the question printed by `myrmia wait RUN_ID` or reopen it with `myrmia trace RUN_ID`. Check the task scope and version. Replace both IDs in **one** of the following commands, then run `myrmia wait RUN_ID` after a positive reply.

```sh
myrmia respond RUN_ID QUESTION_ID 'Use the fiscal year ending June 30.'
myrmia respond RUN_ID QUESTION_ID 'Monthly totals are fine.' --approve
myrmia respond RUN_ID QUESTION_ID 'Summarize by month.' --revise
myrmia respond RUN_ID QUESTION_ID 'Keep the rows separate.' --deny
```

Approval reasons stay in the local trace. A revised brief goes to the worker. Declining ends the run. Responding grants no more calls or time. If the allowance expired, use a separate [extension](#command-reference) without a note, then answer the same ID. See [decision rules](prompt.md#when-a-worker-asks-you).

## Command reference

Use `myrmia resume RUN_ID --additional-calls 4 --deadline 2m --preview` for a read-only projection. This prints both ceilings and the estimated expiry for a linked run. It does not evaluate revision instructions, recover interrupted work or reserve the limits. The controller rechecks eligibility and unfinished calls when you apply. Omit `--preview` only when ready to grant the allowance. For unlimited calls use `--unlimited` in place of `--additional-calls N`. Use `--untimed` in place of `--deadline DURATION` to remove the deadline. The [Python example](python.md#preview-a-continuation) explains the arithmetic.

Use `myrmia --state-dir PATH COMMAND` to select a state directory. Each subcommand accepts `--help`.

| Command | Options and behavior |
| --- | --- |
| `ask PROMPT --queue` | Plan and print a Run ID. Use `wait RUN_ID` to drive just this run under the same limits. |
| `trace [ID]` | List submissions or print a private trace including pending questions, saved versions, calls and checks. |
| `respond RUN_ID QUESTION_ID REPLY` | Answer a clarification. Add `--approve` for permission, `--revise` for a changed brief or `--deny` to decline. Use `wait` again after answering. |
| `resume RUN_ID --additional-calls N --deadline DURATION` | Replace unused calls and set a deadline from confirmation. Use `--preview` to inspect without continuing. Pending questions stay open. For a changed request use `--note TEXT` on a stopped run without a pending question. Cloud work requires `--allow-cloud`. |
| `serve` | `--host` accepts localhost or 127.0.0.1. `--port` defaults to 8377. |
| `demo [feedback]` | Rank customer issues. Uses offline Python workers and an 18-call limit. Specify `--max-calls` to change it. `--workers auto` tries local models first. |
| `demo merge-csv` | `--workers scripted` is offline. Alternatives are `auto`, `lmstudio` and `ollama`. The demo waits and defaults to eight calls. |
| `submit GOAL` | `--worker ID`, repeated `--input PATH`, `--check TEXT`, `--check-cmd COMMAND` or `--plan JSON_PATH`. Use a trusted command or plan only. |
| Run limits | `--max-calls N` or `--unlimited-calls`, `--deadline DURATION`, `--cloud-budget USD` or `--allow-cloud` for a single pinned provider. `--wait` and `--timeout SECONDS` control inline execution. An inline controller timeout can fail a run. |
| `ask PROMPT --worker ID --sole-model --project DIR --project-tokenizer llama.cpp` | [Measure local text exchanges](prompt.md#count-project-tokens-locally) for a project folder. |
| `results KEY` | Show recorded items and the current root publication for a submission or linked run ID. Use `--candidates` to list saved root versions separately. |
| `status [RUN_ID]`, `artifacts RUN_ID` | Inspect run history, task state and all run files, including inputs and intermediate versions. |
| `guide RUN_ID --note TEXT`, `halt RUN_ID` | Optionally scope to `--task ID`. Use the board or Python to continue a stopped run or reauthorize remote work. |
| `keys list`, `keys set` | Save a Keychain item interactively with `--provider ID` and optional `--replace`. |
| `workers list`, `workers discover` | Discovery accepts `--endpoint URL` (default LM Studio), or `--provider ID --source existing`. Alternatives are `env` and `keychain`. |
| `workers add` | Set `--id`, `--model`, optional `--name`, `--tier` and `--disabled`. For local workers set `--endpoint` and `--cost 0`. For hosted workers set provider and source. |
| `workers enable --id ID` | Add `--disabled` to disable. |
| `workers test --id ID` | Authorize remote tests with `--allow-cloud`. |

Advanced local worker options include `--kind openai`, `scripted` or `cli`, `--capabilities` (comma separated), and `--cmd-template`. The CLI adapter uses `{prompt}`, `{prompt_file}` and `{workspace}` substitutions. The external program controls its own tools and permissions. Only run trusted programs. Use the [Python API](python.md) for custom callbacks and [Workers](workers.md) for SSH setup.
