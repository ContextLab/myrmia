# Troubleshooting

## The controller lock is held

A board, inline CLI run or Python client already drives this directory. Use that board, close its owner, or select another state directory. Deleting a lock file while a process is alive can allow two schedulers to race.

## The worker passed its test but my job failed

A short response proves basic connectivity. Check the task’s Activity, saved candidate, review evidence and model context. Some chat models lack tool support. For small outputs choose an exact text file. For work that requires interaction install Chromium in the controller environment.

## Qwen returned an inline reasoning marker

If a reply contains a reasoning marker in the answer or a tool request, Myrmia withholds the whole turn. Look for `finish="withheld"` and `withheld="inline_reasoning"` in the saved receive event. The reported service finish, when recognized, appears in `native_finish`. The send still consumes a call. Check [usage](prompt.md) and the result manifest before repeating work. An earlier tool operation can have succeeded even if a later acknowledgement failed.

Use a server configuration that separates reasoning from the public answer. A request for reasoning effort `none` can still yield a marked reply. Increasing the call budget does not fix the format. A literal tag quoted for documentation can also trigger the check. This check covers recognizable Qwen names on loopback and SSH workers. It cannot identify an opaque model alias or reliably distinguish unmarked reasoning from ordinary text. Separate provider reasoning fields are omitted from the public message. Hosted models retain their own handling.

## The run stopped before generation

Review failed or halted dependencies, the deadline, enabled workers and the remaining calls. Both work and its review must fit. Choose **Continue** with an additional allowance. Remote work needs renewed consent. When the outcome of a paid request is unknown after a crash, inspect provider usage and previous attempts before deciding whether to start another run. Myrmia avoids blindly repeating an ambiguous paid request.

## A summary missed an exception

Open the root task, inspect **Compare with source excerpts** when available, and download the original under **Inputs, dependencies and check history**. Check the relevant section and merge tasks. In Python, [search for the phrase](python.md#search-the-original-documents) in the source text and compare it with the chapter or file summary. Continue the affected reader with a precise note to refresh its dependent outputs. Shorten instructions if the available window cannot fit the task. Use a deterministic reader for data that must survive losslessly.

## An SSH setup or download failed

Check the login and server fingerprint in your SSH client. Confirm that remote Python is available and check the account quota, free memory and architecture. Reconnect after a restart. A custom service needs its loopback model port. Cached weights may be incomplete. For local models check the selected server, download job and volume. Search again if availability changes.

## Where is the output?

Open the run owner. A candidate is an intermediate file. A published version appears only after completion. On macOS use **Show in Finder**. Elsewhere use the browser’s download history. Keep the state directory until you have copied any files you need.
