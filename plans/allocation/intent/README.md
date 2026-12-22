# Qwen started answering the question during file classification

**Do not add this classifier to submission.** The [diagnostic](../intent-comparison.md) stopped on send eight. Two of seven complete replies gave exactly the requested paths. The eighth used all 192 generated tokens and ended mid-sentence. The reserved set stayed closed. No method qualifies on an incomplete run.

[Inspect the exact outbound messages, visible replies and accounting](first-observations.json) for all eight calls on 2d6ac81b0dcce7f927807039b8ca64b19c1cae2b. This was a standalone local test of instructions to Qwen4 35B. Each turn received a system message defining the classification task, a list of attachment names, then the original user message. No uploaded file contents, scoring labels or tools entered these calls. No work was submitted to Myrmia for delivery.

| Call | User wanted | Response | Input | Generated |
| ---: | --- | --- | ---: | ---: |
| 1 | Recap and follow-ups | Empty list | 181 | 1 |
| 2 | Two volunteer documents | Correct names inside a Markdown fence, invalid JSON response | 183 | 15 |
| 3 | An answer about room availability | Correct empty list | 175 | 1 |
| 4 | A phone tree | Asked for the directory | 167 | 40 |
| 5 | Two catalog files | Empty list | 182 | 1 |
| 6 | Feedback on an announcement | Asked for the text | 161 | 55 |
| 7 | Reminder and crew schedule | Both correct | 178 | 7 |
| 8 | An answer about catering | Started giving advice about catering and hit the length limit | 171 | 192 |

The model already missed four of the first five nonempty targets. Even perfect remaining decisions would have reached only 20/24, below the required 22/24. Call six also missed a required no-file decision. The eighth user wanted no file. A correct classification could have taken one token, as on call three. The generated answer shows why granting more tokens alone would leave a task misunderstanding unresolved. This does not establish a general model limitation.

Of the seven complete responses, the current extractor matched four and the literal rule matched seven. The model and guarded model each matched two. The guard added no paths and repaired no replies. The independent offline comparison across the [36 development cases](development.json) and [ten challenge controls](controls.json) is more revealing. The current extractor matched 19/36 and 8/10 respectively. Taking every new filename matched 36/36 and 0/10. On the controls this would promote examples, sources and forbidden files to outputs. The print order already passed the current extractor. The apron request still lost both names. Neither replay reached the model.

On the full 36-row offline comparison the literal rule gained 17 exact decisions and lost none, a difference of 47.22 percentage points with a descriptive paired 95% interval of 30.56 to 63.89. The interval uses 10,000 whole-request resamples from the frozen plan and excludes controls. It describes this particular collection. Two independent reviewers checked the development labels, eight sends, transport and scoring.

Eight local calls consumed 1,398 input tokens including 762 cached and 312 generated tokens. All model identities matched and none reported separate reasoning. The reasoning token count remains unknown. The first seven responses took 3.575 seconds combined. The stop record shows 10.247 seconds since setup began, including an empty load. There is no independent last-call time or postflight service snapshot. No paid calls, retries, paired model intervals or held results. The other 64 planned sends did not occur.
