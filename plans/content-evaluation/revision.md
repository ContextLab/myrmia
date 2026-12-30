# Can an answer improve as Qwen reads?

Qwen reads two neighboring passages at a time. On each call it gets the original words, the request and its current answer. It can keep that answer or replace it. Save the result after visiting all neighbors. Then try every pair of passages that has yet to appear together. Check whether a later reading fixes a specific missing connection, and whether it loses anything the first answer got right.

[The last experiment](focus.md#what-happened) rarely divided the work and lost most of the reports on two of the three requests it did split. Here the program schedules the reading mechanically. Each model call is responsible for the answer. The technique is experimental and the number of pair readings grows quadratically. Claude Opus 5.6 suggested this direction after reviewing aggregate results. Only Qwen runs inside the study.

## A small test before scaling up

Use 12 fresh requests, three each on published QASPER training papers, different Oz chapters, complete Python modules and changing conversations. The papers and one book comparison arrive as oversized messages. The other eight tasks require combining information across files or earlier turns. Each whole input exceeds 4,096 tokens. Freeze the originals, rules, programs, order and separate grading keys before starting. Inspect nothing during the batch. After closure verify model identity, replay the calls from the recorded replies, check exact coverage and confirm which drafts reached later calls.

Compare ordinary Myrmia, the adjacent answer and the final answer with two separate whole-input calls to the same local Qwen. The small calls each have 4,096 tokens, the whole calls 131,072. One whole call is designated primary before the study. The second measurement checks variability. Their order varies across requests. No choosing between answers. All start with 512 tokens to answer and can double on cutoff when space permits. Count missing answers as failures. Also score each path as missing if any call through its endpoint requested more than 1,024 output tokens.

Two fresh judges per request get originals, a reference and shuffled unique replies. Both must accept an answer. Score correct substance separately from full compliance. Lock votes before reviewing the edits independently without grades. Keep disputed results and all losses visible. An invalid reference prevents advancement.

To pursue either version it must improve substance over ordinary Myrmia and preserve each ordinary and whole success under both measures and allowance rules. Protect even a single positive vote. An identical disputed reply preserves that result without earning a pass. The all-pairs version must also improve substance over the adjacent answer without reducing its complete count. At least one non-paper improvement must start with a real adjacent answer rejected by both graders. A reviewer must locate a necessary connection across nonadjacent originals, the first edit correcting it and its survival to the final answer. Extra calls alone could also help. This pilot cannot establish general equivalence.

## Implementation

The opt-in [reader](../../myrmia/content_revision.py) uses the same tree and initial request handling as ContentNavigator. The default for this class is a single adjacent pass. Set `all_pairs=True` explicitly for the second pass. Supply a compatible token counter. Positions refer to the frozen snapshot. The temporary index contains range descriptions. Text comes from the original tree. Binaries remain unavailable. Drafts go only to the trace, apart from the completed answer saved by a successful turn. An incomplete reading can stop the pass without publishing a partial answer. Nothing changes the ordinary reader.

Run `python3 -m unittest tests.test_content_revision` without a model. The Mac keeps the frozen study under `.benchmarks/content-lab/relationships/revision`.
