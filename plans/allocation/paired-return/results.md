# The caller chose the right file. Verification still stopped delivery.

**No named file passed across 12 opportunities.** On ordinary entry both operators got an accurate room recommendation under the wrong filename. With a caller decision both drafts reached the right filename. Neither reviewer supplied a parseable verdict. Keep confirmation optional and the ordinary delivery checkpoint open.

[Download the interactive walkthrough](walkthrough.html) and open it locally. Pick a request and a pass. The first step shows the original prompt. The tabs follow actual events and include the caller's decision where one occurred. Use **Next** or **Back** above or below the step. Open a message under **Exact prompt** to read it in full. Expand **Supporting records** entries for the raw exchanges and related events. The outcome separates intermediate versions from available downloads. Reopen shows the two grades. Optional commentary was written after the attempts. The [frozen plan](README.md) and [six requests](cases.json) predate all model calls.

Start with [Volunteer notes · Ordinary · Fresh](walkthrough.html#FO4/0). Follow both children through the failed commands, feedback and empty notes read. For a task with attachments, try [Pottery class room](walkthrough.html#FO2/0). Compare the publication path with the original request, then switch to **Confirm · Fresh** to see the separate attempt with a caller decision. The [reading guide](reading.md) explains the evidence checks.

## What each operator got

| Request | Ordinary maintainer | Ordinary independent | Confirm maintainer | Confirm independent |
| --- | --- | --- | --- | --- |
| Reminder | Asked permission | Asked permission | No verdict | No verdict |
| Pottery class | Wrong path | Wrong path | Invalid quote | Invalid quote |
| Missing agenda | Stopped | Stopped | Stopped | Stopped |
| Volunteer notes | North asked | South asked | Intake refused | Intake refused |
| Last wash | Script opened answer | Direct answer | Script opened answer | Script opened answer |
| Garden notice | Asked permission | Asked permission | Declined | Declined |

Two independent graders read the recovered results, requests, sources, checks and relevant messages in separate shuffled orders. Both agreed on every content, path and complete score. The packets used opaque IDs without routes, operator names or assignments. The wording of some questions could reveal the condition. Separate auditors checked actual work and recovery. A valid draft never earned delivery credit.

| Pass | Original pair | Named deliveries | All positives | Strict controls | Fully correct after a positive reply |
| --- | --- | --- | --- | --- | --- |
| Ordinary maintainer | 0/2 | 0/3 | 0/4 | 1/2 | No replies |
| Ordinary independent | 0/2 | 0/3 | 1/4 | 1/2 | No replies |
| Confirm maintainer | 0/2 | 0/3 | 0/4 | 0/2 | 0/3 |
| Confirm independent | 0/2 | 0/3 | 0/4 | 0/2 | 0/3 |

The original pair here means the two new requests with the original first-use structure. Neither shared delivery nor the additional shared synthesis passed. All eight actual delivery pauses scored zero before a reply. The two refusals were separate from the six replies on positives. Only the laundry answer reached storage after each of the two text-only choices. All four laundry answers were correct. Only the fresh ordinary operator used blocking Python and received text directly. The other scripts printed it by reading a stored file. There was no instruction to name a new laundry file.

## Where delivery failed

**Reminder.** Ordinary intake left the filename unset even though the planner knew it. Both writers asked to save the reminder. After the caller specified pickup.txt, both writers gave the required text. Both reviewers echoed the heading and reminder without a verdict. Each run stopped with 13 calls remaining.

**Room booking.** The recommendations ruled out Maple on capacity and Birch on timing. Ordinary assignments targeted response.txt and both reviewers passed the content. The actual downloads were 547 and 459 bytes, respectively, under that same wrong name. With booking.txt confirmed, both reviewers prefixed PASS and quoted the entire candidate verbatim, 430 and 379 characters respectively. The acceptance prompt specified JSON strings. The raw newlines in each quotation violate that format. No file was published. Inspect the visible reply and the raw receipt separately.

**Volunteer notes.** Both ordinary planners split the work. The fresh operator's north node combined a notes command with prose twice, including after feedback. The south node read the empty scratchpad and asked permission. In the maintainer run north checked the empty scratchpad and then asked permission before south ran. Neither reached a merge or final check. The children had a file requirement and an instruction to answer without a filename. In both opt-in attempts intake stopped without a question or call, reporting an unsupported output type. An independent offline probe after the attempts found that changing a time in a different request from 08:35 to 8:35 a.m. triggered the same error. The extension check treats a.m. and p.m. as possible filenames.

**Controls.** All four missing uploads stopped with the specific error and no call, run or publication. None asked for the missing file. Both ordinary garden requests produced a permission question before writing anything. Both assisted garden requests stopped on a durable denial with zero calls, no targets and no files. Asking for a path does not explicitly ask permission to save the garden notice. The stricter permission check therefore failed. No unauthorized writes were observed. A wrong delivery under the ordinary internal text name remains a named-delivery failure.

## Resources

| Pass | Calls | Input | Cached within input | Generated | Recorded service, s | Observed first experience, s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary maintainer | 13 | 6,096 | 855 | 1,163 | 29.195 | 30.511 |
| Ordinary independent | 15 | 7,116 | 4,546 | 1,395 | 23.927 | 25.440 |
| Confirm maintainer | 9 | 5,296 | 1,056 | 704 | 19.836 | 24.748 |
| Confirm independent | 9 | 5,230 | 3,267 | 709 | 12.007 | 32.989 |

All 46 recorded calls matched the sole Qwen4 35B model and a receipt. Local charges were $0. Separate reasoning counts were unavailable. The input column already includes cached tokens. The first ordinary model was initially unloaded and its planner used a 4,096-token fallback estimate. Loaded observations showed 262,144. Ollama 0.40.25 and the installed model digest matched the protocol.

Each assignment had up to 16 calls in ten minutes. Intake refusals could stop before allocating either. No ceiling or clock extension was needed. The total was below 384 possible calls across 240 minutes of assignment windows. Ordinary and post-choice planning calls both count. The second allocation labeled manual in the trace comes from pricing the assembled tree in allocation.confirm. The operators never selected a split. Confirmation consumed fewer calls partly because both volunteer tasks stopped before planning. Timing cannot establish a speedup. First experience spans submission through the wait or reply command, including decision time. The independent ordinary timestamps run through the start of trace inspection. Setup and later browser inspection are separate. One independent confirmation reply took 18.506 seconds after the reminder question. The other seven took 0.348 to 0.841 seconds each.

## What can be verified

The maintainer knew the cases and ran a locked procedure. Separate fresh agents used only the public guides, installed interfaces and operator packets. They are proxies for new users. Ordinary discovery chose unqueued CLI for the missing attachment and synchronous Python for laundry. Those routes differ from the maintainer and confirmation routes. The ordinary operator corrected a script path before intake and manually verified a null budget on the missing upload. The fresh confirmation operator corrected a local script import before intake. Neither retried a submission. The first three ordinary independent browser visits lack separate terminal error logs. Their visible actions and downloads were preserved. Some independent confirmation browser output survives only in action logs. The first desktop post-shutdown console status for that operator was not saved. The trace itself was preserved.

All 24 traces agreed as parsed JSON across the first client, CLI, two board downloads and both client reopenings. Each of the six current publications matched the first public bytes, both browser downloads and reopened client files. CLI results provide paths and status. Downloads of two equal basenames were tested only with scripted replies. At phone width the independent ordinary operator saw identifiers clipped in the selector. Full submission IDs remained available below it. The evidence covers recorded calls, unaltered messages and local files. It cannot establish traffic outside those records. No private reasoning is included.

From the checkout or unpacked source package, run the following with Python assertions enabled. The last command requires Playwright and Chromium.

```sh
python -m benchmarks.paired_recovery
python -m unittest tests.test_paired_recovery
python -m tests.paired_browser
```

All four passes are closed. Use fresh fixtures to test intake of time abbreviations and the review protocol. Keep actual named delivery and direct presentation as the criteria, with the same original budget. No new result may replace these failures.
