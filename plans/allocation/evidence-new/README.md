# Did the evidence reach the reviewer?

**Three correct returns in four attempts.** All four writers got the requested results right by the end of their responses. One answer contained a visible false start. The one failed review had both source files and the correct balances in view.

[Explore 12 calls](index.html) · [Inputs and keys](cases.json) · [Records](observations.json) · [Settings](freeze.json) · [Frozen plan](protocol.txt)

| Request | First outcome | Seconds |
| --- | --- | ---: |
| [Trail maps](index.html#1/1) | Correct table | 115.81 |
| [Workshop packs](index.html#2/1) | Error after citing filenames | 78.82 |
| [Repair kits](index.html#3/1) | Correct after visible self-correction | 84.87 |
| [Choir email](index.html#4/1) | Correct email | 66.07 |

## Where the evidence appears

The [map checker](index.html#1/3) cites the requested quantity in BASIS, works out $666.00 and $756.00, and quotes both rows together in its final string. That final quote does not exercise the two CASES fields. The writer put “per map” in the rate cells, a valid answer layout outside the new simple numeric intermediate-cell grammar. The assumptions below the table were unnecessary but consistent with the prompt.

The [booking checker](index.html#2/3) recognizes independent schedules and quotes both answer rows. The harness had flagged four versus six sessions and calculated a hypothetical 28 remaining packs for Printmaking under a common schedule. The files actually specify four Bookbinding sessions and six Printmaking sessions, leaving both teams at zero. Both statements reached the checker. It put the two filenames into one source field and omitted the counts from its explanation. The harness rejected the approval, leaving the user to retry or calculate the balances. No user decision was needed.

The [kit planner](index.html#3/1) gave the expected answer in its proposed check despite instructions to leave that to later calls. That check did not appear in the writer or reviewer messages. The [writer](index.html#3/2) first named Washers, explicitly corrected that to Clips, and left the misleading opening in place. The final conclusion and balances match 11 shared batches. Both graders counted the return as correct. A reader has to read past the first headline.

The [email](index.html#4/2) keeps Monday's room, time and explanation, applies Wednesday's revised directions and omits staff logistics. The reviewer quoted only the subject. That is a valid excerpt but provides little evidence of how carefully the model checked the details. Both graders compared the full text with both notes.

## Measurements

Both independent graders agreed on all outcome and internal labels. No repair, timeout, user clarification or new evidence format occurred. The three delivered files matched their returns. Twelve sends contained 16 application messages. All replies confirmed the model, with 8,193 input tokens, 4,002 generated tokens and about 1,430 retokenized visible reply tokens. First outcomes took 345.57 seconds plus 46.39 seconds of server startup. These four new requests have no matched baseline.

[Shared method](../evidence-repeat/README.md#shared-method) · [Checks](../evidence-repeat/README.md#check-the-records) · [Repeat results](../evidence-repeat/README.md)
