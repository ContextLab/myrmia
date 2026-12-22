# The crew received no apron lists

[Open the walkthrough locally](walkthrough.html) to see the [request](case/request.txt), [input.csv](case/project/input.csv), 15 calls, 89 trace events and 27 history entries. Commentary starts off. Expand any call to inspect the full model request, visible reply and intervening events. The page abbreviates internal identifiers. The worker messages and work records preserve the original contents.

The [fourth first attempt](../destination-review.md) used fcb5da84d89b07088c68c0b4d45fced585219679 and one local Qwen4 35B worker. An independent author supplied the request, input and separate [key](case/key.json). After an empty load, the observer registered the model with medium effort for grouped verification and submitted the unedited request with the project alone. It waited for this run, reopened it and copied the current delivery to an empty grading directory. Nobody supplied a node prompt, corrected a reply or restarted the attempt.

## What the user got

The public submit call returned an ID after 4.551 seconds. After a further 16.480 seconds the wait returned a failed run with “No spare project calls”. Neither pull.txt nor closet.txt existed. There was no candidate. The result manifest listed only a missing response.txt.

Both independent graders failed the empty delivery before inspecting internal calls. Each of the 14 writer replies had proposed the correct contents. Birch needs five more aprons and Cedar needs eight. The team should take 13 and leave 11. The three surplus aprons in Pine stay there. A proposed operation never saved either file.

## What went wrong

| Calls | Events | Input tokens | Generated | Observation |
| --- | --- | ---: | ---: | --- |
| Intake | 1–10 | — | — | Myrmia recorded no destination. The request says “In pull.txt, give…” and “In closet.txt, tell…”. |
| Planner | 11–18 | 777 | 185 | The planner described both files and the calculation. Myrmia rejected a suggestion as incompatible with the text route and assigned no children. |
| Writer 1–4 | 22–40 | 4,162 | 948 | The harness asked for a direct answer without a filename. No native tools were offered. Each reply proposed two textual writes and gave an explanation. |
| Writer 5–14 | 42–89 | 22,521 | 690 | The writer dropped the explanation but repeated both unsupported commands, including after a final instruction to finish. |

The original request includes all 77 source bytes and reached every call. Thirteen workspace responses reported the same JSON parser error at the second object. The last send began with two calls remaining and two mandatory. Myrmia could no longer start a follow-up and preserve review capacity. It stopped with one call unspent. No checker ran. The [previous change](../destination-review.md) bounded consecutive errors during verification. This loop was in a writer.

The observer confirmed the clean revision, original inputs and identical records across reopening. All six saved snapshot pairs also matched byte for byte. Both independent accounting checks counted 15 sends and 15 receipts with matching local identity, 27,460 input tokens including 25,486 cached, 1,823 generated, unknown separate reasoning counts and zero model charges. Service took 20.745 seconds and queueing took 0.141 seconds of the 21.031 seconds elapsed.

Both treatment checks failed because no grouped route ran. All 15 sends explicitly requested no reasoning. The failure is evidence about communicating the requested output and recognizing repeated errors. It provides no measure of medium verification quality. Preserve this result alongside the three earlier failures.
