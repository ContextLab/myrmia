# Local allocation study

Use the [predeclared protocol](../../plans/allocation/next-phase.md) and [results](../../plans/allocation/spending/README.md). Keep the original `.benchmarks/spending` private. A new experiment needs a separate empty working directory. Never resume into a populated capture path.

* `machines.py` and `study.py` capture host identity, freeze the author packets, start a fresh single-slot server for each assignment and call the ordinary Client. The archived scripts in the private directory retain their original hashes. The repository copies have been formatted for readability and add disk and SHA-256 checks before each launch. They require the frozen binaries to reproduce the configuration. The original server was replaced during this study.
* `checkers.py` uses the repository's historical replay helpers to build isolated checker inputs. Only the checker is called live. These are diagnostic copies of earlier replies.
* `controls.py` exercises the direct loop and ordinary project access on disjoint fixtures. `qasper.py` exposes one question and the complete supplied text to each arm. `verify_papers.py` uses the pinned native evaluator on development copies only. No validation answers enter the model loop. The repository launcher now stops after the controls regardless of retrieval success because the frozen temperature and output settings differ. The original access check also failed.
* `audit.py` checks submissions and can prepare blinded packets. `report.py`, `run.html` and `diagnostics.html` build a private, offline walkthrough. `browser.py` verifies the displayed messages, downloaded records and outcomes with Playwright.

## Recheck the evidence locally

From the checkout with Python 3.12 and the original local captures, run the following. Report generation reads the captures and refreshes only the derived HTML. Use the project's browser environment for the last command.

```sh
export PYTHONPATH="$PWD/.benchmarks/spending/candidate:$PWD"
cd .benchmarks/spending
python3.12 ../../benchmarks/spending/audit.py
python3.12 ../../benchmarks/spending/summarize.py > /tmp/myrmia-observations.json
python3.12 ../../benchmarks/spending/pressure.py > /tmp/myrmia-pressure.json
python3.12 ../../benchmarks/spending/diagnose.py > /tmp/myrmia-checkers.json
python3.12 ../../benchmarks/spending/report.py
python3.12 ../../benchmarks/spending/browser.py
```

## Reproduction requirements

For a separately budgeted run, copy the scripts, rules and direct prompt into a new private working directory. Archive the baseline under `base/` with `myrmia` and `benchmarks/twenty`, and the tested product under `candidate/myrmia`. Keep the repository root on the module search path after the baseline for replay tests. Provide the approved plan as `next-phase.md`, the two independent manifests as `text.json` and `project.json`, and the verified v0.3 archive as `qasper.tgz`. Extract the two source files locally. Check the evaluator commit, license and script hashes against the sample manifest before loading any downloaded code. Preserve that revision's GitHub commit response as `evaluator-version.json` and the license as `eval-license`.

The launcher targets the recorded local Ollama installation and LM Studio GGUF file. Verify local paths, identities, actual free space and the available time before starting. Run `python3.12 machines.py`, `python3.12 study.py freeze`, then `python3.12 study.py baseline`. Check the first windows and receipt coverage. Only after the implementation gates and a per-window identity check against the original hashes, use `python3.12 study.py paired`. Run checker and access diagnostics separately with `python3.12 checkers.py` and `python3.12 controls.py`. Never run two servers together. Keep unmatched, blocked or invalidated runs in the record. A frozen sample can be used for regression only.


## Later document schedule

Keep the archived product first on the path above when reproducing the original pressure results. To evaluate the current scheduler separately from the repository root, use `PYTHONPATH="$PWD" python3.12 benchmarks/spending/tree_time.py`. It reads the four frozen first-reader traces, checks measured allowances using the original remaining time, reconstructs dependencies from the tasks and compares schedules with exhaustive unit-duration results. No inference. The [follow-up](../../plans/allocation/tree-results/README.md) describes the new diagnostic.

## Recheck the local transport independently

