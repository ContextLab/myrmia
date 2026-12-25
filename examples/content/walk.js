'use strict';
const $ = (s) => document.querySelector(s);
const esc = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const n = (v) => v.toLocaleString('en-US');
const tag = (t) => '<div class="tag">' + esc(t) + '</div>';
const block = (t, v, cls = '') =>
  '<div class="block ' + cls + '">' + tag(t) + '<p class="copy">' + esc(v) + '</p></div>';
const detail = (title, body) =>
  '<details><summary>' + esc(title) + '</summary>' + body + '</details>';
const raw = (v, cls = '') => '<pre class="' + cls + '">' + esc(v) + '</pre>';
const fact = (label, value) =>
  '<div class="fact"><b>' + esc(label) + '</b><span>' + esc(value) + '</span></div>';
const request = async (url, options) => {
  const r = await fetch(url, options);
  if (!r.ok) throw Error('Could not open ' + url.split('?')[0] + '.');
  return r.json();
};
let runs = [],
  events = [],
  run = '',
  pos = 0,
  tab = 'walk',
  crumbs = [],
  notes = [],
  generation = 0;
const labels = {
  checklist: 'Check facts before writing',
  keep_draft: 'Keep the initial answer',
  join_items: 'Join the checked answers',
  review_item: 'Check one answer',
  review_all: 'Answer from the same originals',
  citations: 'Verify source words',
  unverified: 'Unable to verify support',
  skip_notes: 'Write without the checklist',
  skip_suggestions: 'Continue without these suggestions',
  split_request: 'Reread a smaller part',
  no_text: 'Count entries without readable text',
  skip_clue: 'Leave a long clue out of the comparison',
  linked_rows: 'Follow shared identifiers',
  diagnostic: 'Start from a saved selection',
  anchor: 'Check words against the source',
  connect: 'Connect clues and plan searches',
  prioritize: 'Retry with just a ranking',
  invalid: 'Skip invalid suggestions',
  measure: 'Measure the message',
  delegate: 'Write assignments and checks',
  ranges: 'Load original text',
  gather: 'Read part of the history',
  perform: 'Complete the assignment',
  inspect: 'Check the draft',
  assemble: 'Combine the checked work',
  failure: 'Stop with an error',
  locate: 'Choose original passages',
  narrow: 'Choose among earlier selections',
  selected: 'Check passage numbers',
  resolve: 'Reopen the selected text',
  work: 'Do the assigned work',
  no_matches: 'Continue without earlier material',
  survey: 'Read a whole branch',
  sift: 'Combine partial clues',
  synthesize: 'Connect both novels',
  direct: 'Send the complete prompt',
  review: 'Revisit a previous answer',
  reopen: 'Reopen the original words',
  recheck: 'Check the answer against the original',
  append: 'Store an original',
  verify: 'Compare every byte',
  question: 'Receive a question',
  summarize: 'Summarize one page',
  combine: 'Combine the summaries',
  save: 'Save a guide',
  reuse: 'Reuse a saved guide',
  choose: 'Choose branches',
  route: 'Open the selected branches',
  open: 'Read original bytes',
  start: 'Start reading',
  read: 'Extract evidence',
  merge: 'Combine the evidence',
  answer: 'Write the answer',
  result: 'Return the answer',
  restart: 'Reopen the history',
  rescan: 'Read every branch',
  request: 'Receive a long prompt',
  extract: 'Look for instructions',
  proposed: 'Reopen the proposed instruction',
  author: 'Who is giving this instruction?',
  skip_author: 'Set aside an oversized instruction',
  instructions: 'Combine instructions',
  task: 'Recover the request',
  boundaries: 'Read the two ends together',
  shorten: 'Shorten the notes',
  study: 'Set up a comparison',
  check: 'Check the result',
  ready: 'Finish the index',
  begin_reading: 'Start two readings',
  batch: 'Open consecutive passages',
  update: 'Read and update the note',
  note: 'Carry the note forward',
  gap: 'Keep the preceding note',
  recover: 'Verify all originals',
  resume: 'Resume after a change',
  unresolved: 'Keep the question open',
  binary: 'Keep binary data intact',
};
const title = (e) =>
  e.action === 'resume' && !e.text
    ? 'Reopen the saved conversation'
    : e.error
      ? 'Incomplete call · ' + labels[e.action]
      : labels[e.action] || e.action;
const current = () => runs.find((r) => r.name === run);
const link = (name, i = 0, view = 'walk', path = []) =>
  '#' + [name, i + 1, view, ...path].join('/');
