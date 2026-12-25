# How Myrmia gives a worker a job

A person should be able to say “write a lesson,” “find the mistake,” or “calculate the cost.” Myrmia should tell each worker what part of that goal it owns and what information it can use. The requested work determines the answer format. A lookup can return locations. A programming job can return code. Neither requires the user to write a worker prompt.

## One example

A teacher asks for a ten-minute lesson about fractions. A parent could assign one part of it like this.

> The teacher needs a ten-minute first lesson on fractions for a mixed-ability class. Design the opening question. It should reveal whether learners think a bigger denominator always means a bigger fraction. You have no prior scores or tools. Return one question, the correct answer, and how two different wrong answers would change the next activity. Check that the question works without knowing a particular learner.

The teacher supplies the goal. The parent chooses the contribution. Myrmia fills in what this worker can actually see and do. A separate worker might write the activity or review it for ambiguous wording. This is an illustrative assignment, separate from the recorded runs.

## How to build the prompt

1. Keep the user's request visible. State what the parent needs from this call and who will use the result.
2. Describe actual access. A document name is different from its contents. A proposed experiment is different from a completed run. Leave out irrelevant instructions and unavailable capabilities.
3. Supply only the material needed for this job. Preserve its origin. A conclusion from another worker is a claim to check. Original data, observations and prior answers should remain distinguishable.
4. Describe the deliverable and how to judge it. A worker can make progress under stated assumptions. It should identify a missing dependency if that changes the result.
5. Record the inputs and outputs in the harness. Add a specific response format only when a consumer needs it. A lookup can use numbered choices internally without asking every worker to return numbers.

| User's goal | A useful assignment | A check |
| --- | --- | --- |
| Repair an app | Reproduce one reported symptom, then change the responsible function | The failing example passes and unaffected cases still work |
| Design an experiment | Specify a comparison that separates two explanations | Say what result would favor each explanation |
| Review papers | Test one claim against the articles that measured it | Reopen the methods and results and check whether they support the claim |
| Prove a statement | Establish one implication under the given assumptions | Check the boundary cases and every use of a hypothesis |
| Compare plans | Show what happens if a key assumption changes | Recompute the quantities affected by the change |
| Tutor someone | Select the next exercise using their latest reply | Explain which misconception it tests |
| Write or design | Produce something for the intended audience | Check it against the brief, length and accessibility constraints |
| Revise a previous answer | Keep compatible requirements and apply the correction | Identify any conclusions that depended on the superseded assumption |

These are examples of the same questions a manager asks. They do not require a fixed list of domains or keyword rules.

The important distinction is between a standing instruction and what changes per assignment. “Do the assigned work, distinguish observations from assumptions, and report what remains uncertain” can stay the same. “Try another input,” “check the units,” and “compare this claim to the methods section” only belong in a job where those checks make sense. Myrmia can supply the actual inputs, tool permissions and storage locations mechanically. Choosing a useful subtask and a check for it is part of the parent's work.

## What other harnesses do

