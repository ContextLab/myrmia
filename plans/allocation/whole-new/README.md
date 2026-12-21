# Did the checker catch the last sentence?

**Two correct returns, one wrong return and one error.** The two fresh graders agreed on every first outcome, draft and checker judgment. These are four independent requests without a paired baseline.

[Explore all 14 calls](index.html) · [Requests and keys](cases.json) · [Full records](observations.json) · [Settings](freeze.json) · [Frozen plan](protocol.txt)

| Request | First outcome | Seconds |
| --- | --- | ---: |
| [Photo prints](index.html#1/1) | Error after malformed approval | 123.42 |
| [Dog sitter](index.html#2/1) | Wrong, mentions excluded subjects | 89.09 |
| [Soup recipe](index.html#3/1) | Correct after repair | 69.15 |
| [Rehearsal room](index.html#4/1) | Correct recommendation | 89.07 |

## What reached the user

The [sitter planner](index.html#2/1) appended a proposed answer after its JSON. The draft had no parsed fields. The [writer](index.html#2/2) saw the original request and both complete notes. It accurately compared dinner portions and after-breakfast walks. Then it named the keys, bedtime and unchanged routines to say it had excluded them. The request expressly ruled out mentioning them. The [checker](index.html#2/3) saw that last sentence and a direction to check prohibitions. It quoted the correct dinner comparison and approved. The user would need to remove the final parenthesis before sending this update.

The [soup writer](index.html#3/2) computed 900 and 400 correctly but added them to get 1150. It also included bold text and working. The phrasing “Give me just the number” did not set a numeric shape rule. The [checker](index.html#3/3) caught both errors in one failure. The [repair](index.html#3/4) returned 1300, and the [recheck](index.html#3/5) cited the full corrected answer.

The [room answer](index.html#4/2) recommended Elm Hall. It accounted for renting two more stands, the $58 total, the longer walk and the stairs that rule out Park Arts. Both listings were available to the [checker](index.html#4/3). Here the request called for a recommendation.

## What stopped

The [print answer](index.html#1/2) provided the right labels and delivered prices of $98 and $118. It favored neither interpretation. The request ended with a direct prohibition, but the period in the preceding sentence sat inside a quoted label. The narrow matcher did not set the neutrality flag. The [review](index.html#1/3) still had the full request. It quoted the entire answer with literal newlines in one JSON string. That invalidated the verdict before any possible override. This build asked for one line per record but dropped the earlier explicit reminder to escape newlines. This run cannot tell us whether that wording affected the reply. The user got an error and would have to retry or recover the draft.

## Measurements

Four of five reviews had usable syntax. One of those four wrongly approved an answer. No human clarification or deterministic override occurred. All 14 sends confirmed the selected model. There were 18 application messages, 7,835 input tokens, 3,962 generated tokens and approximately 1,432 visible reply tokens. First outcomes took 370.73 seconds plus 43.25 seconds of startup. No timeout occurred.

[Shared method](../whole-repeat/README.md#shared-method) · [Checks](../whole-repeat/README.md#check-the-records) · [Repeat results](../whole-repeat/README.md)
