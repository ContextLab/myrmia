# Hard development checks, 16 December 2026

The large HotpotQA comparison remains stopped. The tests here use five
synthetic problems and four previously examined examples excluded from that
comparison. They are useful for finding bugs. They cannot estimate held-out
accuracy. No inference on the stopped panel is part of these tests.

## What counts as success

The local Llama 3.2 3B reader had one worker slot, four CPU threads, a
1,024-token context, an evidence fraction of 0.6 and a cap of 64 calls per
case. Each case contains ten documents. The harness requires full byte
credit, at least three tree levels, an unchanged reader build and successful
ledger replay. It scores final publications only. A correct intermediate
draft cannot pass. A pause is a failure.

* The textile and radio problems require the exact answer and exactly the
  three supporting sentences. Changing a single yarn name changes the
  correct mill. A missing link requires an explicit insufficiency or missing
  dependency diagnosis without a published answer. The conflict case
  requires a dispute citing exactly the two opposing passages.
* The four older development items require HotpotQA joint exact match.
  The input consists of the question, directions and the documents.
  Gold answers and sentence identities belong to the scorer.
* The separate [Lean run](proof-examples/README.md) checks mathematical
  claims supplied in a restricted formal language. A successful proof
  of a theorem does not certify any reading of an English source.

## Failures that changed the implementation

Earlier attempts are development history. They are excluded from the
fixed-build counts. In one four-case run only the actual dispute passed.
Two otherwise correct proposals were rejected. The missing-link case
was mislabeled as a dispute. In a later run the right mill was published
with a citation to a commendation for a model of its spinning room.
That line did not establish where the yarn came from.

The reader now separates task instructions from the question when ranking
passages, uses whole named links to recover omitted bridge sentences and
tries to show the verifier both the existing support and the objection.
The replay checker reconstructs the scheduled comparison from the original
sources. Overlap in an isolated keyword cannot add a citation. These
changes can still fail when different people, works or events share names.
A correct model verdict remains an empirical requirement.

## Reproduction

Run from the checkout with the existing excluded development sample at
`.benchmarks/complete-hotpot/sample.jsonl`. For a synthetic-only run omit
the four dev arguments. Use a fresh output folder. The runner exits
nonzero when any case fails. The second command independently grades
the exported results against the fixtures. It does not rerun inference
or authenticate worker receipts. Each terminal run performs live ledger
replay in the first command.

~~~sh
set -- weave dev1 radio dev7 dev0 dev14 weave_changed weave_disputed weave_missing
MYRMIA_CPU_THREADS=4 python -m benchmarks.hard_reader NEW_DIRECTORY "$@"
python -m benchmarks.hard_report NEW_DIRECTORY "$@"
~~~

These commands use the current checkout. The original frozen reader,
fixtures and individual SQLite ledgers remain locally under
`.benchmarks/hard/fifth`. Its `source` subdirectory records the code used
for that run. The exported summaries retain individual run IDs, build and
fixture hashes, decisions, statuses and scores. Synthetic references use
zero-based file and sentence numbers. HotpotQA uses title and sentence index.
