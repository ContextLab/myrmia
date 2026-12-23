# Can Myrmia understand an order without granting itself permission?

**Decision to make.** Stop adding accepted English constructions. Test whether a single model can identify the caller's intent and the evidence for it under the ordinary budget. Measure that separately from the question of whether Myrmia can authorize a file. This first experiment is diagnostic. It cannot enable new public actions.

## Why change course?

The [controller study](README.md) gained seven schedule assignments and missed every direct order in each independent assessment. The [live operators](../operator-return/live.md) never reached a model on four attachment attempts. More time or a stronger model behind the same gate cannot address a pre-routing stop. Meanwhile [explicit planner quotes](../work-order/results.md) identified 21/24 lists, yet [valid structure](../planner-action/results.md) still allowed a changed goal. [Agreement](../route-agreement/results.md) recovered no filenames and [permission review](../permission/results.md) missed a cancellation. Merely asking the planner for consent again is insufficient.

## First comparison

1. Freeze a replay-only driver before examining any new responses. Use the exact 26 garden requests and inputs as development data. Reuse the earlier controller observations for assignment only. Compare two isolated readings of each original request by the same local Qwen4 35B model. Both arms are adapted, inventory-only diagnostics. Ordinary attachment planning can include source samples and workspace operations. Do not describe either arm as a public run. A uses a neutral harness-written request to describe the work and requested results. B requests the same description with explicit fields for effects and timing, quoted evidence for source and output mentions, exclusions, conditions, withdrawals and uncertainty. Freeze both exact templates, decoding, schema, model digest, execution order, budgets and scoring code before the first call. Never expose labels, routes, expected names, operator corrections or scores. Preserve a record of all differences from ordinary intake. Alternate which arm runs first by request index.
2. The diagnostic reader has no router, tools, shared writes, children or publication capability. Supply only the caller's text, separate criteria if present and the input inventory with byte sizes, without private answers or added hints. Expose exact prompts and responses, including failed parsing. Locate exact quoted spans in the original text independently. Repeated or absent spans cannot establish unique evidence. Mark indirect source references explicitly. “Both notes” can be quoted without inventing a file mention. An inventory entry is not a quote from the user. Separate mentions of inputs, outputs and examples. Preserve conditions and their scope. Record disagreements with the deterministic controller and manually adjudicate after freezing the outputs, blinded to arm. A correct quotation alone cannot establish intent. No changes to intake, no use of a model to authorize an action, no publication and no model calls from stopped public submissions.
3. Before inference, preflight against the actual planner and the message budget. Run a scripted identity, truncation, timeout, unsupported schema, malformed reply and over-budget check. Check exact outbound messages, including a withdrawal and a valid filename in a conditional request. Swap equal-length source bodies containing misleading text and assert identical requests. This tests non-disclosure, leaving actual reading and instruction handling to later workflow tests. Stop if the isolation or evidence checks fail. Use one local model instance serially. At most two calls per case across both arms, 52 per packet and 104 total if both packets run. Count every attempted send. No repair or hidden retry. Independent grading is external to Myrmia and must be reported separately. Use the ordinary per-call cap within the ten-minute project limit for each isolated arm. Record elapsed time, prompt size, response and reasoning tokens separately when available, unknown usage explicitly, model settings and server identity. Derive an elapsed estimate from matched local calls before launching. No hosted spend.
4. Freeze the scoring key for each case **before** inference. Record each requested effect, exact names, timing, consent, conditions, source roles and constraints separately from eligibility for one new text file. A null garden label excludes a particular delivery route. Garden 12 requests two files, 13 describes an edit with a preservation constraint and 14 asks for a CSV. Correctly identifying them earns credit. Collapsing them to a single eligible text file, or ignoring them, fails. Distinguish a request to answer now and save later from a refusal, a hypothetical proposal and an unconditional instruction. Preserve ambiguity in the key and accept a clarification only where specified. Freeze equivalent keys and grades independently for fresh material.
   * Report each original, raw reply, quoted evidence, verified spans, interpreted effects, remaining uncertainty and independent verdict. Count exact immediate named assignments on ten direct and three ordinary positives separately. On ten other requests and three questions, measure complete correct disposition as well as false single-file predictions. Preserve incomplete or malformed output, missing evidence, changed requirements and stops as failures. Never give a blank answer credit for abstaining.
   * Two independent graders unaware of labels for the arms score the original and reply against the same semantic key. Normalize presentation without adding content, keep the raw replies and note when the format itself may reveal the condition. Preserve disagreements. A score counts only when both agree. Assess intent without requiring B's schema in A. Distinguish model understanding, formatting, correct assignment, delivery and user acceptance.
   * To advance B require at least six direct hits and strictly more than A, preservation of every correct A decision, all 13 other requests and questions correctly interpreted, verified evidence for every proposed name, no false immediate assignment and no altered requirements. A tie at the ceiling is evidence for retaining A in diagnostics. It does not justify extra complexity. Repeat these criteria on a separately authored and pinned 26-case assessment only after a pass. Do not tune on that assessment. Preserve negative findings and reconsider after failure.
