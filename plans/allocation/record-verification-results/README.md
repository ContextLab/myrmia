# Which records reached the checker?

**Version 7 delivered one complete answer out of two. Version 6 delivered none.** The revised workshop answer was correct, including a room the previous ID filter omitted. Both garden-center runs had the facts to answer and stopped after invalid read commands. The [predeclared two-delivery criterion](../record-verification.md) was missed. The shared pool stays opt-in.

| First user result in trial order | Complete items | Planning calls | All calls / left | Input | Cached within input | Generated | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Orders A · protocol error | 0/3 | 8 | 14 / 2 | 57,104 | 31,378 | 1,018 | 72.40 |
| Orders B · protocol error | 0/3 | 8 | 14 / 2 | 57,109 | 53,246 | 988 | 21.40 |
| Workshops B · complete | 3/3 | 9 | 15 / 1 | 56,978 | 34,630 | 900 | 48.51 |
| Workshops A · protocol error | 0/3 | 2 | 7 / 9 | 17,584 | 4,979 | 618 | 37.14 |

Two independent authors each supplied a synthetic question, files and a separate key. They knew the input shapes. The second author deliberately included a three-letter month prefix. Each pair used identical user input and fresh Client state with automatic planning, shared pool on, the same local Qwen4-35B model, 262,144 context, 16 calls and ten minutes. A used version 6 at `55541f2`. B used version 7 at `00fc8be`. The [measurements](observations.json) identify both revisions, model digest, frozen protocol, files, keys, public results and traces. First answers or exceptions were saved before analysis. No operator assistance, repeated attempts or paid calls. The actual running time includes cached input and shared server effects. The API cost estimate was $0 and separate reasoning counts were unavailable. The comparison does not establish a speed or reliability advantage.

## What the user received

Workshop B returned the following text. The saved artifact matches the public answer byte for byte.

```text
WS-482 KEEP ELM-206, 24 attendees vs 28 seats, projector needed yes and available yes.
WS-739 MOVE MAR-314, 38 attendees vs 32 seats, projector needed no (available yes).
WS-156 MOVE BIR-107, 16 attendees vs 20 seats, projector needed yes but not available.
```

Independent reviewers graded shuffled outcomes against the submitted files. All three workshop decisions, 15 supporting fields and the requested line format were correct. The key alone listed generic yes and no values. The grader checked both projector fields per workshop directly from the original rows. The other three requests raised `PromptError` after an invalid command and an unsuccessful correction. No decision was delivered in those runs.

## Where the paths diverged

**Workshops.** The planning inputs included a 1,632-byte room sample with BIR-107. A proposed three subtasks. Myrmia considered an eleven-call split and a five-call unsplit assignment with fourteen calls left. Both minima fit. With one service slot and unknown timings, the allocator selected the unsplit route. Execution used zero subtasks and no owner suggestion. The reader received the entire room file including MAR-314 on line 149 but only two highlighted rooms. It left out MAR-314, and the merge lacked that room's seat count and projector status. The writer tried two commands with an unsupported tool field. Nine calls remained when it stopped.

B instead spent eight reads and a draft. The last room read was shorter than the original sample. The planner incorrectly said BIR-107 was absent even though it remained visible in the original sample. The readers and merge recovered all three assignments and room records. The exact room_id link allowed MAR-314 into the new hints. Six original rows reached the writer on call 13 and the checker on calls 14 and 15. The checker tried an invalid action field, received a specific syntax correction, then passed with three literal quotes. No new check or automatic verdict retry was added. The workflows diverged before the first changed hint. The result demonstrates delivery on this example and cannot isolate the effect of the code change.

**Orders.** Both files used order_id as their first column. This is outside the new cross-column link rule. Each planner received the short manifest and the GC-851 delivery row in the file samples. Seven sequential reads reached offset 7,168 of orders.csv and missed GC-487. Both drafts warned of the gap. Each table reader then found all three records and each merge supplied all six needed fields, including the missing subtotal. Only GC-615 met both inclusive thresholds at exactly $125 and 15 miles. The separate automatic excerpts repeated the GC-615 order row five times and omitted the other five target rows. The writers received the facts through the merge but tried unsupported command and file_id fields twice. The correction did not identify those specific fields. Neither reached a checker. The original warnings, command errors and loss of evidence are different failure modes.

All 50 calls had replies. The section readers covered all 19,284 input bytes for Orders and 19,366 for Workshops. All 14 section and merge replies were saved. Two in Orders A exceeded the suggested word count. No scratchpad notes or exact planner row receipts were used. The separate [writer lookup control](../record-verification.md) still lost evidence beyond one link on both revisions. These results leave general evidence sharing, recovery and published benchmark comparisons open.