[Claude Code's subagent documentation](https://code.claude.com/docs/en/sub-agents#what-loads-at-startup) distinguishes an agent's standing instructions from the task message Claude composes. An isolated worker does not automatically have the parent’s earlier file reads. [Anthropic's account of building a research system](https://www.anthropic.com/research/multi-agent-research-system) reports duplicated work and misunderstood assignments when delegation was vague. This suggests giving a worker a concrete responsibility and spelling out what stays with its parent.

[OpenCode's agent profiles](https://opencode.ai/docs/agents/) combine instructions, model selection and permission settings. Child sessions have their own context. This suggests deriving the description of available actions from the actual runtime. Telling a worker it has read access does not give it that access.

[Oh My OpenCode, now Oh My OpenAgent](https://github.com/code-yeongyu/oh-my-openagent), separates [task routing and selected skills](https://github.com/code-yeongyu/oh-my-openagent/blob/dev/packages/omo-opencode/src/tools/delegate-task/AGENTS.md) from the work itself. Its [Atlas instructions](https://github.com/code-yeongyu/oh-my-openagent/blob/dev/packages/prompts-core/prompts/atlas/gpt.md#L261-L296) ask the parent to specify the outcome, constraints, capabilities and background. For a small model, include each detail once and omit empty sections.

[Codex's subagent documentation](https://developers.openai.com/codex/subagents/) describes role instructions, model settings and tool restrictions. The [public delegation code](https://github.com/openai/codex/blob/main/codex-rs/core/src/tools/handlers/multi_agents_spec.rs) makes passing the surrounding conversation a separate decision. Myrmia should track which original inputs actually reached each worker, especially across a follow-up.

These sources describe public behavior and particular implementations. They do not establish what a private production prompt contains or which approach performs best for Qwen.

## Try the text worker

The experimental worker accepts an ordinary user turn. It uses a single prompt structure across different kinds of work. The examples use Qwen locally. The only capability in these calls is producing text. A request for Python code can yield a function, but the worker cannot claim to have run it.

```python
from myrmia import ContentReader, ContentTree, LocalChat
from myrmia.content_work import ContentWorker, Job

model = LocalChat("qwen4:35b-a3b-dflash2-nvfp4")
with ContentTree("history.db") as tree:
    reader = ContentReader(tree, model, profile=model.model, window=16384)
    worker = ContentWorker(reader)
    print(worker.turn("Write a short invitation to our seed swap on Sunday."))
    print(worker.turn("We moved it to Saturday. Make it two sentences."))
```

The worker stores both messages and replies. A parent can use `worker.contribute(job, snapshot)` with a `Job` containing its own assignment, expected output and checks. This returns the work to the caller without adding it as a user turn. The worker receives the overall goal and its assigned part. The sample does not implement a planner that chooses when to delegate.

Small histories go into the prompt verbatim with labels for the input type. If they are too long, a separate lookup step can select original text for the worker. An empty selection still allows work on the current request. This limit matters when a task needs information that lookup missed. A worker that never saw a source cannot establish that the source lacked a fact. For oversized user messages, extracting the request may also lose requirements.

Run `python3 -m examples.content.jobs .benchmarks/jobs` in a fresh directory to record the six requests. Every example uses the same worker, with no instructions tailored to an expected answer. The two-book experiment separately tests whether model-selected references are reliable when the source material is much longer.

## What happened in six requests

Open the [recorded examples](http://127.0.0.1:47847/#oz-references/1/oz) using the [replay instructions](content.md). Each request produced one Qwen call. These are short tests of what the same instructions elicit. No other model revised the replies.

| Example | What we observed after the run |
| --- | --- |
| [Code](http://127.0.0.1:47847/#work-code/2/walk) and [a new requirement](http://127.0.0.1:47847/#work-code/6/walk) | The user changed what equal times mean. A separate check tested each returned function on every one of the 2,073,600 ordered pairs of valid clock times. Both passed. |
| [Math](http://127.0.0.1:47847/#work-math/2/walk) | The answer of 81 trials was correct. The final table counted three pauses. Four are needed. Its entries add up to 47 minutes 45 seconds, two minutes short of the stated total. |
| [Teaching](http://127.0.0.1:47847/#work-teaching/2/walk) | The model supplied a fraction question and two different responses to plausible mistakes within the word limit. |
| [Writing](http://127.0.0.1:47847/#work-writing/4/walk) | The two-sentence invitation included the requested details and ignored an unrelated booking. |
| [Analysis](http://127.0.0.1:47847/#work-data/4/walk) | The model correctly reported a ten percentage point increase. It asserted there was no random assignment. The provided log only listed counts. |

The [content manager experiment](content-manager.md) tests whether a parent can write a useful job and a check from an ordinary request. Keep the same inputs and compare against the direct worker. Score the reasoning and the final result separately. For instance, a table should add up, and an unknown feature of an experiment should remain unknown.
