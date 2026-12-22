# All five tool exchanges fit the small model’s window

The [measurement](../project-token-fit.md) at `247cb97` found enough context to keep the July correction in every version of the scripted Bay log task. The largest complete input used **1,699 tokens**. With 4,096 available, one reserved beginning token and a 256-token margin, that left **2,140 tokens** for generation. The proposed comparison needs 512. This is a measurement of the pinned local Llama 3.2 3B template. No model answered a question.

| Caller | Observed final input, compact / spaced | All exchanges, compact / spaced | Correction in observed final input | Correction with all exchanges |
| --- | ---: | ---: | --- | --- |
| Myrmia writer | 1,097 / 1,100 | 1,686 / 1,699 | No | Yes |
| Direct, full instructions | 1,026 / 1,029 | 1,615 / 1,628 | No | Yes |
| Direct, short instructions | 933 / 939 | 1,454 / 1,467 | Yes | Yes |

The latest 1,024-byte read at [1, 1025) survived in every final writer input. All cumulative histories peaked at the final input. Observed short-help Direct peaked one step earlier at 1,020 / 1,030 tokens. The complete inputs contained 5,238 / 5,251 UTF-8 bytes for Client, 4,887 / 4,900 for full-help Direct and 4,162 / 4,175 for short-help Direct before chat framing.

The observed inputs came from the unguarded simulator. On the original guarded path the Client still refused the first full-page continuation at 218 or 215 tokens. Full-help Direct proposed 513 or 510. The [earlier failure](../scripted-access-results.md) stands. The complete inputs are hypothetical histories reconstructed from the original five commands and results in order. The same experiment also measured the two Client planners at 604 tokens each and both checkers at 839. Each checker still needed to retrieve bytes [0, 1024). Keeping text for the writer alone cannot satisfy that requirement.

The [freeze](freeze.json) identifies the private captures and software. The [40 rows](counts.json) compare 80 template renders and token lists across six paths. All complete histories fit, including both command formats. Every message survived rendering in order. The server saw 80 calls each to apply the template and tokenize it, three service checks, and zero generation requests. See the [reproduction steps](../../../benchmarks/spending/README.md#measure-discarded-project-history). There was no paid call.

**Decision.** Plan opt-in local counting for project exchanges. Verify the final messages again after any additions. Test both the user workflow and the direct caller, including a checker that actually retrieves its missing range. Keep the paper pilot blocked pending scripted and real access, identity, budget and grading checks.