const go = (i, view = 'walk', name = run) => {
  location.hash = link(name, i, view);
};
const jump = (i, label) => '<button data-pos="' + i + '">' + esc(label) + '</button>';
const describe = (e) => {
  switch (e.action) {
    case 'begin_reading':
      return 'The reader starts without a working note. It will revisit the same originals in the same order, starting the second reading with the last note of the first.';
    case 'batch':
      return 'Myrmia opened these parts of the original text for the next call. The numbers after @ identify the same passages on both readings.';
    case 'note':
      return 'This note replaces the previous one. A valid passage number shows where to look. It cannot establish whether the note is accurate.';
    case 'gap':
      return 'The reader did not finish a usable update. The previous note stays in use and the original text remains available.';
    case 'citations':
      return 'Myrmia matched each quoted word sequence inside the supplied source. The check ignores punctuation and capitalization. Even an exact match can support the wrong conclusion.';
    case 'unverified':
      return 'At least one requested source phrase or output field could not be verified. The original draft remains available.';
    case 'keep_draft':
      return e.reason;
    case 'join_items':
      return (
        'Myrmia numbers the ' +
        e.items +
        ' returned answers and joins them in order. No model rewrites the combined text.'
      );
    case 'diagnostic':
      return 'This diagnostic used a selection reconstructed from a completed reading. Both versions got the same excerpts. There was no new conversation or storage update.';
    case 'skip_notes':
      if (e.reason === 'incomplete')
        return 'The checklist did not finish. The writer received the selected originals without notes.';
      return 'The checklist or its instructions would not fit. The answer uses the selected originals alone.';
    case 'skip_suggestions':
      return 'The reader did not finish. Myrmia discarded these suggestions. The original text remains available for search.';
    case 'split_request':
      return 'The first reading did not finish. Myrmia will reread bytes ' + e.start + ' to ' + (e.end - 1) + ' in smaller overlapping parts.';
    case 'no_text':
      return 'The earlier labels were too long. The writer gets the request and counts of empty entries (' + e.empty + ') and unavailable binary inputs (' + e.binary + ').';
    case 'skip_clue':
      return 'Clue ' + e.clue + ' would exceed the comparison window on its own. Its original text is still available for selection.';
    case 'linked_rows':
      return 'These files look like tables. Shared identifiers link rows in different files. Myrmia uses those rows and headers for this request.';
    case 'anchor':
      return e.matches.length
        ? 'Myrmia located these consecutive words in the reader’s input. It ignored differences in punctuation, spacing and capitalization. A match does not verify the interpretation.'
        : 'Myrmia could not locate the words, or they appeared more than four times. This suggestion supplied no location.';
    case 'invalid':
      return 'This call produced no usable list. The ordinary search can still run.';
    case 'failure':
      return 'The attempt ended here. There is no finished answer.';
    case 'ranges':
      if (e.origins)
        return 'Myrmia searched the original snapshot again. The proposed answer supplied search terms. No model response was added to the sources.';
      if (e.source_bytes != null)
        return (
          'Myrmia selected ' +
          n(e.retained) +
          ' of ' +
          n(e.source_bytes) +
          ' original bytes. Open an excerpt to inspect it in context.'
        );
      return e.notes
        ? 'Myrmia chose ' +
            e.ranges.length +
            ' original excerpts for this call. ' +
            n(e.omitted) +
            ' other candidate excerpts were left out. ' +
            (e.notes.length
              ? 'Notes from reads ' + e.notes.join(', ') + ' also went forward.'
              : 'No reading notes went forward.')
        : 'The reader gets the next part of the original inputs. Neighboring parts can overlap.';
    case 'selected':
      return e.valid
        ? 'The model kept ' +
            e.kept.length +
            ' of ' +
            e.offered.length +
            ' passages. Myrmia retains their locations in source order.'
        : 'The model’s selection was invalid. Myrmia kept all ' +
            e.offered.length +
            ' candidates from this call.';
    case 'resolve':
      return (
        'Myrmia retrieved ' + e.refs.length + ' excerpts from the originals for the next call.'
      );
    case 'no_matches':
      return 'No earlier material was selected. The current request is still available.';
    case 'measure':
      return (
        'The message uses ' +
        n(e.tokens) +
        ' tokens before chat formatting. Myrmia reserves ' +
        n(e.template) +
        ' for formatting and ' +
        n(e.reserve) +
        ' for the reply and possible retry.'
      );
    case 'append':
      if (e.streamed) {
        return (
          'Myrmia read the UTF-8 stream once and stored it as one user message across ' +
          n(e.pages) +
          ' text pages. The test runner supplied the saved message as a byte stream.'
        );
      }
      return (
        'Myrmia stored ' +
        e.name +
        ' as ' +
        n(e.pages) +
        ' text ' +
        (e.pages === 1 ? 'page' : 'pages') +
        '. Earlier versions remain accessible.'
      );
    case 'verify':
      return (
        'The test read ' +
        n(e.size) +
        ' bytes back through the tree. Every byte matched the supplied original.'
      );
    case 'recover':
      return (
        'After reopening the database, all ' +
        e.count +
        ' books matched the originals byte for byte. Together they contain ' +
        n(e.size) +
        ' bytes.'
      );
    case 'request':
      return e.mode === 'full'
        ? 'The entire original prompt goes to the same model in one message with a larger window.'
        : 'The entire message was saved. The reader will look for the user’s instructions across its pages.';
    case 'task':
      return 'The recovered question guides a second pass through all the original pages.';
    case 'proposed':
      return 'These words occur once in the part the reader saw. Myrmia will ask whether the user or the pasted document is giving the instruction.';
    case 'skip_author':
      return 'The check would not fit. The original text remains available during reading.';
    case 'review':
      return (
        (e.mode === 'context'
          ? 'Find exact quotes or sequences of four matching words. '
          : 'Find exact quotes only. ') +
        'This extra experiment reuses the recorded draft and the original reading calls. The model gets no reference answer.'
      );
    case 'reopen':
    case 'open':
      return (
        'Myrmia opened bytes ' +
        n(e.start) +
        ' through ' +
        n(e.end - 1) +
        ' of this source. The following call receives that text.'
      );
    case 'question':
      return e.every
        ? 'Myrmia will inspect every original page.'
        : 'Myrmia can use summaries to choose what to reopen.';
    case 'route':
      return e.why + ' The next branches are ' + e.opened.join(', ') + '.';
    case 'restart':
      return 'The recorder closed and reopened the database. The current root and earlier versions remained available.';
    case 'save':
      return 'Myrmia attached a guide to this node. The original remains unchanged.';
    case 'reuse':
      return 'This exact node already had a guide for this model and prompt. No new call was needed.';
    case 'rescan':
      return 'The first pass did not produce sufficient evidence. The reader returns to all original pages.';
    case 'study':
      return {
        references:
          'Myrmia reads both books in groups. Readers choose numbered passages. Only original text goes forward as evidence.',
        survey:
          'Myrmia opens both novels branch by branch. It combines their evidence to answer all four questions.',
        direct:
          'The same model receives both complete novels and all four questions in one message.',
        tree: 'The reader follows the stored guides. The guides were built before the questions were submitted.',
        search:
          'Myrmia ranks passages by words and word pairs. The highest ranked passages that fit are supplied in a single call.',
        full: 'The entire novel and question go to the same model in a single call.',
      }[e.mode];
    case 'result':
      return 'This is the recorded answer, reproduced exactly.';
    case 'ready':
      return 'The collection has a guide. Open the tree to compare the overview with the original pages.';
    case 'resume':
      if (!e.text)
        return 'Myrmia reopened the stored conversation, including its own last answer. The follow-up was fixed before the experiment.';
      return 'The original run stopped here. This record explains the intervention.';
    case 'check':
      return 'The reference below comes from the example author. It was kept out of the model prompts.';
    default:
      return '';
  }
};
const effects = {
  update: 'This becomes the working note. The next step records which locations are available to reopen. The note stays separate from the conversation.',
  review_all:
    'This call sees the same original excerpts without the draft or checklist. Myrmia will look for each support phrase before deciding which answer to return.',
  review_item:
    'One answer goes to the final assembly if every review finishes. The draft stays visible.',
  checklist:
    'The writer receives this fallible checklist alongside the original excerpts if it fits. A skipped checklist has its own event.',
  delegate:
    'The program uses these assignments, search terms and checks to prepare the work. The program supplies each worker’s actual inputs.',
  connect:
    'These are proposed searches. Open the selected originals to see which text actually reached the answering model.',
  prioritize:
    'The previous comparison gave no usable choices. Myrmia showed the same clues again and asked for just their order. The writer receives original text.',
  gather:
    'Myrmia saves relevant notes for this request. It also searches the original text independently.',
  perform: 'The draft goes to another call with the same assignment and check.',
  inspect:
    'This reply replaces the draft for delivery or combination. A model can still make mistakes.',
  assemble: 'Myrmia combines contributions and keeps the recorded drafts separately.',
  locate: 'Myrmia checks the chosen numbers against this list. Only positions can go forward.',
  narrow:
    'The original selection is too large. This call selects again from a subset of those passages.',
  work: 'The worker returns the requested work. In a saved turn it becomes part of the history.',
  survey: 'The reader can pass partial clues to its parent. An exact NONE leaves no note.',
  sift: 'This shorter record will be combined with other branches.',
  synthesize: 'The harness returns this completed reply as the answer.',
  recheck: 'The new reply is kept alongside the earlier answer. Neither recording is overwritten.',
  summarize: 'The draft guide will be stored separately from this original page.',
  combine:
    'The parent receives a shorter guide. Its children and their original text stay available.',
  choose: 'Software checks the selection, then opens the chosen branches in their original order.',
  read: 'Relevant notes go to the parent. An exact NONE is left out.',
  merge: 'The combined evidence moves up one level toward the final answer.',
  extract: 'The reader collects possible instructions from the prompt pages.',
  author: 'Only a sender verdict can add this passage to the assignment. All original text stays available for reading.',
  instructions: 'This reply combines possible instructions from several pages.',
  boundaries:
    'The first pass found no request. The reader used the beginning and end of the same original together.',
  shorten: 'The reader tries to fit these notes into the next call.',
  answer: 'Myrmia checks whether the reply asks for more evidence before returning it.',
};
function rootAt() {
  const past = events.slice(0, pos + 1);
  return past.reverse().find((e) => e.root)?.root || events[0].key;
}
async function renderStep() {
  // Never leave the previous step's controls active during an excerpt fetch.
  $('#step').replaceChildren();
  const e = events[pos],
    r = current(),
    last = pos === events.length - 1;
  $('#heading').textContent = title(e) + (e.path?.startsWith('job ') ? ' · ' + e.path : '');
  $('#label').textContent =
    (e.model ? 'Model call' : 'Myrmia') + ' · ' + (pos + 1) + ' of ' + events.length;
  $('#before').disabled = pos === 0;
  $('#after').textContent = last ? 'Start over ↻' : 'Next step →';
  $('#position').max = events.length;
  $('#position').value = pos + 1;
  const restarts = events.flatMap((e, i) => (e.action === 'resume' && !e.text ? [i] : []));
  const end = restarts.find((i) => i > pos) ?? events.length;
  const begin = restarts.findLast((i) => i <= pos) ?? 0;
  const within = (test) => events.findIndex((a, i) => i >= begin && i < end && test(a));
  const answer = within((a) => a.action === 'result');
  $('#result').textContent = answer >= 0 ? 'See answer ↗' : 'Last step ↗';
  $('#result').onclick = () => go(answer >= 0 ? answer : events.length - 1);
  $('#timeline').innerHTML = events
    .map(
      (a, i) =>
        '<button data-pos="' +
        i +
        '" aria-current="' +
        (i === pos ? 'step' : 'false') +
        '"><span>' +
        (i + 1) +
        '</span>' +
        esc(title(a)) +
        '</button>',
    )
    .join('');
  const list = $('#timeline'),
    selected = list.querySelector('[aria-current=step]');
  list.scrollTop = selected.offsetTop - list.offsetTop - list.clientHeight / 2;
  const first = within((a) => a.model),
    fail = within((a) => a.error),
    change = events.findIndex((a) => a.name === 'Friday'),
    ask = events.findLastIndex((a) => a.action === 'question');
  $('#shortcuts').innerHTML = [
    [0, 'Start'],
    [
      events.findLastIndex((a, i) => i < end && a.action === 'append' && a.kind === 'prompt'),
      'Request',
    ],
    ...restarts.map((i, j) => [i, restarts.length === 1 ? 'Follow-up' : 'Turn ' + (j + 2)]),
    [first, 'First call'],
    [within((a) => a.action === 'batch' && a.pass_number === 1), 'First reading'],
    [within((a) => a.action === 'batch' && a.pass_number === 2), 'Second reading'],
    [within((a) => a.action === 'connect' && !a.error), 'Connect clues'],
    [within((a) => a.action === 'checklist'), 'Check facts'],
    [within((a) => a.action === 'ranges' && a.path === 'answer'), 'Selected originals'],
    [events.findIndex((a) => a.action === 'delegate'), 'Plan'],
    [events.findIndex((a) => a.action === 'perform'), 'Worker'],
    [events.findIndex((a) => a.action === 'inspect'), 'Check'],
    [change, 'Update'],
    [fail, events[fail]?.reply?.finish === 'length' ? 'Discarded call' : 'Failure'],
    [ask, 'Question'],
    [events.findIndex((a) => a.action === 'boundaries'), 'Recovery'],
    [events.findIndex((a) => a.action === 'narrow'), 'Narrow'],
    [events.findIndex((a) => a.action === 'resolve'), 'Originals'],
  ]
    .filter(([i]) => i >= 0)
    .map(([i, t]) => jump(i, t))
    .join('');
  const root = rootAt(),
    next = events[pos + 1];
  let s = '';
  if (r.writerTrial) {
    const trial = r.writerTrial;
    s += block('Separate writer test', trial.info);
    s +=
      '<div class="callLinks"><button data-run="' +
      esc(trial.source) +
      '" data-step="' +
      trial.request +
      '">Original user request →</button><button data-run="' +
      esc(trial.source) +
      '" data-step="' +
      trial.read +
      '">Earlier reading calls →</button></div>';
  }
  if (run === 'long-prompt' && pos === 0) {
    const direct = runs.find((r) => r.name === 'full-prompt');
    if (direct?.max_input)
      s += block(
        'One prompt · Two approaches',
        n(direct.max_input) +
          ' input tokens when sent at once. The step-by-step run requested 4,096 per call. Its largest input used ' +
          n(r.max_input) +
          ' tokens.',
      );
  }
  const latest = events
    .slice(0, pos + 1)
    .reverse()
    .find((x) => x.question);
  if (r.name === 'first-attempt' || r.name === 'missed-request' || r.name === 'fallback')
    s += block(
      'Earlier run',
      {
        'first-attempt':
          'This version invented possible hiding places and stopped on a truncated selection.',
        'missed-request': 'Every page returned NONE. The run stopped without finding the question.',
        fallback:
          'This version read all branches when the selection was unusable. The newer version requests a list in a fixed format.',
      }[run],
      'warn',
    );
  if (e.model) {
    s += tag('Model · ' + e.model) + (e.error ? block('Issue', e.error, 'warn') : '');
    if (latest && latest.question && !e.prompt.includes(latest.question))
      s += detail('Question being investigated', raw(latest.question));
    if (e.reply?.request?.format)
      s += detail(
        'Output format supplied by Myrmia',
        raw(JSON.stringify(e.reply.request.format, null, 2)),
      );
    s += '<h3>Exact prompt sent</h3>' + raw(e.prompt);
    if (e.reply) {
      if (e.action === 'delegate' && !e.error) {
        try {
          JSON.parse(e.reply.text).forEach((j, i) => {
            const path = 'job ' + (i + 1);
            const links = ['perform', 'inspect'].map((action) => {
              const k = events.findIndex((x) => x.path === path && x.action === action);
              return k < 0 ? '' : jump(k, action === 'perform' ? 'Worker →' : 'Check →');
            });
            s +=
              block('Assignment ' + (i + 1), j.assignment) +
              fact('Return', j.deliverable) +
              fact('Check', j.check) +
              (j.search?.length ? fact('Search terms', j.search.join(' · ')) : '') +
              '<div class="callLinks">' +
              links.join('') +
              '</div>';
          });
        } catch {
          /* Leave the actual reply visible if parsing failed. */
        }
      }
      s += block('Exact model reply', e.reply.text, e.error ? 'warn' : 'answer');
      s +=
        '<div class="metrics"><span>' +
        n(e.reply.input_tokens) +
        ' input tokens</span><span>' +
        n(e.reply.output_tokens) +
        ' output tokens</span><span>' +
        n(e.window) +
        ' requested window</span></div>';
      if (e.limit)
        s += fact('Output limit', n(e.limit) + ' tokens · ' + (e.reply.finish || 'end unknown'));
      s += fact(
        'Access',
        'One message, shown above. No tools, other files or prior chat available to this call.',
      );
      if (!e.error)
        s += fact(
          'Effect',
          r.writerTrial && e.action === 'work'
            ? 'This reply is kept for comparison. It was never added to the original conversation or shown to the other writers.'
            : (run.startsWith('parts-') || run.startsWith('verify-')) && e.action === 'work'
            ? 'This is the initial draft. Myrmia now checks whether it can review items independently.'
            : run.startsWith('backed-') &&
                e.action === 'work' &&
                within((a) => a.action === 'ranges') >= 0
              ? 'Myrmia stores this draft separately until the source check finishes.'
              : effects[e.action] || 'Recorded the reply.',
        );
      else {
        let effect = 'This reply was not accepted as a finished result.';
        if (next?.action === e.action && next.prompt === e.prompt && next.limit)
          effect += ' The next call repeats this prompt with a ' + n(next.limit) + ' token limit.';
        if (next?.action === 'failure') effect += ' The turn ended without an answer.';
        s += fact('Effect', effect);
      }
    } else if (e.error) {
      if (r.transport?.step === pos + 1)
        s += block('Recorded server response', r.transport.body, 'warn');
      s += fact('Effect', 'No usable model response was recorded. The turn stopped.');
    }
  } else {
    s += '<p>' + esc(describe(e)) + '</p>';
    if (e.action === 'task' && e.slices)
      s += fact(
        'Selection',
        e.slices.length +
          ' original spans retained · ' +
          e.omitted +
          ' candidates too large to add',
      );
    if (e.action === 'task' && e.confirmed)
      s += fact('Confirmed by the model', e.confirmed.length + ' proposed instructions');
    if (e.action === 'citations') {
      const texts = await request('/passages?run=' + run + '&step=' + pos);
      if (events[pos] !== e || tab !== 'walk') return;
      let index = 0;
      for (const selection of e.locations) {
        s += block('Proposed quotation', selection.quote);
        if (selection.matches.length > 1)
          s += fact('Multiple matches', selection.matches.length + ' possible positions');
        for (const ref of selection.matches)
          s += block(
            'Original · entry ' +
              ref.ordinal +
              ' · ' +
              ref.name +
              ' · bytes ' +
              n(ref.start) +
              '–' +
              n(ref.end - 1),
            texts[index++],
            'answer',
          );
      }
    }
    if (e.action === 'anchor') {
      const texts = await request('/passages?run=' + run + '&step=' + pos);
      if (events[pos] !== e || tab !== 'walk') return;
      s +=
        block('Model’s proposed relationship', e.relation) +
        block('Words suggested by model', e.quote);
      const reader = events.findLastIndex((a, i) => i < pos && a.action === 'gather');
      if (reader >= 0) s += jump(reader, 'Read the model call');
      e.matches.forEach((ref, i) => {
        const final = within(
          (a) =>
            a.action === 'ranges' &&
            a.path === 'answer' &&
            a.ranges.some(
              (x) => x.ordinal === ref.ordinal && x.start <= ref.start && ref.end <= x.end,
            ),
        );
        s += block(
          'Original · entry ' +
            ref.ordinal +
            ' · ' +
            ref.name +
            ' · bytes ' +
            n(ref.start) +
            '–' +
            n(ref.end - 1),
          texts[i],
          'answer',
        );
        if (r.otherRanges) {
          const other = r.otherRanges.some(
            (x) => x.ordinal === ref.ordinal && x.start <= ref.start && ref.end <= x.end,
          );
          s += fact('Original excerpts', final >= 0 ? 'Included' : 'Omitted');
          s += fact('More matches', other ? 'Included' : 'Omitted');
        }
        if (final >= 0) s += jump(final, 'Included in selected originals →');
        else if (!r.otherRanges) s += fact('Delivery', 'Outside the final selection');
      });
    }
    if (e.action === 'begin_reading') s += block('Request for the reader', e.goal);
    if (e.action === 'batch') {
      s += block('Note going in', e.before_note || 'No note yet');
      for (const [id, ref] of Object.entries(e.labels)) {
        s += fact('@' + id, 'Entry ' + ref.ordinal + ' · ' + ref.name + ' · bytes ' +
          n(ref.start) + '–' + n(ref.end - 1));
      }
      if (next?.action === 'update') s += jump(pos + 1, 'See the text sent to the reader →');
    }
    if (e.action === 'note') {
      const batch = events.findLastIndex((a, i) => i < pos && a.action === 'batch');
      if (batch >= 0) s += detail('Previous note', raw(events[batch].before_note || 'No note yet'));
      s += fact('Available to reopen', e.valid.map((id) => '@' + id).join(' · ') || 'None');
      if (e.rejected.length)
        s += fact('Unavailable locations', e.rejected.map((id) => '@' + id).join(' · '));
    }
    if (e.action === 'gap') s += block('Unchanged note', e.carried || 'No note yet');
    if (e.action === 'ranges') {
      const texts = await request('/passages?run=' + run + '&step=' + pos);
      if (events[pos] !== e || tab !== 'walk') return;
      if (e.origins?.length) {
        const labels = [...new Set(e.origins.map((x) => x.via))];
        s += fact(
          'How it searched',
          labels
            .map((k) => k + ' (' + e.origins.filter((x) => x.via === k).length + ')')
            .join(' · '),
        );
      }
      if (e.links?.length) {
        s += '<h3>How Myrmia found these excerpts</h3>';
        const trail = e.links
          .map(({ ref, via, parent }) => {
            const j = e.ranges.findIndex(
              (r) => r.ordinal === ref.ordinal && r.start <= ref.start && ref.end <= r.end,
            );
            if (j < 0) return '';
            const bytes = new TextEncoder().encode(texts[j]);
            const original = new TextDecoder().decode(
              bytes.slice(ref.start - e.ranges[j].start, ref.end - e.ranges[j].start),
            );
            const step = parent
              ? within(
                  (a) =>
                    a.action === 'anchor' &&
                    a.matches.some(
                      (m) =>
                        m.ordinal === parent.ordinal &&
                        m.start === parent.start &&
                        m.end === parent.end,
                    ),
                )
              : -1;
            return (
              block((parent ? parent.name : 'Request') + ' → ' + via + ' → ' + ref.name, original) +
              (step >= 0 ? jump(step, 'Trace to reader’s clue') : '')
            );
          })
          .filter(Boolean);
        s +=
          trail.slice(0, 6).join('') +
          (trail.length > 6
            ? detail('More links (' + (trail.length - 6) + ')', trail.slice(6).join(''))
            : '');
        s += '<h3>All selected originals</h3>';
      }
      if (e.reopened) {
        s += fact('Selection', e.fallback ? 'Word search' : 'Locations in the last note');
        if (e.omitted_ids.length)
          s += fact('Left out', e.omitted_ids.map((id) => '@' + id).join(' · '));
      }
      e.ranges.forEach((r, i) => {
        s += detail(
          (e.reopened?.[i] ? '@' + e.reopened[i] + ' · ' : '') +
            'Entry ' + r.ordinal + ' · ' + r.name + ' · bytes ' + n(r.start) + '–' + n(r.end - 1),
          raw(texts[i]) + '<button data-node="' + r.key + '">Open source in tree →</button>',
        );
      });
    }
    if (e.action === 'selected' || e.action === 'resolve') {
      const refs = e.offered || e.refs;
      const texts = await request('/passages?run=' + run + '&step=' + pos);
      if (events[pos] !== e || tab !== 'walk') return;
      const card = (ref, i) => {
        const origin = events.findIndex(
          (a) =>
            a.stage === 'locate' &&
            a.offered.some(
              (x) => x.path === ref.path && x.start === ref.start && x.key === ref.key,
            ),
        );
        return (
          tag('Passage ' + (i + 1) + ' · ' + ref.source) +
          raw(texts[i]) +
          '<div class="metrics">' +
          esc(ref.path) +
          ' · Bytes ' +
          n(ref.start) +
          '–' +
          n(ref.end - 1) +
          '</div>' +
          (origin > 0 && origin !== pos
            ? jump(origin, 'First selection · step ' + (origin + 1))
            : '')
        );
      };
      const included = [],
        excluded = [];
      refs.forEach((ref, i) => {
        (e.kept && !e.kept.includes(i + 1) ? excluded : included).push(card(ref, i));
      });
      s +=
        included.join('') +
        (excluded.length
          ? detail('Omitted passages (' + excluded.length + ')', excluded.join(''))
          : '');
    }
    if (e.question) s += block('Question', e.question, 'answer');
    if (e.text)
      s += block(
        e.action === 'result'
          ? 'Answer'
          : e.action === 'resume'
            ? 'Intervention'
            : e.action === 'review'
              ? 'Earlier answer'
              : e.action === 'note'
                ? 'Replacement note'
                : 'Recorded text',
        e.text,
        e.action === 'result' ? 'answer' : '',
      );
    if (e.reference) s += block('Reference answer', e.reference);
    if (e.anchors)
      s += e.anchors
        .map((a) =>
          block(
            a.seen ? 'Exact phrase reached the model' : 'Exact phrase absent from reading calls',
            a.text + ' · byte ' + n(a.offset),
            a.seen ? '' : 'warn',
          ),
        )
        .join('');
    if (e.action === 'append')
      s +=
        fact('Kind', e.kind) +
        fact('Stored', n(e.size) + ' bytes') +
        fact(
          'History',
          e.before ? 'A new root preserves the earlier version.' : 'This is the first entry.',
        );
    if (e.base) s += '<button data-run="' + e.base + '">See the original run →</button>';
    if (e.action === 'append' && e.kind === 'binary')
      s += '<p class="muted">The original bytes are stored. Binary contents are unavailable to the text reader.</p>';
    else if (
      e.action === 'open' ||
      e.action === 'proposed' ||
      e.action === 'skip_author' ||
      e.action === 'reopen' ||
      e.action === 'append' ||
      e.action === 'request'
    )
      s += '<div id="original"></div>';
    if (e.action === 'check' && r.result) s += block('What the model returned', r.result, 'answer');
    if (e.action === 'ready')
      s +=
        '<button data-tab="' +
        (run === 'oz-index' || $('#compare').hidden ? 'oz' : 'compare') +
        '">Compare the answers →</button>';
  }
  if (['result', 'check', 'answer'].includes(e.action) && r.quotes?.length) {
    s +=
      '<h3>Do the quoted words appear in the original text?</h3>' +
      r.quotes
        .map((q) =>
          block(
            q.offset == null
              ? 'No exact match'
              : (run.startsWith('oz-') ? (q.source === 0 ? 'Wizard · ' : 'Ozma · ') : '') +
                  'Found at byte ' +
                  n(q.offset),
            q.text,
            q.offset == null ? 'warn' : '',
          ),
        )
        .join('') +
      '<p class="muted">This separate check looks for text inside double quotation marks, including any formatting characters. Matching words alone cannot verify their meaning.</p>';
  }
  if (e.path)
    s += fact(/^(job |read |compare |parent|pass )/.test(e.path) ? 'Assignment' : 'Tree path', e.path);
  if (e.key)
    s +=
      '<button class="text" data-node="' + e.key + '">Inspect this node and its sources →</button>';
  if (root && root !== e.key)
    s += ' · <button class="text" data-node="' + root + '">Open this snapshot</button>';
  s += detail('Complete recorded event', raw(JSON.stringify(e, null, 2), 'code'));
  s +=
    '<div class="row next"><span class="muted">' +
    (next ? 'Next · ' + esc(title(next)) : 'End of recording') +
    '</span><button data-pos="' +
    Math.max(0, pos - 1) +
    '" ' +
    (pos ? '' : 'disabled') +
    '>← Back</button><button class="main" data-pos="' +
    (last ? 0 : pos + 1) +
    '">' +
    (last ? 'Start over ↻' : 'Next step →') +
    '</button></div>';
  $('#step').innerHTML = s;
  const dest = $('#original');
  if (dest) {
    const data = await getNode(e.key);
    if (!dest.isConnected) return;
    const text = data.text ?? (data.children.length === 1 ? data.children[0].text : null);
    if (text != null) {
      const part = ['open', 'reopen', 'proposed', 'skip_author'].includes(e.action)
        ? new TextDecoder().decode(new TextEncoder().encode(text).slice(e.start, e.end))
        : text;
      dest.innerHTML = block(
        ['open', 'reopen', 'proposed', 'skip_author'].includes(e.action) ? 'Original passage' : 'Original text',
        part,
        'answer',
      );
    } else if (r.steps && ['open', 'reopen', 'append', 'proposed', 'skip_author'].includes(e.action)) {
      const original = await request('/original?run=' + run + '&step=' + pos);
      if (dest.isConnected)
        dest.innerHTML =
          e.action === 'append'
            ? detail('Read the complete stored text · ' + n(e.size) + ' bytes', raw(original))
            : block('Original passage', original, 'answer');
    } else
      dest.innerHTML = '<p class="muted">Open the node below to browse each original page.</p>';
  }
}
const getNode = (key) => request('/node?run=' + encodeURIComponent(run) + '&key=' + key);
async function browse(ticket) {
  const key = crumbs.at(-1) || rootAt(),
    node = await getNode(key);
  if (ticket !== generation) return;
  const display = (v) =>
    v.name ||
    { pages: 'Group of pages', page: 'Original page', history: 'History' }[v.kind] ||
    v.kind;
  const trail = crumbs.length ? crumbs : [key];
  let s =
    '<div id="crumbs"><button class="text" data-tab="walk">← Step ' +
    (pos + 1) +
    '</button><button data-root>Snapshot root</button>' +
    trail.map((_, i) => '<button data-cut="' + i + '">Level ' + (i + 1) + '</button>').join('') +
    '</div>';
  s +=
    '<h1>' +
    esc(display(node)) +
    '</h1><div class="metrics"><span>' +
    n(node.size) +
    ' bytes</span><span>' +
    node.children.length +
    ' children</span></div>';
  if (node.summary) s += block('Summary from this recording', node.summary, 'answer');
  if (node.text != null) s += '<h3>Original text</h3>' + raw(node.text);
  const calls = events.map((e, i) => [e, i]).filter(([e]) => e.key === key && e.model);
  if (calls.length)
    s +=
      '<h3>Calls on this node</h3><div class="callLinks">' +
      calls.map(([e, i]) => jump(i, i + 1 + ' · ' + title(e))).join('') +
      '</div>';
  if (node.children.length) s += '<h3>Open a child</h3>';
  s += node.children
    .map(
      (v, i) =>
        '<button class="entry" data-child="' +
        v.key +
        '"><b>' +
        (i + 1) +
        ' · ' +
        esc(display(v)) +
        ' ↗</b> · ' +
        n(v.size) +
        ' bytes<p>' +
        esc(v.summary || v.text?.slice(0, 145) || 'Open this branch') +
        '</p></button>',
    )
    .join('');
  s +=
    detail('Permanent address', raw(key, 'code')) +
    '<p class="muted">This browser shows the completed guides for the selected snapshot. The walkthrough shows exactly what was available at each step.</p>';
  $('#branch').innerHTML = s;
}
function comparison() {
  let s =
    tag('Same model · Recorded answers') +
    '<h1>What changes when the book does not fit?</h1><p>Each question goes to Qwen4 35B. Compare the answer with the reference and see which original phrases reached the model.</p>';
  const index = runs.find((r) => r.name === 'book-index');
  if (index)
    s += block(
      'One-time preparation',
      n(index.calls) +
        ' model calls and ' +
        n(index.total) +
        ' input and output tokens for the book guide, including retries. The figures below exclude this shared work.',
    );
  s +=
    '<p class="muted">Reopening quotes or matching phrases shows only the extra work after the 4,096-token hierarchy run. Zero calls means no extract was reopened. The hierarchy can use multiple calls. Keyword search and the full book use one each. Window sizes are requested ceilings. Input counts are from the provider. A phrase check measures access to evidence. It cannot grade the answer.</p>';
  for (const name of ['wheels', 'mice', 'city']) {
    const cases = runs.filter((r) => r.name.startsWith('book-' + name + '-'));
    if (!cases.length) continue;
    s +=
      '<h2>' +
      esc(cases[0].title.split(' · ')[0]) +
      '</h2><p><b>Reference</b> · ' +
      esc(cases.find((r) => r.reference)?.reference || 'Pending') +
      '</p>';
    for (const r of cases) {
      s +=
        '<button class="entry" data-run="' +
        r.name +
        '"><b>' +
        esc(r.title.split(' · ').slice(1).join(' · ')) +
        ' ↗</b><p class="copy">' +
        esc(r.result || 'No completed answer') +
        '</p><div class="metrics"><span>' +
        r.calls +
        ' calls</span><span>' +
        n(r.total) +
        ' tokens</span><span>' +
        n(r.max_input) +
        ' largest input</span><span>' +
        r.anchors.filter((a) => a.seen).length +
        ' of ' +
        r.anchors.length +
        ' reference phrases seen</span></div>' +
        (r.quotes?.length
          ? '<span>' +
            r.quotes.filter((q) => q.offset != null).length +
            ' of ' +
            r.quotes.length +
            ' double-quoted spans match exactly</span>'
          : '') +
        '</button>';
    }
  }
  $('#scores').innerHTML = s;
}
function comparisonReport(test) {
  const open = (id, label, step = 1) =>
    '<button data-run="' + esc(id) + '" data-step="' + step + '">' + esc(label) + ' →</button>';
  let s =
    tag('Myrmia · Recorded experiments') +
    '<h1>What reached the final model?</h1>' +
    '<p>In Notes, Qwen writes about what it read. In Passages, Qwen picks excerpts and Myrmia retrieves the original words. Each pair used the same books and questions.</p>';
  if (!test.comparison.length) {
    return (
      s +
      '<h2>Recorded calls</h2><p>No matching assessment for this recording.</p>' +
      runs
        .filter((r) => r.name.startsWith('oz-'))
        .map((r) => open(r.name, r.title))
        .join(' ')
    );
  }
  s +=
    '<div class="block">' +
    tag('Separate test · General assignments') +
    '<p>One prompt structure, six requests. Open a run to see what Qwen received and returned.</p><div class="callLinks">' +
    runs
      .filter((r) => r.name.startsWith('work-'))
      .map((r) => open(r.name, r.title))
      .join('') +
    '</div>' +
    detail(
      'What worked and what went wrong',
      '<p>After the runs, we tested both versions of the function on every pair of clock times. Both passed. ' +
        open('work-code', 'See the correction', 6) +
        '</p><p>The fraction question gave two teaching moves in 89 words. The invitation ignored the unrelated booking.</p>' +
        '<p>Qwen found the right maximum of 81 trials, but its final table counted three breaks. Four were necessary. ' +
        open('work-math', 'Read the calculation', 2) +
        '</p><p>The rate rose by 10 percentage points. Qwen also claimed there was no random assignment. The supplied counts say nothing about assignment. ' +
        open('work-data', 'Inspect the input', 4) +
        '</p>',
    ) +
    '</div>';
  for (const entry of test.comparison) {
    const a = runs.find((r) => r.name === entry.notes),
      b = runs.find((r) => r.name === entry.passages);
    const answers = entry.items;
    s += '<h2>' + esc(entry.title) + '</h2>';
    for (const [field, run, label] of [
      ['notes', a, 'Notes'],
      ['passages', b, 'Passages'],
    ]) {
      s +=
        '<div class="block"><b>' +
        label +
        ' · ' +
        answers.filter((item) => item[field]).length +
        '/4 with all requested facts</b>' +
        '<div class="metrics"><span>' +
        run.calls +
        ' calls</span><span>' +
        n(run.total) +
        ' tokens</span><span>' +
        n(run.max_input) +
        ' largest input</span></div><div class="callLinks">' +
        open(run.name, 'Walkthrough') +
        open(run.name, 'Final call', run.count - 1) +
        '</div></div>';
    }
    s +=
      '<p>Of ' +
      entry.seen +
      ' numbered passages, ' +
      entry.kept +
      ' survived the first selection and ' +
      entry.final +
      ' reached the final call. ' +
      open(b.name, 'See the originals', entry.resolve) +
      '</p>';
    for (const [i, item] of answers.entries()) {
      s += detail(
        i + 1 + '. ' + item.question,
        block('Reference answer', item.answer, 'answer') +
          block(
            'Retrospective review · Notes ' +
              (item.notes ? '✓' : '✗') +
              ' · Passages ' +
              (item.passages ? '✓' : '✗'),
            item.comment,
          ) +
          detail(
            'Source excerpts',
            item.evidence
              .map(
                (e) =>
                  tag('Book ' + e.book + ' · Chapter ' + e.chapter) +
                  raw(e.text) +
                  '<p>' +
                  (e.final
                    ? 'Retained through the final call.'
                    : e.selected
                      ? 'Dropped during the second selection.'
                      : 'Not retained in full at the first selection.') +
                  '</p><div class="callLinks">' +
                  (e.read ? open(a.name, 'Notes reader', e.read) : '') +
                  (e.locate ? open(b.name, 'Passage selection', e.locate) : '') +
                  '</div>',
              )
              .join(''),
          ),
      );
    }
  }
  return (
    s +
    detail(
      'How to read these results',
      '<p>Codex checked the requested facts after each paired run. Additional unsupported details are described separately. A passage counts as retained only if every byte in that excerpt survived in adjacent positions. Partial matches can still be useful. Counts include retries and exclude building the shared index. The two sets are small and run once per method. The traces preserve mistakes.</p>',
    )
  );
}

