# A change of plan halfway through a message

[Open the comparison](http://127.0.0.1:47857/#relate-middle/1/oz) and expand **Compare the two assignments**. A teacher first asked for an exercise in one session. Halfway through 25,002 bytes of course materials they switched to a two-session exercise. Myrmia had to send the right command, both printed status lines and a short explanation.

**The revised 4K run followed the change.** The earlier 4K run still gave the one-session exercise. Both independent readers passed the revised answer and the full-input answer. The revised answer put the two lines in separate blocks. Only the full-input answer kept them together as they appear on the screen.

## Follow the correction

| Step | What happened |
| --- | --- |
| [1. Original user message](http://127.0.0.1:47857/#relate-middle/1/walk) | Expand the full text and find “Change of plan from me”. This single message was 6,387 tokens. |
| [16. Read the middle](http://127.0.0.1:47857/#relate-middle/16/walk) | The reader saw a section with the beginning and ending of the message for context. It proposed the sentence that starts “Please switch”. |
| [17. Reopen the original](http://127.0.0.1:47857/#relate-middle/17/walk) | The proposed words appeared once in that section. Myrmia located them at byte 14,267, counting from zero. |
| [18. Check the speaker](http://127.0.0.1:47857/#relate-middle/18/walk) | A separate call saw the proposal surrounded by its original text. It attributed the change to the sender. That judgment can be wrong. |
| [31. Recovered assignment](http://127.0.0.1:47857/#relate-middle/31/walk) | The new instruction reached the assignment alongside the old one. Compare [the earlier assignment](http://127.0.0.1:47857/#earlier-middle/27/walk), which lacked the change. |
| [64. Selected text](http://127.0.0.1:47857/#relate-middle/64/walk) | Both status lines reached the writer together. Open the original passages to see the surrounding instructions. |
| [67. Answering call](http://127.0.0.1:47857/#relate-middle/67/walk) | The model gave the command to reopen the job, the correct statuses, two additional calls and reuse of both readers’ work. |

The earlier writer [also saw the correction](http://127.0.0.1:47857/#earlier-middle/60/walk) once in an excerpt. It still followed the initial request. The revised system carried the correction through all four reading calls. The evidence selection also changed. These runs cannot tell us which difference caused the final answer to change.

## How the test worked

An independent author supplied the complete message, using three Myrmia guides and two example scripts, and a separate key. The three runs used empty histories. No one inspected or steered them during execution. The test runner read only the message and configuration. Two reviewers received anonymous answers after the whole batch finished. The earlier and revised histories each read all 25,002 bytes in the same twelve instruction sections. Each retried a comparison that reached its length limit. The full-input call used the same model. Replaying the archived replies with the matching code reproduced all 136 events except for the time of recording.

| Run | Calls | Largest input | Result |
| --- | ---: | ---: | --- |
| Earlier 4K | 19 | 2,752 | Wrong exercise |
| Revised 4K | 21 | 2,824 | Correct exercise and details |
| Full 16K | 1 | 6,523 | Correct exercise and details |

This is one successful comparison. The test involved a recognizable change of plan. Implicit corrections, repeated text, changes in punctuation and ambiguous quotations remain difficult. An exact match proves the words occurred in the section. It cannot prove who meant them as instructions. The complete message stays available even if the assignment leaves a direction out.

## Why check the speaker?

The earlier reader returned an empty list in all 55 instruction searches across seven recorded messages. Simply requiring an entry, with an empty quote allowed, produced 127 proposals. Of these, 120 matched a unique passage in their section. Many were directions from pasted manuals. Asking who was speaking on that set still admitted manual instructions.

In a separate experiment each reader saw the first and last 400 bytes of the message and distinguished requests from supplied material. Of 25 proposed request passages, only five matched exactly and uniquely. Three came from the user, including a change in the middle. Two came from a manual. The second call accepted the three actual directions and rejected both excerpts from the manual. The directions all survived the final size check. The earlier and revised results above come from a different message, held back until the design was fixed.

## Replay or run again

The replay restores the three recordings and verifies original bytes, call contents, sender checks, selected ranges and saved replies. The audit checks the record, not the interpretation. Use an unused folder.

```sh
python3 -m examples.content.replay .benchmarks/change-view --middle
python3 -m examples.content.audit_relationships .benchmarks/change-view
python3 -m examples.content.serve .benchmarks/change-view --port 47857
```

For a fresh comparison with the current reader and the full input, use `python3 -m examples.content.relationships .benchmarks/change-repeat --middle`. This requires the [local model and tokenizer](content-relationships.md). The historical grade belongs only to the original recordings. Use **Notes** to comment on a step. **Ask a question** starts a separate model call and leaves the recording alone.
