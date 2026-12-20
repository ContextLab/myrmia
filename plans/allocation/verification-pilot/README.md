# Can the checker catch a contradictory answer?

**It caught one.** The [lantern calculation](index.html#2/2) starts with 11 sheets and ends with 14. Myrmia requested a correction, gave the next checker the original answer and the objection, and delivered 14 sheets. A separate [pricing answer](index.html#1/2) still recommended an unsupported default.

[Open the four walkthroughs](index.html). Each starts with the original request and files. Select a numbered call to see the actual messages, reply and decision. Expand the notes for commentary. The record below the first caller outcome includes the assignments, chronological events and a JSON download.

| Original request | First outcome | Independent grade under the frozen key | Sends | Seconds |
| --- | --- | --- | ---: | ---: |
| [01 · Embroidery](index.html#1/1) | Both totals, then a recommendation to budget $36 | Wrong | 3 | 397.75 |
| [02 · Lanterns](index.html#2/1) | 14 new sheets after one repair | Correct | 5 | 297.40 |
| [03 · Nest boxes](index.html#3/1) | 36 words, both counts and a limit on the inference | Correct | 3 | 85.51 |
| [04 · Soundcheck](index.html#4/1) | 4:30 pm with the governing correction | Wrong under the key, supported under the request | 2 | 57.98 |

**Both graders scored 2/4 under the prewritten keys.** I would count 3/4 against what the users actually requested. The difference is task 04. The question asks which time to use and why. The answer explains the Wednesday change, identifies the earlier stage sheet and gives the right new time. The hidden key additionally requires the obsolete 4:00 pm time. Both graders recognized that distinction and judged the approval supported. I kept the original grades. A hidden requirement should not become a new instruction to Myrmia.

## What changed in the calls

* In 01 the plan starts from unique colors but also asks about sharing. The final writer and checker did not receive the optional plan. The writer worked out $36 for three distinct colors or $48 for four uses across designs. It then called the first policy standard industry practice without supplied evidence. The checker quoted the recommendation exactly and approved it. The frozen key expressly disallows asserting one rule without support. The [earlier postcard key](../twenty-results/index.html#07/direct/1) credited both labeled readings despite a similar preference. These small studies use different keys and tasks.
* In 02 the [initial check](index.html#2/3) caught both headline and conclusion. [Recheck](index.html#2/5) included the earlier draft, recorded FIXED and quoted the corrected headline. All four tasks followed ordinary text review. None used the special quantity-scope parser. This example shows that an ordinary recheck can work with the earlier draft. It cannot identify the effect of any single change.
* In 03 the writer and checker saw both sources. The answer distinguished nesting activity from unobserved fledging. The mechanical word cap **did not activate**. The filter treats the word “if” as a possible qualification, including in “if more chicks fledged”. The recorded `delivery` rule has no `max_words`. Meeting the limit here was the model's work. No rule was retuned on this pilot.
* In 04 Myrmia skipped planning for a short question with complete inputs. The writer and checker saw both attachments, and the reviewer quoted the corrected time. No assistant selected this route or supplied the decision.

The three planned requests logged six omitted suggestion blocks across initial writing and review, plus two on the lantern repair and recheck. The model produced five answer drafts including the repair. The graders agreed on two wrong drafts, two correct drafts and the soundcheck draft as partial under the key. There were four model approvals, one unsupported, and one justified rejection. All approvals parsed. All four returned texts matched the reopened artifacts. No draft was lost to an unclear verdict. There were no user decisions, timeouts, missing identities, blocked starts, call-limit stops or retries by the observer.

## Controlled checks and limitations

[The plan](../verification-followup.md) covers implementation and evaluation. In [offline tests](../../../tests/test_final_text_records.py), the revised code received the same 40 sequences of public model replies as the [earlier live study](../twenty-results/README.md). Both 19s changed from approval to failure at 77 and 76 words against 75. The replay stopped at that point with a three-call budget. No reply for a hypothetical repair was invented. A separate synthetic test exercises a successful correction. The other 38 sequences retained their recorded decisions, including all eight losses to unclear reviews, both unsupported postcard approvals and the contradictory tea headline. All six historical false dismissals still appeared in the fixed replies, even with earlier drafts supplied. Historical strict-versus-spacing replay separately retains its original prompts and checks.

The pilot measures feasibility on new requests with a single build. It cannot show an improvement in success rate, settle the earlier exact-quotation failures or justify allocation changes. Continue checking unsupported conclusions and approval evidence on independent work. Preserve both visible-request and frozen-key results when they differ.

## Changes after dispatch

The live pilot used the first delivery rule. Implementation review found independent counterexamples where a paragraph limit could be applied to multiple deliverables. Version 2 skips more ambiguous requests, including translations with separate allowances. Earlier checks retain the original detector. The two versions agree on these four requests. The pilot missed the newsletter cap under both versions.

Two 4,096-context regression tests also exposed a loss of room for a reply or a file read. New ordinary checks can substitute a shorter instruction before fitting project evidence. The trace records `compact_review`. A missing candidate at publication now retains a no-verdict event. The current code reproduced all 13 pilot request payloads, recorded decisions and returned answers with the original public replies in an offline test. These changes have no additional live accuracy measurement.

## Method and resources

An independent author supplied [requests, files and keys](cases.json). The [frozen protocol](protocol.txt) and [manifest](freeze.json) preceded the first call. The [launcher](../../../benchmarks/twenty/pilot.py) compared the installed Python source hashes with a git archive of `71628a4`. The unchanged [observer](../../../benchmarks/twenty/observe.py) started with an empty client state, then submitted requests 1–4 in order via `Client.ask` with automatic planning and reasoning, one worker and `sole_model=True`. Each start allowed 16 calls and 600 seconds. Only the requests and attachments went to Myrmia. No custom intermediate prompts, external repairs, forced splits, answers to questions or substituted attempts. Two fresh graders reviewed outcome-only packets with the keys before reading the calls and reopened texts. There was only one build to grade. Commentary was added after capture.

The same local `Qwen4-35B-A3B-Q4_K_M.gguf` was used throughout. The server reported 56,376,690,560 parameters despite the name. File size and modification time identify the local file alongside its name. There is no weight digest. CPU inference used eight threads, one server slot and a 32,768 context with caching and warmup disabled. All 13 calls confirmed the model and stopped normally. The report shortens model paths to filenames and includes the 16 application messages and public replies, excluding private reasoning and server template expansion.

The server reported 6,863 input and 3,200 generated tokens. Retokenizing public replies gave 1,217 tokens. The remainder of 1,983 can include framing and cannot be reported as exact reasoning. Inference fees were $0. First outcomes took 838.63 seconds in total. Startup through token counting took about 15 minutes. The first planner generated about 1.9 tokens per second. Background load varied and offline tests ran concurrently. Timing is descriptive only.

## Inspect the evidence

The [public JSON](observations.json) contains the observations, annotations and both sets of judgments. From the repository root, the first command checks the report without a model. The second uses Playwright and Chromium. The last two use the project's Python test environment with mocked workers.

```sh
python3.12 benchmarks/twenty/pilot_report.py
python3.12 benchmarks/twenty/pilot_browser.py
MYRMIA_OPENJEV=off python3.12 -m unittest tests.test_final_text tests.test_final_text_records
MYRMIA_OPENJEV=off python3.12 benchmarks/twenty/replay.py
```

The public audit checks consistency with the frozen inputs, settings, scripts, usage meter, receipts and rendered HTML. Local checks also compared captured events and file hashes with the original state. These checks do not authenticate the original machine. To rebuild from a separate private capture, the exporter expects the frozen directory, call counts and an `adjudicated.json` mapping two-digit IDs to the grade, individual judgments, overall note and ordered call notes. Keep any future live study separate.
