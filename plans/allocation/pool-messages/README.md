# How many more calls can this node use?

[Plan](plan.md) · [Original seven-call example](../reader-capacity/results.md) · [Usage guide](../../../docs/prompt.md#share-optional-calls-across-agents)

The first prompt used to say how many calls were available “now.” Later messages carried the same instruction even after a lookup spent another call. New pooled requests use communication version 9. The first estimate projects the number of shared spare calls left after turn one of that exchange. When space permits, a workspace continuation gets an updated estimate. On tight budgets the prompt warns that tools may cost retries. The actual send still needs approval from the existing allocator. Default requests do not enable pooling.

## Same replies, new prompts

We ran the ordinary Python client twice with a fake local service returning the seven recorded replies in order. With version 8, all seven payloads matched the live run after normalizing generated run IDs. With version 9, only the first hint carried in each request and two continuation updates changed. The original question, paper, workspace results, model, generation limits, summary, revision and reviewer input remained intact. Both clients delivered the original revision and left nine calls uncommitted. No shared notes appeared. The live walkthrough keeps the original instructions. This offline comparison tests prompt construction and cannot predict the model's response to the new wording.

| Call | Earlier count | Latest estimate in replay | Optional calls at original dispatch |
| --- | ---: | ---: | ---: |
| 1 · Planner | 13 | 12 | 12 |
| 2 · Planner after read | 13 | 11 | 11 |
| 3 · Reader | 11 | 11 | 11 |
| 4 · Writer | 11 | 11 | 11 |
| 5 · Revision | 10 | 10 | 10 |
| 6 · Reviewer | 10 | 10 | 10 |
| 7 · Reviewer after invalid listing | 10 | 9 | 9 |

A second, scripted task protected two calls during planning. The planner saw 2 then 1, while the corresponding dispatch records showed 4 then 3. The reviewer saw 3 then 2. The dispatch balance counts calls beyond mandatory work. The prompt also accounts for the planner's reserve or the execution worker's affordability. Capacity can change while queueing. No model can reserve a call by requesting one.

## When the message fits

The initial hint uses the previous byte threshold. The first planner turn spends a planning call. The first execution turn already has a reservation. The projected count for a continuation uses the same calculation as the finish instruction, including the exception for a funded source read. Required directions and final turns take priority. A fresh count on the latest page is sent only after fitting the other material and generation budget. It stays out of the stored conversation pages used to fit the next request. The full message actually sent remains in the trace.

In the two-lookup test at a 16,500-unit context window, the first continuation got the count, and the next omitted it. The output ceilings stayed at 512 then 248 tokens. At 18,000 both updates fit. The earlier update did not reappear in the last prompt. Both clients kept all prior tool results and the same generation room. With a project token meter or a paged budget, Myrmia checks the initial hint against the rendered size and skips extra estimates on subsequent turns. The renderer may have to count one additional candidate prompt.

## Offline checks

Run `python -m unittest tests.test_pool_messages tests.test_shared_pool tests.test_communication tests.test_document_format tests.test_shared_identifiers tests.test_project_tokens tests.test_paged_reader`. The private comparison uses `python -m benchmarks.long_papers.pool_messages` on the collection computer. It checks the original receipts and performs no live inference. Archived requests through version 8 keep their prior protocol.
