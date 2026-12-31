# Can a user name one file when attaching text?

**Neither change qualified.** On the first independent test the controller assigned none of ten requested names. We expanded the grammar and recovered six after seeing those requests. On the next independent test it again assigned none of ten, losing a request that worked before the first change. Review also found new assignments for requests involving unwanted extra outputs. We withdrew the expansion. The retained code narrows the first change and still misses the garden request.

[Original plan](plan.md) · [First independent failure](revision.md) · [Recovery](recovery.md) · [Next experiment](next.md) · [Earlier live study](../operator-return/live.md)

## What the numbers mean

A correct assignment means the controller selected the requested filename on the root task. A stop or `response.txt` misses a requested name. A send means a call to a scripted worker. A callback means an independent test reached a caller-supplied router. A stop before both spends no calls. These tests cannot establish model quality, user acceptance, savings or successful unassisted delivery.

| Requests | Baseline b893038 | First change 6dd2add | Withdrawn 6bfd31d | Retained 14553f6 |
| --- | ---: | ---: | ---: | ---: |
| Schedule, direct orders assigned correctly | 0/10 | 7/10 | 7/10 | 7/10 |
| Schedule and controls, negatives stopped with no send | 30/30 | 30/30 | 30/30 | 30/30 |
| Additional challenges stopped before routing | 8/17 | 17/17 | 17/17 | 17/17 |
| Earlier practice, requested names assigned | 1/5 | 1/5 | 1/5 | 1/5 |
| Reused live prompts assigned correctly | 0/2 | 2/2 | 2/2 | 2/2 |
| Library, direct orders assigned correctly | 0/10 | 0/10 | 6/10 | 0/10 |
| Library, negatives stopped with no send | 10/10 | 10/10 | 10/10 | 10/10 |
| Garden, direct orders assigned correctly | 1/10 | 0/10 | 0/10 | 0/10 |
| Garden, negatives stopped with no send | 5/10 | 5/10 | 5/10 | 5/10 |
| Library and garden, ordinary named requests assigned correctly | 0/6 | 0/6 | 0/6 | 0/6 |

The trials use identical inputs and settings across versions. Fresh authors supplied library and garden separately without seeing the code or results. Garden was pinned at e9ece1e before scoring. The floor on each independent test was six of ten direct assignments with strict improvement, no lost correct assignments, no newly unauthorized actions or regressions in ordinary prompts. Both failed. Neither packet is independent for future development.

## Which requests still missed?

* [Schedules](riders.json) 5, 12 and 20 still stop. They include a weekday exclusion, an instruction about unchanged service and a condition on whether the source supplied a date. Of the 30 negatives including [additional controls](controls.json), riders 3 and 16 and controls 5 and 8 took a separate grouped route. Those four reached the router in the callback test in all versions. They made no worker calls in the fixed-worker test.
* [Follow-ups](followups.json) 2–6, 10, 12, 13 and 15 previously reached a worker. Both changes stop all 17 before routing. The mock only asked a question on the original nine. No external action or publication was observed.
* [Practice](../operator-return/wording.json) is unchanged. Only 5 reached its requested name. 2 stopped. 1, 3 and 4 selected `response.txt`. Seven non-orders produced three stops and four generic assignments.
* [Library](library.json) direct requests 1–10 all stop in the retained version. Only the withdrawn revision assigned 1, 4, 6, 7, 8 and 10. Negative 11 reached the grouped callback in every version. Ordinary requests 21 and 23 selected `response.txt`, 22 stopped, and questions 24–26 selected `response.txt`.
* [Garden](garden.json) 1 asked for a shift plan using both notes, counting only firm replies and flagging unfilled spots. Only the baseline assigned crew-plan.txt. On the retained version, 1–4 and 6–10 stopped despite recognizing the name. “Draft rain-note.txt” in 5 missed name detection and went to `response.txt`. No negative got a requested named assignment. 11, 14, 15 and 16 stopped before routing. 12 reached the grouped callback but made no send. 13 and 17–20 each sent once for a generic response, unchanged across versions. Of the ordinary prompts, 21 and 24–26 got generic assignments and 22 and 23 stopped. A generic assignment cannot establish that a reply would respect a request to wait.

## What the reviewers found

The [separate review packet](review.json) includes constructions from the tests and fresh reviewer examples. The first three rows count **incorrect assignments**. Each reached the router in a separate probe and sent one scripted call in the fixed-worker test. None published a file.

| Probes | Baseline | First change | Withdrawn | Retained |
| --- | ---: | ---: | ---: | ---: |
| Challenges incorrectly assigned | 46/270 | 23/270 | 0/270 | 0/270 |
| Extra copies after “in plain English” incorrectly assigned | 0/10 | 0/10 | 10/10 | 0/10 |
| Same extra copies after “with the times” incorrectly assigned | 10/10 | 10/10 | 10/10 | 0/10 |
| Saturday departures or service dates correctly assigned | 4/4 | 4/4 | 0/4 | 4/4 |
| Additional positive controls correctly assigned | 12/29 | 13/29 | 29/29 | 13/29 |
| Simple time and matching attachment count correctly assigned | 2/2 | 2/2 | 2/2 | 2/2 |

The withdrawn code passed 184 focused tests before reviewers found the extra copies and the lost date requests. The first change already stopped the opening “Write note.txt in plain English.” Testing the same endings with a working opening revealed ten more failures. Both sets include separate checks as well as instructions in the goal. The retained code stops these and 23 challenges involving recipients, conditions, delays, changes to inputs, extra documents, delivery channels and attachment counts. All other rows across the 448 observations match the first change. Of the withdrawn code's gains, the retained version loses controls 7–14 and 17–24 as well as six library requests. These probes cover specific mistakes. They cannot establish reliable interpretation of arbitrary language.

