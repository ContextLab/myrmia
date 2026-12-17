# Structural verification with Lean

The [evidence reader](evidence.md) can request an experimental Lean check in
addition to its ordinary replay. A successful check concerns the records,
the flow of input bytes and the policy for accepting an output. A model can
still miss a fact, misunderstand a question or endorse an incorrect answer.

## Choosing a check

Set `assurance` on an evidence preview. The default `replay` needs no Lean
installation. For a formal request the reader pins the property, format,
execution mode, checker source and Lean version at preview without contacting
the model or looking for a toolchain. After Start it can provision Lean 4.24.0
on demand. It uses a matching local Lean installation, elan, or GitHub CLI and
a release archive checked against its published digest.

| Request | Eligible output | Additional checks |
| --- | --- | --- |
| `delivery-kernel` or `delivery-compiled` | Answer or report | Ordered source ownership, consumed slots, tree traversal, rooted assertions and rendering commitment |
| `closure-kernel` or `closure-compiled` | Answer or report | Delivery, required goals, all credited premises, review, challenges and current dispositions |
| `diagnostic-kernel` or `diagnostic-compiled` | Unresolved short-answer task | Delivery to a diagnostic decision, typed blocking issue, complete search and an allowlisted diagnostic record |

A diagnostic request cannot publish an answer. Delivery and closure cannot
publish a diagnostic. Unsupported blockers such as a timeout or generic
insufficiency cannot earn a diagnostic check. A worker or verification failure
pauses the run. No fallback changes the request. The same base checks still
apply to a delivery request. The control plane refuses formal publication from
a test adapter.

In **kernel mode**, Lean checks a specialized theorem about the exact
numeric input using kernel reduction. In **compiled mode**, Lean executes
the same Boolean checker using `#eval`. Compiled mode additionally trusts
the compiler and runtime. Both modes check the general theorems and audit
the reported transitive axioms. The allowlist contains only `propext` and
`Quot.sound`. The driver supplies fixed Lean declarations. The varying data
consist of bounded natural numbers, booleans, lists and tuples. No original
text or reply can supply Lean code.

## Independent local replay

Use a fresh destination path. The export **contains the originals, task and
model exchanges**. Keep it private. It omits controller signing keys. The
original private controller state retains the reference commitment. The
verifier checks it before and after replay.

```python
from pathlib import Path
from myrmia import Client, formal

with Client("evidence-demo", max_workers=1) as client:
    reader = client.complete_reader
    # Use the id returned by an evidence reading under the current version.
    rid = "REPLACE_WITH_READING_ID"
    path = Path(f"{rid}.jsonl")
    formal.export(reader, rid, path)
    checked = formal.verify_export(reader, rid, path)
    print(checked["verification"])
```

For a formal reading the controller first serializes the proposed snapshot,
rebuilds a separate database from canonical ordered records, authenticates
the history, reruns the policy and disk checks, and invokes Lean. Only then
can the controller install the output and its verification. Later access
recomputes the binding and the exact input and specialization hashes. Explicit
offline verification runs Lean again and never installs packages. An ordinary
replay export remains an ordinary replay. Verification rejects changed code,
the wrong controller state and an altered export. A saved certificate never
authorizes a new publication.

## What the theorems cover

The packaged file `myrmia/Ownership.lean` contains the propositions and
soundness proofs. The Python module `myrmia.formal` translates authenticated
observations and the independently rebuilt plan to the typed input.
The theorems apply to this numeric representation. For example, the host
calculates the substantive word count, identifies the participants in an
eligibility rule and determines which source statements conflict.

* `soundDelivery` proves per-occurrence interval partitions, including the
  single empty read rule. The inductive traversal consumes an ordered stack
  of open child slots. Only leaves discharge assignments and all assignments
  must be consumed. Each frame checks expected and observed slot digests,
  nonoverlapping positions and decreasing child ranks. The history checks
  ordered dispatches, authorization generations and projected receipt
  commitments. Each frame, writer, proposal, rival, positive derivation,
  verdict and diagnostic witness must identify a positive accepted turn.
  Logical turn numbers are unique and contiguous. Failed attempts and
  transport probes cannot fulfill these obligations. Each rendered assertion must be substantive and rooted. A read or merge turn can occupy only one frame.
* `soundClosure` also requires reviewed coverage of every goal, positive
  current support vertices, decreasing premise ranks, every conjunctive
  premise, credited citations, challenge dispositions and no outstanding
  requirements. Writer turns must occur in the proposal inventory. A derived
  citation list is the ordered union of its checked premise citations. A report with assigned sections checks the ordered union
  of their original scopes and each continuity checkpoint.
