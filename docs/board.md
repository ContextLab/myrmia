# The project board

[Install Myrmia](install.md) and run `myrmia serve`. Leave the terminal open. On the [project board](http://127.0.0.1:8377/#board), choose **Watch live demo**. The demo uses made-up feedback about a notes app. You can run it without a model or key.

## Watch three books being read

Choose **Reading Oz** on the project board. A local Python worker searches the opening excerpts of three Oz novels for Dorothy’s name. The demo runs offline and pauses briefly between tasks so you can watch it work.

![Reading Oz with eight document tasks complete. Two sections of Ozma of Oz are running and its merges are waiting for inputs.](assets/reading.png)

1. In **Document processing**, expand **01 The Wonderful Wizard of Oz.txt** with a click or the Enter key. Each section lists its byte range, status and assigned worker. The first two ranges overlap. The reader records the positions of matching words so the merge can remove duplicates.
2. Select a section to open its task. Check **Activity** and the saved summary. Choose **Task board** to see every file and merge for this run.
3. Expand **Collection summary** to follow the last two merges. The 17 document tasks cover nine sections and eight merges. A separate final task checks the merged counts against the unsplit excerpts.
4. Choose **Review result and sources** and download `references.txt`. The excerpts contain 13, zero and five mentions respectively. The report includes the first match from each excerpt where Dorothy appears.

The counts cover only these excerpts. See [how a reader follows clues across all 14 Oz novels](discovery.md) or try the [Oz retrieval benchmark](benchmark.md).

## Inside Feedback triage

You have three weeks of customer feedback and time for one fix. Sync, search and exports each appear in four comments. Which fix would help the most users?

1. **Read the complaints.** Open **week-1.txt · section 1**. Each record has an ID, a count of affected users and a comment. Review R1 represents 18 users whose phones still show yesterday’s notes.
2. **Follow a handoff.** Look for R2 in both sections of `week-1.txt`. The sections overlap, so both readers found this group of eight users. Open **week-1.txt · summary** and verify that R2 appears only once.
3. **Check the labels.** Open **Classify app reviews** or **Classify support tickets** and compare the saved labels with the expected classifications. Expand **Inputs, dependencies and check history**. The **Shared digest** link on both cards leads to the same collection of 12 comments.

   ![The app review and support ticket tasks on the feedback board](assets/board.png)

4. **Choose a fix.** Open **Rank product fixes** and download `priorities.txt`. Sync affects 60 of 120 users, search affects 36 and exports affect 24. To check how the totals were calculated, open **Compare with source excerpts** and download the original weekly files.

![The checked priority report and its download button](assets/result.png)

To compare rules with a model, [connect a local worker](workers.md), open **New run** and choose **Classify with selected local model**. Python still extracts the records and counts the users. Both modes have the same answer keys, 18-call limit and ten-minute deadline.

To see a repair, choose **New run → Instrument timeline → Try a 3-call limit**. The readers finish, but the combined report fails. [Continue the run](tutorials.md#7-reuse-work-after-a-stop) to fix it without repeating the readers’ work.

## Follow a project

**Running** counts active tasks, including checks in progress. **Queued** holds tasks waiting for a worker or for inputs. **Needs attention** appears when a task stops or needs review. Completed work moves to **Done**. Long lists show 24 entries at a time. Choose **Show more** to see the next group. Counts always cover the full list.

Open a card for checks, guidance and files. **Download** saves the result. A candidate is a draft awaiting review.

On macOS, **Show in Finder** selects the download in `~/Downloads/Myrmia` or the original if you haven’t saved a copy. Identical downloads share a file. Different files with the same name get a number before the extension. Other systems use browser downloads.

Choose **Runs** for a single job. **Replay activity** shows recorded changes without making calls. **Project board** returns to all jobs.

## Draft a run

1. Choose **New run** and select a [worker](workers.md#how-myrmia-chooses-a-worker).
2. Enter a goal. Try “Give each office a separate counter. North handled 3 and 4 requests, South handled 5 and 6. Write one line to counts.txt in the form North=N, South=N, Total=N. Replace each N with its count.”
3. Choose **Draft run**. Moving from the goal into a blank field can start a local draft. Remote drafts require a click. Each draft sends the goal without attachments. It uses one chat call and may also ask [Flash](routing.md#openjev-flash) for local advice. Clicking **Draft run** can download Flash. An automatic draft only uses it if installed. Draft calls are outside the job limit. You may pay even if you discard it.
4. Review the assignments and edit the instructions. **Redraft** keeps your edits. For this example, choose **Exact file contents**, enter `counts.txt` and set the expected text to `North=7, South=11, Total=18`.
5. Check the deadline and call limit. Choose **Start run**. [Try the same example in Python](tutorials.md#3-let-a-model-propose-the-tasks).

**To divide work yourself**, choose **Split into subtasks → Add subtask**. Give each task a goal and check. All use the same worker, inputs and limits. The owner combines the checked outputs. Allow two calls per model-reviewed task, plus extra for tools and repairs.

**To build a web app**, choose **Planned HTML page · browser review**. Try the [recipe prompt](prompt.md#request-an-interactive-result). Allow at least 12 calls and leave out attachments and manual subtasks. Each delegated function gets a card. Open the owner’s **Activity** for the proposed checks.

## Read long documents

Under **New run**, add up to 12 MB of UTF-8 text. Convert PDFs and other formats to plain text first. Myrmia [splits long files](document-processing.md) into overlapping sections and combines the summaries in stages. The board warns if the estimate exceeds your call limit.

The project board shows each active reading job. Select its title to open the run board. **Document processing** counts completed sections and merges for each file. Expand a file to open a task and download its summary. For more than one file, **Collection summary** shows the merges that combine them. In Activity, choose **Read source** or **Read summary** to see what a worker consulted. Compare important claims with the originals. The [document walkthrough](harness.md#document-harness) explains how the stages fit together.

## Continue work

Choose **Continue** on a stopped run or an individual task. Give new instructions to revise completed work. Myrmia keeps the history, input files, prior versions and finished dependencies. The call allowance is additional and the new deadline runs from now. Remote continuations require fresh consent.

**Unlimited calls** and **No deadline** are independent choices on new and continued runs. With both selected, repeated acceptance failures can consume calls indefinitely until you choose **Halt**. Individual requests still time out. Worker errors, missing evidence or failed dependencies can stop a run. Cloud providers may charge for every request.
