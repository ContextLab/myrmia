# The festival planner stopped before the changes

**The visitor got no itinerary.** Myrmia spent all 11 optional calls reading the start of a 16,530-byte festival packet. It reserved five more calls for execution and review but stopped without using them. The comparison then failed during data collection. No direct or shared-pool run started. No eligible reply exists for either independent grader.

[User prompt](prompt.txt) · [Festival packet](paper.txt) · [Independent grading key](key.md) · [Frozen plan](plan.md) · [Comparison status](results.json) · [Excluded attempt](diagnostic.json)

## What actually happened

A fresh Codex agent designed this fictional case. A visitor needs Sunday times, rooms, supplies and supporting record IDs for three workshops. A current itinerary requires combining the programme with the final change log. Myrmia received the unedited prompt and one text attachment. The only model was local Ollama `qwen4:35b-a3b-dflash2-nvfp4`, with 262,144 context and reasoning effort set to none. Collection used commit `67c985e`. No operator intervened.

1. Myrmia classified the requested output as unresolved. The preview called for two sections, one merge, a writer and a reviewer. This reserved five of 16 calls. Previewing the hierarchy did not start those tasks.
2. The planner received the prompt, the filename and size, command instructions and an empty sample list. Calls 1–10 requested consecutive 1,024-byte pages. Myrmia returned each page in the next prompt. All ten pages matched the original bytes. The planner saw all three printed entries. It never saw updates C02, C04 and C06, which begin at offsets 14,407, 15,007 and 15,571.
3. The last message on call 11 ended with “Finish now without another request.” Qwen asked to read at offset 10,240. Myrmia declined the operation. The planner never proposed a split or returned a plan. There was no shared note, child assignment, review, artifact or delivery.
4. The caller received “No planning calls left after reserving execution and review”. About 589 seconds remained. An unrecognized output form does not qualify for the optional-plan fallback in prompt.py. The five protected calls stayed unused. The new parent instruction was never exercised.
5. The collector tried to read a run charge on a submission without a run. That triggered a KeyError and stopped the comparison. The frozen result remains interrupted. A separate offline audit verified all 11 planner calls and 13 service checks. It did not replace the original outcome. There are no paired results.

The excluded attempt took 10.653 seconds, with 23,741 input tokens including 20,122 cached tokens, 163 generated tokens and zero provider charge. Separate reasoning usage was unreported. Model preload took 5.595 seconds outside the caller duration. Neither missing model replies nor a reported output-token limit explains this stop.

## Inspect or reproduce

On the collection machine, open `.benchmarks/festival/diagnostic.html`. Start with the user request, follow call 10's read into call 11 and check the final Changes and Caller outcome. The screen labels this attempt as interrupted and excluded. The original private capture stays on the collection machine.

* Run `python -m unittest tests.test_festival` for scripted trials including an interrupted collection and a planning stop. The corrected collector can now continue after this specific fully observed caller failure. It still stops for unrelated errors. A separate scripted shared-pool test hit the same stop. That observation has no live shared-pool score.
* On the collection machine, `python -m benchmarks.long_papers.festival report` reproduces results.json. The separate `diagnostic` command reproduces diagnostic.json and the private reader after checking the preserved stop, service, calls and pages. Run `python -m tests.capacity_browser diagnostic` with Chromium and Playwright to inspect both widths. Never repeat this reserved trial.
* See the [diagnosis and verification plan](stop.md). The practical issue remains how to give the planner a chance to finish before it spends every optional call, while preserving requests that genuinely require clarification.
