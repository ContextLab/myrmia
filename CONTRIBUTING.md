# Contributing to Myrmia

Start with the [task harness](docs/harness.md#task-harness), the [document harness](docs/harness.md#document-harness) and [issue #1](https://github.com/ContextLab/myrmia/issues/1). The [review](https://github.com/ContextLab/myrmia/issues/1#issuecomment-7629720303) and [design proposal](https://github.com/ContextLab/myrmia/issues/1#issuecomment-7629931218) explain why the owner checks the assembled result.

Choose a fixture that exercises your change. [Feedback triage](docs/board.md#inside-feedback-triage) checks classification and aggregation separately. The [book collection](examples/books.py) tests whether a worker can retrieve evidence lost during repeated summarization. For delegation changes, compute the [same answer directly](examples/custom_worker.py) and [with two readers](examples/tree.py). Keep the final check the same when comparing costs.

## Develop locally

Use Python 3.10 or newer on macOS or Linux. The commands below run from a checkout without API keys, a JavaScript build or a package installation. Keep development runs separate from your personal queue.

```sh
export MYRMIA_STATE="$(mktemp -d)"
python3 -m unittest discover -v
python3 -m myrmia demo feedback
python3 -m myrmia serve
```

Open [the board](http://127.0.0.1:8377/#board). For visual changes, compare the board and task detail at 1120 × 740 and at phone width against the [design references](docs/assets).

- Choose **Watch live demo**. Follow the shared digest from both classification tasks. Download `priorities.txt` and confirm that sync ranks first with 60 of 120 users.
- Under **New run → Instrument timeline**, submit guidance during repair, reload the task link and check that the links open the correct versions. Try the three-call limit and resume the stopped run.
- Start a fresh run to test **Halt**. Include an offline regression test for controller changes.

For automated browser checks, install Playwright in a development environment and run the optional test. It uses a temporary state directory and exercises cloud consent, agent-driven Chromium checks, download inspection and the manual fallback with simulated model responses. Keep provider tests offline and use dummy credentials.

```sh
python3 -m pip install playwright
python3 -m playwright install chromium
python3 -m tests.browser
python3 -m tests.project_browser
python3 -m tests.complete_browser
python3 -m tests.evidence_browser
python3 -m tests.paged_browser
```

Keep the two modules sent over SSH compatible with stock Python 3.6. Use `python3 -m unittest tests.test_registry tests.test_models` for offline fixtures. When updating the pinned Ollama version, check the official Linux amd64 archive digest and run setup twice on an authorized test host with an unused port. Verify the second pass reuses the model, the worker returns exactly `OK` over SSH, and a small exact-file run passes. Avoid committing hostnames or credentials.

On a Mac where the Chromium test process fails at `MachPortRendezvousServer`
with bootstrap error 141, set `MYRMIA_TEST_SINGLE_PROCESS=1` for these offline
tests. Each page gets a fresh Chromium process. This setting applies only
to the test fixtures. It leaves the user’s browser, security settings and
the production validator unchanged.

See [development and release checks](docs/development.md) for the strict documentation build, installed-package tests and review checklist. Update the relevant example and its expected output in [tutorials](docs/tutorials.md) together. Run `python3 -m unittest tests.test_tutorials -v` to check the README and tutorial output. If you change either diagram, run the [documentation browser tests](tests/docs_browser.py) against the rebuilt HTML.

## Where things live

| Path | Responsibility |
| --- | --- |
| [myrmia/api.py](myrmia/api.py) | Public client, jobs, run handles and embedded board |
| [myrmia/documents.py](myrmia/documents.py) | [Document planning](docs/document-processing.md), overlap, bounded merges and source excerpts |
| [myrmia/library.py](myrmia/library.py) | Read-only access to original passages, accepted summaries and document outlines |
| [myrmia/ssh.py](myrmia/ssh.py) | OpenSSH aliases, password prompts and connection lifetime |
| [myrmia/planning.py](myrmia/planning.py) | Draft requests with bounded source access and validate suggested fields |
| [myrmia/project.py](myrmia/project.py) | Directory snapshots, file indexes, ranges and shared note operations |
| [myrmia/submission.py](myrmia/submission.py) | Intake, call history, linked planning budgets and worker context |
| [myrmia/browser.py](myrmia/browser.py) | Chromium actions, observations, file validation and agent evaluation |
| [myrmia/catalog.py](myrmia/catalog.py) and [myrmia/registry.py](myrmia/registry.py) | Live registry adapters, fit estimates and download checks |
| [myrmia/hardware.py](myrmia/hardware.py) and [myrmia/remote_setup.py](myrmia/remote_setup.py) | Host measurements and idempotent user-level installation over SSH |
| [myrmia/static/models.js](myrmia/static/models.js) | Live search, selection and installation progress |
| [myrmia/servers.py](myrmia/servers.py) | SSH forwarding and dedicated Hugging Face endpoints |
| [myrmia/review.py](myrmia/review.py) | Browser export hints and checks on tester-supplied evidence |
| [myrmia/runs.py](myrmia/runs.py) | Plan construction, task workspaces and run controls |
| [myrmia/controller.py](myrmia/controller.py) | Scheduling, verification, repair and restart |
| [myrmia/store.py](myrmia/store.py) | SQLite transactions, reservations, receipts, revisions and events |
| [myrmia/artifacts.py](myrmia/artifacts.py) | Input copies, versioned candidates, independent file comparison and publication |
| [myrmia/downloads.py](myrmia/downloads.py) | Named macOS downloads and Finder selection |
| [myrmia/cloud.py](myrmia/cloud.py) | Fixed provider endpoints, model discovery, Keychain and environment credential sources |
| [myrmia/workers](myrmia/workers) | Inference tool loop, scripted responders and coding CLI adapters |
| [myrmia/demo.py](myrmia/demo.py) | Demo selection and CSV repair exercise |
| [myrmia/feedback.py](myrmia/feedback.py) | Customer feedback data, classification tasks and independent checks |
| [examples](examples) and [docs](docs) | Runnable tutorials, guides, generated API reference and interactive diagrams |
| [benchmarks](benchmarks) | Local retrieval experiments and evidence scoring |
| [myrmia/board.py](myrmia/board.py) and [myrmia/static](myrmia/static) | Local HTTP API, event stream, browser actions, views and styles |
| [myrmia/cli.py](myrmia/cli.py) | Command-line entry point |
| [tests](tests) | Store concurrency and migration, controller lifecycle, walkthrough and adapter tests |

Restart the board after editing frontend assets. The server loads the UI and API together so a new form cannot silently use an older handler.

The browser subscribes to `/api/stream` and fetches `/api/projects` for the overview or `/api/state?run_id=…` for a run when the SQLite event ID changes. Persist state before emitting an event. Keep mutable browser forms outside the refreshed view. Escape dynamic text and serve assets locally. The Outfit fallback is the Latin variable font from `@fontsource-variable/outfit` 5.3.1, distributed under the [SIL Open Font License](myrmia/static/fonts/OFL.txt).

## Try a split

The CLI accepts a JSON plan. Give each child a unique ID, goal, input paths and check. A task may name further children or a `repair` specification. The scheduler waits for every child to pass before dispatching its owner. The owner receives the child files in its own workspace under `child-*.txt`. See [the CSV plan](myrmia/demo.py) for an executable example.

```json
{
  "root": {
    "id": "combine",
    "title": "Assemble a list",
    "goal": "Combine the child files in alphabetical order into list.txt.",
    "expected": {"name": "list.txt", "content": "A\nB\n"},
    "children": ["letters"]
  },
  "tasks": [
    {
      "id": "letters",
      "title": "Write letters",
      "goal": "Write B and A on separate lines in letters.txt.",
      "expected": {"name": "letters.txt", "content": "B\nA\n"}
    }
  ]
}
```

With an eligible worker configured, save this as `plan.json` and run `python3 -m myrmia submit "Sort letters" --plan plan.json --wait`. Set `worker` on individual tasks to pin their workers. Only run trusted plans. A plan can include executable commands.

## Propose a change

Open a pull request against `main`. Describe what a caller sees, how to reproduce it, and the tests you ran. Include a screenshot for visual changes. Keep personal model settings, generated state and session logs out of commits. Optional formatting tools are Ruff for Python and Prettier for the browser files.

For a routing experiment, share a small public fixture with a known answer, a budget, an interesting failure and a decision that could unblock it. Compare direct execution, a fallback and a single split against the same independent check. Include failed runs, interventions, total spend and elapsed time.

## Record a gallery example

Follow the [gallery instructions](docs/gallery.md) with a new output directory. Keep the raw runs private. Review the generated pages and every trace entry before including them in the docs. Remove private metadata and keep the generated HTML unchanged. Exclude any page with sensitive content or unsafe behavior.

The gallery reads curated snapshots from `docs/gallery.json`. Copy the model ID and prompt from `solo.json`, then arrange the recorded steps in order using the individual module responses and revision manifests. Use each step’s `title`, `note` and optional `text` for the handoff or observation. Label supplied templates, retries, manual guidance and incomplete reviews. Each version needs the exact HTML in `source`, the task ID, suite hash, checks and SHA-256 from the matching `*.checks.json` report, the call count and a short verdict. Label failed checks explicitly. Rerun the same checks on all versions before comparing.

Record the planner output separately from any supplied plan. Set `decision.route` to `split` for a nonempty list of accepted functions, `single` for an empty list or `fallback` for an invalid plan. Put the explanation in `decision.note`. Keep Prompt first and the decision second. The model’s prose can disagree with its function list, so verify the recorded assignments. Make clear which call counts include retries.

In `flow`, group simultaneous assignments in one row. Number nodes from zero in reading order. Each node has a label, state, commentary and a list of step indices. Set `parents` to earlier node indices for branches. The default is the previous row. Link a result by its exact `version` name. An optional `image` is the basename without extension of a Chromium capture in `docs/_static/gallery/`. Reuse the image name when two screenshots are byte-identical. Use Markdown in prose and set `code` on literal step output. Sphinx renders prose with embedded HTML disabled. Run `python -m unittest tests.test_gallery` and the documentation browser tests before submitting.
