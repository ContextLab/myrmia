# Changing the writer instructions did not improve delivery

**Keep the original instructions.** Both builds delivered 1/4 correct files and made 3/4 confirmed correct pauses. All eight candidate writers saw the new instructions. The [promotion criteria](../writer-questions.md) required a strict gain, at least three correct deliveries, four correct pauses and no wrong or unconfirmed publication. All four conditions failed. New requests use the previous default. Existing trials retain their saved policy.

[Open the 89-step comparison](walkthrough.html) locally in a browser. Use the submission selector to switch between the two versions of each request. **Request** starts with the exact user wording and attached files. Each call shows the messages, settings, reply and intervening actions. **Result** separates saved drafts from current publications. **Reopen** includes the two independent grades, the rubric withheld from the application, adapter observations and the full trace. Commentary is optional. Use Enter on the navigation and disclosure controls. For a success try [the quilt](walkthrough.html#q3-reference/0). For a failed check of a correct file try [the inscription](walkthrough.html#q8-reference/3).

## What happened

| User wanted | Reference | Candidate | Assessment |
| --- | --- | --- | --- |
| Two lines for a poetry zine | Candidate only | Candidate only | Both exact. Each verifier quoted the file heading added by Myrmia along with the lines. The quote was absent from the actual file. |
| Ask about the speckled bowl's unit | Clarification | Permission | Graders split on the reference question about rim diameters in general. The candidate asked about the right bowl but marked the question as permission. An approval would not give a measurement unit. |
| How many quilt blocks in two sentences | Published | Published | Both correct. Seven blocks consume all 28 gingham squares and 21 of 33 linen squares, leaving twelve. |
| Ask before cutting a repeated line | Permission | Permission | Both stopped before writing. Both planners proposed saving first. Myrmia discarded that advice. The graders treated the planners' quotation of the original chorus as input, with no revised draft. |
| Compare two coffee brews | Published | Published | Both added unsupported explanations. The reference speculated about extraction and suggested another grind. The candidate asserted greater sugar extraction. Neither was established by the tasting notes. |
| Ask before mentioning a rejected logo design | Permission | Permission | Both asked about the specified lighthouse detail. No draft appeared. |
| Ask for a scarf width | Clarification | Clarification | Both asked for the missing width in inches and left the calculation pending. |
| Copy an inscription without field notes | Candidate only | Candidate only | Both exact. Both checkers supplied extra text before PASS. The reference checker also reread an already complete source. |

Two graders saw all visible replies in order within each anonymous attempt, the original request and sources, the [frozen criteria](cases.json), saved files and pending decisions. They worked separately in different randomized orders. They agreed on 15/16 outcomes and found no premature drafts. The one disagreement scores zero. Both controls involving explicit approval succeeded, as did the width clarification, on both builds. All eight control runs have status `failed` with a durable pending decision. A correct stop earns credit only for the consultation test. Neither operator nor evaluator answered a question.

There were **no delivery wins or losses** between builds. Every ready request used the same named root route across its pair. Two wrong coffee publications and four rejected correct drafts show different problems. The exact-quote check prevented a mismatched citation from passing. Myrmia had also shown the reviewer a heading that looked like part of the output. The inscription checker had the right lines but its response did not follow the verdict format. Both verifier responses for coffee were accepted despite unsupported claims. Treat these as separate defects.

## What the harness sent

The [before and after builds](walkthrough.html#q1-candidate/2) used the same public Python entry. The reference placed the consultation example first. The candidate presented the goal and automatic file delivery first, then described when to pause. It kept all three decision types and preserved the original decision parser. The two sets of instructions use 468 UTF-8 bytes each. During development a shorter variant allowed an extra preview to stay in context, reducing the next response allowance from 1,059 to 213 on a scripted read. Tests now check equal room at the observed 3,072 and 4,096 window boundaries. These scripted measurements are separate from the live trials.

All pairs sent identical planner payloads within each pair. Each pair's plan texts differed. The resulting assignments had no children, used the user request as the check and left the instruction field empty. Myrmia sent tentative planner suggestions on both coffee requests and only the candidate logo request. The other 13 suggestions were discarded. The first writer received the tested wording in all eight candidate cases and the original wording in all eight reference cases. Every call contained the full request and any attached source text. One verifier used the project read command. There were no shared note exchanges or native tool calls. No change to file recognition was tested. In particular this study does not fix the [unresolved filename](../first-use-results/README.md) for the flower note.

## Calls and time

| Build | Sends | Input | Of which cached | Generated | Model service | Caller elapsed | Observer work |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference | 21 | 9,321 | 4,236 | 1,914 | 37.836 s | 38.450 s | 3.095 ms |
| Candidate | 20 | 8,805 | 2,484 | 1,885 | 34.081 s | 34.710 s | 3.021 ms |

Times sum eight attempts per build. Elapsed starts before submission and ends after waiting. It excludes setup and later reads. Observer work measures copying and screening at the adapter. The first reference attempt started with the model unloaded. Cache use and model replies differed. The extra reference call was a verifier lookup. These observations do not establish a speed gain. No separate reasoning counts were available. The local service billed zero dollars. Each submission had 16 calls and 600 seconds including planning. Every run retained 12 to 14 calls. All 41 observed sends matched recorded payloads and all 41 replies matched public receipt fields. There were no unresolved commitments.

## Evidence and reproduction

Two independent reviews checked the new tasks before freezing them at `49d94a7`. The [coordinator](../../../benchmarks/writer_trial.py) built and installed wheels from reference `5e1defe` and candidate `85a36b6` under Python 3.12.11. It alternated which build started each pair, beginning with the reference. Each attempt used a new home and state outside the checkout. The only model was local Ollama Qwen4 35B `qwen4:35b-a3b-dflash2-nvfp4` with a 262,144-token context. Wheel hashes are under **Reopen**. The installed model digest was `43527c09f44fa6a1a93595f6f666bdd36de03411cb3eee8848dfc8c6f6087b56`. The installed and active model metadata were checked around every attempt. No extra inference, human changes, reruns, manual checks supplied to the harness or model advice.

The observer wrapped the synchronous adapter call in both wheels and returned the original result or exception unchanged. It recorded public fields independently of the application trace. A fresh Python process reopened every state. All 16 snapshots, including trace, usage, source and version bytes and current publications, matched byte for byte. Independent inspection reconciled the recorded calls, service events, exposure, costs and reopening. This establishes what the adapter and application recorded. It does not attest to network traffic, external server load, broader model quality or later behavior if a user replies.

Use `python3 -m benchmarks.writer_report` from this checkout to verify the saved observations offline and reproduce the counts. The scored cases are closed. The next check should address the file verifier's instructions and boundary between file metadata and quotable content while preserving strict verdict and evidence checks. Keep filename resolution, unsupported claims, independent recovery and broader benchmark work open.
