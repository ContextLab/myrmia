# Checks, limits and privacy

Check individual steps and the final result. In [the CSV demo](tutorials.md#6-catch-a-mistake-between-agents), both readers convert timestamps correctly. The combined file still has the rows in the wrong order. A final check catches the error.

## Exact files and agent review

Exact checks compare one named UTF-8 file, normalizing line endings and ignoring one final newline. Small single-file jobs can use the model’s reply directly. **Agent review** uses a separate review prompt with the selected worker. That verdict can be wrong. Use an independent check for results that need to be reproducible.

For text reviews, the checker should compare the result with the original evidence and reconcile intermediate steps, tables and conclusions. When plausible interpretations change the result, follow explicit instructions and authorized assumptions. For an unresolved choice, give conditional results or ask a precise question. The checker returns `FAIL` with a correction for repairable errors. An unclear verdict stops publication. The candidate remains available for inspection.

In ordinary and quantity-based final chat reviews, the checker sees inline sources before the section labeled `CURRENT ANSWER`. The checker should test whether the same facts support another outcome. For example, a venue might charge a fee once per day or once per booking. Giving both totals and then calling one policy standard still needs support. A user who asks for a conservative budget could reasonably get the higher amount as a precaution. The model must distinguish that advice from a claim about the venue's actual policy.

For answer evidence, copy a short continuous excerpt inside that section. If the text says `**Total:** 42`, then `PASS "**Total:** 42"` preserves the formatting. Removing the asterisks breaks the match. A quotation found only in a source, shared note or earlier draft cannot prove what the current answer says. The section labels guide the model. Myrmia checks against the actual answer, even when the same labels occur in an attachment.

For a review without a table discrepancy or the quantity scope check below, begin with the plain word `PASS` or `FAIL`. Markdown wrappers and JSON objects can make a verdict unreadable to Myrmia. An initial approval consists of `PASS` followed by exact excerpts from the output, each encoded as a JSON string. For example, `PASS "Total 42" "April 2026"` requires both excerpts to appear in the candidate. Multi-line outputs require evidence. Multi-part document reviews with source excerpts require two distinct supporting quotes. For compatibility, a single-line answer can still receive an unqualified `PASS` unless the document rule applies. Commentary after a positive verdict, including a caveat, prevents approval. Use the same format for scripted reviewers. A matching excerpt establishes what the candidate said. The model can still misjudge its truth.

## Checking related quantities

A correct headline can hide errors in the rows below it. Myrmia asks the final chat writer and reviewer to reconcile dependent values with the shared result. If a table describes one trip, for example, all supplies consumed on that trip should reflect the actual passenger count. Independent trips can have different counts.

For some simple Markdown tables Myrmia adds one conditional arithmetic check to the review prompt. It compares quantity times unit price with a subtotal, or computes the count implied by each row's available quantity, usage per unit and remaining quantity. For example, using 12 of 16 units at 3 per person implies 4 people. A second row implying 6 people raises a question about whether the same group is involved. The reviewer still needs to check the source, units, grouping and any adjustments.

This helper looks for one pipe-delimited table with matching English headings and unsigned integer values in the relevant cells. It skips many valid layouts, including tables with currency symbols or decimals in those cells. It reports at most one discrepancy and never approves or rejects an answer. On a review send, `arithmetic` is `included` if the observation fits after higher priority evidence, earlier drafts and generation space, or `no_room` if it does not. Without a detected discrepancy the field is absent. An absent warning gives no assurance of correctness. These observations are derived from the candidate and cannot supply the original source for a scope check.

### Which approval example does the reviewer see?

For linked text answers, delivery version 7 asks for one verdict on the entire answer. The checker should compare every requirement, including exclusions, formatting and advice in the last sentence, with what you actually asked for. It should report all problems in one failure or approve once. A repair approval must still address every earlier objection. A mixed or duplicate verdict can stop the run without a repair. The example combines the applicable evidence requirements as in version 5. The checker supplies its own quotes and explanations. A short quote from one line is usually enough. If a checker copies a multiline answer between quotation marks with raw line breaks, those breaks make the JSON invalid. This can withhold a correct draft. A verbatim copy alone says nothing about whether the answer is supported.

Look for `exclude_topics` under `answer_checks.delivery` in the review contract. For simple final instructions like “Leave out staff logins and receipt printing.” or “Do not mention fees.”, Myrmia looks for those exact words or phrases anywhere in an approved draft. A note saying “Fees omitted” still mentions fees. A match can trigger a repair within the existing budget. This check ignores case and some Markdown. It can miss paraphrases and can flag an unrelated use of the same word. Complex instructions, exceptions and added guidance usually leave the decision to the model.

A recheck can include `required_fixes`. These numbers refer to earlier objections where the stored draft matches its original fingerprint and demonstrably failed the same output shape requirement. For approval the reviewer must mark those corrections FIXED, even if an older draft did not fit in the review prompt. A missing or unverified draft supplies no such requirement.

If you end your request with “Leave the choice open.” or “Do not recommend either option.”, look for `neutral` under `answer_checks.delivery` in the review contract. After an approval, Myrmia checks the full answer for a few direct recommendations like “Choose option A.” or “Budget for the higher figure.” A match can trigger a repair even if the reviewer quoted a correct passage elsewhere. The recorded model reply stays intact. The `check` event explains the decision. Extra guidance, ambiguous instructions and many phrasings leave this judgment to the reviewer. The model can miss an omission, implicit preference or unsupported claim.

* Without a discrepancy or scope check, the first example is a plain approval with one answer quote.
* For quantity scope the example uses BASIS unless the answer offers a recognizable pair of alternatives. CASES examples request either complete table rows or distinct labeled excerpts in prose. A single number always needs BASIS when scope applies.
* A flagged review puts EXCEPTION first in the evidence. For separate maxima, explicit independence takes priority. If the original request or eligible inline sources instead show two matching bookings, the example shows two slots in row order. Other cases get one source slot. A source found later through a page read can still support a verdict. The example stays fixed during that review.
* On a recheck the example shows the required evidence lines, a separate PASS line and how to number the responses to all prior objections. A new draft can change the required evidence.

Inspect `approval_format` in the review contract for the recommended scope evidence, discrepancy evidence and prior review count. Compare the actual send and reply. A null value for an evidence type means that requirement is absent. A disputed approval example travels with the arithmetic warning. When space runs out, both are omitted and the review cannot approve. The format selector can miss usable excerpts or recommend a form for which the model cannot supply sufficient evidence. A recorded recommendation alone establishes neither source support nor compliance.

### When a discrepancy needs an explanation

If every row uses its own maximum and those counts differ, Myrmia also shows the reviewer a conditional calculation. It takes the smallest capacity and recomputes a remaining balance at that common count. The requested count may be different. For example, a user may have specified separate schedules. Under delivery versions 3 through 5 the reviewer must then quote a source indicating separate use or both counts with their activity units. A bare stock figure cannot excuse inconsistent production counts. This English text check can miss valid paraphrases or accept irrelevant matches. It excludes clipped sentences from partial file reads for this check.

New flagged reviews record a versioned `resolution` in the review contract. If a row is wrong or unsupported, respond with `FAIL` and a correction. When the source justifies the apparent mismatch, include `EXCEPTION` and both evidence fields. For example, suppose a table lists a subtotal of 40 for three items at 20 each. The source explicitly says “apply a credit of twenty” and the answer includes the exact text “3 | 20 | 40”.

```text
PASS EXCEPTION "apply a credit of twenty" "The credit reduces 60 to 40." "3 | 20 | 40"
```

Use two JSON strings immediately after EXCEPTION. Quote a continuous passage of at least two words from an applicable original instruction, user clarification or delivered plain text source. Then explain the difference in at least three words, including both flagged integers exactly as shown. Use plain digits for each complete value. Both strings must contain letters. Keep each record on one physical line. Escape any embedded newline as `\n`. A short exact excerpt is usually simpler.

Delivery versions 3 through 7 accept this one-line form for initial approvals. If the quantity scope rule also applies, insert BASIS or CASES and its two evidence fields after the explanation and before the final answer quote. For example, `PASS EXCEPTION "apply a credit of twenty" "The credit reduces 60 to 40." BASIS "once per order" "One credit covers the order." "3 | 20 | 40"` requires both source excerpts.

For separate maxima, versions 4 through 7 also accept two booking sentences in place of the source string. Prefer an explicit rule establishing independence when available. Otherwise give a JSON array of two exact quotes in the order of the flagged rows. The first and second differing counts can come from rows 1 and 3, for example. The quotes can come from separate files.

```text
PASS EXCEPTION ["The Arts team is booked for 4 sessions.","The Books team is scheduled for 8 sessions."] "Bookings justify 4 and 8 sessions." "Team"
```

Version 7 also recognizes active statements like “Team Arts has booked 4 sessions.” A repeated or contradictory booking for the same team in the recognized wording can prevent approval, including with a single source quote. For a two-quote approval inspect `review_links` to see which original bytes support each row.

This form requires distinct simple English labels under Team or Group in the first column and explicit bookings with the corresponding counts and units. It can miss other wording, pronouns and numbers written as words. Only original instructions and delivered original text qualify. The reviewer must still check relevance, conflicting sources and every other row.

The earlier format remains supported. It begins with the EXCEPTION line and its two fields. Keep this format on rechecks.

| Flagged approval | After the EXCEPTION line |
| --- | --- |
| Ordinary | PASS with an answer quote |
| Quantity scope | BASIS or CASES, then PASS with an answer quote |
| Ordinary recheck | PASS alone, then every numbered disposition |
| Quantity scope recheck | BASIS or CASES, then PASS alone, then every numbered disposition |

A missing resolution or a warning that did not fit the final review send prevents approval. An unclear reply stops publication without starting an automatic repair. A valid failure can still request a correction. Myrmia checks the source match and the two integers. The model must judge whether that source actually explains the difference. The new rule does not retroactively apply to earlier reviews that recorded only an advisory.

## Whole answers and quantity scope

A goal asking for a Markdown table and ending with a stand-alone instruction such as “Just the table, please.” can set `table_only` in delivery versions 3 through 5. If a recognizable single pipe table has prose before or after it, Myrmia requests a correction even after a positive review. This check covers a narrow set of English instructions. Other instructions, examples, guidance and ambiguous boundaries can disable it. It does not validate cell contents or establish that the output is a table.

For ordinary linked chat reviews of a final `response.txt`, Myrmia can check the complete saved text after the checker responds. A positive verdict or numbered repair disposition cannot override a recognized format error. For instance, if you ask “Give just the number.”, the digits in `**12**` match a quote, but the Markdown still fails. The candidate remains available. A failed format check can trigger a repair only within the run's existing limits.

The recognizer covers a narrow set of English instructions at the end of a prompt, check or guidance message. Examples include “Return just the integer.”, “Reply in one line.” and “Return only a JSON object.” Outer whitespace is ignored. Numbers use ASCII digits, an optional sign and optional decimal or exponent. Integers exclude decimals and exponents. Arrays and objects must be complete JSON of the requested top-level type, with unique keys, no nonstandard constants, and nesting at most 128 levels. This checks structure only. It does not check a JSON schema or layout. Ambiguous revisions, examples and conflicting instructions can disable recognition. Unsupported wording still goes to the model. Inspect the submission's `answer_checks` events and the run's `review_contract` events for the actual coverage. Child tasks do not inherit a final-answer format.

A narrower check applies to quantitative prompts with multiple digit quantities, a calculation cue such as “how many” or “total”, and a rate expressed with “per”, “each” or “apiece” near a quantity. A price per item, for example, need not imply that a separate charge applies to each item. Myrmia asks the writer to compare readings and give conditional outcomes or ask for clarification if the requested format prevents that. A question sent through the question channel stops the run with status `failed`. The blocking `Client.ask` call raises `PromptError` with the decision required. Inspect `run.submission_trace()["pending"]` and use the [matching decision](python.md#answer-a-pending-question) to answer. This grants no extra time or calls. A question in ordinary answer text does not open a pending decision.

On the automatic text route Myrmia now keeps optional planner instructions and proposed checks out of the final chat writer, repair and checker prompts. An omitted block is recorded in `owner_context` as `independent_text` or `scoped_review`. The original brief, user requirements, guidance and source evidence still apply. Shared notes and child results can carry assumptions, and an independent prompt can still reach the wrong conclusion.

For initial quantity approvals under delivery versions 3 through 5, use one complete line. Give one evidence type with its two fields and a final exact answer quote. For example

```text
PASS BASIS "once for the full order" "The packing charge applies once to all items together." "Total 42"
```

For two open alternatives use a line like `PASS CASES "42 if shared" "48 if separate" "42 if shared"`. In prose, each labeled outcome must be one continuous answer excerpt with a single value. Some valid calculations lack suitable excerpts. The checker cannot invent labels or omit fields. A malformed approval stops publication. The trace preserves the original reply.

In delivery versions 4 and 5 a checker can quote both entire data rows from one simple Markdown table. For example

```text
PASS CASES "| Email | $7 | **$322** |" "| Flyer | $9 | **$414** |" "Email"
```

The table must have two data rows with distinct labels first and different comparable results last. It can include other quantities in between. Use explicit headers such as Source, Rate, Total and preserve pipes and emphasis. A label and rate alone cannot stand in for the row. This checks attribution and format. The reviewer still decides whether those totals are correct and supported.

After a successful judgment using either new form, the submission trace includes a `review_links` event. It identifies answer lines (counting from one) or compared data rows and original UTF-8 byte ranges (from zero, end excluded). Check the separate publication event to see whether the user received an artifact.

The older format also works. Prepend a separate EXCEPTION line when required above.

```text
BASIS "once for the full order" "The packing charge applies once to all items together."
PASS "Total 42"
```

Use exactly two space-separated JSON strings after `BASIS`. The first must quote one continuous passage of at least two words from an applicable user instruction, user reply or delivered original plain-text source. Discuss other facts inside the second string, a distinct explanation of at least three words. Both strings must include letters. Joining separate quotes with a slash breaks this format. The send event records the source references under `basis_sources`. A scratch note, previous answer or tool suggestion cannot independently supply the premise. Omitted material or transformed views cannot supply a plain-text citation. For scoped reviews under versions 2 through 4, a bare rate like “$40 per person” cannot justify a separate monetary adjustment. The narrow check covers two prices with the same $, £ or € symbol, a first rate written with “per” and a second price in a later sentence without its own rate marker. Quote the words that settle the adjustment. The check can miss irrelevant longer quotes or reject an excerpt if the second price is incidental.

When the answer can include alternatives, the checker can instead quote two distinct conditional outcomes from the answer, each with one number and a label.

```text
CASES "42 if shared" "48 if separate"
PASS "42 if shared"
```

If the result is wrong, send `FAIL` and a fix. An unresolved assumption that changes the result calls for `FAIL ASSUMPTION` with the missing fact, differing outcomes and other errors. If the request already resolves the choice, an unsupported alternative is itself a reason to reject the answer. Empty failures and failures mixed with approval lines in versions 2 through 4 stop without a verdict or automatic repair. The original reply remains in the submission trace.

Write approvals on consecutive lines. Starting with version 4, Myrmia can read a `BASIS` or `CASES` approval with blank lines between complete records. A blank separator may contain only spaces or tabs. Use LF or CRLF line endings. The checker must still provide every required line in order. Myrmia never joins a split quote, drops extra commentary or changes the answer. Multiple failure directives or a failure mixed with numbered approval lines stop without a verdict. Ordinary multiline feedback can still request a repair.

When Myrmia skips blank lines, the submission trace records `review_spacing` once per review. Look for the review ID, version, `blank_lines` count and `passed` decision. A null decision means no verdict. The original reply remains in the receive event. Check the run's `check` and `artifact_published` events for the final outcome. No additional call is needed. Restarting uses the recorded protocol. For instance, version 3 still rejects the same internal blank lines.

On a scoped repair, keep the evidence line and use the numbered PASS form below in place of the single PASS line. For example

```text
BASIS "once for the full order" "The packing charge applies once to all items together."
PASS
1 FIXED "Total 42"
```

The objections refer to earlier drafts. A valid objection that is now resolved is `FIXED`. Use `DISMISSED` only if the advice was mistaken at the time. End each numbered line at the closing quote. Extra commentary invalidates the approval. The ordinary FAIL rules still apply. Missing or malformed approval evidence stops publication. Older receipts use their recorded rules. These checks establish that words were supplied and outcomes differ numerically. **They cannot establish that a source resolves the right issue or that the calculation is correct.** An exact but irrelevant quote may pass. Specialized reviews and scripted responders retain their existing protocols.

### Whole-response word limits

A new linked final text review records a versioned `delivery` rule under `answer_checks`. Look for `max_words` to see whether Myrmia recognized a maximum. For example, “Write a short summary in 50 words or fewer.” and “Write a paragraph in at most 30 words.” are supported. The check counts the entire saved response, including headings and Markdown, by splitting on whitespace. If the reviewer approves an overlong answer, Myrmia records a failed check with the measured count. Repair uses the existing budget. The original text is never shortened automatically.

Recognition covers a narrow set of opening English prose requests, sometimes with a short topic or a sentence describing the contents. Delivery rule 2 skips additional multi-output cues such as separate versions or translations. Older receipts retain their own recognition rules. A separate user criterion, instructions or later guidance disables this mechanical limit. Section limits, exemptions, exact-file checks and document summaries need their own checks. Natural language recognition can miss a cap or misread an unusual instruction. If `max_words` is absent, the model still sees the request. A valid count says nothing about factual support.

When a full ordinary review would crowd out the context allowance, Myrmia can shorten its own instructions. Look for `compact_review` in the trace. This keeps the candidate, word limit if present and complete applicable objections in the review request.

### Evidence in a recheck

Both ordinary and scoped checkers may need to decide whether a complaint about a previous version was right. With the delivery rule, or a scoped check from version 3 onward, Myrmia pairs each earlier objection with its numbered draft when spare context permits. It compares the writer's recorded reply with a digest of the checked answer using the same newline handling as the saved text. Earlier drafts are untrusted. They cannot establish a premise or supply an answer quote. The digest also binds a recovered verdict to the answer that was checked. For a new delivery rule, publication uses the saved bytes checked against this digest just before staging.

Read the `prior_drafts` entries on each recheck send. The number refers to the earlier review, and the attempt identifies its writer. An entry can be `included`, `unbound` for an older review without a digest, `unavailable` for a missing receipt, `mismatch` for different text, or `no_room`. A file read can displace an earlier draft on a later call. The checker still gets all applicable objections. If the draft is absent, it must use the original evidence and reject unresolved issues. Changing the user instructions or source version can remove an earlier review from the applicable history altogether. The recorded label alone cannot establish whether the checker judged the objection correctly.

For scoped approvals in versions 3 and 4 and numbered dispositions, quote a current answer excerpt with letters or digits. Do not cut through a numeric token, such as citing just the middle digit of a total. A conditional result must have letters outside its numeric token. The exponent in `3.2e1` is not a label. The numeric check recognizes common signed ASCII decimals, grouped thousands and scientific notation. It is not a general parser for quantities or locales. Earlier receipts retain their historical checks.

## Review a repaired answer

For a linked chat answer in `response.txt` without a dedicated document window, the checker is asked to try another plausible interpretation of labels, units or scope. When a missing fact changes a required result and the user has not authorized assumptions, the answer should show alternatives or ask for clarification. Even an explicit guess can be wrong. The checker should return `FAIL ASSUMPTION` with the missing fact, both outcomes and any other errors. This instruction cannot ensure the model notices ambiguity. An approval can still quote an unsupported answer exactly. Every failed rubric review counts, including an ordinary `FAIL`. After a repair Myrmia gives the checker all failed reviews for the same task and current inputs. The checker must compare each one with the request, sources and new answer. Old advice can be wrong.

For an unscoped recheck, an approval starts with a line containing only `PASS`. A scoped approval requires a `BASIS` or `CASES` line immediately before that `PASS` line. Give one numbered line per earlier failed review, in order. Use `FIXED` for a resolved review and `DISMISSED` for advice disproved by the evidence. Each line needs an exact excerpt of the current answer encoded as one JSON string. For example, after two failed reviews an unscoped checker might return

```text
PASS
1 FIXED "The total is 42 metres."
2 DISMISSED "The source reports metres, so no conversion is needed."
```

A plain approval or a missing item leaves the repair unpublished. A negative review still uses `FAIL` with a correction. Earlier objections remain attached across retries, restarts and budget extensions. New guidance, source selection or a new child result changes which reviews apply. The repair writer can receive shortened ordinary feedback. Explicit assumption findings must fit in full. If the checker cannot see the complete review history, Myrmia stops before approval. Inspect the `review_contract` and `check` run events, the submission's `review_history` events and the recorded messages.

This checks that the reviewer gave a disposition and cited the candidate. A model can still overlook ambiguity or judge a quote incorrectly. Scripted workers and dedicated document, exact, command and browser checks retain their own rules.

## Check an interactive page

Install the optional browser runtime in the same Python environment that starts the controller. From the checkout, run

```sh
python3 -m pip install -e '.[browser]'
python3 -m playwright install chromium
python3 -m myrmia serve
```

Choose **Agent review** and ask for a **single HTML page**. Give a test a person could repeat, such as “Change the theme, reload and check that the new theme persists.” Allow four calls for the page, test plan, verdict and optional follow-up. An unreadable JSON reply can prompt one correction. Budget extra calls for corrections and repairs.

Open **Activity** to see what the agent did in a fresh Chromium session with external resources blocked.

| What the agent tests | Evidence it can use |
| --- | --- |
| Controls | Clicks, typing, keys, dragging, hovering, resizing and reloading. The model sees text, layout and style details. |
| Drawing | Dimensions and a short PNG hash after each step for up to two canvases of at most two million pixels each. For a static drawing, Undo should restore the original hash. |
| Sound | A signal during playback and silence after Stop. Neither this check nor an image hash measures artistic quality. |
| Downloads | Actual filenames, sizes and short text previews. Myrmia compares names in the HTML or check with the saved files. It can miss names generated by code. |

For supported downloads up to 8 MB, Myrmia reopens the file. It checks text for content, JSON for valid syntax, CSV for row counts and widths, PNG for headers and dimensions, and 16-bit PCM WAV for channels, sample rate, duration and peak amplitude. It measures repeated downloads separately.

**Needs testing** means a check still lacks evidence. Check for missing Chromium, blocked resources or an unverified export. Choose **Run browser agent** to retest the saved file within the remaining limits. For **Manual review**, inspect the unmodified download. The form sends only its name and size. Compare any unexpected rename with a known download in that browser.

### Keep working behavior during repairs

For planned toggle grids with a labeled Undo button, Myrmia can also change one pressed pad and undo the change in a separate tab. This catches editors that restore a bulk operation such as Clear but lose the previous state of a single pad. If the structured verdict fails but the reviewer concludes with a pass, Myrmia requests a retest.

Myrmia checks the original page request alongside accepted instructions, distinct review criteria and subsequent guidance for the page. Both browser calls receive the full criteria if they fit the active context. Saving the primary page as `demo.html` does not require a download button. A separate check such as “Click Run” preserves a required download named in the original request. An explicit HTML output filename or a request for a single HTML page in the review criteria also requires browser review when using automatic format selection. If an unsent browser retest is interrupted, reopening returns the saved candidate for another test. The remaining budget still applies. A changed or missing candidate cannot be approved this way.

For planned pages, Myrmia also measures the initial plot in Chromium. It rechecks sparse first frames before flagging problems such as an empty plot or a point cloud compressed into a line. For a matching vision model advertised by LM Studio at the standard loopback address, the browser planner can receive an initial screenshot alongside the text. For the initial 1,100 by 760 frame Myrmia reserves an estimated 4,608 tokens in addition to the text and reply. The exact image token count depends on the local model. A small window can stop review before the send. The trace omits the screenshot. Use a trusted local server. A loopback address cannot establish where that server performs inference. Cloud workers, registered SSH workers and custom endpoints receive text observations. The vision model can suggest issues to investigate. A style preference alone is insufficient to reject a page. Inspect the actual result at more than one screen size.

For an automatically divided page with linked functions, the author repairs the page using exact text replacements. Myrmia checks that each change matches once, keeps the reviewed functions and reattaches the original data. If the measured point cloud collapses into a line and there is exactly one projection worker, Myrmia can ask that worker to revise its function once and retest the same page with the replacement. This needs at least four remaining calls. For other function changes, continue the corresponding task. A revision can still regress. Keep a copy of a known good version and compare the [independent browser checks](gallery.md#try-automatic-planning).

For single-page repairs Myrmia reads the previous saved page, verifies its hash when available and includes the editable source in the next prompt. It stops if the page is missing, changed or over 96 KiB excluding runtime data. For pages without linked functions or with explicit new guidance, the worker can also return a complete replacement. Myrmia rejects ambiguous or overlapping edits. Automatic repairs that repeat a failed page or remove all scripts, styling or a visible heading can also stop for review. You can resume with explicit design guidance.

A browser agent can miss a mismatch between the screen and a download. The [gallery](gallery.md) adds task-specific checks that parse a WAV file and compare every exported earthquake with the source catalog.

## Scope and trust

- The board listens on loopback. The CLI and server share `~/.myrmia` or the directory set by `MYRMIA_STATE` or `--state-dir`. This includes inputs, prompts, results and a SQLite event history. Use a private directory. One controller drives all active jobs in that directory.
- The board accepts text uploads, loopback chat endpoints and the [supported servers and providers](workers.md). Shell checks, task plans, arbitrary remote endpoints and coding CLI templates are for trusted Python and CLI users only. Commands run with your account’s permissions. Workspaces separate task files but provide no OS sandbox.
- Myrmia reserves calls for both the answer and its review. Tool calls count too. A dispatched command uses its full configured cost even if it fails or times out. Failed model calls also use their reserved cost. Unused reservations are released. A finite cash limit excludes workers with unknown costs, even if selected by ID. [Check provider billing separately](workers.md#costs-and-privacy).

## Evidence and reservations

A finite allowance must cover generation and review together. A failed check can trigger two repairs by default. With unlimited calls, non-paged jobs default to at most four repairs. Paged jobs retain the ordinary ceiling. An inconclusive command check records no verdict and stops repairs. A completed check with a nonzero exit status still counts as a failed check. A worker failure has its own attempt limit, three by default. Individual requests still have timeouts. To stop retrying, halt the owner. Reopening work preserves consumed calls and adds the requested allowance.

On **Needs testing**, look up the saved attempt in Activity. For manual review, pass a list of export observations to `Run.record_test`. Each observed download carries `expected`, `name`, `size` in bytes and `reopened=True` after inspecting the saved contents. A source hint for an unused helper may instead have `expected` and an `unavailable` explanation. A required filename detected in the rubric cannot be waived. Use `passed=None` to record an observation without publishing. Replacing the candidate invalidates evidence for the previous version.

The same worker normally reviews its own output. For factual claims, compare source passages with the result. For deterministic transformations, prefer exact files or executable checks. Treat generated HTML, Python callbacks, CLI workers, model output and external documents as untrusted until inspected. Browser network restrictions do not make arbitrary programs safe to run.
