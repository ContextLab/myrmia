# Did a matching draft recover requested filenames?

**No improvement on independent requests.** Both builds assigned the exact list of new paths for 10 of 24 messages. The candidate changed none of the assigned paths across the 200 independent probes. The [decision rule](../reconcile.md) required at least one gain. Keep the candidate disabled. No live trial of this change was warranted. This was an offline intake test. It measured neither model quality nor delivered files.

| Requests | Exact before | Exact after | Probes per build | Scripted drafts per build | Probes reaching new review | New bindings |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [70 public](public-report.json) | 41 | 44 | 852 | 788 | 226 across 19 requests | 3 |
| [24 independent](fresh-report.json) | 10 | 10 | 200 | 200 | 78 across 9 requests | 0 |

[Public reference](public-base.jsonl) · [Public candidate](public-candidate.jsonl) · [Independent reference](fresh-base.jsonl) · [Independent candidate](fresh-candidate.jsonl)

Each build linked all 1,052 probes. Sixty-four public probes skipped planning. No probe stopped before or after planning. The candidate introduced no wrong paths or lost matches. No disagreements, denials, input-only proposals, empty responses or unrelated proposals changed an assigned path. Neither build called a live service. The probes repeat variants of 94 user requests.

## What failed

On the independent requests both builds got 2 of 10 single names, 1 of 2 pairs and 7 of 12 empty lists right. Nine positive requests were missed. **Five messages that requested no new file still received a named assignment** in both builds. The new check could never correct those because it runs only after intake leaves the destination unresolved.

| Independent cases | Expected | Both builds | What the logs show |
| --- | --- | --- | --- |
| r01, r22 | One new file each | None | No destination review recorded. Both names contain spaces. |
| r04, r07, r10, r14, r19 | One new file each | None | The agreeing draft reached the check. It declined the original wording. For example, r10 names the deliverable with “Name it lockers.json.” |
| r17 | One new file | None | The source role check declined the wording about walk.md. |
| r15 | Two new files | None | Source role uncertain. A one-name rule could not recover both. |
| r05, r12, r24 | Two, one and one | Exact | Already correct. |
| r03, r06, r16, r18, r20 | None | shifts.csv, cues.txt, till.csv, tables.csv, roster-new.csv respectively | Intake treated advice, an example, a withdrawal, an old direction and future approval as current instructions. |
| r02, r08, r09, r11, r13, r21, r23 | None | None | Correct for new paths only. For example, r08 asks for an edit. Its empty list earns no evidence that an edit would succeed. |

Across the 78 additional reviews there were 42 uncertain user directions, 27 uncertain source roles and nine empty draft objects in the absent-proposal control. All nine still linked to runs targeting `response.txt`. See the [messages](cases.json) and [answers](answers.json). In r04 “skip cancellations” describes which orders to include. The rule screens out “skip” even for content instructions. The log identifies uncertainty about the direction and does not isolate the effect of that word.

On public requests only dev10 (`Getting Around.md`), dev22 (`handoff.md`) and dev33 (`teachers.txt`) improved. The final candidate declined prior24 (`friday.txt`) after we tightened the input-role checks. All six recorded drafts from three earlier problems gave the requested name in offline replay. See the `archived` entries in the [public report](public-report.json) and the [diagnostic function](../../../benchmarks/reconcile_results.py). Five drafts gave the name in the instructions and check. The other gave it only in the title. That result says nothing about whether the earlier writers would have finished. We developed the rule with those examples in view.

## Decision

The [earlier direction study](../directions-results/README.md) also failed to translate development gains into independent progress. Stop extending the phrase list. A future intake change needs to examine existing positive assignments as well as missed ones, distinguish references from current authorization and allow the user to resolve uncertainty. Keep these now public cases for regression only. Leave the writer and checker defaults unchanged. Continue the separate [paper access work](../autonomous-access-results/README.md), then revisit first-use delivery and recovery. Neither this study nor the earlier [short-paper results](../short-results/README.md) establish practical success.

## What changed

A queued automatic request can fall through to a generic answer even though the planner names the correct file. The candidate inspects the already recorded draft only when intake left the output unresolved. It requires a single supported root filename, a naming or saving clause in the original request and the identical name in a delivery action or expected-file check. It declines uncertain source roles, conflicts and incomplete proposals. It cannot assign a name based on the planner alone. The complete conditions are in [destination.py](../../../myrmia/destination.py). These English patterns miss valid paraphrases and may still misread indirect instructions. This experiment cannot establish safe handling of arbitrary language.