The [two synthetic probes](../../plans/allocation/paper-access.md) use the installed macOS llama-server and Llama 3.2 3B, pinned by SHA-256. Only the isolated observer needs psutil 7.2.2. Start in the repository root. Use a new private directory below the ignored `.benchmarks` directory. Run these once per reviewed freeze with no concurrent measured inference.

```sh
python3.12 -m venv .benchmarks/observer
.benchmarks/observer/bin/python -m pip install psutil==7.2.2
.benchmarks/observer/bin/python -m unittest tests.test_paper_transport tests.test_qasper
.benchmarks/observer/bin/python -m benchmarks.spending.probe_transport freeze .benchmarks/transport-trial
.benchmarks/observer/bin/python -m benchmarks.spending.probe_transport run .benchmarks/transport-trial
```

Check `complete.json` or `stop.json`, the raw wire records and `server.log`. A partial directory is an incomplete attempt. The observer inspects only its child process's listeners. This control does not open benchmark questions, compare retrieval or change the historical blocked pilot.

## Compare scripted access without a server

For the historical protocol use revision `e5b2a02` and its original captures together. For fresh offline runs use the current revision throughout. The [new Client measurements](../../plans/allocation/role-errors-client.json) include the writer correction. The guarded and unguarded controls still compare all Direct fields with the [original baseline](../../plans/allocation/scripted-access-results.json). See [the differences](../../plans/allocation/role-errors.md). Do not combine historical captures and current code or infer parity from these controls.

In the current protocol a mixed question and source read stops without executing either action. Use `--legacy` only for the fixed project history comparison below. The output records which grammar ran.

From the repository root, run the observation and guard controls in a new directory. The prompts, replies, traces and source views stay local. This simulation replaces HTTP and the Client transport slot, uses no hosted model and cannot authorize a scored benchmark.

```sh
mkdir -p .benchmarks
python3 -m unittest tests.test_scripted_access tests.test_paper_transport
python3 -m benchmarks.spending.scripted_access .benchmarks/access-current
```

[Why the comparison stopped](../../plans/allocation/scripted-access-results.md) explains the generation settings, recorded messages and remaining checks. A refused generation remains in the proposed requests with a stop reason. Inspect the separate simulated sends for what actually went through. Never reuse a directory or count a replay as an independent attempt.

## Measure discarded project history

Use the same isolated observer, pinned server and model as the two transport probes. The original measurement uses the archived corrected spacing run. To reproduce it, start with a fresh scripted access archive at the reviewed revision. Keep both directories private. The first argument after the action is the scripted archive and the second is a new local measurement directory.

```sh
python3 -m benchmarks.spending.scripted_access .benchmarks/access-check --legacy
.benchmarks/observer/bin/python -m unittest tests.test_project_fit
.benchmarks/observer/bin/python -m benchmarks.spending.project_fit freeze .benchmarks/access-check .benchmarks/fit
.benchmarks/observer/bin/python -m benchmarks.spending.project_fit run .benchmarks/access-check .benchmarks/fit
```

The [protocol](../../plans/allocation/project-token-fit.md) compares each observed exchange with the same history before eviction. The tool validates the archived observations against the published scripted results. It generates three additional offline captures with spaced JSON, freezes the input hashes, then uses the local template and tokenizer to write `counts.json`. No message is sent to a generation endpoint. A successful command establishes that the measurement finished. Inspect the fit and evidence columns separately. Treat the cumulative histories as hypothetical.

## Repeat the offline history test

Use an empty destination. The [measured project control](../../plans/allocation/measured-access-results/README.md) uses a synthetic template and synthetic token lists. It checks drafted instructions, every exchange, the checker’s extra read, usage bounds and a missing-read failure. The comparison against archived template requests was a separate audit.

```sh
python3 -m unittest tests.test_project_tokens tests.test_project_fit
python3 -m benchmarks.spending.measured_access .benchmarks/measured-project
```

## Check scripted exchanges on the local service

**Historical live commands only.** Both this and the following live procedure describe the previous protocol, last compatible at `e5b2a02`. The original live runs used `7dea39f` for metadata and `e387e62` for autonomous access. Keep each revision with its own captures. Current offline tests still run. Current live validation requires a separate freeze and a new measured baseline before either comparison can proceed. The old hash checks remain in force.

