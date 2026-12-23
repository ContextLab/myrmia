# Six additional paper questions

[Protocol and reporting criteria](plan.md) · [Prior one-paper result](../reader-capacity/results.md)

The experiment compares four Myrmia configurations and direct Qwen on the same six QASPER training questions. Each submission starts from the original question and its required answer format. Myrmia receives the paper as a file. Direct Qwen receives it inline. No operator answers or repairs any call.

## Collection and checks

Use `python -m unittest tests.test_paper_series tests.test_capacity_trial` for an offline rehearsal with scripted replies. It exercises all 30 assignments, checks refusals to overwrite existing records, and tests interruptions before setup, during later papers and while publishing completion records. The earlier comparison still uses its original order. Its four verified observations replayed unchanged.

The collector `benchmarks.long_papers.paper_series` reserves training positions 32–37. The collection command is single-use on the collection machine. Never retry or remove its series folder. After a terminal record exists, `python -m benchmarks.long_papers.paper_series replay` checks captures offline and prints measurements for verified assignments. An unstarted paper has no observation. A preflight or transport failure ends the series. A verified Myrmia PromptError counts as a caller failure.

Four implementation reviews covered collection. The collector now handles a failed setup after earlier papers, verifies reasoning and cached token totals against service observations and distinguishes an ordinary caller failure from an unexpected error. Dispatch and completion markers become visible only after a complete write. A stop while closing the series can preserve six verified papers. The last review reported no outstanding issues.

Rehearsal results only establish collector behavior. Support judgments, native benchmark scores and a comparison with direct Qwen require the independent assessment in the protocol.
