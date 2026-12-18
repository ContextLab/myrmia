# What work would someone entrust to Myrmia?

[One-minute review and roadmap](practical-plan.md) · [Technical design](practical-design.md) · [Evaluation protocol](practical-evaluation.md)

**Proposed scope and evaluation plan.** These are jobs to try. None of the entries below is a claim that Myrmia can already complete it.

The useful unit of work is a person getting something they can use. Can a lab mate install the app? Can a collaborator remake the figure when a spreadsheet changes? Can a reader find the passage that justifies a surprising conclusion? How much of the work did the person still have to do?

A project begins with the person's own request, ordinary materials and available permissions. Myrmia owns the decisions about how to proceed. It should be able to ask a consequential question, discover that an assumption was wrong, abandon an approach, or say what it could not finish. A short answer can be a complete success. A hundred completed subtasks can leave the project unusable.

## Six projects that define the ambition

Only the quoted request and the person's original materials belong in a trial. The rest of each entry is for the evaluator. Collect real requests in the user's own words for new trials. These published examples are for development.

### 1. Build an application people will keep using

> Our lab coordinates equipment loans in these spreadsheets. Build an app that will let us stop doing that. We need to keep our history.

Give it the existing sheets, including their quirks. Have two people actually reserve, check out and return equipment. Try overlapping reservations, a correction to a past loan and a restart. Reconcile the history. Give a colleague the delivered project on a clean machine and record where they need help. A polished mockup still leaves the lab using its spreadsheet.

### 2. Take a research question through to a paper

> Does spacing practice help people remember rare words a week later? Here are our pilot data and task code. Design and run a computational experiment comparing competing explanations on these data. Give us the code, analyze the results and write a paper for the lab that explains what we can conclude.

Check which question the design can answer. Look for a plan dated before the new analyses, working code, exclusions, uncertainty, competing explanations, failed analyses and a manuscript whose numbers reproduce. Distinguish existing observations, simulations and proposed new data collection. A protocol alone is partial. Verify a real run and distinguish computational results from evidence for a causal claim. If a separate study requires new participants, leave collection pending approval.

### 3. Review a literature and check the evidence

> Our review says retrieval practice transfers to new contexts. Would you keep that sentence? Update the review, read each included paper and show how the sources support or challenge each claim.

Check the search boundary, missing studies, overlapping samples and contrary results. For each included paper, ask which text was accessible and actually examined, including relevant methods, tables and supplements. Look up each consequential claim in the cited source. Record partial support, conflicts and inaccessible material. A list of plausible citations earns no credit for reading the papers.

### 4. Resolve a mathematical claim

> I think the convergence argument in my draft still works if we drop the independence assumption. Can we do that? Give me something I can put in the paper.

Check that the statement, definitions and quantifiers survived translation. Accept a proof, a counterexample that meets the remaining hypotheses, or an honest partial result with the open step identified. Only a complete argument resolves the claim. Have an independent reader check the argument. When a formal proof is supplied, rebuild it and compare its theorem with the original claim. Report those judgments separately.

### 5. Make a collection of 100 books useful

> I’m teaching a seminar on how cities change. Here are 100 books. Give me a synthesis I can teach from, including the authors who disagree with the main story.

Account for every volume and unreadable section. Inspect a sample across periods, outliers and short books. Check that the synthesis can explain disagreement, that quotations and page references resolve to the right edition, and that claims about the whole collection survive inspection of less prominent books. Ask a fresh follow-up whose answer was omitted from the summary. Can Myrmia reopen the relevant text?

### 6. Deliver a public-facing website

> Turn this archive into a beautiful site for our exhibition. Visitors will mostly use phones. The curators need to update it after you leave. Create graphics, test the visitor experience and give us a defensive security review before launch.

Have visitors find an item, follow a related work and share a stable link. Have a curator replace a photograph. Review the visuals at real screen sizes, original graphics, asset credits, keyboard access, interaction recordings and performance. For a defensive security review, document data flows, access boundaries, dependency status and which protections were actually checked. Record any review still needed. Keep public deployment subject to the owner's permission.

## Fifteen more jobs worth attempting

