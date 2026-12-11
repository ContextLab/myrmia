# ContextLab/sippy issue 1: if you build it...

# Overview

This is a starter issue, stating just the idea. The repository is empty aside from the readme and license, so we need to build from scratch. The overarching goal here is: can we build a harness, useable by (ideally) any LLM agent, that provides a mechanism for splitting tasks in a hierarchical way, as needed, to provide reliable results at minimum cost and maximum quality.

# Core approach

The fundamental idea is: for an agent at capability X with task Y:
 - If you are a "free" cost agent (e.g., running locally, and you're not in current use) AND you can do the task easily, then just do it and return the result
 - Otherwise:
   - Split the task into smaller/simpler sub-parts
   - Farm each sub-part out to new copies of yourself (if you are already low-cost) OR (if available) lower-cost/simpler models
   - Once available, review the results. Send back to copies of yourself (if you are already low cost) or lower-cost/simpler models (if available) to implement fixes as needed. Repeat until all components pass (if issues are simple) OR follow the escalation procedure (if issues are complex):
     - if the task is more complex then initially assumed, further sub-divide and repeat the above process (but now for each sub-task in turn). I.e., call the process recursively.
     - If it's not clear how to sub-divide the task or solve it, THEN you can ask a more powerful model ONE level above you. This follows the "advice" sequence below.

Advice sequence:
 - If you are web capable, execute a search to see if there are existing solutions we can use or adapt. If so, suggest to the advice-asker. Otherwise continue to next step.
 - Ask a fresh subagent of your own type to brainstorm potential solutions, ranked by likelihood of success. Where possible, run small scale simulations, back-of-the-envelope calculations, and/or web fetches (if capable) to inform rankings. Pass the first option to the advice-asker, evaluate success or failure when complete, then the second (if failure), and so on, until either we've exhausted available ideas or success is achieved. If we've exhausted all options, we need to initiate the advice sequence for ourselves (which could either loop in an even more powerful model, or re-ask another sub-agent of our own type, if we're already the most powerful model available).
 - Otherwise, ask a subagent of the next most-powerful model above you to do the above two steps.
 - If all else fails (you're already a top-level model, you've exhausted all brainstormed ideas) stop and ask the (human) user. Provide a summary report of what was tried and what worked and what failed. Use human's feedback to re-initiate the brainstorm sequence.

# Core reasoning

The idea is: use free models wherever possible, and use lower-cost models wherever possible -- but escalate as needed to get the job done. Each agent judges itself and anything under it.

The least powerful models are what do the actual work, but their tasks are (heavily) constrained by more powerful manager models, who carefully evaluate the work before passing it to their own managers.

# Other critical features

1. Must work with claude code, codex, and agy
2. Must support huggingface models (served via their inference providers) AND local models (served via lm studio or ollama)
3. Must be able to visualize "live" progress, kahban-board style, with each task represented as a card that is clickable to see real-time progress, link to files/products directly, with options to provide additional notes/guidance that will be considered by the job's "owner" (manager). Also need an option to halt task and anything under it immediately if the direction is wrong, as judged by the human user. All this happens in a nice web interface, served locally.
4. Must be able to define a "hierarchy" of models, organized by power (with defaults auto-populated by whatever providers are available, and whatever the local machine OR connected machines/servers/inference providers can support). In this same interface, we need a way of testing that one or more models work.
5. Support running locally (with metal/CUDA acceleration if hardware supports it) OR via GPU server OR via huggingface infrastructure OR purely with cloud-based providers (e.g., claude code, codex, agy).
6. Must abide by terms of use of each system/provider.

https://github.com/ContextLab/sippy/issues/1#issuecomment-7629720303

## GPT-6.2-Astra High Review

I’d keep the idea of buying a little expertise when a cheaper worker gets stuck. I’d change the first routing rule. As written, even a paid agent that could finish a one-line task immediately must split it, delegate it, and review the result. **Give every agent a direct-solve option. Make a split earn its overhead, and judge the choice by the cost and quality of the completed user task.** A useful promise for Sippy would be “meet this acceptance criterion within this budget and deadline.” Users could set a zero-cloud-spend budget or pay for higher quality when the task warrants it.

### When is the cheap route actually cheaper?

Suppose a direct, verified solution costs 10¢. A cheaper attempt costs 2¢ and its review costs 1¢. If an unsuccessful attempt then needs the same 10¢ fallback, the expected cost is `3¢ + (1 − p) × 10¢`, where `p` is the probability the first attempt is correct and passes review. The cheap route saves money only when `p > 30%`. At 20% it costs 11¢ on average. This illustration assumes the review catches every wrong answer and the fallback costs the same after a failure. A reviewer that waves mistakes through can make the dashboard look cheaper while users get worse results.

I would change three parts of the design.

- **Estimate the whole route before dispatch.** Include the manager’s input and output, context repeated across children, tool use, integration, verification, and likely fallback. For local models, track GPU time, queue delay and memory separately from cash. One idle GPU can be a bargain for an overnight job and a poor choice for eight concurrent workers with a deadline.
- **Distinguish expected cost from maximum exposure.** In the example, the cheap route can require 13¢. With a hard 10¢ cap and a requirement to finish, choose the direct route up front. Reserve spending atomically across siblings, including final verification. In zero-cloud-spend mode, exhausting local options should return partial work and the blocker. An opaque backend whose charges cannot be bounded is ineligible for a hard cash cap.
- **Learn the routing rule from verified outcomes.** Start with an editable table by task type, worker, and verifier. Track actual cost, latency, pass rate, and the fraction of accepted results that fail independent checks. With little evidence, use a conservative default. Update it as outcomes accumulate and recheck it when a model or serving configuration changes. FrugalGPT and RouteLLM give relevant baselines for cascading and routing. Anthropic observed roughly 15 times the token use of ordinary chats for multi-agent runs in its own research system. None of those measurements establishes Sippy’s savings. [FrugalGPT](https://arxiv.org/abs/2305.05176) · [RouteLLM](https://arxiv.org/abs/2406.18665) · [Anthropic’s engineering report](https://www.anthropic.com/engineering/multi-agent-research-system)

### Where the hierarchy can fail, and what to do about it

| Weak point | Proposed fix | How to check it |
| --- | --- | --- |
| “One level up” assumes a universal ranking. A local coding specialist may be the best implementer while a different model is better at reviewing requirements. | Keep the user-editable tiers as defaults. Filter by required tools, context size, allowed data destinations, and current capacity. Rank eligible workers by past results on that role. Allow a specialist or a direct solve when intermediate tiers add cost. | Include a task where the nominally weaker model is the better specialist and one where the strongest endpoint lacks a required tool. |
| All children can pass while the parent fails. For example, a CSV reader emits seconds while a report generator expects milliseconds. Each passes its own fixtures. | Before splitting, have the owner name the deliverables, shared interface, dependencies, and end-to-end acceptance check. Give siblings a shared example with units and separate workspaces for edits. Keep tightly coupled work together. Have one owner integrate the outputs. | Run a known input through the assembled reader and report. The root stays open until the observed timestamp matches the expected one. |
| A worker and its manager can share a blind spot. A fresh copy of the same model can confidently endorse the same error. | Prefer executable checks, known answers, or directly inspected source evidence. Keep acceptance fixtures under the owner’s control. For judgment calls, use a rubric and periodically have a person review a blinded sample of accepted *and* rejected results. | Seed plausible wrong answers, including a fabricated citation to a real paper. Measure false acceptance and unnecessary escalation separately. Multi-agent failure analyses identify both misalignment and verification failures. [Cemri et al.](https://arxiv.org/abs/2503.13657) |
| Brainstorming can loop forever at the top tier. Search, retries, and peer calls each create another opportunity to restart. | Give the entire run a shared call limit and deadline. A proposed retry must name the new evidence or the different hypothesis it will test. Search when an external fact could resolve the blocker and the data may leave the machine. Ask the user immediately when they alone know a missing requirement. | Give the top-tier agent the same failed suggestion twice. It should stop within budget and report the blocker, attempted fixes, preserved artifacts, and the smallest decision needed to resume. |
| An advisor can spend as much explaining a fix as doing it. Conversely, a cheap worker may need only one missing fact. | Send a short escalation packet with the goal, relevant artifact, failed check, and one question. Offer a bounded hint, direct takeover, and stop as explicit choices. After a hint, rerun the failed check and compare the remaining options using the remaining budget. | Compare hint-then-retry with immediate takeover on the same failures. Short stronger-model hints have worked on math and code benchmarks. Whether that transfers to repository tasks is an open question worth testing. [LLM Shepherding](https://arxiv.org/abs/2601.22132) |

### A practical shape for the harness

**Give other agents one way in.** A small local service with a CLI could expose submit, status, artifacts, guidance, and cancel. An agent that can call a tool or run a command could then use Sippy without adopting its internal planner. Agents propose actions. The service owns the queue, budgets, permissions, and final task state. Pass each worker only its allocated inputs and permissions. For workers with built-in delegation, disable nested spawning where supported or charge the entire nested job against one enforceable allocation.

**Use two kinds of worker adapter.** An inference endpoint returns model output. Sippy supplies the tool loop and verifies any proposed action. A coding CLI already owns a tool loop, workspace, and permission system. Give it a scoped job and consume its documented events. Preserve the distinction when reporting capabilities and enforcing budgets.

| Worker | Practical integration |
| --- | --- |
| LM Studio, Ollama, Hugging Face Inference Providers | Start with their common chat-completions interface. Discover models on configured endpoints, then offer a small, explicitly metered test of the exact model/provider pair for the features the user needs, such as tool calls or structured output. Store the result and date. Let the serving runtime handle Metal or CUDA. Set concurrency per physical host, including configured remote GPU servers. The same scheduler can run entirely against hosted endpoints. [LM Studio](https://lmstudio.ai/docs/developer/openai-compat) · [Ollama](https://docs.ollama.com/openai) · [Hugging Face](https://huggingface.co/docs/inference-providers/index) |
| Claude Code and Codex | Claude Code supports noninteractive jobs with structured output. Codex offers exec for batch jobs and an app server for streamed events, approvals, and interrupts. Keep authentication inside the documented integration. Record the account mode and applicable terms for each enabled adapter. Anthropic documents specific conditions for products that run Claude Code, including user-owned credentials and direct billing. [Claude Code automation](https://code.claude.com/docs/en/headless) · [Claude Code terms](https://code.claude.com/docs/en/legal-and-compliance) · [Codex interfaces](https://developers.openai.com/blog/codex-as-a-platform) |
| agy (Google Antigravity) | Invoke the unmodified CLI as a scoped subagent through its headless interface. Google explicitly permits this use under its additional terms and prohibits repurposing the harness as a raw inference proxy or pooling individual entitlements. Keep the adapter’s purpose and credential handling consistent with the account agreement. [Headless mode](https://antigravity.google/docs/cli/headless/) · [Antigravity terms, §6](https://antigravity.google/terms/) |

**Make the board tell the truth about work in flight.** SQLite, an artifact directory, and a local web page fed by server-sent events would suffice for a first version. A card should show who owns the task, what it is waiting for, budget reserved and used, the latest check, and a link to the output it checked. Store guidance as a versioned event. Show when the owner acknowledges it and recheck work affected by the change. On Halt, atomically block new descendants and prevent late results from being merged, then interrupt running workers. Show cancellation requested until the backend confirms it. An already submitted remote call may still incur a charge. On restart, reconcile in-flight attempts before redispatch so a lost acknowledgement cannot trigger a duplicate paid job.

### The first experiment I’d trust

1. **Exercise the control flow with zero provider credits.** Script worker responses for direct success, failed review, incompatible child outputs, repeated advice, quota exhaustion, and cancellation during a split. Replay a crash immediately after dispatch. Assert that the controller respects the root budget, never promotes a stale result, and can explain why it stopped. This validates the machinery. Model quality still needs real tasks.
2. **Run a paired local pilot.** Use the same frozen tasks, tools, and independent acceptance checks for a direct local worker, a simple cheap-first cascade, and Sippy with a single permitted split. Include a trivial edit, independent evidence gathering, a change spanning two modules, and an ambiguous request whose correct outcome is clarification. Add a direct strong-model baseline when credits permit. Keep tuning tasks separate from the evaluation set.
3. **Decide in advance what would justify recursion.** Measure end-to-end accepted quality, false accepts, total spend across *all* runs divided by independently verified completions, local compute, and tail latency. Include failures and human interventions in the report. Compare paired outcomes by task family and show uncertainty. Expand recursion only in families where it improves cost at a predeclared quality floor, or improves quality within the same budget. If a simple cascade wins for routine tasks, ship that route as the default there.

I’d publish the pilot as a small table showing, for each task family, what direct execution cost, how often a hint rescued a failed attempt, and what a split bought after integration and review. Those numbers could become Sippy’s first routing defaults.


https://github.com/ContextLab/sippy/issues/1#issuecomment-7629931218

## GPT-6.2-Astra High Initial Design Suggestion

I’d build Sippy around one promise to the caller. **Tell it what result you need, how you’ll recognize success, and what it may spend.** Sippy returns either a deliverable with the evidence that it passed, or partial work with the failed check and the decision needed to continue. The hierarchy in the issue gives a worker somewhere to turn when it gets stuck. The [earlier review](https://github.com/ContextLab/sippy/issues/1#issuecomment-7629720303) gives the owner a reason to decide whether that extra call is worth making.

### One run, from submission to acceptance

```mermaid
flowchart TD
    A["User or agent submits a goal, acceptance check and limits"] --> B["Owner proposes a route"]
    B --> C{"Controller can reserve the route and final check?"}
    C -->|Yes| D{"Selected route"}
    C -->|No| E{"Another feasible route?"}
    E -->|Yes| B
    E -->|No| H["Return partial work and blocker"]
    D -->|Direct| F["Worker produces a candidate"]
    D -->|Split| G["Children fulfill contracts, then owner integrates"]
    F --> V{"Owner verifies this deliverable"}
    G --> V
    V -->|Pass| P["Publish artifact and evidence to caller"]
    V -->|Fail| R{"What could resolve the failed check?"}
    R -->|Specific repair or new split| B
    R -->|Missing expertise| I["Request bounded advice or takeover"]
    I --> B
    R -->|User decision or exhausted options| H
```

Each child can use the same loop. Its caller is its parent. Only the root check can complete the user's run.

For example, suppose the request is “Combine two instruments’ CSV exports into one chronological report.” Give the owner a fixture in which one instrument records an event at 2 seconds and the other at 1,500 milliseconds. The second instrument’s event must appear first. An idle local worker might handle the whole job. If the two formats warrant separate workers, the owner first specifies the shared output fields and timestamp unit. Both readers might pass their own tests while the merged report still sorts the events incorrectly. The owner can then send the two offending rows, the expected order, and the observed order to the worker responsible for the conversion. That worker gets a small repair task, and the root reruns the original fixture on the assembled report.

### What makes the decisions

| Component | Responsibility |
| --- | --- |
| Local controller | Accept `submit`, `status`, `artifacts`, `guide`, and `halt` through one API used by agents, the CLI, and the board. Keep tasks, dependencies, attempts, reservations, and events in SQLite. Store versioned outputs in an artifact directory. |
| Task owner | Define the acceptance check before dispatch. For a split, specify each child’s inputs, deliverable, dependencies, and shared interface. Give siblings isolated workspaces. One owner integrates their outputs and records which artifact version each check examined. |
| Scheduler | Filter workers by tools, context, permitted data destinations, capacity, and remaining limits. Use editable model tiers as initial preferences. Compare eligible routes using observed results for the task type and role. |
| Worker adapters | For LM Studio, Ollama, and Hugging Face Inference Providers, let Sippy run the tool loop. For Claude Code, Codex, and agy, submit a scoped job through the CLI’s supported interface and collect its events and artifacts. Enable each adapter only for account modes and uses its provider permits. |

**Routing and accounting.** Start with three candidates where applicable: solve directly, try a cheaper worker with a fallback, or split and integrate. Estimate the full route, including repeated context, reviews, repairs, and queue time. From the review’s example, a 2¢ attempt plus a 1¢ check followed by a possible 10¢ fallback can be attractive *on average*, yet reserving that entire route requires 13¢. With a 10¢ cap and a required fallback, select the verified 10¢ direct route. The controller reserves funds across siblings in one transaction and protects the root verification allowance. A backend whose maximum charge cannot be bounded is ineligible under a hard cash cap. A zero-cloud-spend run can still allocate local GPU time against its deadline.

**Advice has a return path.** A stuck worker sends the owner a relevant artifact, a failed check, what it already tried, and one question. If an external fact would resolve it and the inputs may leave the machine, search. Otherwise a fresh peer can rank hypotheses and propose a small test. Try the best remaining hypothesis, record the outcome, and ask the next suitable advisor for a hint or a scoped takeover when warranted. Every call shares the root deadline and call limit. A repeated idea needs new evidence to justify another attempt. If only the user can settle a requirement, surface that question immediately.

### What the user sees and controls

The local board shows cards moving through **Ready → Running → Checking → Done**, with **Blocked** and **Halting** visible. Opening a card reveals its owner, dependencies, reserved and spent budget, latest check, and links to the exact inputs and outputs. A guidance note gets a revision number. The owner acknowledges it and rechecks affected work before publishing. Halt immediately closes the subtree to new work and prevents late results from merging. The card stays in Halting until running attempts are accounted for. After a restart, the controller reconciles outstanding dispatches before issuing a paid retry.

A setup view discovers models on configured local, remote GPU, and hosted endpoints. Users can edit tiers, test a specific model/provider pair, see any cost before testing, and inspect the dated result. Capacity belongs to the serving host, so two registered models sharing one GPU do not imply two free execution slots. The serving runtime handles Metal or CUDA. The same controller can use a fully hosted configuration.

### A first milestone that needs no provider credits

Drive the CSV example with scripted workers. Have both children report success, make the merged fixture fail, and replay three endings: a successful repair, an exhausted budget, and a human halt while the repair is in flight. Also interrupt the controller just after dispatch. On replay, the event log should explain every reservation, show which report was checked, and demonstrate that a late result cannot complete a halted run or trigger a duplicate paid attempt.

That would establish whether the harness keeps its promises. To decide whether delegation earns its cost, run the same held-out tasks locally through direct execution, a cheap-first cascade, and Sippy with one split allowed. Score the final artifacts independently and compare false accepts, total spend per verified completion, GPU time, and tail latency, including failed runs. Enable deeper recursion for a task family once it improves those results at the chosen quality floor.