A match records the original and draft spans, retains the first requirements record and links a superseding one to the assignment. The ordinary named writer, checker and download route handle subsequent work. The planner request is unchanged. Later prompt text and usable output budgets can change because the named route has different instructions. A recorded binding survives reopening even when the default is off. There is no extra model call to choose a filename.

The transaction fixes apply independently. A stop during planning now prevents a later assignment. Failure cleanup checks the stored run link and preserves it. Deferred estimates are restored once after rollback. [Integration tests](../../../tests/test_destination.py) cover both entry points, explicit approval, a wrong save, repair, reopening, large-file tools, limits and interruption. They use test doubles. The [scorer tests](../../../tests/test_reconciliation_study.py) cover conflicting proposals, drops and unlinked changes.

## Inspect or reproduce the comparison

The [plan](../reconcile.md) and [independent case hashes](freeze.sha256) preceded implementation. Both builds used the same driver from the candidate archive. Each call created a new local state directory, supplied the original user prompt, created the project from the recorded sources if present and invoked `Client.submit_prompt` with a sole local worker. The transport returned a synthetic draft. A probe ended at assignment or an intake error. No writer, checker or model ran. The six historical diagnostics use only the existing [driver](../first-use-results/walkthrough.html) and [file](../file-comparison/walkthrough.html) captures.

* Read the independent [requests and sources](cases.json), [path inventory](inventory.json) and [answer key](answers.json). The driver loads the first two. The scorer reads the key after the two logs are closed. For the 70 development requests, use [36 examples](../intent/development.json), [10 controls](../intent/controls.json) and [24 previous cases](../directions-results/cases.json). Each supplied development file contained `input` followed by a line feed.
* Join the logs on `id` and `variant`. For each name in inventory order, starting at 0, the proposals agree, conflict on the check, deny saving or treat the name as a source. The other two proposals contain an empty object or an unrelated name. That gives four probes per name plus two per request. `dispatched` counts calls to the mock. `payload` hashes the exact planner request serialized as JSON with sorted keys. `resolution` records a fallback reason or exact spans and a link to the planner call. An empty array means the additional check never ran. Call and event identifiers can vary between runs.
* Each original request gets one vote for its exact ordered list of new paths. A single desired path uses the agreeing proposal for that name. Otherwise every one-name agreement must match the whole list, using the unrelated proposal if the inventory is empty. A correct empty list says nothing about the quality of a response. Every probe counts for regressions and unsupported changes. The [scorer](../../../benchmarks/reconcile_results.py) also checks that the two planner payload hashes agree and that changes reach the correct linked assignment.
* The frozen cases are now public. Use them only for replication and regression checks. Future independent tests need fresh requests.

From the repository root with Python 3.12 and the project dependencies installed, verify the hashes and regenerate the reports from the saved logs in a new directory.

```sh
(
set -eu
p="$PWD/plans/allocation/reconciliation"
(cd "$p" && shasum -a 256 -c freeze.sha256 && shasum -a 256 -c checks.sha256)
out=$(mktemp -d)
for batch in public fresh; do
    src=public
    if [ "$batch" = fresh ]; then src="$p"; fi
    python3 -I benchmarks/reconcile_results.py "$src" "$p/$batch-base.jsonl" \
        "$p/$batch-candidate.jsonl" "$out/$batch-report.json"
    cmp "$p/$batch-report.json" "$out/$batch-report.json"
done
)
```

To repeat the offline experiment from the two original git trees, run this second recipe from the repository root. Use a fresh output directory. Do not replace the original logs.

```sh
(
set -eu
p="$PWD/plans/allocation/reconciliation"
trial=$(mktemp -d)
mkdir "$trial/base" "$trial/candidate"
git archive f973a769aefbfc1f954d2af6f8e5fa5c47f92387 | tar -x -C "$trial/base" -f -
git archive 1d0cf8a40b58d9bb795c5c645917a2783ab0a4f3 | tar -x -C "$trial/candidate" -f -
export HOME="$trial" MYRMIA_STATE="$trial/state" MYRMIA_OPENJEV=off
for batch in public fresh; do
    src=public
    if [ "$batch" = fresh ]; then src="$p"; fi
    for build in base candidate; do
        python3 -I "$trial/candidate/benchmarks/reconcile.py" "$trial/$build" \
            "$src" "$trial/$batch-$build.jsonl"
    done
    python3 -I "$trial/candidate/benchmarks/reconcile_results.py" "$src" \
        "$trial/$batch-base.jsonl" "$trial/$batch-candidate.jsonl" "$trial/$batch-report.json"
    cmp "$p/$batch-report.json" "$trial/$batch-report.json"
done
)
```