The [metadata protocol](../../plans/allocation/checked-project-access.md) requires the original private access and fit captures, their exact hashes, the pinned CPU service and a fresh output directory. Run from the repository root on a clean revision. The script checks live token counts, process identity, leases and receipt validation. It supplies scripted replies. No model answers are generated. Preserve a stop record if any check fails.

```sh
python3 -m unittest tests.test_checked_access
.benchmarks/observer/bin/python -m benchmarks.spending.checked_access freeze .benchmarks/access-check .benchmarks/fit .benchmarks/checked
.benchmarks/observer/bin/python -m benchmarks.spending.checked_access run .benchmarks/access-check .benchmarks/fit .benchmarks/checked
```

## Compare unassisted access to a synthetic field log (historical revision only)

Use the [autonomous protocol](../../plans/allocation/autonomous-access.md) only after validating the scripted controls. This local experiment starts a fresh service for each assignment and **generates real answers**. It requires the reviewed private opening views, matching software and resources. Reserve up to 20 minutes. The first command below runs offline tests only.

```sh
python3 -m unittest tests.test_autonomous_access
.benchmarks/observer/bin/python -m benchmarks.spending.autonomous_access freeze .benchmarks/checked .benchmarks/field
.benchmarks/observer/bin/python -m benchmarks.spending.autonomous_access run .benchmarks/checked .benchmarks/field
```

Inspect stop.json first if present. Preserve all partial observations. A completed pair records transport and outcomes, including wrong answers. Grade support, reopening and recovery independently from the actual model-facing inputs in each case. This is a development control. It never starts the QASPER pilot.

## Compare consent prompts

The [paired protocol](../../plans/allocation/choices/README.md) uses ordinary local callers on two archived commits. The [runner](../choices.py) records a single first attempt per assignment. It accepts only a separately adjudicated continuation. Keep all raw captures in a new private directory. Run the offline checks with `python3 -m unittest tests.test_choices tests.test_decisions`.

The [completed diagnostic](../../plans/allocation/choices/results/README.md) is closed. Run `python3 -m benchmarks.choices_report` for the offline audit. The following instructions document the archived procedure.

For the live diagnostic use the committed candidate and a clean checkout, the frozen local service and the specified case order. Run `python3 -I benchmarks/choices.py .benchmarks/choices-run 1 start`. For a pending decision give a fresh evaluator only the printed JSON and the adjudication rules. Return its one ruling using the same directory and number with `approve`, `answer` or `stop` in place of `start`, adding `--finding` and the evaluator's explanation. No evaluator text is sent to the model. A stop with no pending item closes automatically. Proceed to the next numbered entry only after `done.json`. Interrupted runs stay incomplete. Never use these scenarios as independent cases again.

## Fast service after three tool calls

Run `python3 -m benchmarks.spending.dispatch_room` from the checkout for an offline [delay sweep](../../plans/allocation/dispatch-room.md). Each JSON line gives delay, whether borrowing was enabled, full allowance and time remaining before the injected delay in seconds, actual sends, unused calls and cancelled intents. This diagnostic imports scripted test fixtures. Run it outside the timed test suite.

## Compare project guides without generating answers

The [compact guide protocol](../../plans/allocation/compact-access.md) uses one local synthetic log and programmed actions. It compares the old instructions with the experimental guide and the repaired previews. The product default remains unchanged. Run the offline tests from the repository root with Python 3.12.

```sh
python3 -m unittest tests.test_compact_access tests.test_checked_access tests.test_autonomous_access
```

The metadata step requires the pinned server, model and psutil version in the [service setup](../../plans/allocation/paper-access.md). Start from a clean reviewed revision. Choose a new private directory. The first command runs the scripted comparisons offline and saves the source, message and code hashes. Inspect the freeze before running the second command. Leave the machine free of competing workloads.

