# Long paper follow-up

This [predeclared study](plan.md) asks whether Qwen returns supported answers through the ordinary Myrmia client and whether clearer instructions for readers and merges help. A is the default. B changes only the instructions. D is one direct call with the whole paper inline. These are six selected training questions. The validation benchmark remains separate.

## Reproducing the experiment

Use the measured revision in a clean checkout on the study machine. Follow the [original input and evaluator instructions](../long-papers/README.md#how-to-reproduce-the-comparison). Keep the verified training file and evaluator in .benchmarks/spending. Do not copy any other private observation into the new series. Use Python 3.12, the pinned local worker, an idle service and the disk, memory and version checks in the [original protocol](../long-papers/plan.md). The training set is sufficient.

These commands only rehearse. They should pass before collection.

```sh
export MYRMIA_OPENJEV=off
python -m unittest tests.test_paper_followup tests.test_long_papers tests.test_short_papers tests.test_qasper
python -m benchmarks.long_papers.control
python -m benchmarks.long_papers.run rehearse --followup
```

Only the series command below contacts the model. It can make up to 198 calls and take up to 138 minutes of assignment time plus setup. It uses no paid provider. Never resume a stopped series. Grade once after a terminal record on the measured revision.

```sh
python -m benchmarks.long_papers.run series --followup
python -m benchmarks.long_papers.grade --followup
```

The original series is separate. The follow-up uses .benchmarks/paper-followup. A case such as 0-A means the first paper on the default route. Each closed case has an input, resource observations, a capture and its digest. Only closed answers with a valid prediction appear in the two independent reader packets. Give each reader just their own blind.json. Inspect all evidence and the full supplied paper as specified in the plan. Keep the mapping private until both have finished. Report all disagreements.

For an individual closed A or B case, inspect a copy. Substitute the actual case name in this example.

```sh
inspect_dir=$(mktemp -d)
cp -R .benchmarks/paper-followup/series/0-A/state "$inspect_dir/"
python -m myrmia --state-dir "$inspect_dir/state" serve
```

Select **Runs → Inspect submissions and drafts → Walk through this submission**. D has no board state. Its private capture records the actual single request, response, service-reported model and token counts. Keep all full inputs, captures, states, packets and walkthroughs on the study machine.
