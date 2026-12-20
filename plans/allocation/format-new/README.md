# Did one example produce one verdict?

**One correct return in four attempts.** The checker wrote two approvals for two billing scenarios and three approvals for a single number. A third check followed the example but could not provide acceptable source evidence. The choir message reached the user.

[Explore all 12 calls](index.html) · [Input requests and keys](cases.json) · [Full records](observations.json) · [Settings](freeze.json) · [Frozen plan](protocol.txt)

| Request | First outcome | Seconds |
| --- | --- | ---: |
| [Bike hire](index.html#1/1) | Error after two approvals | 211.77 |
| [Studio clay](index.html#2/1) | Error after insufficient source quote | 189.10 |
| [Ferry tickets](index.html#3/1) | Error after three approvals | 89.62 |
| [Choir rehearsal](index.html#4/1) | Correct message | 54.19 |

## Where review broke down

The [bike answer](index.html#1/2) gave both totals, $90 for a fee per bike and $78 for one delivery fee. Each sentence included multiple numbers. The selector showed BASIS. It offered no example of how to cover both possibilities in the same explanation. The [checker](index.html#1/3) wrote one BASIS approval per sentence. The parser stopped at the duplicate verdicts. The ambiguity itself was part of what the user wanted explained.

The [clay answer](index.html#2/2) was correct. Both teams use all their stock. The checker saw both files. The phrase “Team Cedar has booked 5 sessions” falls outside the existing two-quote form, which recognizes constructions such as “The Cedar team is booked for 5 sessions.” The [recommended one-clause example](index.html#2/3) was a poor fit. The checker explained five and four sessions correctly but quoted only the statement about each team's separate clay supply. That statement does not specify how many sessions either team booked. The harness has no suitable way to express this particular pair of sources. This constraint was known before the trial.

The [ferry writer](index.html#3/2) calculated 96 and wrapped it in bold markers, violating the plain-number instruction. The [checker](index.html#3/3) sent a separate approval for the price, discount and format. It incorrectly said bold was acceptable. The duplicate approvals stopped processing before the whole-answer rule could request a repair.

The [choir writer](index.html#4/2) used both notes. The message is ready to paste. The checker quoted the sentence about the locked doors and garden entrance, and the file matched the return.

No request needed further user input. All three errors left the user to retry or complete the work. None triggered a repair. This set has no paired baseline.

## Measurements

The two independent graders agreed on the first outcomes and internal labels. Twelve sends contained 16 application messages. All replies confirmed the selected model. The calls accounted for 6,188 input tokens, 3,936 generated tokens and approximately 1,021 retokenized visible tokens. Time to first outcomes totaled 544.67 seconds plus 30.21 seconds of startup. No timeouts or identity mismatches occurred.

[Shared method](../format-repeat/README.md#shared-method) · [Checks](../format-repeat/README.md#check-the-records) · [Repeat results](../format-repeat/README.md)