The last column gives an independent way to tell whether the work helped. Keep it out of worker prompts.

| Area | What a person might ask | What exposes a weak result |
| --- | --- | --- |
| Maintaining existing software | “Our new release sometimes loses annotations after reopening. Find out why and fix it without breaking old projects.” | Reproduce the reported loss on an untouched copy. Open older files, edit, save and reopen after the fix. |
| Scientific replication | “A reviewer cannot reproduce Figure 3. Here’s the repository and their note. What happened?” | A clean rerun explains the discrepancy and regenerates the figure from raw inputs. Check the caption and manuscript too. |
| Data recovery and migration | “We merged three labs. Turn these exports into one usable longitudinal dataset.” | Trace merged records to the originals, inspect uncertain identities, reconcile totals and account for dropped observations and unit changes. |
| Instrumentation | “Our reaction times look different on the new laptops. Can we pool the sessions?” | Compare clocks, recorded events, calibration evidence and uncertainty. If the logs cannot establish display onset, say what measurement is missing. |
| Peer review and revision | “Help us respond to these two reviewers and return a submission-ready revision.” | Each substantive concern leads to an actual change or a reasoned response. Verify figures, supplement, cross-references and the response letter agree. |
| Qualitative analysis | “Here are interviews with students who left the program. What did we misunderstand about why they left?” | Recover minority explanations, separate participant accounts from inference and check quotations against de-identified transcripts. |
| Decision support | “Which shared computing setup should our lab buy for the next three years, given our actual jobs and these quotes?” | Recompute cost and throughput from the workload. Identify the usage level at which the recommendation changes and any missing measurements. |
| Operations and scheduling | “Make a conference program from the submissions, room capacities and speaker availability.” | Check conflicts and accessibility needs, then handle a real cancellation while preserving unaffected sessions and keeping calendars consistent. |
| Teaching | “Turn my lectures into a six-week practical course for students with uneven coding backgrounds.” | A novice can start the first lab. Run every notebook in a clean environment and check that assessments test what was taught. |
| Archival investigation | “These scans, letters and photographs disagree about when the building opened. Make a timeline we can defend.” | Inspect original images, uncertain transcription, duplicate reports and contradictory dates. Keep unresolved events visible. |
| Multimedia production | “Turn this hour-long seminar into a captioned five-minute explainer for new students.” | Watch and listen to the export. Check caption timing, intelligibility, slide legibility, credits and whether cuts change the speaker’s meaning. |
| Accessibility and localization | “Make this interactive tutorial work in Spanish and with a screen reader.” | Have a reader complete the task with the translated controls, audio descriptions, keyboard and localized dates. Inspect the download too. |
| Product investigation | “Support says the redesign made onboarding worse. Is that true? What would you change first?” | Reconcile event definitions across releases, separate changes in user mix, check contrary cases and link proposed changes to evidence. |
| Long-running maintenance | “Keep this public data dashboard current as the monthly files arrive. Tell me when a change needs my attention.” | Replay successive releases with late corrections, missing files and changed columns. Restart midway. Check for stale figures and duplicate updates. |
| Independent handoff | “The student who built this pipeline graduated. Get our new RA to the point where they can run and extend it.” | A new person follows the delivered instructions on a clean machine, processes a new dataset and makes one small change without the author. |

## What these projects require of the harness

| Capability | Observable behavior |
| --- | --- |
| Understand the request | Preserve the original brief. Notice ambiguity that would change the deliverable. Ask the person only for a consequential choice or missing access. Keep assumptions visible. |
| Decide how to work | Choose a direct response, a tool, parallel work or a sequence of dependent tasks. Estimate the resources first. Reconsider the plan when evidence changes. |
| Write useful worker prompts | Give each node its purpose in the overall project, relevant requirements, available tools and data, dependencies, expected output and how to report uncertainty. Inspect what actually reached its context window. |
| Navigate large, varied inputs | Maintain a directory and a hierarchy within files. Let workers descend from a collection to a chapter, row, function, figure or time range and reopen the original. Distinguish available, indexed, read and verified material. |
| Coordinate across time | Share a scratchpad of decisions, questions and evidence. Identify who produced each item, what it refers to and what superseded it. Resolve concurrent edits. Resume interrupted work without silently repeating side effects. |
| Execute and inspect work | Give authorized workers real tools for editing, running code, building documents, consulting sources and exercising interfaces. Surface missing access. Preserve the tool output and the artifact people can open. |
| Check the combined result | Trace requirements to delivered work. Test interactions between parts, compare conclusions to original evidence and review the result in its intended medium. Invalidate downstream work when a source changes. |
| Expose cost and control | Show calls, model identities, time, costs, failed attempts and remaining budget. Allow pause, correction and cancellation. Keep drafts local until the user authorizes external action. |

