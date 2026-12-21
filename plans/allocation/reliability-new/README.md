# How well did verification transfer to new requests?

**Two correct answers, one wrong answer and one error.** Both independent graders agreed on every first outcome, draft and review. The two failures had different causes. The checker caught the framing mistake but returned an unusable rejection. It missed the paper calculation entirely.

[Explore all 12 calls](index.html) · [Requests and keys](cases.json) · [Full records](observations.json) · [Settings](freeze.json) · [Frozen plan](protocol.txt)

| Request | First outcome | Seconds |
| --- | --- | ---: |
| [Library changelog](index.html#1/1) | Correct, three bullets | 55.17 |
| [Framing bill](index.html#2/1) | Error after mixed verdict | 162.78 |
| [Paper balance](index.html#3/1) | Wrong, Willow balance 55 instead of 76 | 248.44 |
| [Seed swap](index.html#4/1) | Correct, three labeled lines | 40.82 |

## The two failures

The [framing writer](index.html#2/2) obtained the correct subtotal, $294, and reported $199 after a $20 discount. It also gave bold text and an explanation when the user requested a plain number. “Reply with just the plain number” did not set a numeric shape rule. The [checker](index.html#2/3) saw the full request and correctly computed $274. It returned `FAIL BASIS`, mixing a negative judgment with an evidence field reserved for approvals. The parser stopped without requesting a repair. The user got an error and would have to retry or finish the calculation. The checker’s $274 never became a normal answer.

The [paper writer](index.html#3/2) counted three Cedar sessions and two Willow sessions from the calendar. Cedar's balance of 91 is right. Willow used 42 sheets, leaving 118 − 42 = 76. The answer gives 55 both in the table and in its explanation. The wrong balance implies that Willow used three sessions of supplies. Both rows therefore imply the same count, so the conditional warning for differing counts never appeared. The [checker](index.html#3/3) received both complete CSV files and quoted only Cedar. The parser accepted the approval. The user would have to notice and correct the Willow balance.

## The two successes

The [library answer](index.html#1/2) gives the three relevant changes from the two release notes. The contract lists staff logins and receipt printing as excluded topics. The writer omitted both. The [seed swap answer](index.html#4/2) uses the requested labels and preserves the pickup location, where to put each sign and who gets them back. Both approvals quote one line. The graders checked the whole answer.

## Measurements

All four writers sent one candidate. Three approvals parsed, including the false approval of Willow. The one substantively correct rejection did not parse. There were no repairs, human questions, deterministic overrides, timeouts or visible output-limit stops. Returned files matched on reopening. These independent requests have no paired baseline.

All 12 sends confirmed the selected model. They contained 16 application messages, 6,139 input tokens, 2,683 generated tokens and approximately 950 visible reply tokens. First outcomes took 507.20 seconds plus 38.25 seconds of startup.

[Shared method](../reliability-repeat/README.md#shared-method) · [Checks](../reliability-repeat/README.md#check-the-records) · [Repeat results](../reliability-repeat/README.md)
