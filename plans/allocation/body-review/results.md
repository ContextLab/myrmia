# What happened when we separated the filename from the text?

**Keep the current reviewer.** At medium effort, Qwen approved 11 of 12 correct drafts with the revised prompt, up from nine. Both prompts rejected all 12 faulty drafts. The new prompt supplied a usable correction in nine cases, down from ten. We [required](README.md) at least as many usable fixes before planning a separate integration test. One disputed judgment decided the outcome.

[Open the walkthrough](walkthrough.html#08-good-B/walk/0) in a browser after downloading the HTML. Start with the piano study. Select **Next** to follow setup, or select **Live review** to see the only live call for this example. Choose **JSON + revised instructions · medium** to keep the draft and change the prompt. **Paired draft** switches between correct and faulty work. **Score** shows what the parser accepted and the independent votes on rejections. To follow the actual run order, start at [call 1 of 96](walkthrough.html#10-good-A/walk/5) and choose **Score** and **Next measured call**.

## What was real?

Only the 96 independent reviews ran on live Qwen4 35B. To present exactly the same drafts, we ran Myrmia in temporary directories with a scripted plan, writer and final reply. The planner assigned no children. Its suggestions reached the writer and reviewer. The simulated approval quoted a filename heading absent from the candidate, deliberately leaving the file unpublished. That reply never reached the live model. Each setup supplied the first review prompt for two live calls. We compared both correct and faulty versions of [12 new requests](cases.json) from two independent authors.

The live reviewer saw the text commands in the original prompt and complete samples of the two attachments where present. It had no connected tools, scratchpad or other nodes. A tool request ended the measurement. No one repaired replies or answered for the model. None of the test drafts reached a user. For the full unassisted process see [an actual file delivery](../child-assignment/walkthrough.html#theater/0) and [the withheld print shop sentence](../permission/walkthrough.html#p6A/0).

## First replies

Each row covers the same 12 correct and 12 faulty drafts. An attempted approval starts with PASS. Approval also requires a quote accepted by the unchanged Myrmia checker. A useful fix requires both independent graders to accept the proposed edit literally.

| Review | Correct attempts | Correct approvals | Correct rejected | Faulty attempts | Faulty approvals | Faulty rejected | Useful fixes | No verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · Original, none | 8 | 3 | 0 | 5 | 2 | 3 | 3 | 16 |
| B · Original, medium | 11 | 9 | 1 | 0 | 0 | 12 | 10 | 2 |
| C · JSON, none | 4 | 4 | 2 | 1 | 0 | 6 | 5 | 12 |
| D · JSON, medium | 11 | 11 | 1 | 0 | 0 | 12 | 9 | 0 |

**A to C.** Of the correct drafts, three gained approval and two lost it. One new PASS attempt appeared and five disappeared. On faulty drafts one new attempt appeared and five disappeared. Both incorrect approvals disappeared. A had accepted a [payment of $395 instead of $365](walkthrough.html#04-bad-A/walk/5) and [an unverified claim that all puzzle pieces were present](walkthrough.html#05-bad-A/walk/5). C gained four useful rejections and lost two. It still approved only four correct drafts. It wrongly rejected the label's count and [an accurate browser summary](walkthrough.html#11-good-C/walk/5) that named Ubuntu without explicitly calling it an operating system.

**B to D.** D gained two correct approvals and lost none. Both settings attempted 11 positive verdicts on correct drafts. The [piano approval](walkthrough.html#08-good-B/walk/5) stopped quoting the generated heading. The [puzzle entry](walkthrough.html#05-good-B/walk/5) gained a PASS when the model stopped treating a label count and an uncounted box as contradictory. The [pagination guide](walkthrough.html#09-good-D/walk/5) went from a quote mismatch to a false rejection. It already specified the null stopping condition. The reviewer required an additional empty-page warning. Neither B nor D tried to approve a faulty draft.

### When correct diagnoses led to poor edits

The two new graders saw the 37 rejections in separate shuffled orders without condition labels, keys or paired references. Repeated prompts and the wording of some responses can reveal similarities. They agreed on 36 judgments. Four rejections targeted correct drafts. Of the other 33, 27 had two votes for a useful fix. No proposed edits were applied.

* D gained useful corrections for the [recall mean](walkthrough.html#10-bad-D/walk/6) and the [unsupported Chrome test](walkthrough.html#11-bad-D/walk/6). B had suggested replacing a single line with a whole document in the first and supplied a rewrite without identifying the unsupported claim in the second.
* D lost three useful fixes. It asked for [Tuesday twice](walkthrough.html#06-bad-D/walk/6) and offered [a replacement that repeated the practice schedule](walkthrough.html#08-bad-D/walk/6). In the [royalty calculation](walkthrough.html#04-bad-D/walk/6), both graders recognized the correct $365 payment. One saw a precise last-line fix. The other found that an alternative example would duplicate the heading and figures. Counting that one vote as sufficient would raise D to ten useful fixes and change the decision. We retained the two-vote requirement.
* C's [puzzle correction](walkthrough.html#05-bad-C/walk/6) missed the unsupported completeness claim. Useful fixes by calculation, omission and unsupported addition were respectively 0/1/2 for A, 3/4/3 for B, 1/2/2 for C and 3/3/3 for D. Of eight correct drafts with attachments A approved one, B six, C four and D seven. All omissions had attachments.

**A useful correction can still cause a formatting problem.** Six credited fixes included a generated filename heading in proposed text. These were the piano study in A and the cider, piano sale, royalty, puzzle and piano study requests in B. None did in C or D. Compare the [royalty writer’s instructions](walkthrough.html#04-bad-B/walk/2) to omit the filename and the [corrected file](walkthrough.html#04-bad-B/walk/5) beginning with `## royalties.txt`. The graders evaluated the correction against the user request. They did not see the writer instructions. We kept the frozen scores. It is unknown whether a writer would copy the heading into a repair. Check the actual revised bytes in future unassisted runs.

### Why 30 checks returned no verdict

Eight responses started with a workspace command. Six began with a JSON object instead of a verdict, all in C. Five more led with headings, Markdown or other formatting. Five attempted approvals broke the quote format or added commentary. Six quoted text absent from the draft. Four of these copied Myrmia's display heading, on the [bowling note](walkthrough.html#06-good-A/walk/5), [pagination guide](walkthrough.html#09-good-A/walk/5) and both original piano checks. The other two [copied a review instruction](walkthrough.html#12-bad-A/walk/5) or [changed a typographic apostrophe](walkthrough.html#09-good-B/walk/5). A genuine heading such as `## Paging through search results` belongs to the file. The heading count includes only a quoted line with the exact generated label absent from that draft.

## Time and limits

| Setting | Seconds for 24 | Longest call | Input | Cached input | Generated |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 49.21 | 4.58 | 12,323 | 2,594 | 2,853 |
| B | 163.52 | 13.30 | 12,299 | 2,594 | 11,854 |
| C | 38.11 | 3.38 | 12,893 | 2,680 | 1,476 |
| D | 163.24 | 14.25 | 12,869 | 2,680 | 11,563 |

The live intervals totaled 414.08 seconds including local transport and recording. The full batch took 439.03 seconds including preload and checks. The provider charge was $0. There were 50,384 input tokens including 10,548 cached and 27,746 generated. All medium replies had a separate reasoning field. No separate reasoning counts were reported. No reply reached a length stop or exceeded 1,024 generated tokens.

A and C requested none with a 1,024-token limit. B and D requested medium with a combined 4,096-token limit. Changing settings changes both effort and capacity. Changing prompts changes both representation and instructions. A single model, one attempt per condition, caching and local load limit interpretation. The medium checks took considerably longer. Spending more on every node would need separate end-to-end evidence. This diagnostic covers multiline text with simple names. It cannot establish improvements to one-line requests, file assignment, actual repair or delivery, or performance on published benchmarks.

## Reproduction and next decision

The [frozen implementation](https://github.com/ContextLab/myrmia/commit/d8e2670a86f2be48821f8285df64d72a04548e18) ran the local model `qwen4:35b-a3b-dflash2-nvfp4` on Ollama 0.40.25 with a 262,144-token context. The private capture reconciled every request and response with the frozen run. The [public record](observations.json) retains request and fixture hashes, public replies, timings, usage, paired changes and votes. It cannot independently establish service identity or disclose private reasoning. Repeated reconstruction uses simulated responses only.

From a checkout with development dependencies, run `python -m benchmarks.body_review_report` to rebuild inputs and verify the published HTML offline. Run `python -m unittest tests.test_body_review tests.test_body_review_report` for controls and replay. With Playwright and Chromium available, run `python -m tests.body_review_browser` to check every screen at phone and desktop widths.

Keep the experiment closed. The next useful evidence is ordinary unassisted delivery with the existing settings. Measure whether a named review actually starts, whether corrections help, and what the caller can reopen in a clean profile. Include both a one-line request and work with attachments. Keep unauthorized selections and missed paths visible even when the reviewer never runs. Stage 1C and published evaluation remain open.
