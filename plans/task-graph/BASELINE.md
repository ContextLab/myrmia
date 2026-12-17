# Starting point, 17 December 2026

This historical commit records the previously uncommitted document reader, board, experiments, tests, documentation and design example on top of b396798. No private run directory, model weights or active job is included. The branch starts with known failures, including the live radio omission and unsupported publications in [offline controls](../reader-checks/t5/recovery/README.md). The current source digest already differs from the archived radio run after a change to the failure policy.

A fresh Astra review of the 255 inherited paths found no unrelated changes or unsafe inclusions. The historical reproduction helper in the local benchmark cache is unavailable to a fresh checkout. The source distribution omitted the benchmark HTML template. Address both before packaging and final reproduction. Do not infer a green reader from this snapshot.

On this Mac, 60 tests in the following groups passed in 30.273 seconds. This was an offline control run.

```sh
MYRMIA_CPU_THREADS=4 PYTHONPATH=. python -B -m unittest tests.test_study_gate tests.test_prose_check tests.test_delivery_check tests.test_answer_repair
```
