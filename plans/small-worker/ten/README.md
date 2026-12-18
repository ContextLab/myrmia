# Ten more questions for the small-worker harness

**Development experiment.** The tram benchmark explicitly selected
`graph.answer_question()` and set a 12-call budget. The developer changed
the translation prompt and output format after seeing two failures. The
recording shows the resulting implementation on a familiar problem.
This guided experiment did not measure ordinary `ask`. The subsequent
[baseline](../../stage-0/README.md#tram-from-entry-to-first-stop) and
[ordinary tram walkthrough](../../stage-1/tram.html) show those attempts.
See the [practical evaluation plan](../../practical-scope.md).

[Open the Qwen4-35B execution trace](tram.html) in a browser. On GitHub,
download the HTML file first. This separate run starts with just the two
tram files and the question “Starting at Quay, which stops can I reach
after exactly four tram rides?” It is excluded from the formal-goal
comparisons below.

Qwen chose Quay and four `nextStop` moves. The question left the edition
open, so Myrmia ran both. Edition 6 had no outgoing ride from Quay.
Edition 7 returned Abbey, Museum and Park. Qwen supplied the first two
ride results in edition 7. Python supplied the empty set in edition 6 and
finished edition 7 when the shared 12 calls ran out. Lean checked each
generated request and its answer. Matching “tram rides” to `nextStop`
was a model judgment.

The report includes each message, response, workspace request, handoff
and final check. The JSON download contains the completed run. Expand
the section under call 1 to inspect two separate earlier attempts that
stopped at translation. To make a fresh capture with the same local setup, run
`python3.12 -B -m benchmarks.tram_trace > tram-run.json` from the project
root. The recorder observes the stock path worker without changing its
prompts, decisions or answers.

**Qwen4 35B A3B solved eight of ten questions with checked steps and no
Python answer repairs.** It got one right directly and six without repairs
in the original harness. Llama 3B needed Python on every step in both runs.
OpenJev 9B answered more steps correctly after the changes, yet lost its
one complete success. The exact solver alone got all ten right in 0.323 s.
For these formal questions, it was the fastest and simplest solution.

| Model | Direct correct | Original without repairs | Revised without repairs | Original children correct | Revised children correct | Python repairs before → after |
|---|---:|---:|---:|---:|---:|---:|
| Llama 3B | 0/10 | 0/10 | 0/10 | 0/27 | 0/27 | 27 → 27 |
| OpenJev 9B | 0/10 | 1/10 | 0/10 | 6/27 | 11/27 | 21 → 16 |
| Qwen4 35B A3B | 1/10 | 6/10 | 8/10 | 19/25 | 22/27 | 6 → 5 |

Every direct and checked whole prompt fit. No whole-task first response
with workspace access was correct in either run. In the original, Qwen
solved pottery after two file listings, skipping two children. All other
checked successes without repairs required decomposition. In the revised
run, Qwen solved 19 of the 24 steps where copying every visible target
would fail. OpenJev solved eight and Llama solved none.

All 60 original and revised checked outputs verified and reopened correctly.
The difference between **7/30 and 8/30 without repairs** masks changes in
both directions. In both runs, the model supplied a correct last answer in
9/30 cases. Two original and one revised success at the final step depended
on a Python repair earlier in the path. Here are the number of Python step repairs in each run.
Zero means that the model supplied the required answers. The only correct
direct response was Qwen on orchard stalls.

| Task | Llama original → revised | OpenJev original → revised | Qwen original → revised |
|---|---:|---:|---:|
| Orchard stalls | 1 → 1 | 1 → 1 | 0 → 0 |
| Pottery kilns | 2 → 2 | 0 → 1 | 0 → 0 |
| Festival posters | 3 → 3 | 2 → 1 | 0 → 0 |
| Tea shipment | 4 → 4 | 3 → 1 | 0 → 0 |
| Ferry transfer | 2 → 2 | 1 → 1 | 1 → 0 |
| Prop cupboards | 3 → 3 | 3 → 2 | 2 → 0 |
| Recording sessions | 2 → 2 | 2 → 2 | 0 → 1 |
| Four tram stops | 4 → 4 | 3 → 3 | 2 → 4 |
| Trail maps | 2 → 2 | 2 → 2 | 0 → 0 |
| Bike fleet | 4 → 4 | 4 → 2 | 1 → 0 |

Qwen recovered the ferry, prop and bike questions but dropped Montréal
on the recording question. On the tram cycle it missed Park on ride one,
reversed the correct order on ride two, missed Quay on ride three and
returned only Abbey on ride four. Each attempt used the corrected preceding
set, so the later misses were independent of passing along a wrong answer.

Two independent designers supplied five questions each. A third reviewer
checked the input rows and hand answers with separate SQL joins. Each case
starts with a name and follows one to four directed links through records.
The task is to return the distinct endpoints in sorted order. These are
public development problems in one task family. They test decomposition,
evidence selection and handoffs. The controller receives a formal goal, so
a success says nothing about translating free prose into a correct goal.

## The questions and checked answers

The source files [A](../../../benchmarks/worker_ten_a.json) and
[B](../../../benchmarks/worker_ten_b.json) contain the full questions, tables,
intermediate sets and why each case is tricky. Only the specified start,
edges and source data go into the worker's assignment. A label on a file
does not identify a unique file.

| Question | What can go wrong | Checked answer |
|---|---|---|
| Which stalls does Pine Farm supply? | Mixing editions or including Pine farm | Stall 2, Stall 3, Stall 7 |
| Which kilns did the club's sessions use? | Confusing a request with actual use | None |
| Who printed the Tide Festival posters? | Losing a branch when two acts share a poster | Bay Press, Ink Mill |
| Which stores received Lot 42? | Applying one edition to four different steps | Fig Mart, Plum Shop |
| Where can two ferries from Cove take you? | Reversing a leg or mixing up the number of rides | Lime, Rock, Sand |
| Who manages the cupboards for the play's props? | Following a prop with no matching cupboard | Imani, Ravi |
| Where was Été "Live" recorded? | Dropping punctuation, accents or case | Córdoba, Montréal |
| Where can four tram rides from Quay take you? | Treating a return to Quay as the end | Abbey, Museum, Park |
| Who stocks maps of Pine Ridge? | Dropping a second file called stock or counting a store twice | Camp Store, Depot Books, North Outfitters |
| Which suppliers serve the district's bike fleet? | Ignoring later files or combining unrelated rows | Forge Works, Oak Components, Reed Metal, Willow Wire |

The ten specifications span 26 files and 117 rows. The independent check
matched all 17 intermediate sets and ten final sets. It also checked the
45 direct lookups, 23 compositions and 66 source citations in the ten
[exact explanations](exact.jsonl). Distinct paths can lead to the same
answer. In the tram example, the sets after each ride are Museum and Park,
then Grove and Market, then Hill and Quay. Hill leads to Abbey and the
second visit to Quay makes both Museum and Park reachable again.

## How to read the results

- **Direct** uses one detailed prompt with all records, a JSON array grammar
  and no workspace. We check the exact sorted list, including duplicates.
- **Original** and **revised** try the entire task with workspace commands
  enabled if it fits. A failed whole attempt leads to one assignment per
  step, further divided if necessary. One assignment can use several calls.
  The next step always receives a checked set, even when Python had to
  supply it. A correct late step can depend on an earlier repair.
- **No repair** means every required proposal after routing was supplied
  correctly by the model. Python still plans the path, computes a complete
  reference, checks every proposal, combines results, and verifies the
  final answer. A wrong whole answer can be recovered by correct children.
  The formal goal uses the Python verifier. These runs did not invoke Lean.
- **Exact** runs the graph without a model. Each checked trial saves a result,
  closes the client and verifies the result again with a new client.

## What changed

The original prompt told a child to exclude intermediate names even when
those names were the child's answer. Children now stop after one specified
edge and return its targets. The workspace header no longer demonstrates
a specific file request. A failed exchange closes its node with an explicit
reason so siblings can tell it ended.

For the revised trials we also enabled `PathWorker(..., scope_rows=True)`.
Python selects the current edition and relation and attaches the original
file number and zero-based row index. The child still has to match the
source names. The independent check uses the original rows. This is extra
controller work. Across all 27 potential unsplit steps, the filter reduces
355 row appearances to 128. On three steps, simply returning every visible
target would succeed. These are the first festival step, the second tea step
and the first prop step. The remaining 24 require selection. A model that
solves a task whole never sees those child prompts.

We changed multiple things together after inspecting early failures. The
revised run is exploratory. A difference between it and the original
cannot be attributed solely to prompt wording or row filtering. After the
9B model lost a task it had previously solved, we added a follow-up using
the same revised instructions without filtering. This compares the default
full batch with the filtered batch plus its position metadata and explanation.

**What did filtering change for OpenJev?** All ten whole prompts and
replies were identical between the filtered and unfiltered follow-up
conditions. Each used 37 calls without any tool request. The same checked
subjects went to all 27 children. With all rows visible, seven were right,
20 needed repair, and pottery required no repair. With filtering, seven
previously wrong children succeeded and three previously correct ones
failed. The net result was 11 correct steps but zero complete tasks without
repair. In both conditions all ten final checked answers verified and
reopened. Filtering remains optional.

**Did the workers get better at choosing names?** For a closer comparison,
pair each model and step attempted in both the original and revised trials.
Exclude the nine pairs where returning all visible targets would work in
the filtered version. Among the remaining 70 pairs, exact matches went
from 22 to 25. Ignoring order, workers got the right names on **27 of 70
in both conditions**. This exploratory comparison is one reason to avoid
claiming that the revised prompts improved reasoning.

After the captures, a reviewer identified another wording issue. Workspace
replies appear above the instructions, which referred to evidence below.
The current prompt distinguishes contextual replies from the batch that
contributes to the result and makes requesting context an alternative to
answering. The scripted tests cover this clarification. None of the model
scores measure that last wording change.

## Where the controller helped

**Recovering from an incorrect answer.** On the pottery question the original
9B whole-task response listed all four kilns. The first child returned
`["Glazing"]`, the club's only session in edition 8. The next returned
`[]`. Glazing used Kiln A in edition 7 and only requested Kiln C in edition 8.
The revised filtered child saw the two edition-8 uses rows. It returned both
Kiln B and Kiln D even though those rows belonged to other sessions. Python
rejected the proposal and supplied the empty set. The final checked answer
was identical in both runs.

**Filtering out distractors.** In the original checked runs, 54 children
needed repairs. Of these, 32 included all the correct names plus extras,
five missed names and included extras, and four omitted names. Another
six were order errors, two hit the output limit, and five ended with a
repeated request or an exhausted call budget. Of ten length stops across the direct and original
checked trials, nine left incomplete lists. One 3B tea reply still parsed.
Each of the ten had already included at least one incorrect name.

**Formatting a set.** The original 9B festival workers proposed the acts in
the order Reeds, Echo and the shops in the order Ink Mill, Bay Press. The
names were right. The order was wrong. An optional controller change,
`normalize_sets=True`, now sorts and deduplicates endpoint proposals before
a second check. It records each such success as `normalized`. An extra or
missing name still fails. The option was off during every measured trial.

Testing the recorded arrays separately identified six original order errors
and no duplicate-only errors. Counting those six as formatting work would
reduce the 54 repairs to 48. It would recover the 9B festival task and
the 35B bike task, bringing the original 7/30 to 9/30 with formatting
assistance. The two order errors in the revised trials both occurred on
tasks with other errors. Giving credit for correct sets in any order
therefore reverses the aggregate comparison to 9/30 original and 8/30
revised. These counts use fixed replies. A new run could take different
actions. The experiment does not establish an overall improvement.

**Access to context.** All 53 original commands listed files or checked
empty notes. None fetched facts from the underlying files. The 3B worker
made 44 file requests originally and 56 after the example was removed.
A separate scripted bike test navigates two levels of parts using live
handles, reads a fragment of the fifth file, posts a note and retrieves
both that unverified note and a prior checked union in the next child.
The test deliberately limits retained workspace history to one response.
It checks that the protocol works. It provides no evidence of a model
learning to use that protocol.

## Inference and workspace use

Each row sums ten questions. Input counts include repeated context.
Requests are a subset of calls. They include repeats stopped before a tool
ran. A length stop counts as a failed reply, even if the prefix parses.
The transport passes an empty string to the
worker after a length stop, so consult the raw `finish` field when a node
reports `empty_reply`. The direct and original records share [one file](baseline.jsonl). The
[revised trials](revised.jsonl) and [9B follow-up](unscoped.jsonl) are
separate. In each checked trial, `attempts` use zero-based half-open call
ranges into `prompts` and `trace`. `tools` records each attempted tool
window, while `handoffs` shows the checked set supplied to the next step.

| Model | Condition | Calls | Requests | Length stops | Input tokens | Output tokens | Seconds |
|---|---|---:|---:|---:|---:|---:|---:|
| Llama | Direct | 10 | 0 | 6 | 3,771 | 453 | 35.885 |
| Llama | Original | 76 | 44 | 3 | 42,401 | 1,205 | 256.051 |
| Llama | Revised | 73 | 56 | 1 | 34,736 | 1,171 | 241.733 |
| OpenJev | Direct | 10 | 0 | 0 | 3,597 | 242 | 81.195 |
| OpenJev | Original | 37 | 0 | 0 | 18,275 | 564 | 323.644 |
| OpenJev | Revised | 37 | 0 | 0 | 15,495 | 573 | 237.222 |
| OpenJev | Revised without filtering | 37 | 0 | 0 | 17,307 | 553 | 258.522 |
| Qwen | Direct | 10 | 0 | 1 | 3,707 | 117 | 62.206 |
| Qwen | Original | 43 | 9 | 0 | 22,395 | 397 | 359.432 |
| Qwen | Revised | 46 | 11 | 0 | 20,489 | 385 | 305.996 |

The revised trials used 156 calls, the same as the original checked trials.
Stopped repeats rose from five to 22. Of 67 revised requests, 65 asked
for file listings. Qwen also read the first 192 bytes of a prior assignment
on the ferry task and listed two groups in the file hierarchy on the tram
task. The fragment did not include a prior result. Of 53 original requests,
48 executed and 47 reached a later prompt. The bike worker used its last
call for a listing. Of 67 revised requests, 45 executed and all 45 reached
a later prompt. No model read file contents through a tool or posted a note. All
the needed facts were already supplied in the prompts. These ten examples
cannot establish how well a model navigates oversized evidence.

## Reproduce the checks

From the repository root, run the independent audit with Python 3.12.
It needs only the standard library. It derives answers and citation trees
from the two source files, rebuilds the workspace data for these trials,
checks call intervals and tool windows, and totals repairs and costs.
None of the measured tasks needed a file or row split.
The unit tests exercise splitting and workspace access separately.

```sh
python3.12 -B -m benchmarks.audit_worker_ten
python3.12 -B -m unittest tests.test_worker_ten tests.test_task_context
```

To replay the actual controller, use the original source for each capture.
The first snapshot fixes the ten specifications before inference. The second
clarifies the human descriptions and changes the harness. Start names,
operations, facts, file order and expected sets are identical. The third
snapshot adds the unfiltered follow-up under the revised instructions. Running
`--phase baseline` on a newer checkout would instead use its newer prompts.

```sh
captures="$PWD/plans/small-worker/ten"
work=$(mktemp -d)
mkdir "$work/original" "$work/revised" "$work/followup"
git archive 151ad7c myrmia benchmarks | tar -x -C "$work/original"
git archive 8581c61 myrmia benchmarks | tar -x -C "$work/revised"
git archive 2d94077 myrmia benchmarks | tar -x -C "$work/followup"
PYTHONPATH="$work/original" python3.12 -B benchmarks/replay_worker_ten.py \
    "$captures/exact.jsonl" "$captures/baseline.jsonl"
PYTHONPATH="$work/revised" python3.12 -B benchmarks/replay_worker_ten.py \
    "$captures/revised.jsonl"
PYTHONPATH="$work/followup" python3.12 -B benchmarks/replay_worker_ten.py \
    "$captures/unscoped.jsonl"
```

Replay checks the source version, regenerates the complete prompts,
executes the tools, feeds back the saved responses, compares all fields
except elapsed time and reopens each checked result. The recorded prompts
and windows stand in for the tokenizer's fit decisions. The original token
counts, stop reasons and model outputs remain observations from inference.

For fresh inference on the same Mac with the three weights installed at
the paths in [the server helper](../../../benchmarks/prompt_quality.py),
use those three source directories in the same shell. Run sequentially.
Each file begins its model blocks with the weight and source hashes.
Generation can vary across machines and server builds.

```sh
(cd "$work/original" && python3.12 -B -m benchmarks.worker_ten --phase exact) > "$work/exact.jsonl"
(cd "$work/original" && python3.12 -B -m benchmarks.worker_ten --phase baseline \
    llama3b openjev9b qwen35b) > "$work/baseline.jsonl"
(cd "$work/revised" && python3.12 -B -m benchmarks.worker_ten --phase revised \
    llama3b openjev9b qwen35b) > "$work/revised.jsonl"
(cd "$work/followup" && python3.12 -B -m benchmarks.worker_ten --phase unscoped \
    openjev9b) > "$work/unscoped.jsonl"
python3.12 -B -m benchmarks.audit_worker_ten "$work"
```

Each server runs locally with four CPU threads, one slot, reasoning mode
off, temperature zero and seed 42. The context is 1,024 tokens. The plain
prompt limit is 896, with the remaining 128 for wrapping, up to 48 output
tokens and margin. We also check the wrapped prompt plus 48 against the
context. The budget is 12 chat completions per checked task. Tokenizer
queries and Python checks use time but do not count as completions.
Inference runs with one loaded model at a time. Times include staging and
reopening on checked tasks, exclude loading the weights and can be affected
by other work on the machine.
