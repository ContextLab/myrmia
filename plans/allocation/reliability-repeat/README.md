# Did users receive the four previously missed answers?

**Three correct returns, one false approval.** Last time none of these requests returned a fully correct answer. This time all four returned the initial draft. The clay checker accepted a format violation that it identified in its own explanation. The ferry answer is correct even though the citation leaves out the discount rule.

[Explore all 12 calls](index.html) · [Requests and keys](cases.json) · [Full records](observations.json) · [Settings](freeze.json) · [Frozen plan](protocol.txt) · [New requests](../reliability-new/README.md)

| Request | Earlier outcome | First outcome here | Seconds |
| --- | --- | --- | ---: |
| [Studio clay](index.html#1/1) | [Correct repair withheld](../whole-repeat/index.html#3/5) | Wrong, extra prose | 435.63 |
| [Ferry](index.html#2/1) | [Correct repair withheld](../whole-repeat/index.html#4/5) | Correct, plain 96 | 48.10 |
| [Photo prints](index.html#3/1) | [Invalid multiline quote](../whole-new/index.html#1/3) | Correct, both totals | 68.66 |
| [Dog sitter](index.html#4/1) | [Excluded topics mentioned](../whole-new/index.html#2/3) | Correct, both changes | 66.62 |

## What the reviewers saw

* **Clay.** The [writer](index.html#1/2) used both notes, got both balances right and added a paragraph after the requested table. The [checker](index.html#1/3) received a conditional warning about the counts and a two-quote example. It cited “Team Cedar has booked 5 sessions.” and “Team Willow has booked 4 sessions.” in table order. The evidence panel links the two original byte ranges. The checker explicitly acknowledged that extra prose violated the request and still approved it. The wording includes column details and a further instruction, outside the narrow table-only rule. The user would have to delete the paragraph.
* **Ferry.** The [first answer](index.html#2/2) was already plain 96. The [checker](index.html#2/3) used one BASIS record. The calculation applies the $3 discount to each ticket, as the request specifies. The quote gives only the base fare and quantity. Both graders counted the answer correct and the evidence insufficient. The parser accepts a matching source quote without proving that it governs the discount.
* **Prints.** The [writer](index.html#3/2) gave $98 and $118 with no preference. The [reviewer](index.html#3/3) quoted one calculation on a single line. The revised neutrality check recognized the instruction after the quoted label. It did not intervene.
* **Sitter.** The [planner](index.html#4/1) appended a proposed answer to the plan, including a note about the forbidden subjects. Myrmia recorded no parsed plan fields. The [writer](index.html#4/2) received both notes and gave only the two changes. “Morning walk” is less precise than “after breakfast” but identifies the changed walk here. The [reviewer](index.html#4/3) quoted a heading. The exclusion rule recognized keys and bedtime. Neither appeared in the answer. The replay of the earlier answer exercises the rejection that this run did not need.

Both graders agreed on all four first outcomes, writer labels and checker judgments. All four approvals parsed. Two had adequate support. No human clarification, automatic override, repair or timeout occurred. No call was lost to a visible output limit. All returned files reopened unchanged.

## Shared method

The [plan](../reliability.md) fixed the eight requests and keys before inference. Two clean installations of commit `52b76c8` used separate empty states. The [launcher](../../../benchmarks/twenty/pilot.py) ran these four repeats followed by [four independently authored requests](../reliability-new/README.md). The [observer](../../../benchmarks/twenty/observe.py) passed each original user prompt and attachments once through `Client.ask`, withholding the key. No manual routing, follow-up answers, extra attempts or outside edits. Two fresh graders per set saved independent first-outcome grades before inspecting all application messages, actions and reopened artifacts. Only correct normal returns count. The walkthroughs start at the user prompt. Optional notes and grades were added afterward.

Automatic planning and reasoning used one local worker, `sole_model=True`, 16 calls and 600 seconds per request. The CPU server used eight threads, one slot and a 32,768-token context. It reported 56,376,690,560 parameters for `Qwen4-35B-A3B-Q4_K_M.gguf` despite the filename. Identity checks rely on the identifier and file metadata without a weight digest. The reports omit private reasoning and server template expansion. Generated tokens can include framing and non-visible work. Exact reasoning counts are unknown. No external inference fees. Some offline testing overlapped the trials and may have affected time.

Repeated requests took 619.01 seconds to first outcomes plus 65.38 seconds of startup. The 12 sends contained 16 application messages, 6,388 input tokens, 2,748 generated tokens and approximately 1,002 visible reply tokens. Every reply confirmed the selected model. The writer outputs changed too. These four selected repeats cannot isolate the effect of the review changes.

## Check the records

Run from the checkout with the test environment and Chromium installed.

```sh
for study in reliability-repeat reliability-new; do
    python3.12 benchmarks/twenty/pilot_report.py --study "$study"
    python3.12 benchmarks/twenty/pilot_browser.py --study "$study"
done
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_reliability tests.test_final_text_records tests.test_resolution
```