```sh
export MYRMIA_OPENJEV=off
python3 -m benchmarks.spending.compact_access freeze .benchmarks/guide-control
python3 -m benchmarks.spending.compact_access run .benchmarks/guide-control
```

The service supplies metadata, template formatting and tokenization only. The observer returns the scripted replies, including a planner reply that lacks required fields and triggers the ordinary fallback. Compare `results.json` with `freeze.json`. For each path, inspect `case.json` and `history.json` for messages, read receipts, sample positions, rendered input tokens, caller limits and effective limits. Each fake response charges one simulated completion token. Count no generated tokens. Inspect `server.log` for unexpected inference. The four negative cases must reject an approval that omits a necessary read. A recorded failure stops the batch. Keep the partial evidence and do not restart into that folder. No benchmark question or answer key is needed.

This command covers the scripted comparison only. The shared workflow and verification functions accept a separate source and question. The archived `autonomous_access` entry point still uses Bay and its original opening hashes. Leave that attempt closed. The [independent protocol](#independent-access-protocol) has its own opening checks, deadlines and dispatch review.

## Replay the guide comparison

The [guide measurements](../../plans/allocation/compact-access-results/README.md) are complete. Open the [walkthrough](../../plans/allocation/compact-access-results/walkthrough.html) locally or run `python3 -m benchmarks.spending.guide_report` to verify the public trace offline. The script checks the stored inputs, outputs and accounting without model calls.

To verify the export against the original private folder, pass that folder to `python3 -m benchmarks.spending.guide_report` as the only argument. It reads the fixed freeze and existing captures, uses the public page as the template and creates `guide-copy.html` exclusively in the current directory. Compare that file byte for byte with the published page. It cannot recreate private originals from public data. Keep the original trial closed.

## Independent access protocol

**Closed.** [Willow Street results](../../plans/allocation/independent-access-results/README.md) and the [local walkthrough](../../plans/allocation/independent-access-results/walkthrough.html) preserve the unsuccessful trial. Run `python3 -m benchmarks.spending.independent_report` for offline verification. With the 407 original private files, pass the study root as the only argument to write a new `willow-copy.html` in the working directory using the public page as template. Compare the bytes with the published file. This verifies the capture digest and rechecks raw service, guard, caller and tool records. No model is contacted. Keep all raw captures private.

The historical commands below document the frozen attempt. The subsequent [handoff fix](../../plans/allocation/independent-closure.md) leaves the first launch strict. Only after clean shutdown and reconciliation may the next prelaunch bind wait on EADDRINUSE, for at most 45 seconds within the arm deadline. A successful bind is still required. The change was tested on disposable sockets.

The [independent study](../../plans/allocation/independent-access.md) separates a one-time non-send check from the later one-time live comparison. The default build refuses both. The experiment requires the clean, reviewed candidate, pinned local server and Python environment, the registered original files and independent approval of each freeze. Only `inputs/question.txt` and `inputs/log.txt` enter the workflows. The key stays outside `inputs`. The study directory holds private absolute paths and raw traces. Keep it out of version control. Do not repeat either batch.

Run the offline tests with `python3 -m unittest tests.test_independent_access`. These use a different synthetic log. The opening gate exercises the real lease, records the proposed call, checks both measurements and stops at the dispatch boundary. The following commands document separate steps. Inspect each freeze before the matching execution. Wait for the source, code and opening reviews at the points in the plan.

```sh
export MYRMIA_OPENJEV=off
python3 -m benchmarks.spending.access_trial freeze-opening "$study"
python3 -m benchmarks.spending.access_trial opening "$study"
```

After a clean independent review of the exact opening, create the live freeze on the same build. Compare both arm signatures including service-added headers before allowing any generation. The last command enables local inference and takes up to 20 minutes plus the file checks.

```sh
python3 -m benchmarks.spending.access_trial freeze-trial "$study"
python3 -m benchmarks.spending.access_trial trial "$study"
```

The original files and registration, both private freeze files and raw attempts are separate. Preserve `stop.json`, all partial files and the unstarted assignment on failure. Never send model traffic from a scoring script. Restore the default guide on closure.
