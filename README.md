> [!IMPORTANT]
> **Sippy is in the brainstorming phase. The product does not exist yet.** The walkthrough, commands, and screenshots below show the proposed experience. [Help shape Sippy in issue #1](https://github.com/ContextLab/sippy/issues/1) or [read the contributing guide](CONTRIBUTING.md).

<img src="docs/assets/sippy.svg" width="128" height="128" alt="Sippy, a smiling bubble tea with three tapioca pearls connected in a task tree">

# Sippy

Give an AI agent a job, a way to check its work, and a spending limit. Sippy routes the job to a local model or a hosted worker. That worker can finish it in one pass, ask for a hint, or delegate pieces that can be checked independently. You get the finished artifact and the evidence that it passed. If the run gets stuck, you get the work so far, the failed check or blocker, and what it would take to continue.

- **Put idle hardware to work.** Run entirely on your laptop, add a GPU server, or use hosted workers. Set a $0 cloud budget for a local job. Track GPU time and queue delays separately from API spend.
- **Set one budget for the whole job.** Before dispatch, Sippy reserves enough for the chosen route, including fallback and final verification. Sibling tasks draw from the same limit. A hard cash cap rules out workers whose maximum charge is unknown.
- **Buy help where it counts.** A worker can ask a specialist one focused question, hand over a difficult step, or split independent work. One owner puts the pieces together and runs your original check on the assembled result.
- **See what each worker is doing.** Open a card on the local board to inspect its inputs, output, latest check, and reserved and spent budget. Leave guidance or halt a task and its descendants.

## Quick start · merge two instrument exports

One instrument timestamps events in seconds and another in milliseconds. You want one CSV in time order. The two-row example below makes a units mix-up easy to spot.

**1. Connect a local worker.** In the local board’s **Workers** view, add your running Ollama or LM Studio endpoint. Pick a discovered model, review the cost shown for its capability test, and run the test. Its dated result tells you which features work for that model on that endpoint.

**2. Give Sippy a small job with a check.** Create the two inputs in an empty directory.

```sh
printf 'event,time_s\nA,2\n' > seconds.csv
printf 'event,time_ms\nB,1500\n' > milliseconds.csv
```

Submit the two files through the board or use the proposed CLI below. The budget allows local compute and caps cloud spend at zero.

```sh
sippy submit "Merge the instrument exports into report.csv in chronological order" \
  --input seconds.csv --input milliseconds.csv \
  --check "The columns are event,time_ms and the rows are B,1500 then A,2000" \
  --cloud-budget 0 --deadline 10m --max-calls 8
```

**3. Inspect the result.** Open the run on the board, or pass the run ID printed by `submit` to `sippy status` and `sippy artifacts`. In a successful run, the artifacts include this report and the check result for that exact version.

```csv
event,time_ms
B,1500
A,2000
```

### Inside the run

In this split-route mockup, both CSV readers passed their individual checks. The assembled report still put A first. The owner keeps the root task open and sends the two offending rows back for repair.

![Run board mockup showing two completed readers, a blocked root task, and one local worker repairing the timestamps. Cloud spend is zero.](docs/assets/run-board.png)

Open the root card to see what changed. In the second mockup, the owner acknowledged a note about units, reran the original check, and published version 2. The failed version stays in the history.

![Task detail mockup comparing the failed A-before-B order in version 1 with the verified B-before-A order in version 2, with links to the report and its check.](docs/assets/acceptance-check.png)

Use **Guide** to leave a note. The owner acknowledges it and rechecks the work it affects. **Halt** immediately closes the selected branch to new work and prevents late results from being merged. The card shows **Halting** while running attempts are accounted for. A remote call already in flight may still incur a charge.

## Bring your workers

| Worker | How Sippy uses it |
| --- | --- |
| Ollama and LM Studio | Connect a local machine or a configured GPU server. Sippy manages the tool loop. The serving runtime handles Metal or CUDA, and models sharing a GPU share its capacity. |
| Hugging Face Inference Providers | Select and test a model/provider pair. Sippy manages the tool loop and checks whether the route fits your data and spending limits. |
| Claude Code, Codex, and Google Antigravity (`agy`) | Give the coding CLI a scoped job through its supported interface and collect its events and artifacts. Each adapter uses the account modes and workflows its provider permits. |

Edit model tiers in **Workers** to express your preferences. Sippy considers the tools a job requires, where its data may go, available capacity, and how each eligible worker has performed on similar jobs. A calling agent gets the same controls as the board through `submit`, `status`, `artifacts`, `guide`, and `halt`.

## Help shape Sippy

Have a task where a small local model does most of the work but sometimes needs help? Share a small example, what a correct result looks like, and what you would let the run spend. [Contributing guide](CONTRIBUTING.md) · [Design discussion](https://github.com/ContextLab/sippy/issues/1) · [MIT license](LICENSE)
