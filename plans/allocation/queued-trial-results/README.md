# A bakery order reached review but failed delivery

**Zero of two files delivered.** Two independent grading agents found no output on reopening. Both later verified that the two saved candidates matched the withheld key. The checker rejected a correct result, and Myrmia misread the rejection. This was one development task. It cannot estimate general accuracy.

Open the [interactive walkthrough](walkthrough.html) locally in a browser. Start with the exact user prompt, then step through all four calls. Expand the full request to see the tool definitions. Commentary is optional. Each step includes the recorded events up to the next dispatch. The last screen separates the return from the later inspection. Download the original CSV from the first screen. There are no delivered files to download.

## What the user experienced

A separate author agent supplied the [request](case/request.txt), [source](case/project/orders.csv) and separate [grading key](case/key.json). The observer used the [frozen protocol](../queued-trial.md) on e1c556b8dc98cbb27a3bf22e7aa1c57dba2da058. It loaded the model with an empty request and registered the discovered local worker. No task instructions came from the observer. The key stayed outside the project. No one corrected a prompt, answered a question, selected a split or resumed the job.

`Client.submit_prompt` returned a run ID after 4.390 seconds. `run.wait(only=True, ...)` returned a failed run after another 11.439 seconds. The recorded error said “Invalid file-set verdict. Require a literal excerpt per requested file.” The two named items were `candidate_only`. Both public file lists were empty, with no committed publication. The initial and reopened submission listings, traces, event histories, usage, manifests and file inventories matched byte for byte. The controller stopped after the first review.

## What actually happened

| Call | Trace events | Input | Generated | Result |
| --- | --- | ---: | ---: | --- |
| Draft | 14–16 | 885 | 179 | The planner proposed no subtasks. Myrmia allocated one writer with three required execution calls. |
| Write | 25–29 | 1,215 | 623 | The model sent two native writes together. Both succeeded in its workspace. |
| Acknowledge | 31–33 | 1,865 | 65 | The writer received both tool replies and described the files. |
| Verify | 38–40 | 1,087 | 134 | The model demanded 13 Scones and returned FAIL followed by two line breaks and a reason. |

Event 21 includes `manual: true`. Myrmia calls [allocation.confirm](../../../myrmia/allocation.py) automatically as it creates the run. The flag marks a final price check of the chosen assignments. No operator selected them.

The last row for 003 cancelled the order. The last row for 005 transferred it to Station. Neither belonged in the Hill Street totals. The writer excluded both, counted 7 Baguettes and 3 Croissants, preserved the quoted name and listed 021, 002, 008 and 016 in order. Both assessors reached those results from the source before examining any internal records.

All four payloads included the complete 542-byte source. The verifier also received the full contents of both candidates. Its mistake was visible in the response. A second failure arose in the harness. The [original parser](https://github.com/ContextLab/myrmia/blob/e1c556b8dc98cbb27a3bf22e7aa1c57dba2da058/myrmia/file_sets.py#L230-L260) required a literal space after FAIL. It reported a missing PASS quotation and stored NO VERDICT. No repair ran. Merely recognizing that rejection could have led to a harmful repair.

## Resources and evidence

The sole worker was `qwen4:35b-a3b-dflash2-nvfp4` with a 262,144-token server context. Each request set reasoning effort to `none`. The local server reported 5,052 input tokens including 1,849 cached, and 1,001 generated. It did not report reasoning separately. Service occupied 15.689 seconds of the 15.829 seconds elapsed. The ledger charged four calls, left twelve uncommitted and reconciled without discrepancies. The 600-second submission deadline and 660-second observation limit both held. No paid service was called.

The walkthrough shortens internal IDs consistently. Model-facing payloads, public replies, tool arguments, write identities, the source and prompt are unchanged. The exact private observer files remain outside version control. Chromium exercised keyboard navigation, optional commentary, all four payloads and responses, the source download, reload and previous navigation at 390 and 1280 pixels. The [next experiment](../group-review.md) compares checkers independently of this delivery result.

The assessor sequence comes from their separate blind and post-run reports. Those assessments were outside the Myrmia trace. See the [research handoff](../../../HANDOFF.md) and [implementation plan](../../practical-implementation.md) for the remaining work.
