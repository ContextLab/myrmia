# Myrmia for real projects

## One-minute review

The [latest component checks](allocation/phase-results/README.md) show why time forecasts remain observational and why a complete review history still requires independent grading.

The [time and verification checks](allocation/time-check/README.md) show how a correct route calculation can still rely on an unstated assumption.

[Earlier observations](allocation/worker-fit/README.md) show how the reasoning setting changes generation costs and how an unsupported answer passed verification.

**Goal.** Someone brings a problem and the materials they already have. Myrmia decides how to do the work, coordinates small models and tools, checks the result against the original request and hands back something the person can use. We measure how much work the person still has to do.

**First findings.** The [12 Stage 0 observations](stage-0/README.md) include one observer setup failure, five stops at file intake and one created run. No delivery reached the user. The [first project intake repeat](stage-1/README.md) preserved the originals in all 12 cases. Delivery still failed. Inspect the [tram](stage-1/tram.html) and [figure](stage-1/figure.html) records. Keep the planned ten additional independently designed jobs. Show a clickable record of a whole run with Qwen4-35B as the only model, including setup, failures and every handoff.

**Active work.** The [first allocation comparison](allocation/README.md) and [matched repeat](allocation/repeat/README.md) had no usable primary deliveries. The [planning and resource allocation plan](planning-and-resources.md) describes how to protect the original task and leave enough time for the final answer and checks. It includes a one-slot versus two-slot example and tests for when splitting is essential.

**Build in order.** Connect ordinary requests to a durable project. Teach Myrmia to assess what a worker can handle, split reasoning and large materials independently, and generate each worker's instructions. Let workers consult one another, reopen originals and revise dependent work. Give them tools to make, run, inspect and deliver real artifacts. Verify both the plan and the result wherever the task permits.

**What would convince us?** On fresh projects, more people finish with a usable result or spend less time fixing it than with the same model working directly. Count silent errors, setup, cost and unfinished jobs. Make the 3B-only comparison primary. Test whether its work made a difference. Measure 9B, 35B and simpler software separately. No one rescues a measured run.

**Published benchmarks.** Use [Terminal-Bench 2.1, SpreadsheetBench 2 Verified and QASPER](published-benchmarks.md) to check tool use, finished files and research evidence independently.

**Limit.** A proof can establish an exact property of a stated task. Matching an open-ended request, judging quality and predicting future performance need separate evidence. An unresolved obligation stays visible.

[Implementation sequence](practical-implementation.md) · [21 project briefs](practical-scope.md) · [How the harness should work](practical-design.md) · [How to test it](practical-evaluation.md)

## Starting point

The first intake changes have been tried on development cases. Published benchmarks remain pending. The active baseline is the checkout as shipped at the time of each trial. Record its revision and configuration. The [unchanged product trial](stage-0/README.md) used `dea9457`. The inventory below refers to the earlier planning snapshot at `2e36b1f`.

| Already present | Missing demonstration |
| --- | --- |
| [Ordinary ask](../myrmia/prompt.py), the [board](../docs/board.md), task plans and document reading | One ordinary request completing a multi-file project through planning, execution, independent inspection and delivery |
| [Graph workers](../docs/small-workers.md), checked finite tasks, controlled language and an opt-in English path translator | Discovering the right task, representation and checks autonomously across domains |
| [Persisted objects](../myrmia/task_graph.py), [finite job coordination](../myrmia/task_work.py), [live worker workspace](../myrmia/task_context.py) and [reader coordination](../myrmia/scratch.py) | Durable communication and unrestricted cross-depth references within authorized project scope across these paths |
| [Worker assessment](../myrmia/task_ability.py), [routing](../myrmia/task_dispatch.py) and [formal checks](../docs/formal-verification.md) | Calibrated decisions on new work, checked composition at arbitrary depth where supported and honest limits elsewhere |

The [tram development run](small-worker/ten/README.md) used a developer-selected method and revised prompt. The [gallery](../docs/gallery.md) used curated handoffs and feedback. Keep both for diagnosis. Neither measures ordinary unattended completion.

## Delivery sequence

Each stage produces a usable increment or a recorded failure. Numbers below are proposed engineering targets. They are not historical commitments. Each stage starts with a failing acceptance example, attaches the evidence named below, and reruns earlier affected checks. The same person may implement multiple stages. Independent evaluators never join the product's execution.

