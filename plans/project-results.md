# Reopen the result of a submission

**First change for Stage 1B.** A person needs to find what Myrmia delivered even if the first attempt failed. When I ran `myrmia artifacts` on temporary copies of the four [recorded submissions](allocation/shared-identifiers-results/README.md) at f821b16, the two successful cases each listed 33 files. Only one was a current root publication. The two failures listed 35 and 30 files, including four published child files each. Neither had a delivered answer. This is a real workflow problem even when model quality is unchanged.

## One inventory across the interfaces

1. Derive a versioned result manifest from the existing committed requirements, accepted additional edits, root task and artifact events. Reopen on demand. Keep existing trace results and file APIs compatible. Never rewrite stored traces or infer publication from disk contents. Only the latest root publication of a completed run is current. Every candidate, superseded publication and child is separate. Retain full relative paths, attempt and task IDs. Avoid duplicate scans and avoid loading the full call log just to list results.
2. List each recorded named output and each required source edit with the actual target name. For text, exact or page work use the bound output path when available. Track unnamed requirements by their recorded descriptions with fulfillment unassessed. Qualify the inventory as the recorded contract only. No inventions from filenames or new prompt parsing. State what is missing, what exists only in a candidate and what was published. A matching name establishes only a path match. Never infer semantic fulfillment, human approval or verified file bytes. Preserve an empty or unknown contract on preflight failures and legacy jobs. Separate run status from item status and distinguish pre-run status. Retain current behavior on incomplete disk writes. Use existing file access controls.
3. Add `Run.result_manifest()`, a JSON field on linked submission traces and `myrmia results KEY` with a separate candidate view, supporting both submission and run IDs on linked jobs. Keep `artifacts` as the old full filesystem inventory. Include available submission IDs in pre-run CLI errors. Surface item states in board submission details above the existing version-specific downloads. Preserve candidate labels. Use text nodes and the existing path validation. No prompt, worker or call-budget changes. Update CLI, Python, prompt and board guides, handoff, and the implementation plan.
4. Exercise successful, interrupted, rejected, pre-run, reopened and revised work across processes, including nested duplicate basenames, root and child attempts, additional edits and unrelated files. Reconcile old and new output against the four untouched private records on disposable copies. Test a real board session against stored results on desktop and mobile, check keyboard operation and compare downloaded bytes. Run affected tests, static checks, strict docs and package replay. Fresh reviewers check each change before and after implementation. The inventory must yield one current file per successful vehicle run and none on either ticket failure. No new model quality claims.

## What follows

Queued ordinary project prompts still reject named multi-file delivery. Plan this separately around the existing workspace, assignment, resource, verification and atomic publication path. Preserve the string contract of Client.ask. Require the same effective request, user-selected model policy, planner decisions and checks on equivalent interfaces. Address typed permission responses, extension wording, revisions and independent new-user tests. This inventory addresses one part of the [implementation plan](practical-implementation.md). The matched 32-start comparison and the two strict walkthroughs remain necessary. Continue the [paper control](allocation/project-token-fit.md) independently.

## Review refinements

Match the single latest root publication by event identity. A reopened run has no current file until it completes again. Compare the same relative target inside each root version independently. Never combine child files or multiple incomplete versions to claim a complete set. A rejected or superseded candidate is historical. A source and destination may differ. For “Fix main.py and return the modified source as result.py”, keep both recorded obligations and the edit source main.py, both targeting the one result.py. Do not report a missing main.py. Track a candidate match by version, including saved partial work, independently of current publication.

Use one consistent database snapshot with narrow queries on the lightweight API and CLI. Avoid constructing a Submission there because loading it can read every event to restore deadlines. Compute the same inventory from the rows already present during trace rendering. Check consistency during concurrent publication and reopening, with over 500 events, a pre-run failure, and a legacy run with no submission. Leave the latter accessible through its existing APIs and explain the missing link. Never fall back to listing working files.

Report pre-run cases on traces, CLI and board even without a Run. Distinguish recorded but unstarted targets from a request rejected before contract capture. Include a nested, two-edit Job through the actual public API using scripted transport and test actual saved files. Keep a real autonomous multi-edit attempt, immutable per-version manifest history and ordinary multi-file delivery as open gates. This derived view does not establish any of those.

## Checks on the implementation

The [Python guide](../docs/python.md#check-what-a-run-delivered) defines the manifest fields. The full local history retains all earlier versions. The new command lists only saved root versions with `--candidates`. A separate checked work product still requires inspecting the actual files and their checks.

| Archived first outcome | Files in the original CLI listing | Saved root candidates | Current root files | response.txt |
| --- | ---: | ---: | ---: | --- |
| Vehicles A | 33 | 1 | 1 | Published |
| Vehicles B | 33 | 1 | 1 | Published |
| Tickets A | 35 | 2 | 0 | Candidate only |
| Tickets B | 30 | 0 | 0 | Missing |

Using a disposable copy per run, I compared the Python manifest, the full trace and separate CLI processes with both IDs. Earlier version records matched the original traces. The two delivered files matched the originally downloaded bytes. Old outcomes remain unchanged.

The [offline tests](../tests/test_result_manifest.py) use the normal Client with simulated inference. They cover renamed edits, rejected requests, older records, two same-name outputs in different folders, concurrent snapshots and resumption. The [project tests](../tests/test_project_inputs.py) cover an interrupted process and a halt after only one of two target files was written. The [browser test](../tests/project_browser.py) reopens a saved state with a new Client, selects the publication by keyboard and checks both nested downloads against the saved bytes at 390 and 1,120 pixels. It uses a new browser and controller in the same test process. These are interface checks. They do not demonstrate a model building a project unaided.
