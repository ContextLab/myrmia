# Following a family relationship through 24 documents

The [recorded example](chain.json) uses the local Myrmia controller with a **scripted worker**. It demonstrates what evidence the controller requests and accepts. It cannot establish how well a language model understands a book. The example contains no benchmark data.

The reader has to find the country where a grandparent of the author of *Rain* was born. The scoped records in this fixture give a single parent at each step. The reader must stay in collection Atlas, year 2024, edition E2. **The published answer was Finland.**

| Check | Original document | Fact supplied | Previous check consumed |
| --- | --- | --- | --- |
| 57 | 24 | Mira#1 wrote *Rain*. | The question names *Rain*. |
| 58 | 23 | Nora is a parent of Mira#1. | 57 |
| 59 | 11 | Kai is a parent of Nora. | 58 |
| 60 | 12 | Kai was born in Åbo. | 59 |
| 61 | 1 | Åbo is in Finland. | 60 |

The worker had one slot. Its test tokenizer counts one token per three bytes, with a 1,024-token context. Each reader saw a complete original and the tree reached level five. The search visited all 24 originals on seven pages. Documents 24, 23 and 11 were on the first page. Documents 12 and 1 were on the second. Each binding check reopened only its own original. The reader then challenged the result against all 24 documents one at a time. The writer, alternative check and final review consumed turns 86–88. Including preflight, the journal contained 89 accepted turns.

The JSON contains the complete inputs, search pages, ordered parent IDs, selected prompt excerpts, scripted replies, displayed answer, code digests and replay outcome. Document numbers start at one. The test file names start at zero. This is a readable projection of a temporary run. It contains no private signing key or reusable approval.

## What can prevent publication

The [regressions](../../../tests/test_occurrences.py) exercise both scheduling orders separately. A change of edition, a missing parent, two possible authors or an explicit denial can change the result. A lookup can suggest a candidate but cannot prove it. The reader checks typed identifiers within each scope, retains repeated occurrences and requires independent checks for ambiguous references. The test grammar uses a collection, point in time and edition in square brackets. Those three fields must match exactly. The ordinary prose reader has no automatic right to treat a shared name as a verified identity.

To rerun the mechanism checks from the repository root, use `python -m unittest tests.test_occurrences` in the project's Python environment. This does not download a model or start a study.
