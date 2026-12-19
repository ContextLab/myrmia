# How much time did the model get, and what passed review?

**No answer reached the user on any of the three first attempts.** Separating page lookups from answer writing prevented one bad estimate. The research job finished three passage summaries. The tram checker found two mistakes and then approved an answer with an unstated assumption. The application stopped on the approval format. The [delivery checkpoint](../../planning-and-resources.md#5-show-what-happened-and-measure-the-change) stays open.

Each walkthrough starts with the original user prompt. Expand the task index and the sends to inspect the assignments and messages. The stop shows what the caller actually got. Commentary was added after each run. The downloads contain observation records, with full application messages in the HTML.

| First attempt on `026ace0` | Sends / replies | Elapsed | Result of Client.ask |
| --- | ---: | ---: | --- |
| [02 · Reproduce Figure 8](figure.html#candidate-strict-02) | 11 / 8 | 385.46 s | A dependency timed out |
| [08 · Assess a published claim](claim.html#candidate-strict-08) | 5 / 4 | 252.73 s | Required section four timed out |
| [10 · Four tram rides](tram.html#candidate-strict-10) | 8 / 8 | 305.62 s | Unclear approval |

## Where the time went

**Figure 8.** The planner saw notebook cells and the paper’s page 15 text, including the caption. It could not see the plot. It created three siblings. The third was asked to synthesize findings it did not receive from the other two. The first requested seven more notebook pages. It had training and plotting code by the third page and continued into unrelated examples. The library worker received the sampling helper. Two groups of `n // 2` points give only four observations when five were requested.

In the [previous strict attempt](../worker-fit/figure.html#candidate-strict-02), the last turn of that first child had 10.6 seconds. Here its seven page requests took 55.4 seconds for the first and 7.4–9.1 seconds each for the other six. They were recorded as one tool request and six cached tool requests. None trained the writing estimate. The three children had **49.23, 57.25 and 71.29 seconds** on their final sends. All timed out. The server logged at least 791 generated tokens on the first interrupted call. Myrmia received no answer from that call. Five calls and about 215 seconds remained, but synthesis and review depended on missing work. No code or verified location reached the user. Plot quality remains untested.

**Research.** Nine passages, four merges, writing and review required 15 of 16 calls. Myrmia skipped the draft. Both XML files were attached and the assigned ranges covered all 90,559 bytes. The [earlier fixed attempt](../worker-fit/claim.html#candidate-main-08) stopped at the first passage with a 53.90-second allowance. The new reader had 65.90 seconds for the same 11,171 source bytes. It spent 51.90 seconds processing the prompt and 5.44 generating a summary.

The second reader used the one spare call to list files already named. That took 63.91 seconds. A cached continuation returned its summary in 7.52 seconds. The third reader finished in 62.18 seconds. The summaries preserved the conditional probability argument and a numerical example. The second asserted that reverse bias is less common, omitting the article’s caveat about the lack of large-scale evidence. Saving a summary does not establish its accuracy.

The fourth reader got 61.14 seconds. Its last prompt progress sample reached 100% at 55.49 seconds. No reply arrived. The first four distinct ranges covered bytes 0 through 43,741 of the first article, counting overlaps once. The later ranges, including the entire Goodman and Greenland response, went unsent. The failure left 11 calls and about 348 seconds unused. No merge, synthesis or final review ran.

These were cold estimates. A deadline split that protects later work can still end a viable individual call early. The [timing rules](../../../docs/prompt.md#how-the-budget-works) now distinguish commands, cached turns, writes, acknowledgements and answers. A timed-out passage supplies a lower bound for its stage and size class. A supported profile requires three comparable completed calls. Cached follow-ups cannot supply the missing cold measurements. Fresh state in each attempt prevented learning across attempts. Queue reservations and historical bounds were tested separately with controlled timings.

## What the checker caught

[Tram 10](tram.html#candidate-strict-10) had both complete files at the outset. The opening headline said Quay and Market. Its own conclusion said Museum, Abbey and Canal. The checker rejected the contradiction and proposed the latter set. The repair reread both files and repeated the proposal. The next checker recovered Park via Quay → Museum → Market → Quay → Park. It treated 6 and 7 as lines and allowed transfers. The second repair gave **Museum, Park, Abbey, Canal** without the condition. The final review returned

```text
PASS
["**Museum, Park, Abbey, Canal**"]
```

The [verdict parser](../../../docs/checks.md) required quoted text directly after PASS. It recorded no verdict because of the array. This prevented publication for a formatting reason. The model still missed the ambiguity. Pooling all directed tram links yields those four stops. The first field has no label. Under the frozen edition interpretation, edition 7 gives Abbey, Museum and Park, while edition 6 has no tram leaving Quay. A useful answer would make the assumptions explicit or ask for clarification. None of the three saved versions did so.

## Separate tram follow-up

After the first batch, the general checker instruction gave an example of the required quoted approval and explicitly required FAIL for unresolved answer-changing ambiguity. The parser stayed the same. The [separate follow-up](tram.html#repeat-strict-10) used `3e12f07745244a54fc21893c1df64af773e14bf4`, the same observer, prompt, files, limits and model in fresh state. Server load took 22.37 seconds. All four sends had matching replies.

**One returned answer, still incomplete.** The writer invented a Quay self-loop and included stops reached in two or three rides. The checker recomputed the four-hop paths. The repair gave all four correct routes under the pooled interpretation and excluded walking. The final checker quoted the repaired headline in the required form. The 1,363 returned bytes matched the artifact reopened through a fresh Client on a copy of the state. The answer calls the numeric labels lines without evidence that establishes this reading, alternatives or clarification. The original ambiguity check still fails. A correct quote confirms what the answer says. It does not settle the meaning of the data.

The cases expose two separate problems for further evaluation. Measure how much time remains for generation after processing the prompt, including when a reader takes an extra turn. Check whether the final answer preserves answer-changing assumptions through repairs. Use independent grading and new cases before crediting either change with better delivery.

## Run records and limits

| Group | Seconds | Sends / replies | Input / output tokens | Cached input | Queue / service s | CPU prompt / generation s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Strict 02, 08 and 10 | 943.82 | 24 / 20 | 63,626 / 4,671 | 35,868 | 2.20 / 939.81 | 460.56 / 239.98 |
| Separate follow-up 10 | 168.06 | 4 / 4 | 4,357 / 2,155 | 0 | <0.01 / 167.75 | 62.78 / 104.93 |

Elapsed time includes the observer and Client. Queue and service sum recorded application intervals. Prompt and generation columns sum completed timing pairs from the server. These clocks overlap. Usage counts cover received replies only. Cached tokens are included in input. Retokenizing public text on copies estimates visible output. The remainder may include formatting and hidden work. Exact reasoning counts and total compute for interrupted operations are unknown. Local inference fees were USD 0.

- [Observation records](observations.json) contain build IDs, observer digests, order, limits, estimates, sends, server timings and first stops. Paths to the model are shortened to the file name. Displayed payload digests use that representation. Raw databases and logs remain local.
- Use the [frozen inputs](../../stage-0/README.md#what-the-evaluator-supplied) and the [earlier protocol](../worker-fit/README.md#how-to-inspect-or-reproduce-the-observations). The first batch used a clean Python 3.12 install of `026ace01485bb021482decde872c686fda729755` in order 02, 08, 10. Original prompt bytes and all 38 file hashes matched. Each attempt used fresh state, the ordinary Client.ask path with the original folder or text files, `sole_model=True`, 16 calls, ten minutes and default automatic reasoning. No rubric, hints, manual repairs, warm-up or extra turns. Every first attempt raised PromptError. A successful observer exit means the failure was captured. Two independent readers checked the requests, internal calls, sources and outcomes against the frozen rubrics.
- Both batches used a fresh local CPU server per batch, one slot, four threads, 32,768 context, cloud disabled and OpenJev off. Cache could carry across the three initial attempts. Offline tests and other activity overlapped. The first server loaded in 40.49 seconds before the first request. The only offered model was Qwen4-35B-A3B Q4_K_M. The server reports 56,376,690,560 parameters. The label and parameter count remain unreconciled. All 24 first-batch sends requested that worker. All 20 replies matched its ID. Four sends have no returned identity.
- These are previously exposed development cases. Earlier timings give context. Different cache state, server load, generated plans and settings prevent a causal speed comparison. This exercise does not estimate benchmark accuracy or demonstrate a benefit from a higher reasoning cap.
