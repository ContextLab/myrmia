# Can the real local service fit the complete exchange?

**Yes for these scripted exchanges.** Build `7dea39f` used the [frozen procedure](../checked-project-access.md) with the actual Llama 3.2 3B CPU service and the original field log. Myrmia acquired 26 distinct reservations. The model generated zero answers. A script supplied every command, answer and approval. Only the template and input token counts, metadata, leases and workflow behavior were measured.

| Workflow | Scripted replies | Largest input in tokens, compact / spaced | Final input in tokens, compact / spaced |
| --- | ---: | ---: | ---: |
| Client | 9 each | 1,686 / 1,699 | 1,272 / 1,275 |
| Direct with full help | 6 each | 1,615 / 1,628 | 1,615 / 1,628 |
| Direct with short help | 6 each | 1,454 / 1,467 | 1,454 / 1,467 |
| Client without required checker read | 8 compact | 1,686 / — | 839 / — |

All 40 earlier histories matched their frozen messages and rendered inputs. The two new checker continuations shared the same 839-token prefix and identical source result. Spaces after two colons and one comma in the read command added three tokens. Both kept the correction. The longest input left 2,140 tokens after allowing one leading token and 256 spare. The common guard allowed at most 512 generated tokens. Each simulated receipt charged one artificial output token.

All six positive scripts returned their supplied answer. Omitting the checker read blocked the supplied approval. The caller made 411 metadata requests, including one slot check. The observer separately archived 153 service responses including startup. No generation appeared in the server log. Caller captures contain decoded successful responses. The observer retains raw responses to its own requests.

[All counts and visibility by step](observations.json) · [How to run](../../../benchmarks/spending/README.md#check-scripted-exchanges-on-the-local-service)

The original byte-based stop is preserved. This evidence supports trying autonomous decisions. It establishes neither the model's ability to find the correction nor comparable paper performance. Keep scoring closed.