function managementReport(test) {
  const open = (run, key, label) =>
    run?.steps[key]
      ? '<button data-run="' +
        esc(run.name) +
        '" data-step="' +
        run.steps[key] +
        '">' +
        esc(label) +
        ' →</button>'
      : '';
  let s = tag('Myrmia · Unassisted runs') + '<h1>Can a smaller window do the work?</h1>';
  if (!test.trials.length)
    return s + '<p>No matching assessment. Open Walkthrough to inspect the recordings.</p>';
  s += '<p>' + esc(test.summary) + '</p>' + detail('How this was tested', raw(test.method));
  for (const group of [...new Set(test.trials.map((t) => t.group))]) {
    s += '<h2>' + esc(group) + '</h2>';
    for (const t of test.trials.filter((x) => x.group === group)) {
      const team = runs.find((r) => r.name === 'team-' + t.id);
      const bounded = runs.find((r) => r.name === 'window-' + t.id);
      const linked = runs.find((r) => r.name === 'linked-' + t.id);
      const focused = runs.find((r) => r.name === 'focused-' + t.id);
      const single = runs.find((r) => r.name === 'single-' + t.id);
      const answer = (r, name) =>
        block(name, r.result || 'No completed answer') +
        '<div class="metrics"><span>' +
        n(r.calls) +
        (r.calls === 1 ? ' call' : ' calls') +
        '</span><span>' +
        n(r.max_input) +
        ' largest input</span><span>' +
        n(r.total) +
        ' total tokens</span></div>' +
        open(r, 'last', 'See final call');
      s +=
        '<div class="block">' +
        tag(
          focused
            ? 'Linked rows only · ' + t.focused
            : team
              ? 'Managed · ' + t.team
              : 'Excerpts · ' + t.window,
        ) +
        '<h3>' +
        esc(t.title) +
        '</h3><p class="muted">' +
        esc(t.comment) +
        '</p>' +
        '<div class="callLinks">' +
        open(focused || team || bounded, 'goal', 'User request') +
        (focused
          ? open(focused, 'ranges', 'Follow links')
          : team
            ? open(team, 'delegate', 'Assignments')
            : open(bounded, 'ranges', 'See excerpts')) +
        open(focused || team || bounded, 'last', 'Final call') +
        '</div>' +
        detail(
          'Compare answers and evidence',
          '<div class="callLinks">' +
            open(team, 'gather', 'Reading') +
            open(team, 'perform', 'Worker') +
            open(team, 'inspect', 'Check') +
            open(bounded, 'ranges', 'Original excerpts') +
            open(single, 'work', 'Direct call') +
            '</div>' +
            (focused ? answer(focused, 'Linked rows only · ' + t.focused) : '') +
            (linked ? answer(linked, 'Linked rows and other excerpts · ' + t.linked) : '') +
            (team ? answer(team, 'Managed · ' + t.team) : '') +
            (bounded ? answer(bounded, 'Original excerpts · ' + t.window) : '') +
            answer(single, 'Direct · ' + t.single) +
            block('Independent answer key', t.key) +
            block('After the run · Review', t.review),
        ) +
        '</div>';
    }
  }
  return s;
}