| Stage and lead | Work and dependencies | Evidence required to advance |
| --- | --- | --- |
| **0. Observe** · evaluation | Before product edits, freeze the outside observation method and comparison rules. Record all 12 [pre-edit observations](practical-evaluation.md#2-build-evidence-in-increasing-difficulty), including the short tram question. | Preserve all first outcomes, even rejected submissions. Compare what the user can see with internal events available today. Mark missing observations. Freeze a prioritized list of concrete failures. |
| **1. Make work inspectable** · product | After 0, add observation and project identity to the CLI, Client and board. Support original requests, directories, outputs and a bounded local workspace. | An ordinary request can proceed from entry to an openable file or an explicit limit. A reviewer can follow every call without changing decisions. Deliver the [clickable Qwen4-35B walkthrough](practical-evaluation.md#3-show-exactly-what-happened). Compare instrumented and uninstrumented behavior on deterministic fixtures. |
| **2. Plan and check a split** · reasoning | After 1, connect intent, competence tests, generated prompts, recursive task and object division, and the first verified operators. | Pass the five routing controls and independent plan, partition and result checks in the [design](practical-design.md). Demonstrate automatic multi-level splits under an unreliable planner. Run a real 3B-only attempt from ordinary entry. Trace any consumed contribution and exact fallback. |
| **3. Coordinate and recover** · runtime | After 2, persist the shared scratchpad, subscriptions, cross-links, budget and restart state. | Pass the eight-part dependency test, a large repository test and an interrupted source revision. A worker can recover evidence outside its branch. A correction reopens only affected work. |
| **4. Deliver across domains** · applications | Build tool adapters after 1. Integrate with 2–3. Complete the application, analysis and evidence review first. Then add proof, collection and site workflows. | For each of the six, deliver an inspectable project through the ordinary interface, run its independent checks and document actual limitations. Keep failed domains open. Never count the easier deliverables as substitutes. |
| **5. Test transfer** · independent evaluation | After 4, freeze a candidate and run ten additional fresh development jobs. Diagnose misses and correct general mechanisms. Rerun regressions, then freeze the revised candidate for the [published suites](published-benchmarks.md) and separate untouched jobs. | Report all three benchmark comparisons, coverage of all 21 briefs, paired 3B-only and tool-only evidence, uncertainty, costs, intervention history and the [decision rule](practical-evaluation.md). Retire exposed tasks from new-evidence claims. |
| **6. Deliver the implementation** · maintainers | After relevant gates, independently reproduce from clean installations and close the requirements ledger. | Updated usage and limitations, full benchmark and failure reports, tests, downloadable traces, clean source and package builds. Commit documentation with each increment. At implementation handoff, push the reviewed branch and verify the remote revision and clean checkout. Release remains separate. |

**When a gate fails.** Keep the failed result, identify the earliest failed requirement and return to its stage. Work on independent capabilities can continue. A missing browser, unavailable corpus or insufficient compute leaves that claim open. Do not relax the requirement, count a proxy as completion or let a single blocked proof prevent unrelated empirical work.

## What the first iteration should deliver

1. An evaluator collects three existing issues with original inputs. Prefer public issues and licensed example materials. If any are unavailable, substitute a published replication package with a reported figure, a public application issue with the corresponding source tree, or a disputed published claim with openly accessible papers, respectively. Use the public question or issue as written and exclude any published solution patch or answer key. Only a record for every required case, interface and model condition unlocks Stage 1. Preserve blocked cells as such. Public substitutes establish development baselines only. Keep owner usability and follow-up open. The [penguin rehearsal](practical-scope.md#where-to-start) can test setup.
2. A product observer documents the actual first action a new user must take, through setup, return value and opening the result. For Qwen-only, include any configuration burden. Follow the pre-edit matrix for the board and ordinary file-capable Client. Preserve the difference if one works and the other fails.
3. A maintainer uses those failures to choose the first general improvement. For example, if a project cannot enter with its hierarchy intact, implement directory intake before tuning worker prompts for that project. Keep the same front door for the next trial.
4. Deliver the first before-and-after case report, including the original failure, the exact change and the next fresh test. No claim of transfer on a repaired example. Use measured throughput and review hours to estimate the next stage before expanding compute.

## Map back to earlier requests

| Request | Account for it in | Evidence to retain |
| --- | --- | --- |
| Help even tiny models with complex work. Assess understanding before seeing an answer. | Design §§1–2 | Candidate-independent specification, alternative readings, calibrated local tests, routing and refusal reasons |
| Recursively split both reasoning and oversized inputs. Verify the task and the answer. | Design §§3, 5 | Two linked trees, split checks, reconstruction, conditional proofs, independent result checks |
| Let the harness write every child prompt and supply context, files, partial reads and shared notes. | Design §§2–4 | Actual sent payloads, token fit, source windows, cross-branch messages and restart record |
| Keep eight parts as a starting test. Move past logic problems. | Stages 3–5 and the 21 briefs | Dependency and revision test, six complete projects, wider coverage ledger |
| Separate weak models, weak prompts and orchestration failures. Use a 35B-only walkthrough. | Evaluation §§1–4 | Role-by-role model identities, controlled comparisons and verbatim trace |
| Try ten more jobs, audit outputs and internal calls with fresh reviewers, fix issues and repeat. | Evaluation §§2, 5 | Independent authors, findings by case, retests and fresh review decisions |
| Show precisely what a user experiences. Keep commentary separate. | Evaluation §§1, 3 | Untouched first outcome, downloadable artifacts, optional annotations and intervention log |
| Keep work focused and defensible. Document, benchmark and ultimately deliver a clean repository. | Stage 6 and evaluation §5 | Scope limits, safe defaults, independent verification and remote status |

The [earlier graph proposal](task-graph/README.md) and [experiment definitions](task-graph/EXPERIMENTS.md) remain technical references. Reuse their applicable checks and label partial coverage. The paused study and altered-record work stay separate. No credit toward their historical gates follows from this plan. No paid run, private data transfer, external publication or release is part of planning.