5. Measure time and calls separately for the default ledger and the opt-in shared pool. Compare an extra interpretation call with replacing a planner call. A replacement has to produce an equally usable plan, preserving instructions, checks and subtask choices within the same limits, before any delegation or savings claim. Record active policy, reason, margin, draft limit, remaining calls, time window, cancellation, held reservations and returned credits. Preserve mandatory work and review, and zero sends on declined public orders. Do not change pool policy on the basis of simulated slack.

## How much room is actually available?

We replayed the [scripted orchard workflow](../../../tests/test_attachment_intent.py) at 14553f6. We used the original files, automatic planning, the test's programmed responses and 262,144 context. For each limit and setting we created a new Workflow fixture, passed the limit as max_calls and set shared_pool explicitly. The minimum includes eight readers, three merges, a writer and a reviewer. The table shows calls actually dispatched and the number left uncommitted. None of these runs measures model quality or elapsed time on Qwen.

| Limit | Default | Shared pool enabled | Shared planning margin |
| ---: | --- | --- | --- |
| 12 | Stopped, 0 sent | Stopped, 0 sent | Below minimum |
| 13 | 13 used, 0 left | 13 used, 0 left | Planning bypassed |
| 14 | 13 used, 1 left | 13 used, 1 left | Planning bypassed |
| 15 | 14 used, 1 left | 13 used, 2 left | 2 protected, 0 draft calls allowed |
| 16 | 14 used, 2 left | 14 used, 2 left | 2 protected, 1 draft call allowed |

All runs above the 12-call stop completed with scripted replies. At 16 calls both settings used a planner. Under the [opt-in policy](../../../myrmia/tree_planning.py) a second planning send would exceed the [available balance](../../../myrmia/shared_pool.py). The two remaining calls are available for execution. At 15 calls only the default setting used a planner. These observed differences are why the comparison must separate policies.

<details>
<summary>Repeat the ten scripted observations from the repository root</summary>

```sh
MYRMIA_OPENJEV=off MYRMIA_STATE=$(mktemp -d) HOME=$(mktemp -d) python - <<'PY'
from tests.test_attachment_intent import Workflow, respond, rows, cases

case = cases()[2]
for pooled in (False, True):
    for calls in [12, 13, 14, 15, 16]:
        t = Workflow()
        t.setUp()
        try:
            t.get.return_value["default_generation_settings"]["n_ctx"] = 262144
            t.post.side_effect = respond
            print(pooled, calls, end=" ")
            try:
                r = t.submit(
                    case["prompt"],
                    case["inputs"],
                    sole_model=True,
                    shared_pool=pooled,
                    max_calls=calls,
                ).wait(12)
            except ValueError as e:
                print(t.post.call_count, str(e)[:140])
                continue
            trace = r.submission_trace()
            print(
                r.status,
                t.post.call_count,
                rows(trace, "send")[0]["role"]["kind"],
                rows(trace, "tree_planning"),
                trace["balance"]["uncommitted"],
            )
        finally:
            t.doCleanups()
PY
```

</details>

## Before any runtime experiment

Require a separate design and fresh review of what explicit deterministic evidence could permit each effect independently of any model prediction. No silent relaxation for a plausible answer or accurate quote. If this cannot be implemented without spending a call on a stopped order, report that conflict and keep the diagnostic isolated. Do not force the user to write node prompts, choose a route or restate an existing request for the evaluation. A candidate must still preserve existing stops on genuine conflicts and pass the fixed controls and new independent admission gate. Only subsequent unassisted paired installations, actual source access through multiple merge levels, recorded review, publication, reopening, downloaded content and independent grading can establish useful delivery.

The [published benchmarks](../../published-benchmarks.md), [practical projects](../../practical-evaluation.md) and [implementation stages](../../practical-implementation.md) remain separate requirements. No score here passes Stage 1C.