function relationshipReport(test) {
  const open = (run, step, label) =>
    step
      ? '<button data-run="' + esc(run) + '" data-step="' + step + '">' + esc(label) + ' →</button>'
      : '';
  const buttons = (name, row) =>
    '<div class="callLinks">' +
    open(name, row.request, 'User request') +
    open(name, row.task, 'Assignment') +
    open(name, row.read, 'Read') +
    open(name, row.connect, 'Follow clues') +
    open(name, row.selected, 'Selected text') +
    open(name, row.checklist, 'Check facts') +
    open(name, row.initial, 'Draft') +
    open(name, row.check, 'Independent answer') +
    open(name, row.locations, 'Verify quotations') +
    open(name, row.final, row.finalLabel || (row.initial ? 'Final answer' : 'Final call')) +
    '</div>';
  let s =
    tag('Recorded runs · ' + test.model) +
    '<h1>' +
    esc(test.headline || 'Can Myrmia connect the clues?') +
    '</h1>' +
    '<p>' +
    esc(test.summary) +
    '</p>' +
    detail('How this was tested', raw(test.method));
  for (const row of test.breakdown || []) s += fact(row.label, row.value);
  let previousGroup;
  for (const item of test.relationships) {
    if (item.group && item.group !== previousGroup) {
      previousGroup = item.group;
      s += '<hr>' + tag(item.group);
    }
    if (item.overview)
      s +=
        '<details data-case="' +
        esc(item.attempts[0].name) +
        '"><summary>' +
        esc(item.overview) +
        '</summary>';
    s += '<h2>' + esc(item.title) + '</h2><p>' + esc(item.question) + '</p>';
    const [main, ...others] = item.attempts;
    s +=
      '<section class="block">' +
      tag('After the run · ' + main.label) +
      (item.overview ? '<p class="copy">' : '<p>') +
      esc(item.note) +
      '</p>' +
      fact('Assessment', main.grade) +
      buttons(main.name, main);
    if (item.caseFeedback) {
      s +=
        '<div class="callLinks">' +
        ['question', 'note']
          .map(
            (kind) =>
              '<button data-feedback="' +
              kind +
              '" data-source="' +
              esc(main.name) +
              '" data-final="' +
              main.final +
              '">' +
              (kind === 'question' ? 'Ask about this comparison' : 'Note on this comparison') +
              '</button>',
          )
          .join('') +
        '</div>';
    }
    if (main.assignment && others[0]?.assignment) {
      s += detail(
        'Compare the two assignments',
        '<div class="pair">' +
          [others[0], main]
            .map(
              (a) =>
                '<div>' +
                block(a.label, a.assignment) +
                open(a.name, a.task, 'Recorded assignment') +
                open(a.name, a.read, 'First reading call') +
                '</div>',
            )
            .join('') +
          '</div>',
      );
    }
    if ((main.assignment && others[0]?.assignment) || (item.pair && others.length)) {
      s += detail(
        item.pairLabel || 'Compare the two answers',
        '<div class="pair">' +
          (item.pairLabel ? item.attempts : [others[0], main])
            .map(
              (a) =>
                '<div>' +
                block(a.label + (item.pairLabel ? ' · ' + a.grade : ''), a.answer) +
                open(a.name, a.final, a.finalLabel || 'Final call') +
                '</div>',
            )
            .join('') +
          '</div>',
      );
    }
    if (item.path?.length) {
      s +=
        '<h3>' +
        esc(item.pathTitle || 'Trace one connection') +
        '</h3><div class="callLinks">' +
        item.path.map((p) => open(p.run || main.name, p.step, p.label)).join('') +
        '</div>';
    }
    if (item.judgments?.length) {
      s += detail(
        'Independent reviews',
        item.judgments.map((j) => block(j.label, j.text)).join(''),
      );
    }
    const show = (a) =>
      fact(a.label, a.grade) +
      fact(
        'Usage',
        n(a.calls) +
          ' calls · ' +
          n(a.tokens) +
          ' total tokens · ' +
          n(a.max_input) +
          ' largest input',
      ) +
      (a.before && a !== main ? detail('First draft', raw(a.before)) : '') +
      raw(a.answer) +
      (a === main ? '' : buttons(a.name, a));
    s +=
      (main.before
        ? detail(
            'Compare draft and returned answer',
            block('First draft', main.before) + show(main),
          )
        : detail('Read the actual answer', show(main))) +
      (others.length ? detail('Compare other runs', others.map(show).join('')) : '');
    if (item.settings?.length) {
      s += detail(
        'Separate experiment · Thinking off and on',
        '<p>After the live runs, we repeated each saved final prompt twice. Only the thinking setting differed within each pair. Both calls had a new output allowance. Neither reply entered the original conversation. Total output counts include thinking. Only the visible answer is shown.</p>' +
          item.settings
            .map(
              (pair) =>
                block(pair.label, pair.note) +
                fact('Allowance', n(pair.window) + ' context · ' + n(pair.limit) + ' output') +
                open(pair.name, pair.call, 'See the original call with this exact prompt') +
                '<div class="pair">' +
                pair.variants
                  .map(
                    (a, j) =>
                      '<div>' +
                      tag(j ? 'Thinking on' : 'Thinking off') +
                      '<p>' +
                      n(a.input_tokens) +
                      ' input · ' +
                      n(a.output_tokens) +
                      ' output</p>' +
                      (a.complete
                        ? ''
                        : block(
                            'Incomplete',
                            'Reached the token limit. Counted as a failure.',
                            'warn',
                          )) +
                      raw(a.text || 'No visible answer.') +
                      '</div>',
                  )
                  .join('') +
                '</div>',
            )
            .join(''),
      );
    }
    if (item.reviews?.length) {
      s += '<h3>Review one question</h3>';
      for (const r of item.reviews) {
        s += detail(
          'Item ' + r.n + ' · ' + r.label,
          block('Initial answer', r.draft) +
            block('Checked answer', r.answer) +
            '<div class="callLinks">' +
            open(main.name, r.ranges, 'Reopened sources') +
            open(main.name, r.call, 'Check one answer') +
            open(main.name, r.locations, 'Verify quotations') +
            '</div>',
        );
      }
    }
    if (item.diagnostics?.length) {
      s += detail(
        'Earlier test with identical excerpts',
        '<p>These calls used a fixed selection from a previous reading. The only extra input in the second answer was a checklist and its instructions.</p>' +
          item.diagnostics.map(show).join(''),
      );
    }
    s += detail(
      'Check the answer against the sources',
      block('Independent key', item.key) +
        item.evidence
          .map(
            (e) =>
              block(e.name, e.text) +
              fact('In final excerpts', e.present) +
              open(main.name, e.source, 'Open original') +
              open(main.name, e.read, 'See reading call'),
          )
          .join(''),
    );
    s += '</section>';
    if (item.overview) s += '</details>';
  }
  return s;
}
async function ozChallenge() {
  // Keep expanded evidence open when returning from a recorded step.
  if ($('#quiz').childElementCount) return;
  const test = await request('/challenge');
  if ($('#quiz').childElementCount) return;
  if (test.relationships) {
    $('#quiz').innerHTML = relationshipReport(test);
    return;
  }
  if (test.trials) {
    $('#quiz').innerHTML = managementReport(test);
    return;
  }
  if (test.comparison) {
    $('#quiz').innerHTML = comparisonReport(test);
    return;
  }
  let s =
    tag('The Wonderful Wizard of Oz  ×  Ozma of Oz') +
    '<h1>Can Qwen connect clues across two books?</h1>' +
    '<p>One Astra agent wrote four questions. Two others answered independently. Qwen saw the same questions in both runs, without the answers.</p>';
  if (test.scores) {
    const count = (id) => test.scores.filter((v) => v[id]).length;
    s +=
      '<div class="block">' +
      tag('Answer check by Codex · The two Qwen runs missed different questions') +
      '<div class="metrics"><b>Myrmia + Qwen ' +
      count('survey') +
      '/4</b><b>Direct Qwen ' +
      count('direct') +
      '/4</b><b>Astra with both books 4/4</b><b>Astra with search 4/4</b></div>' +
      '<div class="callLinks"><button data-run="oz-survey">Step through Myrmia →</button>' +
      '<button data-run="oz-direct">See the direct call →</button></div></div>';
  }
  for (const [i, item] of test.items.entries()) {
    const grade = test.scores?.[i];
    let review = '';
    if (grade) {
      const reply = (id) => {
        const text = runs.find((r) => r.name === id).result;
        return text.split(/(?=^## Question \d)/m)[i + 1];
      };
      review =
        block('Codex review', grade.note, grade.survey && grade.direct ? '' : 'warn') +
        '<div class="callLinks">' +
        grade.steps
          .map((step) => '<button data-evidence="' + (step - 1) + '">Step ' + step + ' →</button>')
          .join('') +
        '</div>' +
        detail(
          'Myrmia + Qwen · ' + (grade.survey ? 'Correct' : 'Incorrect'),
          raw(reply('oz-survey')),
        ) +
        detail(
          'Direct Qwen · ' + (grade.direct ? 'Correct' : 'Incorrect'),
          raw(reply('oz-direct')),
        );
    }
    const evidence = item.evidence
      .map((a) => {
        const source =
          (a.book === 1 ? 'The Wonderful Wizard of Oz' : 'Ozma of Oz') + ' · Chapter ' + a.chapter;
        return (
          '<h3>' +
          esc(source) +
          '</h3>' +
          raw(a.text) +
          (a.step == null
            ? '<p class="muted">No single branch call contained this entire quote.</p>'
            : '<button class="text" data-evidence="' +
              a.step +
              '">See the reading call at step ' +
              (a.step + 1) +
              ' →</button>')
        );
      })
      .join('');
    s +=
      '<div class="block">' +
      tag('Question ' + (i + 1)) +
      '<p>' +
      esc(item.question) +
      '</p>' +
      detail(
        'Reveal answer and compare evidence',
        block('Answer key', item.answer, 'answer') +
          review +
          detail('Astra with both books · Correct', raw(item.full_astra)) +
          detail(
            'Astra with search · Correct',
            raw(item.independent.answer) +
              item.independent.evidence
                .map((a) => raw('Book ' + a.book + ' · Chapter ' + a.chapter + '\n' + a.text))
                .join(''),
          ) +
          evidence,
      ) +
      '</div>';
  }
  s +=
    '<h2>What did Qwen return?</h2><p>The hierarchy reads both texts in bounded calls and combines notes. The direct reader gets both books in one message. Open either record to inspect the raw prompts and replies.</p>';
  for (const id of ['oz-survey', 'oz-direct']) {
    const r = runs.find((x) => x.name === id);
    if (!r) continue;
    s +=
      '<div class="block">' +
      tag(r.title) +
      '<div class="metrics"><span>' +
      r.calls +
      (r.calls === 1 ? ' call' : ' calls') +
      '</span><span>' +
      n(r.total) +
      ' tokens</span><span>' +
      n(r.max_input) +
      ' largest input</span></div>' +
      '<p class="copy">' +
      esc(r.result || 'No completed answer yet.') +
      '</p><button data-run="' +
      r.name +
      '">Follow this run →</button></div>';
  }
  s += detail(
    'How the comparison works',
    '<p>The check counts an answer only if it gets all required facts right. Identifying the man as the private is sufficient. Quotation accuracy is separate. Both runs use the same local Qwen model with thinking off. Counts cover the question runs. The two indexing walks record the separate setup work. Myrmia read every text branch for these questions. A quote reaching a reader does not prove the final answer used it correctly.</p>' +
      block('Astra with both books', test.full_method) +
      block('Astra with search · Reader’s account', test.method),
  );
  $('#quiz').innerHTML = s;
}
async function render() {
  const ticket = ++generation;
  try {
    $('#error').textContent = '';
    const [id, number, mode, ...trail] = location.hash.slice(1).split('/');
    const chosen = runs.some((v) => v.name === id) ? id : runs[0].name;
    if (run !== chosen) {
      const records = await request('/events?run=' + chosen);
      if (ticket !== generation) return;
      run = chosen;
      events = records;
    }
    pos = Math.min(Math.max((Number.parseInt(number, 10) || 1) - 1, 0), events.length - 1);
    tab = ['tree', 'compare', 'oz'].includes(mode) ? mode : 'walk';
    crumbs = trail.filter((key) => /^[0-9a-f]{64}$/.test(key));
    $('#runs').value = run;
    $('#runs').closest('label').hidden = ['oz', 'compare'].includes(tab);
    $('#viewer').hidden = tab !== 'walk';
    $('#browse').hidden = tab !== 'tree';
    $('#scores').hidden = tab !== 'compare';
    $('#quiz').hidden = tab !== 'oz';
    for (const b of document.querySelectorAll('.tabs button'))
      b.setAttribute('aria-pressed', String(tab === b.id));
    if (tab === 'walk') await renderStep();
    if (tab === 'tree') await browse(ticket);
    if (tab === 'compare') comparison();
    if (tab === 'oz') await ozChallenge();
    if (ticket !== generation) return;
    if (tab === 'oz' && trail[0] === 'answers') {
      const row = [...document.querySelectorAll('#quiz > [data-case]')].find(
        (el) => el.dataset.case === run,
      );
      if (row) {
        row.open = true;
        const comparison = row.querySelector('.pair')?.closest('details');
        if (comparison) comparison.open = true;
        row.scrollIntoView();
        return;
      }
    }
    window.scrollTo(0, 0);
  } catch (err) {
    $('#error').textContent = err.message;
  }
}
$('#runs').onchange = (e) => go(0, 'walk', e.target.value);
$('#before').onclick = () => go(pos - 1);
$('#after').onclick = () => go((pos + 1) % events.length);
$('#position').onchange = (e) => go(Number(e.target.value) - 1);
for (const b of document.querySelectorAll('.tabs button')) b.onclick = () => go(pos, b.id);
document.addEventListener('click', (e) => {
  const el = e.target.closest('button');
  if (!el) return;
  const d = el.dataset;
  if (d.pos != null) go(Number(d.pos));
  if (d.node) location.hash = link(run, pos, 'tree', [d.node]);
  if (d.child)
    location.hash = link(run, pos, 'tree', [...(crumbs.length ? crumbs : [rootAt()]), d.child]);
  if (d.cut != null) location.hash = link(run, pos, 'tree', crumbs.slice(0, Number(d.cut) + 1));
  if (d.root != null) go(pos, 'tree');
  if (d.tab) go(pos, d.tab);
  if (d.evidence != null) go(Number(d.evidence), 'walk', 'oz-survey');
  if (d.run) go(Number(d.step || 1) - 1, 'walk', d.run);
  if (d.feedback) dialog(d.feedback, d.source, Number(d.final) - 1);
  if (d.return) {
    $('#drawer').close();
    location.hash = d.return;
  }
});
const box = $('#drawer'),
  drafts = new Map();
let kind, pinned;
async function feedback() {
  notes = await request('/feedback');
  $('#count').textContent = notes.length;
  $('#threads').innerHTML = notes
    .map((a) => {
      const r = runs.find((r) => r.name === a.run);
      return (
        '<div><button class="text" data-return="' +
        esc(link(a.run, a.step, a.location || 'walk')) +
        '">' +
        (a.location === 'oz'
          ? esc($('#oz').textContent)
          : a.location === 'compare'
            ? 'Comparison of book runs'
            : esc(r?.title) + ' · Step ' + (a.step + 1)) +
        '</button><p class="copy">' +
        esc(a.text) +
        '</p>' +
        (a.reply ? block('Local reply', a.reply) : '') +
        '</div>'
      );
    })
    .join('');
}
function dialog(mode, source, index) {
  kind = mode;
  const path = tab === 'tree' && !crumbs.length ? [rootAt()] : crumbs;
  pinned = { run, step: pos, kind, location: [tab, ...path].join('/') };
  $('#at').textContent =
    tab === 'oz'
      ? $('#oz').textContent
      : tab === 'compare'
        ? 'Comparison of book runs'
        : current().title +
          ' · Step ' +
          (pos + 1) +
          ' · ' +
          (tab === 'tree' ? 'Tree view' : title(events[pos]));
  $('#dialogTitle').textContent = mode === 'question' ? 'Ask about this step' : 'Leave a note';
  $('#disclosure').textContent =
    mode === 'question'
      ? 'A local model sees relevant code and the selected record. It may receive excerpts or metadata for large inputs. Reports include separate reviews. Explanations can be wrong. Questions and replies are saved on this Mac.'
      : 'Notes are saved on this Mac for Codex to read. No model call.';
  if (source) {
    pinned = { run: source, step: index, kind, location: 'walk' };
    $('#at').textContent =
      runs.find((r) => r.name === source).title + ' · Step ' + (index + 1);
    $('#disclosure').textContent =
      'Saved at the original writing call. ' +
      (mode === 'question'
        ? 'The local model receives that record, the five answers and the later reviews. Long inputs may be excerpted. Explanations can be wrong.'
        : 'Codex can read this note. No model call.');
  } else if (tab === 'oz' && $('#quiz [data-feedback]')) {
    $('#disclosure').textContent =
      'This is for the overall results. For a specific comparison, use its own buttons. ' +
      (mode === 'question'
        ? 'The local model receives only the report summary and code. Answers can be wrong. Questions and replies are saved on this Mac.'
        : 'Notes are saved on this Mac for Codex. No model call.');
  }
  $('#send').textContent = mode === 'question' ? 'Ask locally' : 'Save note';
  $('#state').textContent = '';
  $('textarea').value = drafts.get(JSON.stringify(pinned)) || '';
  $('textarea').placeholder =
    mode === 'question' ? 'Why did Myrmia reopen this passage?' : 'What did you notice?';
  box.showModal();
  $('textarea').focus();
  feedback();
}
$('#ask').onclick = () => dialog('question');
$('#note').onclick = () => dialog('note');
$('#close').onclick = () => box.close();
box.onclose = () => drafts.set(JSON.stringify(pinned), $('textarea').value);
$('#form').onsubmit = async (e) => {
  e.preventDefault();
  const here = pinned,
    text = $('textarea').value.trim();
  if (!text || $('#send').disabled) return;
  $('#send').disabled = true;
  $('#state').textContent = kind === 'question' ? 'Waiting for local reply…' : 'Saving…';
  try {
    const reply = await request('/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...here, text }),
    });
    drafts.delete(JSON.stringify(here));
    if (here === pinned) {
      if ($('textarea').value.trim() === text) $('textarea').value = '';
      $('#state').textContent = reply.reply ? 'Saved. Reply below.' : 'Saved.';
    }
    await feedback();
  } catch {
    if (here === pinned) $('#state').textContent = 'Unable to confirm. Check your saved notes.';
  } finally {
    $('#send').disabled = false;
  }
};
window.onhashchange = render;
async function start() {
  runs = await request('/runs');
  if (runs.some((r) => r.steps)) {
    $('#compare').hidden = true;
    $('#oz').textContent = 'Results';
  }
  if (runs.some((r) => r.name === 'oz-references')) {
    $('#compare').hidden = !runs.some((r) => r.name.startsWith('book-city-'));
    $('#oz').textContent = 'Experiment';
  }
  $('#runs').innerHTML = runs
    .map((r) => '<option value="' + r.name + '">' + esc(r.title) + '</option>')
    .join('');
  await render();
  await feedback();
}
start().catch((e) => ($('#error').textContent = e.message));