* `soundDiagnostic` requires a mandatory unclosed goal, no pending
  investigation, a complete scope scan, and an absent binding or supported
  conflict. Both cases require nonempty checked references. A conflict requires two distinct witness turns. Only a fixed typed record of identifiers, checks and references
  can be certified. This does not prevent a reader from inferring information
  by consulting the referenced originals.
* `pagesRefine` and `restartRefines` establish the equality of partitioned,
  restarted and contiguous folds for the same deterministic transition and
  ordered input. The [disk replay measurements](formal-replay.md) exercise
  a concrete implementation. The SQLite implementation remains trusted.

### Resolving the evidence behind a result

For a path query, replay reconstructs the typed relations from the source
bytes. A local letter selects one of the originals on that turn. The binding
must inspect exactly that original and the continuation must repeat the same
letter. The selected source must match the current input key. Replay follows
a unique continuation until the selected terminal, then checks the final
response and the reviewed source. An unanswered search or unresolved
alternative prevents closure. These rules depend on the Python translation
of a small, explicit relation grammar.

For an assigned-section report, replay tracks the original event notes,
including notes grouped into summaries. A paragraph may cite only selected
notes. The support review must receive the same selected notes, directly or
through checked summaries. A separate challenge reopens all scoped passages,
including those which were omitted from the paragraph. The continuity check
consumes the previous approved section, and cumulative coverage checks consume
the retained sections and any prior memory checkpoint. The checkpoint can
lose information even if its recorded inputs are complete.

### Download integrity

For new readings, the local controller signs the canonical journal digest
even when Lean was not requested. It also commits the Markdown bytes and
the JSON payload of the citation map or diagnostic. The verification record
includes this commitment, so it receives a separate signature. On download,
a second renderer reconstructs the complete expected response including
the verification record. The reader compares the bytes before sending
headers. A private buffer spills to temporary disk above 256 KiB and serves
only the checked copy. The formal build also pins the board's download and
rendering code. These checks end at the response bytes. Browser layout and
what a person understands from the text remain outside the theorem.

### Trust and limits

The trusted boundary includes the host, pinned controller and checker build,
the receipt issuer and actual tokenizer observations, cryptography, the
canonical decoder, policy and relation translation, source and output layout,
storage, and atomic publication. Lean does not implement the tokenizer, replay
a native model, authenticate a MAC or prove the natural-language judgments.
A claim about the decoded graph depends on faithful translation from the
journal. Receipt commitments authenticate the local adapter's observations.

The Lean specialization is finite. It rejects more than 16,384 attempts,
65,536 input edges or 4 MiB of numeric certificate text. The process has a
180-second timeout and a 2 GiB Lean allocator cap. These are safety limits,
not a validated input envelope. The structural scale gate measures a separate
bounded fold. Full-scale kernel proofs, host-independent proof checking and
empirical answer quality require separate evaluation.

## Reproduction

Run these from a checkout with the matching Lean toolchain already installed
for the optional tests. The native matrix explicitly starts fresh local model
runs, so use it only on a machine configured for the native reader.

```sh
python -m unittest tests.test_formal tests.test_formal_replay
MYRMIA_TEST_LEAN=1 python -m unittest tests.test_formal
python -m benchmarks.formal_scale --full
MYRMIA_CPU_THREADS=3 python -m benchmarks.formal_native .benchmarks/formal-state --scoped
MYRMIA_CPU_THREADS=3 python -m benchmarks.formal_native .benchmarks/formal-state --diagnostic gap --assurance diagnostic-compiled
MYRMIA_CPU_THREADS=3 python -m benchmarks.formal_native .benchmarks/formal-state --diagnostic gap --assurance diagnostic-kernel
```

## Native development evidence

Each measured run used its own submission, key, inference calls, exported
journal and controller. The local Llama 3.2 3B worker used three CPU threads,
one slot and an 80-call cap. The context was 1,024 tokens for an answer
or diagnostic and 2,048 for the report. Each successful trial checked the
actual loopback view and permitted downloads, restarted the client, reran
independent verification, and tested altered export bytes. A disposable copy
with a changed generation had to refuse the stale view, all downloads and the
old export after another restart. Generation tampering tests refusal on stale
state. A full live correction workflow is a separate case.

The answer case asks where Iris won a poetry prize. The expected answer is
Paris. The diagnostic cases use invented codes. A single mapping from TUX55 to
PR822 has no terminal destination. A second mapping from TUX55 to EL055
creates an incompatible alternative. The two-section report must preserve
both source sentences exactly, each with its own citation. A pass here
establishes that the short extractive path worked. It does not test free-form
report writing at scale.

The sequence of development trials exposed failures that matter even when
an output check passes.

* On build `2a35b086e4df`, delivery and closure on the city question and
  the genuine conflict diagnostic passed in both modes. In two eight-call
  missing-link runs the model mislabeled the gap as a conflict and publication
  stopped. On the initial report task the model invented a logging dispute.
  A support check returned YES. Three subsequent continuity reviews rejected
  the drafts and the controller withheld the report after 15 calls.
