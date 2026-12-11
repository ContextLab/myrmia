# Contributing to Sippy

Sippy is in the brainstorming phase. The most useful contribution right now is a small job that helps us decide when to solve directly, ask for help, or split the work. You can contribute a fixture, review the proposed user experience, or help design the first controller experiment.

## Share a task

Post your example as a comment on [issue #1](https://github.com/ContextLab/sippy/issues/1). A few lines and a tiny, shareable input are enough. Include the following details if you know them.

| What to include | Example |
| --- | --- |
| The job and deliverable | Merge two instruments’ exports into a CSV with columns `event,time_ms`. |
| A check someone else can run | Given A at 2 s and B at 1,500 ms, expect exactly `B,1500` followed by `A,2000`. |
| Available workers and limits | One local GPU, no cloud spend, eight calls, ten minutes. Input files must stay on the host. |
| An interesting failure | Both readers pass their own tests, but the combined report puts A first. |
| What you need back | The corrected report and the check that passed, or the partial report and the first unresolved mismatch. |

Use invented or public inputs that others can share and rerun. For interface feedback, point to a specific card or step in the [README walkthrough](README.md#inside-the-run) and describe the decision you were trying to make.

## Help with the first experiment

The proposed first milestone uses scripted workers and the two CSV rows above. It needs no provider credits. Pick one outcome and describe the sequence of events and what a caller should observe.

| Scenario | Evidence to look for |
| --- | --- |
| A repair succeeds | The root check fails on version 1. The owner integrates the repair, checks version 2, and publishes that version with its passing result. |
| The repair would exceed the budget | The controller preserves the partial report and failed check, explains the limit, and returns control to the caller. |
| A human halts the repair | The subtree accepts no new work. A late result cannot replace the partial report. The run records when the in-flight attempt is accounted for. |
| The controller restarts just after dispatch | The event history accounts for the reservation and the outstanding attempt before any retry. One dispatch cannot produce two paid jobs on replay. |

If you want to help evaluate routing, propose a held-out task with an independent check. We want to compare a direct worker, a cheap worker with a fallback, and a run allowed one split on the same inputs. Count failed runs when calculating spend per verified completion. Record false accepts, local GPU time, and latency so we can see what a split actually bought.

## Propose a change

For a design question, join the issue discussion. For a concrete edit, fork the repository, make the change on a branch, and open a pull request against `main`. Link the relevant discussion and describe the user-visible outcome. Include the expected result for a fixture or a rendered preview for a visual change.

The [original proposal](https://github.com/ContextLab/sippy/issues/1), [design review](https://github.com/ContextLab/sippy/issues/1#issuecomment-7629720303), and [proposed design](https://github.com/ContextLab/sippy/issues/1#issuecomment-7629931218) explain the routing and verification decisions behind the walkthrough.
