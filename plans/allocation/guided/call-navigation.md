# Keep one number per model call

In the public guide at 1280 × 825, the second theater call had three numbers. The sidebar said “Step 3 of 6”, the main heading said “Writer · Call 2” and the active button said “1 · Inputs”. After Next the heading changed to “Request two writes”. The dropdown counted the original request as step one. The current paper reader already uses the correct call numbers.

## Plan

1. In the public guide, count only actual sends. Start and delivery get their own labels. Use the same role, child when applicable and call number on Inputs, Response and Changes, in the menu and for Next. Use plain section names. Keep the reported model and actual task on each screen. Keep Overview, existing URLs, keyboard and history controls, and study provenance. Preserve the current file-open example.
2. Put a short description of the reading order on the opening screen. Keep the exact request first. Keep the file, command and function inventory and open verbatim transcript, complete recorded reply with tool arguments, and separate shared storage, other nodes, artifacts, records and other activity. Distinguish tool requests from confirmations and interval events from causation.
3. Add a clickable “What happened next” block below Changes. Identify the next recorded call by number, role, reported model and input message count. If the request contains tool messages, count them explicitly. Never infer a handoff from timing or preview a future reply or grade. On the last call point to the actual user outcome. Keep sticky Next for long pages. Use existing recorded data only. No inference or edits to run data or archived reports.
4. Rebuild the public guide and compare its embedded records to the prior artifact. Test all 45 requests and 139 calls in offline Chromium at 390 and 1280 pixels. Compare the displayed identities, messages, replies, tool requests, effects, next links and downloads with the records and existing Overview checks. Check browser history, keyboard, phone menu, switching mode and screenshots of the two-write example. Run the documentation build and regression tests. Review the plan and the resulting change in successive fresh rounds until clean.

The first review identified an important distinction. Count only literal tool-role messages and omit that detail when zero. Workspace feedback can arrive in a user message. Verify theater call 3 (four messages, two with the tool role), postcard call 4 (workspace feedback under user), and the guest-to-staff transition in the garden tour.

## Results

Two plan reviews and two implementation reviews covered the change. The first implementation review found that two previously numbered “Check the draft” buttons in Overview had lost their distinct accessible names. Their labels now include the call number. The final reviewer independently checked the labels and example links in Chromium.

The embedded records match the previous guide exactly. Offline Chromium followed 139 calls across 45 requests and verified 19 downloads per mode at each width (390 and 1280 pixels). The tests in `tests.focus_browser` and `tests.guided_browser` cover both the new links and the existing sticky Next controls. The strict documentation build passed. These are presentation and fidelity checks. They do not measure model performance.