* On build `2553b8c492b0`, the model received an explicit search inventory
  and a separate fallback check. Both diagnostics passed in both modes.
  The report returned the first original sentence exactly, but review
  rejected it three times. Publication stopped after 20 calls.
* On build `06526993ff7e`, a local continuity check passed but the initial
  report task still stopped after 10 calls when the partial coverage check
  returned UNCLEAR. The separate `--scoped` task asks for one factual
  sentence per award including the winner, prize, city and year. Its
  expected source text and citation checks remain unchanged.

These historical observations apply to the recorded source builds. A later
change to the pinned code requires fresh trials before promotion. No case was
re-signed to change its requested mode or credited as a different build.

### Build C trial log

The pinned source commitment was
`06526993ff7eb1cfc7ad249471eb34c6f4b7ac6757a06afbc1ef3cb8bd6752b1`.
Each trial below used one worker with three CPU threads. Time is measured in
seconds through the retrieval, restart and mutation checks. The failed trial
stopped before those checks and has no complete timing or prefill measurement.

| Task | Assurance | Outcome | Calls | Prefill tokens | Seconds | Reading |
| --- | --- | --- | ---: | ---: | ---: | --- |
| report | delivery-compiled | paused | 10 | — | — | `71c4a63b85de1a49a0de73cf6d11732a` |
| scoped report | delivery-compiled | complete | 15 | 2103 | 31.313 | `694539496dd3f50738d25897917785a5` |
| scoped report | delivery-kernel | complete | 15 | 2103 | 31.408 | `b83915d19f22c83d3ee233c7aa5f7f86` |
| scoped report | closure-compiled | complete | 15 | 2103 | 56.573 | `a3af6af18aea06ebefd357e500578572` |
| scoped report | closure-kernel | complete | 15 | 2103 | 53.727 | `6aab6bb972fbe8e33616bd95c33d181e` |
| conflict | diagnostic-compiled | unresolved | 9 | 1282 | 21.294 | `922c38b0ee86d5b9027e1c93e4c2270b` |
| conflict | diagnostic-kernel | unresolved | 9 | 1282 | 21.241 | `8ee9aa31c99366add29c878c985a61f7` |
| gap | diagnostic-compiled | unresolved | 9 | 1155 | 18.773 | `3f5dd058f2067da07e9d733f1787c44c` |
| gap | diagnostic-kernel | unresolved | 9 | 1155 | 18.869 | `958985623721ffeb8aa6b348db49e3f4` |
| answer | delivery-compiled | complete | 9 | 1286 | 19.821 | `11d718ccc8dd0571dd7e8dc61bacbb06` |
| answer | delivery-kernel | complete | 9 | 1286 | 19.962 | `95fa454590158cd2d734799d5b722164` |
| answer | closure-compiled | complete | 9 | 1286 | 20.094 | `7ecae9b9465a704c9425af0dfe02d4e8` |
| answer | closure-kernel | complete | 9 | 1286 | 20.625 | `34dc6e931fc414acfad20a6856c3592f` |

### Build D trial log

Build `67c8f22d9ab6e8b74a3aa2ba6f846fe579a85c3f4d5e471a099ed8564f65608a`
passed eight of twelve trials. All four answers passed, as did both kinds
of diagnostic in both modes. Each scoped report stopped after ten calls.
The model copied the first award sentence exactly, voted NO when asked to
check the assertion against that same sentence and repeated the rejected
draft. The controller withheld the report before invoking Lean. The browser
test refused to start with only eight passing trials.

Revision 11 restores the earlier entailment question when the proposed
text and its one credited note both reproduce the same short original.
A negative or uncertain vote still blocks the draft. The reader also
requires the source challenge, continuity check and review of the ordered
report against the task. The failed trials remain in the record.

### Build E trial log

Build `f56eff7c5ad7a8408ce3620f8fb9063b7f2926298aef9823de093454a01f8160`
also passed eight of twelve. Four answers and four diagnostics passed.
All four scoped reports reached the independent challenge. The model
approved the original sentence in its section check and then voted NO
when comparing that sentence to the original. Each stopped after ten
calls without publishing. The browser test rejected the incomplete set.

The next protocol asks whether the paragraph is compatible with the
source. It retains the same three verdicts. The reviewer still sees each
original separately, including any the writer did not cite. A contradiction,
a misleading omission or uncertainty blocks the paragraph. The partial
review asks about sections due so far, and the final review explicitly
requires the complete task.

### Build G trial log

