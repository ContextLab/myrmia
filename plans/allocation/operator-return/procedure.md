# Reproduce the operator comparison

The [trial](trial.md) sets the questions, limits, scoring and stop conditions. The separate [operator packet](packet.txt) is all the independent operator receives with their empty workspaces, inputs, guides, tooling and installation. Keep this procedure, answers, rehearsal and maintainer captures away from that operator. The private directory contains complete traces, original state and operational paths. Do not commit or share it.

## Before intake

Use macOS, Python 3.12, uv, the local Ollama service specified in the trial, Playwright and Chromium. From a clean checkout at the recorded freeze revision, put exactly one locally built wheel in `.benchmarks/field-return/`. Keep assertions enabled. Supply absolute paths for CHROMIUM and BPY, the latter a Python executable with Playwright. The observer uses the checkout. All six callers use the isolated installation with a new state and HOME, no inherited worker or provider configuration. The rehearsal uses other fixtures, simulates model transport, disallows caller network access during intake and uses local browser and metadata connections. Run this separately before freezing.

```sh
python -m benchmarks.field_return.rehearse
python -m benchmarks.field_return.freeze
python -m benchmarks.field_return.run start
python -m benchmarks.field_return.run recover
```

Do not repeat a started intake. The scripts expect a new directory with no prior freeze. The first phase registers the local worker and records each request, settlement and first public read before starting the next. The CLI form prints a run ID on success, then a separate wait drives execution. The Python caller prints the run ID and settled status. An intake exception has its own stream. The first public byte capture is a new process after the original caller exits. Preserve the closed state before first inspection. The recovery phase returns to a copy of the closed state at the same relative location, compares the CLI, public Python reads and board, downloads and reconnects at both widths. Server startup can advance unsettled work. Never use the board to complete a measurement. A launcher failure warrants inspection of already saved evidence, never a new submission.

## Independent pass

Before releasing the independent workspace, have a fresh reviewer audit the completed maintainer evidence, the worker and every receipt, charges, statuses, source evidence and recovery. Verify the independent installation and pristine case directories again. Give a fresh operator with no original conversation or checkout knowledge only the workspace location, the packet and tool paths. The independent operator discovers and records their own commands. Repeat the audit against their records. Grade separately using the [recovery rules](../recovery.md). Save independent decisions before attributing outcome differences to any model or component. Inspect terminal results and bytes even for a published file under a wrong name.

For handoff, store the observer's private signoff as `.benchmarks/field-return/audit.json`. Include `reviewer`, a boolean `resolved` for complete service evidence and six ordered entries in `cases`. Each entry has its dispatched `calls`, `evidence` hash of the captures (SHA-256 of sorted-key Python JSON of relative paths to SHA-256 digests), and inspection notes. Include the separate missing-file verdict from case 6 and its verification after restart. A recorded product failure with fully observed settlement can permit the next pass. The start and recovery markers alone establish no delivery credit. Run `python -m benchmarks.field_return.release` to verify first-pass captures, independent installation and fresh workspaces before handoff. Never send the observer's signoff to the independent operator.
