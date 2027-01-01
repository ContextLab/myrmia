# Which originals should a second reader reopen?

Keep the ordinary answer and everything its writer saw. Give another reader the same assignment, that answer, and original passages that did not reach the writer. Let it point to words that would change the answer. Check those words against the originals before considering any revision. First test whether we can supply that reader with the missing material reliably.

## Why a second reading?

The [last comparison](fresh-results.md) caught two different problems. Sometimes the words reached the writer and it still made a mistake. Sometimes the writer never saw the words even though an earlier reader found them. This step tackles the second problem. Simply choosing the better of the two saved replies could at best raise six expected complete answers to nine out of twenty. Five of the six pairs that differ on complete success were papers. Neither choice solves a book question.

An exploratory count on those same closed inputs found 281 of 813 distinct direct matches missing or incomplete in the writer excerpts. Median spare room was 58 tokens. Treating a match as useful is a guess. Some readers called important words only indirectly related. We need to know how much is lost by trusting that distinction.

## Test without generating any answers

Use all 40 short attempts in the closed comparison, each in isolation. Use only the events for one ordinary attempt at a time. Reopen the snapshot from the answer ranges event read-only. The final tree head contains the draft and would be wrong. Keep the exact user goal in the job and the actual returned answer. Replace the writer’s role instructions with the reader’s. For a pasted prompt keep the assignment that the system actually recovered. Use the writer's original entry numbers, source labels and UTF-8 byte offsets throughout. Keep its excerpts and its answer intact. Use the recording for input only. No answer keys, marks, whole replies or reviewer notes may guide which text to show.

Compare three choices on the same messages.

1. Reopen missing matches that the reader labeled direct.
2. Reopen missing matches of either strength.
3. Reread all the original text, including sections where no match was recorded.

For the first two choices use the recorded, located matches from the ordinary reader. Use the navigator’s anchor events. Their match lists omit unlocated quotations and quotations with more than four locations in a group. Count each exact location once per writer. Direct wins if the reader gave both labels. A match is missing unless a single writer excerpt or recovered instruction slice in the same occurrence contains it completely. Extend each missing location by 640 bytes on each side where available. Cut only at character boundaries. Merge overlaps and neighbors in the same occurrence. The third choice is the control for losses from depending on the first reader. Include all text at its input snapshot. Empty entries and binary content have no text to read.

Walk ranges in source order with bounded reads. Fill successive messages with exact, labeled text. When a range must be split, repeat up to 1,024 bytes across the cut, at most half the previous piece. Advance at character boundaries on every step. The initial idea of 640 bytes could split even one of the missing 674-byte passages. Include the full assignment and draft and the same checking instructions in every message. Check the complete rendered message with labels using the pinned tokenizer against 2,816 tokens. Reduce overlap if needed to fit new text. Reserve 256 for framing and at least 1,024 for a reply at 4,096. A frame or character that cannot fit is an explicit failure. Never trim the assignment or the answer. Verify each emitted range against original bytes and reconstruct the promised coverage independently. Test repeated sources, Unicode, tiny pages, dense text, distant corrections, duplicate matches and oversized inputs. Run the reader again after reopening the tree.

## Decide from the closed measurements

Count messages, estimated input tokens (rendered content plus the previously observed 23 framing tokens for each call), distinct matches, new bytes and failures per writer. Seal the ordered messages, ranges and counts before loading any marks. Compare with all 95 marked rows per short method, including repeated use of a location for different requirements. Count a passage as available if the ordinary writer saw it intact in an excerpt or recovered direction, or a single new message includes the full passage in one excerpt. Also report coverage across split messages separately. For each requirement count whether a single message (ordinary or new) shows every marked passage together. Include any direction slices shared by all messages. The draft is never evidence. Never count combined fragments as a passage seen together. Papers have no equivalent passage table. Include them in all operational measures.

Prefer the cheapest option by total checked input tokens that delivers all 58 originally missing or partial marked passages intact with no operational failures. If none qualifies, keep the decision open. Also report any losses versus a narrower choice, and every passage missed by all three. If the control fails to supply any marked row intact, investigate the boundary and withhold the decision. Never use the answer marks to place cuts. Source availability alone cannot establish that the model saw the relationship, used the text or matched whole-input quality. Keep ordinary answers unchanged. Plan, independently review and freeze the subsequent unattended model test separately.