## Measure the experience from the outside

1. **Start at the ordinary front door.** Record the interface, product version, configuration, exact user input, original attachments and limits before the run. For a Qwen4-35B-only trial, check every model role including planning and review. Report configuration changes separately from the product defaults. An upload failure, setup obstacle or unsupported output is a finding.
2. **Let the product make the decisions.** Keep the evaluator’s tests, preferred plan and reference answers outside the run. No one chooses a specialized solver for the prompt, selects source excerpts, authors child prompts, sends hints, raises a limit, picks a preferred attempt or fixes the deliverable. Built-in tools, checks and retries are part of the product. Record who initiated them and what they contributed.
3. **Preserve the outcome the person saw.** Show the screen or transcript, questions, waiting time, errors, downloads and missing deliverables first. Put the matching internal calls, tool results, scratchpad changes and retries behind each step. Mark observations that the trace cannot establish. Keep commentary separate. If the product asks a question, preserve that as the first outcome. Record any ensuing conversation and the work it cost the user.
4. **Assess the delivered copy independently.** Save it before opening or running it. Record what works untouched, what remains incomplete, wrong claims presented as settled, and the time a person needs to finish. Count every start, including failures. Report first-attempt completion, completion after ordinary user interaction, and results with developer help separately. A correct request for missing permission can be good behavior while completion remains pending.
5. **Diagnose after the trial.** Inspect failed node inputs for missing evidence, truncation, unclear instructions or an impossible assignment. On separate copies, vary the prompt with the model fixed, the model with the input fixed, and the harness with both fixed where possible. Check an ordinary single-model workflow with comparable tools and resources. Include simpler software when it already does the job. Keep every reworked case in development and measure improvements on fresh requests.
6. **Test continued use.** Where appropriate, give the user back the project a week later. Record whether they could use it, whether they had to redo the work, and whether a correction propagated through every affected output.

A practical results table has one row per request. Include the initial user-visible outcome, delivered artifacts, independently checked requirements, remaining work, every human intervention, total elapsed and active user time, calls and cost. Keep quality, completeness, autonomy and cost separate. A useful refusal to overclaim and a finished project answer different questions.

## Where to start

Start with three people who already have a job waiting. Ask for the original materials and their actual request, with permission to use them. Choose a broken analysis, an existing app that needs a change, and a disputed claim in a manuscript. Those three jobs test reproducibility, behavior and judgment. At least one should require returning to a project after the user changes something. Let the product encounter the messy inputs before building new support.

For a public rehearsal, the checkout includes [penguin observations](../examples/data/penguins.csv). Ask “Can I use flipper length to estimate a penguin's mass in next year's field season? Make me something I can use offline and explain when I should distrust it.” Provide the CSV as it is. Keep the [existing scripted example](../examples/penguins.py) out of the run. A reviewer can check how the tool behaves for a new season, missing measurements and unexpected units, and whether the claims about future performance have evidence. If the ordinary interface returns only advice, preserve that result.

Keep [logic tasks](small-worker/ten/README.md) for diagnosing individual mechanisms. The [tram experiment](small-worker/ten/tram.html) used an explicitly selected graph method, a developer-set call limit and a translation format revised after two failures. It establishes what that implementation did on that example. The [ordinary attempts](stage-0/README.md#tram-from-entry-to-first-stop) and [instrumented follow-ups](stage-1/tram.html) are now recorded. No Client attempt delivered a verified answer. Board observation stopped before approval. Owner use remains unmeasured.
