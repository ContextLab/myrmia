# Did the replacement 3B server account for every send?

**Yes for the two synthetic probes.** Build `148d146` ran the [guard checks](paper-access.md) using the pinned Llama 3.2 3B blob, the replacement llama-server, one CPU slot and a 4,096-token context. The [commands](../../benchmarks/spending/README.md#recheck-the-local-transport-independently) run only this local transport check.

| Synthetic request | Template tokens | Admission including margin | Input | Generated | Actual reply |
| --- | ---: | ---: | ---: | ---: | --- |
| Single user message | 41 | 682 | 42 | 2 | green |
| Conversation with a UTF-8 tool result | 76 | 717 | 77 | 7 | Café Étoile |

Both responses used the one-token allowance above the independently rendered and tokenized input. Both responses reported zero cached tokens and a normal stop. The server log confirms no truncation. The two requests used 128 tokens in total. The complete receipt and timings match the server log with SHA-256 `8ed7822970f9a18ccfe0eedfa1ef39bf1a62de6f6e524ddc4a72802797a83346`. The two launches were tasks 0 and 3. Both releases reported no truncation. The wire used 512 maximum generated tokens and temperature zero. No paper was opened or scored. These are synthetic calls directly through the guard. The second prompt includes a simulated read result.

The [earlier pilot](spending/diagnostics.md) remains blocked. Direct and the planner shared a 593-byte sample. The writer saw 618 bytes. Next verify both real workflows use the same guard, then test on disjoint access controls before committing to any scored trial.
