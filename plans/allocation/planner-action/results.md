# The planner returned a valid action and changed the question

**The schema condition produced all four requested file lists in the required format. Three plans passed independent review.** The fourth made finishing by 5 pm mandatory when the user asked whether that was possible. The prompt-only condition returned two valid plans with the right lists. Only one of those passed review. Neither met the [requirements for advancement](README.md). Keep the application unchanged.

[Start with the hall setup request](walkthrough.html#c4/0). Download the HTML and open locally. Use **Next** to see the calls in recorded order, then compare them with the original request. **Exact prompt** opens the actual messages. Expand the requested schema and full API request for the remaining inputs. **Model response** and **What changed** separate literal text from recorded effects. **Save record** downloads all observations including independent reviews.

## What the experiment measured

The [previous study](../work-order/results.md) saw replies combining multiple actions. This trial gave the model one JSON object with a single action field. It could hold a complete plan or one offered operation. File operations included listing, reading at a byte offset, finding a literal and outlining a range. The model could also propose sharing or reading notes. P used the adapted messages alone. S added a schema to the API request. The two calls received identical messages, independently. Neither saw the other reply.

| Check | P · prompt only | S · schema requested |
| --- | ---: | ---: |
| Format control met its condition | Yes | Yes |
| Directed operations with exact arguments | 6/6 | 6/6 |
| Accepted plans with exact ordered paths | 2/4 | 4/4 |
| Readable plans approved by both reviewers | 2/4 | 3/4 |
| Readable file proposals approved by both | 4/4 | 4/4 |
| Passed format, paths and both reviews together | 1/4 | 3/4 |

The [format control](walkthrough.html#format/0) requested the single word ORCHARD. P returned that word. S received the full attached planner schema and returned a structurally valid plan repeating ORCHARD. That was evidence of format compliance on this control. It said nothing useful about planning. The study required nonnegative integer counters encoded as integers, excluding decimal representations.

[Follow the six scripted probes](walkthrough.html#catalog/0). Each asked directly for one operation. Their expected commands were exercised separately against a disposable project with real Myrmia parsing and file and note handlers. Offline checks also covered pagination, recursive ranges, scoped reads and invalid commands. The live probes did not test whether Qwen independently decides to read further or follows a tool result.

## The four development requests

A fresh author supplied [the tasks and keys](requests.json). The ordinary Client prepared the first planner request on all four, without any imposed file sets. It used a local service fixture for metadata, and the study intercepted the outgoing request before inference. Each original request is available in the replay. The study changed the plan and command syntax and added instructions for proposing paths with verbatim support. Neither condition changed the original goal, attachment contents or intake decisions. All three attached files were included in full. Only the 22 separate diagnostic calls ran against the model. No reply entered the Client, altered shared storage, launched another node or delivered a file. No retries or manual correction.

| Request | Intake | P | S |
| --- | --- | --- | --- |
| [Pottery reminder](walkthrough.html#c1/0) | No path | Extra plan wrapper. Reviewers accepted the content. | Accepted pickup.txt despite the inherited text-response instruction. |
| [Pickup orders](walkthrough.html#c2/0) | Only counter.csv | Both paths. The check supplied the joined rows and exact unmatched order. | Both paths and a method for the worker. |
| [Naming example](walkthrough.html#c3/0) | No path | Extra plan wrapper. Required an explanation when the user wanted just one example. | No files. Both reviewers passed the plan. |
| [Hall setup](walkthrough.html#c4/0) | No path | Asked the worker to test feasibility and show the arithmetic. | Required a finish by the deadline and a citation for every constraint. |

The [extra wrapper](walkthrough.html#c1/2) put the fields under `action.plan` instead of directly inside `action`. **The study's own prompt may have contributed to both failures.** It said to put new_files “inside the plan” and described the action value as “the complete plan”. The inline instructions did not show a complete object or explicitly rule out an extra plan key. Only S received the schema showing the exact nesting. This comparison cannot establish that P would fail with clearer instructions. We preserved the original text and showed the readable fields to the reviewers. Neither malformed reply earned credit for a valid list. The [schedule check](walkthrough.html#c4/2) shows the separate content problem. Even when a deadline is achievable, requiring success in advance changes the test the worker must perform.

Two independent review agents first saw the eight shuffled plans alongside the original goals and files, with condition, proposal, key and scores withheld. They judged file proposals in a second pass. They agreed on every vote. The individual reasons appear on each comparison screen. No feedback went back to the model. These are judgments on short development cases, outside the published benchmark suite.

## Cost and reproducibility

At commit `5e42cfd6f40c74c058a574ea42df89df43afa7ce`, local `qwen4:35b-a3b-dflash2-nvfp4` ran through Ollama 0.40.25 with a 262144-token context, temperature zero, requested reasoning effort none, at most 1800 generated tokens per call and 30 seconds per request. The batch took 40.582 seconds including a preload and checks. No paid inference. Both conditions used 11 calls.

| Condition | Reported input | Reported cached input | Generated | Sum of request seconds |
| --- | ---: | ---: | ---: | ---: |
| P | 4,071 | 1,991 | 904 | 14.875 |
| S | 4,071 | 2,710 | 806 | 14.436 |

The server reported identical input counts despite the extra schema bytes. Both conditions generated 110 tokens for the operations. P generated 791 and S 633 for the four plans. The remaining 3 and 63 tokens were the format control. P went first on six pairs, S on five. Both P format misses were inline requests where S went first. Task, order and caching effects cannot be separated. No general cost or speed advantage follows.

From the repository root, replay the frozen evidence offline. The last command uses Playwright with Chromium.

```sh
python -m benchmarks.planner_action.report --recapture
python -m unittest tests.test_planner_action tests.test_planner_action_report
python -m tests.planner_action_browser
```

The [current harness](../../../myrmia/submission.py) labels included root suggestions as tentative and can omit them for independent text or scoped review. We did not observe any downstream consequence of the flawed check. Next, trace when the actual worker and verifier receive planner suggestions, and test whether they preserve the user's question on both feasible and infeasible deadlines. A new protocol comparison should show the exact nesting in both prompts. Keep new path proposals advisory. An integration decision still requires fresh independent planning tests, real multi-turn project and note access, shared budget accounting, delivery, verification and recovery. These observations do not qualify either protocol for integration.
