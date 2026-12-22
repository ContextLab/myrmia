# Did the project caller keep the correction?

**Yes in the simulator.** We tested the [opt-in local token policy](../local-project-tokens.md) on the original synthetic log. This exercise used scripted answers, a mock lease, an artificial template and token counts estimated from its bytes. No live model answered, reviewed or retrieved anything.

| Workflow | Sends per format | All input bytes, compact / spaced | Smallest proposed ceiling, compact / spaced | Correction at answer time |
| --- | ---: | ---: | ---: | --- |
| Client | 9 | 29,718 / 29,756 | 1,024 / 1,024 | Both |
| Direct, full help | 6 | 18,549 / 18,584 | 1,800 / 1,800 | Both |
| Direct, short help | 6 | 14,199 / 14,234 | 1,800 / 1,800 | Both |

The simulator supplied the listing, invalid offset, full first page, literal search and overlapping page commands. Both formats retained every exchange in order. The original [215-token stop](../scripted-access-results.md) occurred after the first page in the spaced Client path. The new synthetic allowance there was 2,540. Both callers were limited to 512 tokens per simulated generation by the separate transport guard. Bytes include repeats and exclude chat framing. Preserving history can increase input work.

The harness required the checker to reopen bytes [0, 1024). We scripted this read at send eight and approval at send nine. Both copies published the scripted answer. In a separate compact control we scripted approval immediately at send eight. The harness rejected it because the checker lacked the required page. The first diagnostic associated that extra read with the wrong send when reporting visibility. We fixed the observer to count actual send events. New [observations](observations.json) include all 50 simulated sends. The nine earlier archived path aggregates were unchanged.

In a separate audit the 40 previously measured role and content arrays matched the [local template study](../project-token-fit-results/README.md). The two extra positive checker inputs had no prior measurement. These simulated counts cannot establish service behavior. Require a real template and lease test, then independent autonomous access before considering the paper pilot.