We replaced the queued F build before inference to include the new
handling of declined notes. Build
`e3f89221f0cac35b5145d3f2a56dc01d7bcbf2f54f294de1675dd630ba2d57e6`
passed all four answer and all four diagnostic runs. In each of four
scoped report runs the first original sentence passed its event, support,
challenge and continuity checks. The model then answered NO when asked
whether the text satisfied the task so far. Each reading stopped at 12
calls. This happened before certification of a complete report. The
browser suite rejected the incomplete matrix.

The next version asks the intermediate reviewer to apply the requirement
to each submitted subject. It includes the original task and the ordered
text through the current section. The final reviewer still gets the
whole-report instruction and the total number of required sections.

### Build H trial log

Build `0b253b9795b6f45618485814ea62ada029ffb0df57ab9638687c10bd9d0a21ee`
passed all four answers and four diagnostics. Each scoped report now
passed its intermediate review. Both requested award sentences passed
the individual checks. Both were then submitted in full on the last
call. The model returned NO on the final coverage question in all four
runs. Each stopped after 19 calls. The incomplete matrix failed the
browser check. These deterministic repeats use the same source material
and model. They do not constitute independent samples of answer quality.

### Build I trial log

Build `23c79028cae8d98f0abc8426f81d2ddc58ee4de4cb818a20c345c666f4cd93a8`
passed all 12 native trials and the 12 corresponding Chromium checks.
The matrix covered four answers, four two-section reports, two missing
dependencies and two conflicts. We exercised both compiled and kernel
verification. The two reporting subjects were unchanged. The final review
asked whether each subject had its requested information and whether all
sections together fulfilled the whole request. The complete goal, both
sections and all three possible judgments remained in the review. Negative
tests with NO and UNCLEAR on only that last call blocked publication.
The 148 calls across the twelve trials took 342.719 seconds including
checks and replay. This result concerns the short development fixtures.
It does not establish the quality of longer reports.

## Writing mathematical proofs

For a mathematical question with a precise statement, use the Python proof
writer. It asks the local Llama worker for a Lean tactic sequence, checks
that sequence against the supplied statement, and can retry with feedback
from Lean. This operation has its own interface. The ordinary document
reader does not translate prose into a theorem.

~~~python
from myrmia import Client
from myrmia.mathematics import Goal, Writer

problem = Goal("2 * tri n = n * ( n + 1 )")
with Client("proof-state", max_workers=1) as client:
    with Writer(client, context=1024, calls=8) as writer:
        source, attempts = writer.prove(problem, attempts=8)
        if source is not None:
            print(source)
        else:
            print(attempts[-1]["feedback"])
~~~

Use a space between tokens. Variables are single lowercase letters of type
`Nat`. Expressions support natural numbers, parentheses, addition,
multiplication, natural subtraction, `tri n` and `oddSum n`. Subtraction
stops at zero. Relations are `=`, `≤` or `<`. The optional second argument
to `Goal` is a tuple of explicit hypotheses. All claims are conditional on
those hypotheses. A proof does not establish that they can all be true.

The controller supplies the recursive definitions in the emitted file.
`tri` sums 1 through n, and `oddSum` sums the first n odd numbers. Both
start at zero. The model chooses among tactic combinations built from the
problem syntax. The transitivity method instead asks for one step at a time,
backtracks at dead ends and checks the entire proposed proof. For long
chains of natural inequalities, `chain` computes intermediate bounds and
assigns each premise and merge its own proof request. It then passes the
assembled theorem and all intermediate proofs to Lean.

`writer.compose(problem)` lets the model assemble up to five individual
tactics. Its grammar limits vocabulary and syntax. It supplies no menu of
complete scripts. This is a separate test of proof construction. The
default `prove` method gives the model more guidance. Neither method can
publish a successful proof on a model verdict alone.

Only a restricted expression and tactic language is accepted. No arbitrary
Lean commands from the model or document are executed. The local checker
runs Lean 4.24.0 and audits the final theorem for dependencies, permitting
only `propext` and `Quot.sound`. A rejected proof or exhausted search does
not establish falsity. The negative fixture includes a separately checked
counterexample.

To run the small development checks, use a fresh local directory. The
first command can acquire the worker and Lean on demand. The second
reconstructs the proofs with the installed checker and saved replies.
With no argument, the last command tests the arithmetic tactic alone.

~~~sh
python -m benchmarks.hard_math proof-run transitive tri odds linear false chain
python -m benchmarks.check_math proof-run
python -m benchmarks.check_math
~~~

For a separate pair of identities combining the two recursive sums, run
both generation modes and compare their outcomes independently. The first
command returns a nonzero status if either mode fails a case. Replay checks
both successes and failures.

~~~sh
python -m benchmarks.compose_math mixed-run
python -m benchmarks.compose_math mixed-run --replay
~~~

The saved record lets you inspect what was submitted and check mathematical
validity offline. Worker authentication happens during generation. The
export omits the secret key, so a detached copy cannot prove authorship.