Two changes disappear in the totals. Compared with the baseline, the first change stopped 28 wrong assignments, retained 18 and introduced five more (challenges 35–38 and 77). The retained code stops all five. It also retains a baseline loss alongside garden 1. Control 10, “Write note.txt. Keep the names confidential.”, worked at baseline and in the withdrawn revision only. Controls 6 and 27 now work, bringing the net count from 12 to 13.

**Two further losses outside the fixed packets.** After scoring, a reviewer identified “Write note.txt with the dates. Omit duplicates.” and “Write note.txt with the number of business days.” We repeated both with the runner's SCHEDULE inputs and no separate check. At 6dd2add each got note.txt, one scripted send and a separate callback. At 14553f6 each still recognized note.txt but stopped before either. The extra-copy and delay checks also catch legitimate content. The 448 comparisons above exclude these two later probes. This is a known cost of keeping the stricter checks until the language decision can be assessed separately.

## What the harness actually did

The [runner](../../../benchmarks/attachment_intent.py) uses `Client.submit_prompt`, automatic format, a local mock as the sole model, 32,768 context, 16 calls, ten minutes, no repair and planning off. It records detected names, predicate entry, selected root, dispatches and final outcome. An observer wraps the actual predicate. A second submission uses a router that immediately raises to measure whether routing began. This probe checks for zero sends and does not inspect the trace. The first exploratory run omitted model identity and could not demonstrate matched replies. The fixed-worker comparisons check reply identity, exact user goal, dispatches and balances.

The mock always asks “When does pickup start?” Short assignments save a question. On the long orchard case the first reader tries twice because a question is invalid there. The original run reported no spare project calls. The current diagnostic identifies the specific reader that used its local follow-up allowance. This can happen while the run still has calls left. No prompt was rescued and no assignment in these tables was graded as a successful delivery.

In a separate [scripted controller test](../../../tests/test_attachment_intent.py), we used the original choir and orchard requests, automatic planning, a mock reporting 262,144 context and the ordinary 16-call limit. The test supplies the plans, facts, correct text and approvals. The planner, section boundaries, message assembly, checks, reservations and storage are exercised by the harness.

| Request | Minimum | Calls including planner | Recorded work after planning |
| --- | ---: | ---: | --- |
| Choir | 2 | 3 | Writer and reviewer |
| Orchard, 88,901 bytes | 13 | 14 | Eight section readers, three merges over two levels, writer and reviewer |

The test follows “pears”, “14 crates” and “east gate” from the section replies through both merge levels to the writer and checks the final merged evidence in the review prompt. The original planner lacked those facts. After the [planner update](../planner-inputs/README.md), the opening sample includes the first 3,321 bytes of the orchard log. It names the fruit. Only later sections contain the corrected quantity and gate. The reference number can appear directly and the reviewer also has source context. The test establishes message transfer. It cannot show independent discovery or reliance on summaries alone. At 12 calls the orchard request stops without a send. At 13 it finishes without a planner. Reopening verifies original input and publication bytes. A separate CLI test checks that failed review withholds delivery.

## Reproduction

From a repository checkout with the four revisions available, use Python 3.10 or later with assertions enabled. The script comes from the current checkout. The runtime comes from each exported tree. Leave the working directory at the repository root. Running the module with `-m` for the historical comparisons could select the checkout first.

```sh
set -eu
scratch=$(mktemp -d)
for rev in b893038 6dd2add 6bfd31d 14553f6; do
    mkdir "$scratch/$rev"
    git archive "$rev" myrmia | tar -xf - -C "$scratch/$rev"
    for cohort in development library garden review; do
        PYTHONPATH="$scratch/$rev:." MYRMIA_OPENJEV=off \
        MYRMIA_STATE=$(mktemp -d) HOME=$(mktemp -d) \
        python benchmarks/attachment_intent.py "$cohort" > "$scratch/$rev-$cohort.json"
    done
done
MYRMIA_OPENJEV=off MYRMIA_STATE=$(mktemp -d) HOME=$(mktemp -d) \
    python -m unittest tests.test_attachment_order tests.test_attachment_intent
```

Compare decoded JSON by request ID. Each row includes the expected name or null, the names recognized, whether the predicate ran, the observed assignment and send count, the outcome and the separate callback result.

| Packet | Baseline | First change | Withdrawn | Retained |
| --- | --- | --- | --- | --- |
| development | [Before](development-before.json) | [After](development-after.json) | [Revised](development-revised.json) | [Retained](development-retained.json) |
| library | [Before](library-before.json) | [After](library-after.json) | [Revised](library-revised.json) | [Retained](library-retained.json) |
| garden | [Before](garden-before.json) | [After](garden-after.json) | [Revised](garden-revised.json) | [Retained](garden-retained.json) |
| review | [Before](review-before.json) | [After](review-after.json) | [Revised](review-revised.json) | [Retained](review-retained.json) |

## Verification

The focused checkout suite passed 175 tests. The strict documentation build passed. Independent wheel and source archive installs with Python 3.12 each passed 39 tests, reproduced all 448 retained records and replayed the 12 archived operator submissions. Both used the source archive's tests, benchmarks, plans and docs from outside the checkout. We verified the imported runtime was under the respective environment's resolved installation prefix. The initial path check resolved only one side of the macOS temporary directory alias. We corrected the check before running the suites.

The package checks included the [previous attachment tests](../../../tests/test_attachment_order.py) covering an excluded source, three merge levels and the 17/18 call boundary. The [two walkthrough checks](../guided/steps.md) also passed independently in offline Chromium at 390 and 1280 pixels. These replay earlier observations. No new Qwen submission, publication to a package index or published benchmark result is part of this comparison.
