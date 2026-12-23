# Protecting two calls for correction

[Protocol and decision rule](../paper-planning/live.md) · [Earlier playback](../paper-planning/README.md)

The question is whether protecting two calls during planning leads to a corrected, supported answer. A uses the default client. P sets only `protect_tree_recheck=True`. D gives the same local model the full request and paper in one message. Each of six new training questions goes through all three routes. Every run starts without examples, hints or manual corrections.

## Collection

Use the [follow-up environment](../paper-followup/README.md) and a clean checkout of the measured commit. The QASPER training input and native evaluation files must already match the frozen hashes. Keep the validation set closed. Run offline controls first.

```sh
python -m benchmarks.long_papers.control
python -m benchmarks.long_papers.run rehearse --allocation
python -m unittest tests.test_live_planning tests.test_tree_planning tests.test_paper_planning
```

Only for a new collection on the configured idle Mac, run `python -m benchmarks.long_papers.run series --allocation` once. Budget up to 198 calls and 138 minutes of assignment time, plus setup. No paid service. Then run `python -m benchmarks.long_papers.grade --allocation` once on that same checkout. Keep the raw files, keys and independent readings private in `.benchmarks/live-planning/`. A stopped series is final. Grade its closed prefix for coverage only. Never retry it or delete an earlier archive.

The parent reserves all existing service lanes for this endpoint. The child takes its ordinary lease in a fresh profile. Before and after checks can detect new lanes and active connections at those times. They cannot exclude an unrelated short-lived client between checks. A failed context probe or transport error stops further sends. The observer keeps the first fault and available usage even if a later consistency check also fails. A timeout can leave the final usage unknown.
