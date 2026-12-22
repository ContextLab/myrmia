# What did the planning calls buy?

**Keep automatic planning unchanged.** Disabling it saved 23 sends across four development requests. It produced one more complete delivery. The [advance rule](../route.md) required two more, both overall and within the three eligible requests. On those three, automatic planning delivered one of three in 32 calls and the bypass delivered two in 16. The food delivery request is outside that policy.

| First result, in order | Delivered | Planning / all calls | Calls left | Input / cached subset | Generated | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Orders A · protocol error | 0/3 | 8 / 14 | 2 | 57,249 / 47,070 | 1,233 | 33.69 |
| Orders B · protocol error | 0/3 | 0 / 6 | 10 | 20,700 / 2,745 | 583 | 33.38 |
| Workshops B | 3/3 | 0 / 5 | 11 | 14,683 / 156 | 485 | 24.87 |
| Workshops A | 3/3 | 6 / 12 | 4 | 36,428 / 17,575 | 875 | 37.95 |
| Chilled food B | 3/3 | 0 / 6 | 10 | 17,553 / 541 | 707 | 32.10 |
| Chilled food A | 3/3 | 7 / 13 | 3 | 44,854 / 37,206 | 805 | 23.46 |
| Rooms A · verification error | 0/3 | 1 / 6 | 10 | 18,359 / 634 | 1,087 | 36.75 |
| Rooms B | 3/3 | 0 / 5 | 11 | 16,275 / 644 | 873 | 31.80 |

## What the user received

Two independent graders checked shuffled first outcomes against the original requests, keys and source rows. All five returned answers were complete with no unsupported additional claims. All five saved files matched the public text byte for byte. The exceptions returned no usable answer. The three items within each request are related. Count whole requests as the unit of delivery.

* **Orders.** Both failed. A's planner saw the list and scanned seven consecutive pages. The writer saw a warning about incomplete planning reads even though the two table readers and the merge supplied all six facts. The writer returned instructions and checking criteria twice. B’s table readers omitted the requested figures. The list survived. A separate excerpt showed the GC-615 subtotal. Its table readers supplied general statistics, including an estimate of 250 orders for 198 records. Its writer twice tried to open the merge artifact by name using invalid fields. A’s two table readers received matching-row hints using IDs from the planner. B’s received none. Both tables use the same first-column identifier. The existing link rule needs a distinct second key. Extra calls alone did not restore the evidence.
* **Workshops.** Both kept ELM-206 and moved the two unsuitable bookings. MAR-314 was six seats short and BIR-107 lacked a projector. With planning, the checker issued an invalid room search despite having the original rows. It corrected that mistake. Without planning, the same facts reached the writer and checker through independent matching.
* **Chilled food.** Both identified the 9.1 and 8.7 °C peaks for review, left the 6.5 °C batch unflagged and preserved arrival order. A used five planner receipts plus one independently selected row. Its tree policy reported an unsupported workflow, despite its seven planner calls.
* **Rooms.** Both writers made all three decisions correctly. A’s reader claimed 96 rooms in a 144-row inventory. The error stayed out of the draft. A's checker replaced each newline between a bold heading and its explanation with a space inside three approval quotes. The text failed exact matching. The prompt asks for at least two quotations. The [optional correction](../../../myrmia/review_retry.py) requires exactly the minimum number, here two. Three quotations made this reply ineligible. B's checker chose three continuous body quotes. B alone delivered the three notes. A change in quotation choice can explain this pair without a better division of work.

## What was measured

The [record](observations.json) identifies the frozen revision, Qwen4-35B digest, trial manifest, file and key hashes, runs and calls. A used automatic planning. B used the public `plan=False` option. Both used communication version 7, local sole-model mode, shared pool on, a 262,144 context, 16 calls, ten minutes and fresh Client state. No operator repairs, repeated attempts within a cell or paid requests. These four requests were reused from earlier comparisons, with no change to those original outcomes. No subtask split or scratchpad note occurred. The document readers covered every original byte. All 28 section and merge outputs were saved. The bypass had no explicit tree handoff event. Its first execution send records its actual balance.

A used 45 calls, 156,890 input tokens including 102,485 cached, 4,000 generated and 131.85 seconds. B used 22 calls, 69,211 input including 4,086 cached, 2,648 generated and 122.15 seconds. Uncached input was higher for B. Neither a compute saving nor a speed advantage follows from this small comparison. Separate reasoning usage is unknown. The estimated API charge was zero. All 67 sends reconcile to receives, service records and usage. The local walkthrough includes the inputs and returns. It was checked at widths of 390 and 1,300 pixels, including every downloaded trace.

Next, test whether readers can share the same explicit list of identifiers across two named tables without assuming that one table must supply different keys for the other. Keep the exact quotation rule. Test a bounded review correction for three or more quotations separately. Stage 1 and published comparisons remain open.
