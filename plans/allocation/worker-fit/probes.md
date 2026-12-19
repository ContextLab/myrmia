# Can the model think longer while keeping the same answer target?

**Yes, as a target.** This local server accepted a separate cap on thinking. It also counted all generated tokens toward one ceiling. A model that stops reasoning early may use the extra space for its answer. Conversely a long response can still hit the ceiling.

[Open the paired Myrmia walkthrough](dial.html) to inspect the actual Client.ask messages, public replies, assignments and token counts on the same inventory question with reasoning off and high. Both runs reached 27. The three response targets stayed at 1,800, 4,096 and 1,024. Total generation increased from 171 to 842 tokens. Retokenized public text increased from 168 to 407. End-to-end time rose from 31.19 to 67.65 seconds. The inputs to the later calls differed because the planner generated different instructions. This pair used the intermediate tree recorded in the walkthrough, before further work on source coverage, concurrent offers and implicit endpoints. It is separate from the project comparison.

These [26 direct development calls](probes.json) tested the adapter settings before the comparison. I wrote the prompts and sent them directly. They measure model behavior outside Myrmia. No project question or benchmark input was used. The model ID matched on every reply. Each of three groups used a fresh local Qwen4-35B-A3B Q4_K_M llama-server process on CPU, four threads, one slot, no warmup, context 32,768 and temperature zero. Times include changes in caching and system load. There were no remote charges.

## Same question and answer target

The depot loaded 121 cases on each of six trucks. Each sent 53 by rail and eight road cases came back. The correct road delivery was 400. The test looked for the string `400` in the response. It did not check the calculation. The last two requests used the same thinking cap to compare the effort flag independently.

| Effort | Requested thinking cap | Combined cap | Generated | Public text estimate | End | Contained 400 | Seconds |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: |
| Server default | Unspecified | 80 | 80 | 0 | Length | No | 5.02 |
| None | Off | 80 | 62 | 61 | Stop | Yes | 4.08 |
| Server default | 16 | 96 | 59 | 41 | Stop | Yes | 2.76 |
| Server default | 64 | 144 | 144 | 79 | Length | No | 6.33 |
| High | 128 | 208 | 198 | 68 | Stop | Yes | 9.02 |
| Low | 128 | 208 | 122 | 36 | Stop | Yes | 6.91 |

The server returned aggregate usage without a reasoning count. Public text was retokenized on that server without a leading special token. Even with thinking off, the difference was one token. Delimiters and stop tokens make subtraction inexact. The probes used a nominal answer target of 80. Myrmia additionally allows eight tokens for delimiters when space permits. That margin and the [level settings](../../../docs/prompt.md#how-the-budget-works) are engineering choices. A single example cannot establish which level is best.

## What happened in each role

Two independent ledger examples used opposite condition orders. One required subtracting six cancellations and the other subtracting twelve unusable rolls. Each pair had identical messages and maximum generation. The table sums the two responses per role. All 16 stopped normally.

| Role | Default generated | Thinking off generated | Default seconds | Off seconds |
| --- | ---: | ---: | ---: | ---: |
| Plan | 2,178 | 623 | 99.94 | 30.58 |
| Read | 807 | 221 | 52.00 | 26.46 |
| Write | 932 | 284 | 44.23 | 15.78 |
| Check | 1,274 | 166 | 61.60 | 12.04 |

Both settings recovered the totals of 39 and 57 in reading and writing. All four planning replies wrapped JSON in Markdown and some used structured objects where Myrmia needs a string. Neither setting guarantees adherence to a schema. Both checkers rejected the erroneous total of 58. With thinking off the checker also rejected the correct answer, saying the public sentence was absent. The default checker accepted it with a Markdown-formatted verdict, which itself poses a parsing problem. The automatic setting therefore keeps bounded reasoning for checks. It requests shorter generations for other roles by disabling thinking. This is a starting choice for this server.

An earlier four-call campus-name probe used a ceiling of 192. The default generated 59 tokens with a separate reasoning field. Disabling reasoning through effort, template settings or both produced eight each without that field. None matched the exact string `Harbor 48`. The prompt may also invite the full name Campus Harbor. Only counts and match flags were recorded for that probe and the depot test. The ledger records include the public replies. No private reasoning text was retained.
