'use strict';
const $ = (s) => document.querySelector(s);
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const raw = (v) => `<pre><span>${esc(v).replaceAll('\r', '&#13;')}</span></pre>`;
const detail = (title, inner) => `<details><summary>${esc(title)}</summary>${inner}</details>`;
const label = (s) => `<div class="label">${esc(s)}</div>`;
const json = (v) => raw(JSON.stringify(v, null, 2));
const titles = {
  none: 'No source',
  query: 'Question only',
  choices: 'Question + choices',
  whole: 'Whole source',
};
const link = (n, which = 'choices') => '#case/' + n + '/' + which;
const button = (href, text) => `<a class="button" href="${href}">${esc(text)}</a>`;
const num = (n) => n.toLocaleString('en-US');
const id = (n) => String(n).padStart(2, '0');
const pill = (good, text) => `<b class="pill ${good ? 'yes' : 'no'}">${esc(text)}</b>`;
let study,
  current,
  serial = 0,
  selection = 'all',
  active;
async function get(path, opts) {
  const res = await fetch('/' + path, opts);
  if (!res.ok) throw Error('Could not open the requested record.');
  return res.json();
}
async function event(name) {
  const [data] = await get('events?run=' + encodeURIComponent(name));
  return data;
}
function grade(c, key) {
  return study.calls[c.calls[key] - 1].choice === c.answer;
}
function outcome(c) {
  const left = grade(c, 'query'),
    right = grade(c, 'choices');
  if (left !== right) return right ? 'Gain' : 'Loss';
  return right ? 'Both correct' : 'Both wrong';
}
function renderList() {
  const included = (c) =>
    selection === 'all' ||
    selection === c.group ||
    selection === outcome(c) ||
    (selection === 'Whole only' && grade(c, 'whole') && !grade(c, 'choices'));
  const entries = study.cases.filter(included);
  $('#items').innerHTML = entries
    .map(
      (c) =>
        `<a href="${link(c.number)}"><b>${id(c.number)}</b><span><small>${esc(c.group)} · ${esc(outcome(c))}${c.first ? '' : ' · repeated source'}</small>${esc(c.question.slice(0, 140))}${c.question.length > 140 ? '…' : ''}</span>${pill(grade(c, 'whole'), 'Whole ' + (grade(c, 'whole') ? '✓' : '×'))}</a>`,
    )
    .join('');
  $('#size').textContent = entries.length + ' questions';
}
function home() {
  const options = [
    'all',
    'Gain',
    'Loss',
    'Both correct',
    'Both wrong',
    'Whole only',
    ...new Set(study.cases.map((c) => c.group)),
  ];
  $('#main').innerHTML = `${label('Recorded comparison · 52 questions · 204 Qwen calls')}
    <h1>Did searching the choices help?</h1>
    <p class="lede">Qwen gained 4 correct answers and lost 10. Of the 28 right with the whole source, the new search kept 17 and missed 11. It also solved 2 that the whole source missed. We rejected this version.</p>
    <div class="grid">${Object.keys(titles)
      .map(
        (k) =>
          `<div class="score">${titles[k]}<strong class="big">${study.counts[k]} / 52</strong><small>${k === 'whole' ? '131,072' : '4,096'} token window</small></div>`,
      )
      .join('')}</div>
    ${detail(
      'What the scores mean',
      `<p>All four versions saw the identical question and four choices. “Question only” means only the question was used to search. “Question + choices” also searched for each answer and took turns adding passages. Each model returned a letter. The published key determined the score after the run.</p>
    <p>The study used all short LongBench v2 literary, user guide, game transcript and multi-news items. This local test used JSON and a custom prompt. It tests choosing an answer, not writing one from scratch. A correct guess can lack evidence.</p>
    <p>There were 208 results from 204 calls. Four prompts were shared. There were 51 different sources. Questions 10 and 33 use the same one. Removing 33 leaves all correct counts unchanged. Of 178 calls with identical settings and prompts in a previous interrupted run, the selected letter changed on 22. One of 11 letters also differed for identical requests on an older runtime. Only this completed run was graded. A single difference cannot establish its cause.</p>
    <p>The source text and search decisions were prepared before dispatch. We show the actual calls in the order Qwen received them. Reviews, keys and notes were kept separate.</p>`,
    )}
    <p>Only two gains also beat the empty source. For <a href="#case/7/choices">question 7</a> the readers disagreed about whether enough evidence arrived. For <a href="#case/24/choices">question 24</a> both preferred another answer. See <a href="#case/45/choices">question 45</a> for a loss despite relevant evidence.</p>
    <div class="row"><h2 id="size"></h2><select id="filter" aria-label="Filter questions">${options.map((k) => `<option value="${esc(k)}">${esc(k === 'all' ? 'All questions' : k === 'Whole only' ? 'Whole passed, choice search missed' : k)}</option>`).join('')}</select></div>
    <p class="muted">Gain and loss compare searching with choices against searching with the question alone.</p>
    <div id="items" class="list"></div>`;
  $('#filter').value = selection;
  $('#filter').onchange = (e) => {
    selection = e.target.value;
    renderList();
  };
  renderList();
}
function changes(data) {
  const bytes = new TextEncoder().encode(data.text);
  const ranges = (k) => data.tree.arms[k].ranges;
  const at = (k, i) => ranges(k).some((r) => r.start <= i && r.end > i);
  const edges = [
    ...new Set(['query', 'choices'].flatMap((k) => ranges(k).flatMap((r) => [r.start, r.end]))),
  ].sort((a, b) => a - b);
  const text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });
  let body = '',
    added = 0,
    lost = 0;
  for (let i = 1; i < edges.length; i++) {
    const start = edges[i - 1],
      end = edges[i];
    const old = at('query', start),
      now = at('choices', start);
    if (old === now) continue;
    if (now) added += end - start;
    else lost += end - start;
    const tag = now ? 'ins' : 'mark';
    body += `<p>${now ? 'Added' : 'Dropped'} · bytes ${num(start)}–${num(end - 1)}</p><pre><${tag}>${esc(text.decode(bytes.slice(start, end)))}</${tag}></pre>`;
  }
  return detail(
    `Compare excerpts · ${num(added)} bytes added · ${num(lost)} dropped`,
    body || '<p>Identical original passages.</p>',
  );
}
function assessments(data) {
  if (!data.reviews) return '';
  return detail(
    'How two reviewers checked the evidence',
    `<p>Independent AI reviewers saw the entire source and both excerpt lists in shuffled order, without model replies or the answer key. Their judgment concerns support. Only the published key determined the scores. A question mark means the reader could not settle on an answer.</p>` +
      data.reviews
        .map(
          (r, i) =>
            `<h2>Reader ${i + 1} · ${esc(r.choice)}</h2><p>${esc(r.why)}</p>` +
            ['query', 'choices']
              .map(
                (k) =>
                  `<b>${titles[k]} (${esc(r[k].blind_label)}) · ${r[k].sufficient ? 'sufficient' : 'insufficient'}</b><p>${esc(r[k].reason)}</p>` +
                  (r[k].verified.length
                    ? detail(
                        'Wording found only in these excerpts',
                        r[k].verified.map(raw).join(''),
                      )
                    : ''),
              )
              .join(''),
        )
        .join(''),
  );
}
function wire(label, data) {
  return detail(
    label + ' · ' + num(data.bytes) + ' bytes',
    `<small>SHA-256 ${esc(data.sha256)}</small>${raw(data.body)}`,
  );
}
function view(c, arm, call) {
  const n = call.number,
    index = c.number;
  const chosen = study.calls[n - 1].choice,
    opts = call.settings;
  const path = c.tree.arms[arm];
  const links = call.uses
    .map((u) =>
      button(
        link(u.case, u.arm),
        '#' + id(u.case) + ' · ' + titles[u.arm] + ' · key ' + u.answer + (u.right ? ' ✓' : ' ×'),
      ),
    )
    .join(' ');
  const approach = {
    none: 'The source block was empty.',
    whole: 'The full original text went into the source block.',
    choices:
      'Each search took a turn. Myrmia tried the question first and then the question paired with each choice, sorted by choice text.',
    query: 'Myrmia ranked passages using words and word pairs from the question alone.',
  };
  const history = Object.entries(call.prior)
    .map(
      ([run, prior]) =>
        `An excluded run with the same request on ${run === 'quiet26' ? 'the same runtime' : 'an earlier runtime'} returned ${prior.letter ? 'the same letter' : 'a different letter'}.`,
    )
    .join(' ');
  const count = (name) => path.decisions.filter((d) => d.result === name).length;
  const search = path.searches
    ? detail(
        `${path.decisions.length} proposals · ${count('added')} added · ${count('covered')} covered · ${count('too long')} too long`,
        `<p>The tree supplied overlapping windows of up to 1,200 bytes. Myrmia ranked windows by matching words and adjacent word pairs. It merged overlapping or adjacent ranges and kept the result if the input fit in 3,776 tokens. Positions below use UTF-8 bytes with the end excluded.</p>` +
          json(path.searches) +
          json(path.ranges) +
          detail('All proposals in order', json(path.decisions)),
      )
    : '';
  $('#main').innerHTML =
    `<div class="row">${button('#summary', '← All questions')}<div class="controls">
    ${index > 1 ? button(link(index - 1, arm), 'Previous question') : ''}
    ${index < 52 ? button(link(index + 1, arm), 'Next question →') : ''}
  </div></div>
  <section class="panel">
    ${label('Question ' + id(index) + ' of 52 · ' + c.group)}
    <p class="question copy">${esc(c.question)}</p>
    <ol type="A">${c.options.map((o) => `<li class="copy">${esc(o)}</li>`).join('')}</ol>
    ${detail(
      'Full original source · ' + num(new TextEncoder().encode(c.text).length) + ' bytes',
      '<small>Item ID ' +
        esc(c.id) +
        ' · Source ' +
        esc(c.tree.source) +
        ' · Tree snapshot ' +
        esc(c.tree.root) +
        '</small>' +
        raw(c.text),
    )}
    ${c.reviews && c.reviews.every((r) => r.choice !== c.answer && r.choice !== '?') ? '<p>Both readers chose a different answer from the key. The recorded grade stands.</p>' : ''}
    ${changes(c)}
    ${assessments(c)}
  </section>
  <div class="row"><h2>Choose a recording</h2><span>Published answer <b>${esc(c.answer)}</b></span></div>
  <div class="grid">${Object.keys(titles)
    .map((k) => {
      const record = study.calls[c.calls[k] - 1];
      return `<a href="${link(index, k)}" class="${k === arm ? 'current' : ''}">${titles[k]}${pill(grade(c, k), record.choice + (grade(c, k) ? ' · correct' : ' · incorrect'))}<small>Call ${record.number}${record.uses.length > 1 ? ' · shared' : ''}</small></a>`;
    })
    .join('')}</div>
  <section class="panel" id="recording">
    <div class="row">${label('Call ' + n + ' of 204 · ' + titles[arm])}<button id="here">Note or question</button></div>
    <h2>${esc(call.model)}</h2>
    <p class="muted">${esc(call.time)} · ${num(opts.num_ctx)} token window · ${num(call.tokens[0])} input · ${num(call.tokens[1])} output</p>
    <h2>1. How the input was prepared</h2>
    <p>${approach[arm]} The benchmark supplied the question and choices. The runner built one user message for each condition before any replies arrived. No files, tools or previous messages were attached.</p>
    ${search}
    <h2>2. What Qwen received</h2>
    ${detail('Exact user message', raw(call.prompt))}
    ${wire('Request body with output format', call.sent)}
    <p class="muted">This is the message sent to Ollama. The server’s internal token sequence was not recorded.</p>
    <h2>3. What Qwen returned</h2>
    ${raw(call.text)}
    ${wire('Response body', call.received)}
    <h2>4. What changed</h2>
    <p>The runner saved the reply. No other writer saw it and no original text changed. The scorer later compared ${esc(chosen)} with ${esc(c.answer)} for this question. ${call.uses.length > 1 ? 'This call was reused. ' : ''}${history}</p>
    <div class="controls">${links}</div>
    <h2>5. What ran next</h2>
    <div class="controls">${n > 1 ? button('#call/' + (n - 1), '← Call ' + (n - 1)) : ''}
    ${n < 204 ? button('#call/' + (n + 1), 'Next recorded call · ' + (n + 1) + ' →') : 'Last call. Replay and scoring followed.'}</div>
    <p class="muted">This follows the actual request order across questions.</p>
  </section>`;
  current = 'call-' + n + '-at-' + index + '-' + arm;
  $('#recording').dataset.run = current;
  $('#here').onclick = () => feedback(current);
}
async function render() {
  const ticket = ++serial;
  try {
    $('#error').textContent = '';
    current = null;
    const [page, text, mode] = location.hash.slice(1).split('/');
    if (study.kind === 'edits') return await editRoute(page, text, ticket);
    if (study.kind === 'deeper' || study.kind === 'fresh')
      return await deeperRoute(page, text, ticket);
    if (study.kind === 'handoff') return await handoffRoute(page, text, ticket);
    if (study.kind === 'revision') return await revisionRoute(page, text, ticket);
    if (study.kind === 'writing') return await writingRoute(page, text, ticket);
    if (page !== 'case' && page !== 'call') {
      current = null;
      home();
      window.scrollTo(0, 0);
      return;
    }
    const entry =
      page === 'call' ? study.calls[Number(text) - 1].uses[0] : { case: Number(text), arm: mode };
    const index = entry.case,
      arm = entry.arm;
    if (!Object.hasOwn(titles, arm)) throw Error('Unknown method');
    const n = study.cases[index - 1].calls[arm];
    const [c, call] = await Promise.all([event('case-' + index), event('call-' + n)]);
    if (ticket !== serial) return;
    view(c, arm, call);
    if (page === 'call') $('#recording').scrollIntoView();
    else window.scrollTo(0, 0);
  } catch (e) {
    if (ticket !== serial) return;
    $('#main').replaceChildren();
    current = null;
    $('#error').textContent = e.message;
  }
}
const box = $('#feedback');
const drafts = new Map();
function reference(name) {
  const [, call, , item, which] = name.split('-');
  if (study.kind === 'edits') {
    const r = study.calls[Number(call) - 1];
    return { url: '#call/' + r.number, label: editTitle(r) };
  }
  if (study.kind === 'handoff') {
    const r = study.calls[Number(call) - 1];
    return {
      url: '#call/' + r.number,
      label: 'Call ' + call + ' · ' + r.case.toUpperCase() + ' · ' + writers[r.method],
    };
  }
  if (['revision', 'deeper', 'fresh'].includes(study.kind)) {
    const info = study.calls[Number(call) - 1];
    return {
      url: '#call/' + Number(call),
      label:
        'Call ' +
        call +
        ' · ' +
        info.case.toUpperCase() +
        ' · ' +
        (study.kind === 'revision' ? stepTitle(info) : deepStep(info)),
    };
  }
  if (study.kind === 'writing') {
    const info = study.calls[Number(call) - 1];
    return {
      url: '#call/' + Number(call),
      label: 'Call ' + call + ' · ' + info.case.toUpperCase() + ' · ' + names[info.tag],
    };
  }
  return item
    ? {
        url: link(Number(item), which),
        label: 'Call ' + call + ' · Question ' + item + ' · ' + titles[which],
      }
    : { url: '#call/' + Number(call), label: 'Call ' + Number(call) };
}
function outsideReply(reply) {
  if (!reply) return '';
  const title =
    reply === 'Question saved. The local model could not answer this time.'
      ? 'Local question status'
      : 'New Qwen explanation · outside the recording';
  return '<b>' + title + '</b><p class="copy">' + esc(reply) + '</p>';
}
async function notes() {
  const data = await get('feedback');
  $('#threads').innerHTML =
    data
      .map(
        (note) =>
          `<div><a href="${esc(reference(note.run).url)}">${esc(reference(note.run).label)} · ${esc(note.kind)}</a><p class="copy">${esc(note.text)}</p>${outsideReply(note.reply)}</div>`,
      )
      .join('') || 'No saved notes yet.';
}
async function feedback(n) {
  active = n;
  $('#where').textContent = n ? reference(n).label : 'Saved notes and questions';
  $('#entry').hidden = !n;
  $('textarea').disabled = !n;
  $('#saved').textContent = '';
  $('textarea').value = drafts.get(n) || '';
  box.showModal();
  try {
    await notes();
  } catch (e) {
    $('#saved').textContent = e.message;
  }
}
box.onclose = () => drafts.set(active, $('textarea').value);
$('#close').onclick = () => box.close();
$('#notes').onclick = () => feedback(current);
$('#threads').onclick = (e) => {
  if (e.target.closest('a')) box.close();
};
$('#entry').onsubmit = async (e) => {
  e.preventDefault();
  const n = active,
    text = $('textarea').value.trim(),
    kind = e.submitter.name;
  if (!text || !n) return;
  const toggle = (v) =>
    $('#entry')
      .querySelectorAll('button')
      .forEach((b) => (b.disabled = v));
  toggle(true);
  $('#saved').textContent = kind === 'note' ? 'Saving…' : 'Waiting for local Qwen…';
  try {
    await get('feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run: n, step: 0, kind, text, location: 'walk' }),
    });
    if (drafts.get(n)?.trim() === text) drafts.delete(n);
    if (active === n) {
      if ($('textarea').value.trim() === text) $('textarea').value = '';
      $('#saved').textContent = 'Saved on this Mac.';
      await notes();
    }
  } catch (err) {
    $('#saved').textContent = err.message;
  } finally {
    toggle(false);
  }
};
get('challenge')
  .then((data) => {
    study = data;
    if (['deeper', 'edits', 'fresh'].includes(study.kind)) {
      const title =
        study.kind === 'fresh'
          ? 'Longer requests'
          : study.kind === 'edits'
            ? 'Checking one change'
            : 'Reading smaller pieces';
      document.title = 'Myrmia · ' + title;
      document.querySelector('header .wrap > a').textContent = 'Myrmia  /  ' + title;
      document.addEventListener('click', (event) => {
        if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)
          return;
        const target = event.target.closest('a')?.getAttribute('href');
        if (target?.startsWith('#call/') && target === location.hash && $('#recording')) {
          event.preventDefault();
          $('#recording').scrollIntoView();
        }
      });
    }
    if (study.kind === 'handoff') {
      document.title = 'Myrmia · Reader to writer';
      document.querySelector('header .wrap > a').textContent = 'Myrmia  /  Reader to writer';
    }
    if (study.kind === 'writing') {
      document.title = 'Myrmia · Focused readings';
      document.querySelector('header .wrap > a').textContent = 'Myrmia  /  Focused readings';
    }
    if (study.kind === 'revision') {
      document.title = 'Myrmia · Reading in pairs';
      document.querySelector('header .wrap > a').textContent = 'Myrmia  /  Reading in pairs';
    }
    window.addEventListener('hashchange', render);
    render();
  })
  .catch((e) => ($('#error').textContent = e.message));
// The writing comparison has a single chronological series of physical calls.
const names = {
  plan: 'Plan the readings',
  D: 'Direct answer',
  G1: 'General reader 1',
  G2: 'General reader 2',
  G: 'Writer with general reports',
  F1: 'Focused reader 1',
  F2: 'Focused reader 2',
  F: 'Writer with focused reports',
  O: 'Earlier Myrmia',
  W: 'Earlier whole input',
};
const family = (id) =>
  ({ p: 'Pasted paper', h: 'Conversation', b: 'Oz books', c: 'Code files' })[id[0]];
const markNames = { P: 'Complete', T: 'Format issue', F: 'Failed', A: 'Ungradable' };
const methodNames = {
  D: 'Direct',
  G: 'Two general',
  F: 'Two focused',
  O: 'Earlier Myrmia',
  W: 'Earlier whole',
};
function writingHome() {
  const { totals, cases } = study;
  $('#main').innerHTML =
    label('32 requests · 82 recorded calls') +
    `<h1>Did Qwen divide the work?</h1>
  <p class="lede">Only 3 times. For the other 29 requests Qwen returned an empty list. Myrmia counted the same direct answer in all three conditions.</p>
  <div class="controls">${cases
    .filter((c) => c.plan === 'split')
    .map((c) => button('#case/' + c.id, c.id.toUpperCase() + ' · ' + family(c.id)))
    .join('')}</div>
  <h2>How many answers passed?</h2>
  <div class="grid writers">${Object.entries(methodNames)
    .map(
      ([k, name]) =>
        `<div class="score">${name}<strong class="big">${totals.complete[k]} / 32</strong><small>${totals.substance[k]} on substance</small></div>`,
    )
    .join('')}</div>
  ${study.gradable ? '' : '<p>Some judgments are unresolved. These counts are provisional.</p>'}
  <p>Both independent graders had to agree. The substance count includes correct answers with only a formatting mistake. Three splits give little evidence about the value of focused readings.</p>
  ${detail('What was held fixed', `<p>Each new writer saw the same excerpts previously selected by Myrmia. Each call used the same local Qwen model with a 4,096-token window. The planner saw the goal alone. It could return two questions or an empty list. Two general readers considered the whole task. Two focused readers got one question each. Neither method used the other’s reports. All new calls ran unattended in one batch.</p><p>The two earlier columns are recordings from a previous runtime with different output allowances. The whole version had a 131,072-token window. This is a writing test using earlier material. A new end-to-end comparison is still needed.</p>`)}
  <h2>In order of the first call</h2>
  <div class="list" id="items">${cases.map((c) => `<a href="#case/${c.id}"><b>${c.id.toUpperCase()}</b><span><small>${family(c.id)} · Call ${c.calls.plan}</small>${esc(c.goal)}…</span><b class="pill">${c.plan === 'split' ? 'Two questions' : 'Direct only'}</b></a>`).join('')}</div>`;
}
function effect(c, call) {
  const tag = call.tag,
    cut = call.status === 'length',
    split = c.plan === 'split';
  if (tag === 'plan')
    return split
      ? 'The two questions went to the two focused readers, one each. The general readers and all writers were kept separate from the plan.'
      : 'The empty list triggered a direct answer. No extra readers or writers ran.';
  if (tag.length === 2)
    return cut
      ? 'The reader hit its output limit. Its entire report was left out.'
      : `Myrmia put this report in slot ${tag[1]} for the ${tag[0] === 'G' ? 'general' : 'focused'} writer only.`;
  return (
    (cut
      ? 'The writer hit its output limit. The text remains in the log and the answer counts as missing.'
      : 'Myrmia recorded the answer for later grading.') +
    (split ? '' : ' The direct result counted in all three new conditions.')
  );
}
function writingAnswers(c) {
  return `<section class="panel" id="answers"><h2>Answers and independent reviews</h2>
    <p>Added after the run. Two independent AI graders saw the originals and a reference and a shuffled set of replies. Repeated replies were graded once per grader.</p>
    ${detail('Reference shown to graders and their comments', json(c.reference) + c.comments.map((text, i) => `<p><b>Grader ${i + 1}</b> ${esc(text)}</p>`).join(''))}
    ${Object.keys(methodNames)
      .filter((k) => c.plan === 'split' || !['F', 'G'].includes(k))
      .map((k) =>
        detail(
          names[k] + ' · ' + c.grades[k].map((g) => markNames[g.mark]).join(' / '),
          (c.answers[k] === null ? '<p>No completed answer.</p>' : raw(c.answers[k])) +
            c.grades[k]
              .map(
                (g, i) => `<p><b>Grader ${i + 1} · ${markNames[g.mark]}</b> ${esc(g.reason)}</p>`,
              )
              .join(''),
        ),
      )
      .join('')}
    ${detail(
      'What happened between readers and writers',
      `<p>D is the direct writer, G uses general readings and F uses focused readings. Numbers identify the readers. A separate reviewer assessed the process without seeing grades.</p><p>${esc(c.process.why)}</p>${Object.entries(
        c.process.reports,
      )
        .map(([tag, r]) => `<p><b>${names[tag]}</b> ${esc(r.why)}</p>`)
        .join('')}<p>${esc(c.process.assembly)}</p>`,
    )}
  </section>`;
}
function writingView(c, call) {
  const n = call.number,
    tag = call.tag,
    next = study.calls[n];
  const access =
    tag === 'plan'
      ? 'Only the goal and the instruction for writing two questions or declining.'
      : tag.length === 2
        ? tag[0] === 'F'
          ? 'The goal, selected originals and one planner question.'
          : 'The goal, selected originals and an instruction to consider the whole request.'
        : tag === 'D'
          ? 'The goal, selected originals and empty report slots.'
          : 'The goal, selected originals and any completed reports from this method.';
  $('#main').innerHTML =
    `<div class="row">${button('#summary', '← All requests')}<a href="http://127.0.0.1:47871/#relate-${c.id}/1/oz/answers">Earlier comparison · separate local viewer ↗</a></div>
    <section class="panel">
      ${label(c.id.toUpperCase() + ' · ' + family(c.id))}
      <h2>What the user sent</h2>
      ${c.request === c.goal ? raw(c.request) : detail('Complete incoming message', raw(c.request)) + detail('Goal recovered by the earlier reader', raw(c.goal))}
      ${c.sources.length ? detail('Earlier material · ' + c.sources.length + ' entries', c.sources.map(([kind, name, text], i) => label(i + 1 + ' · ' + kind + ' · ' + name) + raw(text)).join('')) : ''}
      ${detail('Exact excerpts reused from the earlier run', raw(c.originals))}
      <p>The new test starts after selection. ${c.plan === 'split' ? 'The model proposed two questions.' : 'Only the planner and the direct writer ran.'}</p>
      <div class="controls">${Object.entries(c.calls)
        .map(
          ([t, no]) =>
            `<a class="button" href="#call/${no}" ${n === no ? 'aria-current="step"' : ''}>${no} · ${names[t]}</a>`,
        )
        .join('')}</div>
    </section>
    <section class="panel" id="recording" data-run="call-${n}">
    <div class="row">${label('Call ' + n + ' of ' + study.calls.length + ' · ' + c.id.toUpperCase())}<button id="here">Note or question</button></div>
    <h1>${names[tag]}</h1>
    <strong>${esc(call.model)}</strong><p class="muted">${esc(call.time)} · 4,096 token window · ${num(call.tokens[0])} input · ${num(call.tokens[1])} output</p>
    <h2>What Qwen received</h2><p>${access} One user message. No attached files, tools or other chat turns.</p>
    ${detail('Exact user message', raw(call.prompt))}${wire('Request body', call.sent)}
    <p class="muted">The recording captures Ollama’s request body. Internal token IDs were unavailable.</p>
    <h2>What Qwen returned${call.status === 'length' ? ' · cut off' : ''}</h2>${raw(call.text)}${wire('Response body', call.received)}
    <h2>What changed</h2><p>${effect(c, call)} The runner saved a trace. No conversation, shared note or original changed.</p>
    <h2>What happened next</h2>
    <div class="controls">${n > 1 ? button('#call/' + (n - 1), '← Call ' + (n - 1)) : ''}
    ${next ? button('#call/' + (n + 1), 'Next · ' + next.case.toUpperCase() + ' · ' + names[next.tag] + ' →') : 'Last call. Offline replay and reviews followed.'}</div>
    </section>${writingAnswers(c)}`;
  current = 'call-' + n;
  $('#here').onclick = () => feedback(current);
}
async function writingRoute(page, key, ticket) {
  if (!['case', 'call'].includes(page)) {
    writingHome();
    window.scrollTo(0, 0);
    return;
  }
  const byCall = page === 'call',
    n = byCall ? Number(key) : study.cases.find((c) => c.id === key)?.calls.plan;
  const item = study.calls[n - 1];
  if (!item) throw Error('Unknown recording.');
  const [c, call] = await Promise.all([event('case-' + item.case), event('call-' + n)]);
  if (ticket !== serial) return;
  writingView(c, call);
  if (byCall) $('#recording').scrollIntoView();
  else window.scrollTo(0, 0);
}

const revisionMethods = {
  O: 'Ordinary Myrmia',
  A: 'Neighbors',
  P: 'All pairs',
  W: 'Whole input',
  W2: 'Whole repeat',
};
function stepTitle(r) {
  if (r.pair)
    return (
      (r.pair[1] === r.pair[0] + 1 ? 'Neighbors' : 'Distant pair') + ' · ' + r.pair.join(' and ')
    );
  return {
    extract: 'Locate the request',
    author: 'Check who is speaking',
    gather: 'Find evidence',
    connect: 'Connect the clues',
    work: revisionMethods[r.method] + ' answer',
  }[r.action];
}
function revisionHome() {
  const { calls, cases, totals } = study;
  $('#main').innerHTML =
    label('12 requests · ' + num(calls.length) + ' recorded calls') +
    `<h1>Did revising the answer help?</h1>
  <p class="lede">Qwen read two neighboring passages at a time and updated a draft. Then it revisited distant pairs. Only one answer passed after the first reading. It failed after a later edit.</p>
  <div class="controls">${button('#call/351', 'See the passing first pass')}${button('#call/389', 'Find where it went wrong')}${button('#call/444', 'Watch evidence disappear')}</div>
  <h2>Answers that passed</h2>
  <div class="grid writers">${Object.entries(revisionMethods)
    .map(
      ([k, title]) =>
        `<div class="score">${title}<strong class="big">${totals.complete[k]} / 12</strong><small>${totals.substance[k]} on substance</small></div>`,
    )
    .join('')}</div>
  <p>Both graders had to agree. The substance count includes answers with a presentation mistake only. Missing answers failed. ${study.valid ? '' : 'Some judgments are unresolved.'}</p>
  ${detail('How to read the comparison', '<p>Ordinary Myrmia selected excerpts for one writer. Neighbors and All pairs are two points in one new run. All three used 4,096 tokens per call. Whole input and its repeat gave the same model the entire request and all prior material in one message with 131,072 tokens. The primary whole call was designated in advance. Sometimes the repeat ran first.</p><p>All calls ran unattended. Reviews followed closure and replay. Twelve requests cannot establish equal quality.</p>')}
  <h2>Explore the requests</h2>
  <div class="list" id="items">${cases.map((c) => `<a href="#case/${c.id}"><b>${c.id.toUpperCase()}</b><span>${family(c.id)}${c.id === 'b3' ? ' · pasted' : ''} <small>Call ${c.first}</small></span><b class="pill">${c.missing.includes('A') ? 'Stopped on neighbors' : c.missing.includes('P') ? 'Stopped on distant pairs' : 'Both passes finished'}</b></a>`).join('')}</div>`;
}
function revisionEffect(r) {
  if (r.failure)
    return (
      (r.status === 'length'
        ? 'The retry also hit its limit. No partial text was accepted. '
        : r.edit
          ? 'The complete draft was saved in the trace. It was too long for the next reading. '
          : '') +
      'This run ended without publishing an answer. ' +
      esc(r.failure)
    );
  if (r.status === 'length')
    return 'This text was discarded. Myrmia retried the same message with more output space.';
  let description = {
    first: 'Myrmia saved the first draft.',
    replaced: 'This reply replaced the previous draft.',
    kept: 'The model asked to keep the draft. It stayed unchanged.',
    same: 'Qwen wrote out the same draft again. Its text stayed unchanged.',
  }[r.edit];
  if (!description)
    description = {
      gather: `The navigator recorded ${r.changes.anchor || 0} clues before its next call.`,
      connect: 'The navigator used this reply to rank possible excerpts for the writer.',
      work: 'Myrmia recorded the completed answer.',
      extract: 'Myrmia checked the proposed directions against the original text.',
      author: 'Myrmia used the verdict to decide whether to include the proposed instruction.',
    }[r.action];
  if (r.changes.adjacent)
    description += ' The first pass ended here. Myrmia saved this answer for comparison.';
  if (r.changes.task) description += ' Myrmia assembled the request for the next stage.';
  if (r.changes.result) description += ' It added the answer to this conversation only.';
  else if (r.edit)
    description += ' The next reading received this draft. Conversation history did not change.';
  return description;
}
function revisionAnswers(c) {
  const check = c.process;
  return `<section class="panel" id="answers"><h2>Which answers passed?</h2>
  <p>Two fresh AI graders saw the originals, a reference and replies in shuffled order. Each graded identical replies once. All reviews were added after the run.</p>
  ${Object.entries(revisionMethods)
    .map(([k, name]) => {
      const votes = c.grades[k];
      return detail(
        name + ' · ' + votes.map((x) => markNames[x.mark]).join(' / '),
        (c.answers[k] === null ? '<p>No completed answer.</p>' : raw(c.answers[k])) +
          votes.map((x, i) => `<p><b>Grader ${i + 1}</b> ${esc(x.reason)}</p>`).join(''),
      );
    })
    .join('')}
  ${detail('Reference and grader comments', json(c.reference) + c.comments.map((x) => `<p>${esc(x)}</p>`).join(''))}
  ${detail('How the draft changed', `<p>A separate reviewer checked the edits without seeing the grades.</p><p>${esc(check.support)}</p><p>${esc(check.changes)}</p>`)}
  </section>`;
}
function revisionView(c, r) {
  const n = r.number,
    next = study.calls[n],
    original = c.request;
  const links = Object.entries(c.calls)
    .map(([m, nums]) => button('#call/' + nums[0], revisionMethods[m] + ' · ' + nums[0]))
    .join('');
  const sequence = c.calls.P.map((no) => study.calls[no - 1]);
  const later = sequence.find(
    (x) => x.number > n && (x.edit === 'first' || x.edit === 'replaced' || x.failure),
  );
  const jump =
    r.pair && later && later.number > n + 1
      ? button(
          '#call/' + later.number,
          (later.failure ? 'Jump to stop · ' : 'Next change · ') + later.number,
        )
      : '';
  const transitions = sequence
    .filter((x) => x.pair)
    .map(
      (x) =>
        `<a href="#call/${x.number}" class="button" ${n === x.number ? 'aria-current="step"' : ''}>${x.number} · ${x.pair.join('+')} · ${x.failure ? 'Stopped' : x.status === 'length' ? 'Cut off' : x.edit === 'kept' || x.edit === 'same' ? 'Same' : 'New'}</a>`,
    )
    .join('');
  const checkpoint = c.adjacent
    ? button('#call/' + c.adjacent, 'Neighbors finished · ' + c.adjacent)
    : '';
  const back = n > 1 ? button('#call/' + (n - 1), '← Call ' + (n - 1)) : '';
  const ahead = next
    ? button('#call/' + (n + 1), 'Next · ' + (n + 1) + ' · ' + stepTitle(next) + ' →')
    : 'Last call in the study.';
  $('#main').innerHTML =
    `<div class="row">${button('#summary', '← All requests')}${label(c.id.toUpperCase() + ' · ' + family(c.id))}</div>
   <section id="original" class="panel" data-case="${c.id}"><h2>What the user sent</h2>
    ${c.stream ? detail('Complete pasted message', raw(original)) : raw(original)}
    ${c.sources.length ? detail('Original entries · ' + c.sources.length, c.sources.map(([kind, name, text], i) => label(i + 1 + ' · ' + kind + ' · ' + name) + raw(text)).join('')) : ''}
    <h2>Where to start</h2><div class="controls">${links}</div>
    <div class="controls">${checkpoint}${button('#call/' + c.calls.P.at(-1), 'Last pair · ' + c.calls.P.at(-1))}<button id="reviews">Answers and grades ↓</button></div>
    ${detail('Jump to a revision', '<p>Call number · passage numbers · change to the draft</p><div class="controls">' + transitions + '</div>')}
   </section>
   <section id="recording" class="panel" data-run="call-${n}">
    <div class="row">${label(c.id.toUpperCase() + ' · ' + revisionMethods[r.method] + ' · Call ' + n + ' of ' + study.calls.length)}<button id="here">Note or question</button></div>
    <h1>${stepTitle(r)}</h1>
    <b>${esc(r.model)}</b><p class="muted">${esc(r.time)} · ${num(r.window)} token window · ${num(r.tokens[0])} in · ${num(r.tokens[1])} of ${num(r.limit)} out</p>
    <div class="controls"><button id="up">User request ↑</button>${back}${ahead}${jump}</div>
    <h2>What Qwen received</h2>
    <p>One message. No tools or other chat turns. ${r.pair ? (c.stream ? 'The recovered request' : 'The current request') + ', two original passages out of ' + r.total + (r.before === null ? ' and no earlier draft.' : ' and the current draft.') : r.method.startsWith('W') ? 'All entries and the entire request.' : ''}</p>
    ${r.pair ? (c.stream ? detail('Recovered request', raw(r.goal)) : '') + r.originals.map((part, i) => detail('Original passage ' + r.pair[i], raw(part))).join('') : ''}
    ${r.before !== null && r.before !== undefined ? detail('Draft going in', raw(r.before)) : ''}
    ${detail('Exact user message', raw(r.prompt))}${wire('Request body', r.sent)}
    <h2>What Qwen returned${r.status === 'length' ? ' · cut off' : ''}</h2>${raw(r.text)}${wire('Response body', r.received)}
    <h2>What changed</h2><p>${revisionEffect(r)}</p>
    ${r.initial.length ? detail('Stored before this first call', json(r.initial)) : ''}
    ${r.records.length ? detail('Records after this call', json(r.records)) : ''}
    <p class="muted">The two revision passes shared one draft. The ordinary run and both whole runs used separate histories. Reviews and visitor notes were separate.</p>
    <div class="controls">${back}${ahead}</div>
   </section>${revisionAnswers(c)}`;
  current = 'call-' + n;
  $('#here').onclick = () => feedback(current);
  $('#up').onclick = () => $('#original').scrollIntoView();
  $('#reviews').onclick = () => $('#answers').scrollIntoView();
}
async function revisionRoute(page, key, ticket) {
  if (!['case', 'call'].includes(page)) {
    revisionHome();
    window.scrollTo(0, 0);
    return;
  }
  const n = page === 'call' ? Number(key) : study.cases.find((c) => c.id === key)?.first;
  const item = study.calls[n - 1];
  if (!item) throw Error('Unknown call.');
  const [c, r] = await Promise.all([event('case-' + item.case), event('call-' + n)]);
  if (ticket !== serial) return;
  revisionView(c, r);
  if (page === 'call') $('#recording').scrollIntoView();
  else window.scrollTo(0, 0);
}

const writers = {
  D: 'Repeat writer',
  I: 'All matches',
  N: 'Matches + notes',
  X: 'Wider excerpts',
  O: 'Earlier Myrmia',
  W: 'Whole input',
  W2: 'Whole repeat',
};
const earlierLink = (n, title) =>
  `<a href="http://127.0.0.1:47876/#call/${n}" target="_blank" rel="noopener">${esc(title)} · ${n} ↗</a>`;
function handoffHome() {
  const cards = (which, methods) =>
    `<div class="grid">${methods
      .split(' ')
      .map(
        (k) =>
          `<div class="score"><b>${writers[k]}</b><strong class="big">${study.totals[which].substance[k]} / 12</strong><small>${study.totals[which].complete[k]} met every requirement</small></div>`,
      )
      .join('')}</div>`;
  $('#main').innerHTML =
    label('12 requests · ' + study.calls.length + ' new calls including retries') +
    `<h1>What reached the writer?</h1>
 <p class="lede">The original writer saw complete matches for 167 of 200 observations that readers located. We kept the same reading and tested what happened when the writer saw all 200.</p>
 <div class="controls">${button('#call/1', 'Step through the calls →')}${button('#call/46', 'A filename without its source')}${button('#call/39', 'Same prompt, different result')}</div>
 <h2>Correct on substance</h2>
 ${cards('primary', 'D I N X')}
 <p>Each new writer saw the same assignment. The first repeated the original prompt. The others got every located phrase, the same phrases with the reader’s interpretations, or more surrounding text in place of notes.</p>
 <h2>Earlier answers, graded alongside them</h2>
 ${cards('primary', 'O W W2')}
 <p>All seven used the same Qwen model. The short calls used a 4,096-token window. Both whole readings used 131,072. Each answer needed two positive reviews. The new reviews split on one paper that passed earlier, reducing each whole score by one. These are development examples.</p>
 ${detail('Retries and the 1,024-token comparison', `<p>Earlier and repeated ordinary answers matched exactly on ${study.identical['O-D'].length} requests. Whole answers matched on ${study.identical['W-W2'].length}. A length cutoff can trigger a longer retry. This count excludes any path that requested over 1,024 output tokens, including earlier reading steps.</p>${cards('limited', 'D I N X')}${cards('limited', 'O W W2')}`)}
 <h2>Choose a request</h2><p>Each page links to the original user message, reader calls, writer inputs and grades. The counts below refer to observations with no whole match in the ordinary excerpts.</p>
 <div class="list" id="items">${study.cases.map((c) => `<a href="#case/${c.id}"><b>${c.id.toUpperCase()}</b><span>${family(c.id)}${c.id === 'b3' ? ' · pasted' : ''}<small>Starts at call ${c.first}</small></span><b class="pill">${c.lost} of ${c.located} absent</b></a>`).join('')}</div>`;
}
function findingList(c, r) {
  const entries = c.findings.map((f, i) => {
    const visible = f.locations.filter((m) => m.seen.includes(r.method)).length;
    const originally = f.locations.some((m) => m.seen.includes('D'));
    const state = !f.locations.length
      ? 'No match'
      : !originally
        ? 'Absent in ordinary'
        : 'Seen in ordinary';
    const title = i + 1 + ' · ' + state + ' · ' + f.quote.slice(0, 88);
    const words = f.locations
      .map(
        (m) =>
          label(
            'Entry ' +
              m.ordinal +
              ' · ' +
              m.kind +
              ' · ' +
              m.name +
              ' · bytes ' +
              m.start +
              ' to ' +
              m.end +
              ' (end excluded)',
          ) +
          raw(m.text) +
          `<p>Complete span shown to ${m.seen.map((k) => writers[k]).join(', ')}.</p>`,
      )
      .join('');
    return {
      state,
      body: detail(
        title,
        `<p>${earlierLink(f.reader, 'Open original reader call')}</p>${label('Reader’s quote · ' + f.strength)}${raw(f.quote)}${label('Reader’s interpretation · may be wrong')}${raw(f.relation)}<p>${f.locations.length ? visible + ' of ' + f.locations.length + ' possible locations in this writer’s excerpts.' : 'No support located within this reading.'} ${r.method === 'N' && f.locations.length ? 'This writer also received the interpretation.' : 'This writer did not receive the interpretation as a note.'}</p>${words}`,
      ),
    };
  });
  return ['Absent in ordinary', 'No match', 'Seen in ordinary']
    .map((state) => {
      const items = entries.filter((x) => x.state === state);
      return items.length
        ? detail(state + ' · ' + items.length, items.map((x) => x.body).join(''))
        : '';
    })
    .join('');
}
function laterMatches(c) {
  if (!c.later?.length) return '';
  return detail(
    'After the run · look for note wording in other entries',
    '<p>This separate lookup ran when the report opened. It looks for distinct phrases and identifiers in other entries the same reader saw. The writers did not use this lookup. A match can be coincidental.</p>' +
      c.later
        .map((m) => {
          const f = c.findings[m.position - 1];
          return detail(
            'Finding ' + m.position + ' → entry ' + m.entry + ' · ' + m.words.slice(0, 85),
            label('Earlier reader’s note') +
              raw(f.relation) +
              label(
                'Original entry ' +
                  m.entry +
                  ' · match at bytes ' +
                  m.start +
                  ' to ' +
                  m.end +
                  ' (end excluded)',
              ) +
              `<pre class="later"><span>${esc(m.left)}<mark>${esc(m.words)}</mark>${esc(m.right)}</span></pre><p>${earlierLink(f.reader, 'Open the earlier reading')}</p>`,
          );
        })
        .join(''),
  );
}
function handoffGrades(c) {
  return `<section id="answers" class="panel"><h2>Answers and independent reviews</h2><p>After the run, two fresh AI reviewers read the full originals and independently graded anonymous answers. Identical replies appeared once per reviewer.</p>
 ${Object.entries(writers)
   .map(([k, title]) => {
     const votes = c.grades[k],
       old = c.historical[k],
       cut = study.over.includes(c.id + '-' + k);
     return detail(
       title + ' · ' + votes.map((v) => markNames[v.mark]).join(' / '),
       (cut ? '<p>Excluded under the 1,024-token ceiling.</p>' : '') +
         (c.answers[k] === null ? '<p>No completed answer.</p>' : raw(c.answers[k])) +
         votes.map((v, i) => `<p><b>Reviewer ${i + 1}</b> ${esc(v.reason)}</p>`).join('') +
         (old
           ? `<p>Earlier votes · ${old
               .split('')
               .map((m) => markNames[m])
               .join(' / ')}</p>${earlierLink(c.earlier[k].at(-1), 'Earlier writer call')}`
           : ''),
     );
   })
   .join('')}
 ${detail('Reference and reviewer comments', json(c.reference) + c.comments.map((x) => `<p>${esc(x)}</p>`).join(''))}
 ${detail(
   'Separate check of sources and changes',
   `<p>${esc(c.process.support)}</p><p>${esc(c.process.changes)}</p>` +
     Object.entries(c.process.basis)
       .map(([k, x]) => `<p><b>${writers[k]}</b> ${esc(x)}</p>`)
       .join(''),
 )}
 </section>`;
}
function handoffView(c, r) {
  const n = r.number,
    retry = r.effect === null,
    next = study.calls[n],
    calls = c.calls[r.method];
  const nav =
    (n > 1 ? button('#call/' + (n - 1), '← Previous') : '') +
    (next
      ? button('#call/' + (n + 1), (retry ? 'Retry' : 'Next call') + ' · ' + (n + 1) + ' →')
      : button('#summary', 'Finish'));
  const controls = Object.keys(c.calls)
    .map((k) => button('#call/' + c.calls[k][0], writers[k] + ' · ' + c.calls[k][0]))
    .join('');
  const description = {
    D: 'The exact prompt from the ordinary writer.',
    I: 'Every located phrase and nearby words from the originals.',
    N: 'The same excerpts as All matches, plus fallible reader notes.',
    X: 'All matches with space for more surrounding original text.',
  };
  $('#main').innerHTML =
    `<div class="row">${button('#summary', '← All requests')}${label(c.id.toUpperCase() + ' · ' + family(c.id))}</div>
 <section id="original" class="panel" data-case="${c.id}">
 <h2>What the user sent</h2>${c.stream ? detail('Full pasted request', raw(c.request)) : raw(c.request)}
 ${c.sources.length ? detail('Original entries · ' + c.sources.length, c.sources.map(([kind, name, text], i) => label(i + 1 + ' · ' + kind + ' · ' + name) + raw(text)).join('')) : ''}
 <p>${earlierLink(c.earlier.O[0], 'See the earlier reading from its first call')}</p>
 <h2>Compare writers</h2><div class="controls">${controls}</div></section>
 <section class="panel" id="recording" data-run="call-${n}">
 <div class="row">${label(c.id.toUpperCase() + ' · Call ' + n + ' of ' + study.calls.length)}<button id="here">Note or question</button></div>
 <h1>${writers[r.method]}${n === calls[0] ? '' : ' · retry'}</h1>
 <b>${esc(r.model)}</b><p class="muted">${esc(r.time)} · ${num(r.window)} token window · ${num(r.tokens[0])} in · ${num(r.tokens[1])} of ${num(r.limit)} out</p>
 <div class="controls"><button id="up">Request and writers ↑</button><button id="reviews">Answers and grades ↓</button>${nav}</div>
 <h2>What Qwen received</h2><p>${description[r.method]} One message, no tools, no access to the notebook or other answers.</p>
 ${c.stream ? detail('Directions recovered by the earlier reading', raw(c.goal)) : ''}
 ${detail('Exact user message to Qwen', raw(r.prompt))}${wire('Request body', r.sent)}
 <h2>What Qwen returned${r.status === 'length' ? ' · cut off' : ''}</h2>${raw(r.text)}${wire('Response body', r.received)}
 <h2>What changed</h2><p>${retry ? 'Myrmia discarded this draft and sent the identical prompt again with a larger allowance.' : r.effect.action === 'result' ? 'The experiment saved this answer for review.' : 'The experiment recorded a failed answer.'} No conversation entry changed. The other writers received no part of this reply.</p>
 ${detail('Records for this attempt', json({ error: r.error, after: r.effect }))}
 <div class="controls">${nav}</div></section>
 <section id="observations" class="panel"><h2>Trace the evidence</h2>
 <p>The notebook was rebuilt from the earlier reading after it closed. Open any finding to compare the reader’s words with the originals. A matching phrase does not verify its meaning.</p>
 ${findingList(c, r)}
 ${detail('History and notebook addresses, then writer excerpts', json(c.roots) + json(c.ranges[r.method]))}
 </section><section id="later">${laterMatches(c)}</section>${handoffGrades(c)}`;
  current = 'call-' + n;
  $('#here').onclick = () => feedback(current);
  $('#up').onclick = () => $('#original').scrollIntoView();
  $('#reviews').onclick = () => $('#answers').scrollIntoView();
}
async function handoffRoute(page, key, ticket) {
  if (!['case', 'call'].includes(page)) {
    handoffHome();
    window.scrollTo(0, 0);
    return;
  }
  const n = page === 'call' ? Number(key) : study.cases.find((c) => c.id === key)?.first;
  const item = study.calls[n - 1];
  if (!item) throw Error('Unknown call.');
  const [c, r] = await Promise.all([event('case-' + item.case), event('call-' + n)]);
  if (ticket !== serial) return;
  handoffView(c, r);
  if (page === 'call') $('#recording').scrollIntoView();
  else window.scrollTo(0, 0);
}

// This page is derived only from the closed smaller-piece study.
const deepMethods = {
  W: 'Whole input',
  O: 'Ordinary Myrmia',
  S: 'Smaller pieces',
  U: 'Earlier whole',
  V: 'Earlier whole repeat',
  B: 'Earlier ordinary',
};
const freshNames = {
  U: 'Whole · U',
  V: 'Whole · V',
  W: 'Whole · W',
  B: 'Myrmia · B',
  O: 'Myrmia · O',
};
function attemptName(key) {
  return (study.kind === 'fresh' ? freshNames : deepMethods)[key];
}

function freshHome() {
  const p = study.score.primary;
  const valid = !!p.tables;
  const percent = (v) => (100 * v).toFixed(1) + '%';
  function show(metric, title) {
    const row = p.tables.all.scores[metric];
    const avg = (methods) =>
      percent([...methods].reduce((total, m) => total + row.rates[m], 0) / methods.length);
    return (
      '<div class="score">Myrmia · ' +
      title +
      '<strong class="big">' +
      avg('BO') +
      '</strong><small>Whole input ' +
      avg('UVW') +
      '</small></div>'
    );
  }
  $('#main').innerHTML =
    label('20 requests · ' + num(study.calls.length) + ' recorded calls') +
    '<h1>What survived the shorter window?</h1>' +
    '<p class="lede">The same Qwen received each request five times. Myrmia read it twice in 4,096-token steps. Three other attempts received everything at once.</p>' +
    (valid
      ? '<div class="grid smaller">' +
        show('parts', 'Required parts') +
        show('complete', 'Complete answers') +
        show('substance', 'Correct substance') +
        '</div>' +
        '<p>Each request counts equally. Two independent AI reviewers had to agree. These averages describe a small diagnostic sample.</p>' +
        detail(
          'How to read the comparison',
          '<p>Each part is a separate requirement. Correct substance allows a presentation mistake. A factual error can fail the answer even when it passed each listed requirement. Both short attempts missing a part that two whole attempts got right is a reason to look closer. Repeated replies can differ at the same settings.</p>' +
            json(study.score),
        )
      : '<p>Reviewers could not grade ' +
        esc(p.ungradable.join(', ').toUpperCase()) +
        '. The comparison is withheld.</p>') +
    '<h2>Start with a request</h2><p>Each row shows complete answers from Myrmia and the whole input. Conversations are authored examples.</p><div id="items" class="list">' +
    study.cases
      .map((c) => {
        const full = p.passes?.[c.id].complete || '';
        const hits = (ms) => [...ms].filter((m) => full.includes(m)).length;
        return `<a href="#case/${c.id}"><b>${c.id.toUpperCase()}</b><span>${family(c.id)}${c.stream && c.id.startsWith('b') ? ' · single paste' : ''}<small>${num(c.tokens)} tokens with the whole input</small></span><b class="pill">${valid ? hits('BO') + '/2 · ' + hits('UVW') + '/3' : 'Open'}</b></a>`;
      })
      .join('') +
    '</div>';
}

function reviewedCalls(c, m, text) {
  const mentioned = new Set(
    [...text.matchAll(/(?:call\s*#?|#)([0-9]+)/gi)].map((hit) => Number(hit[1])),
  );
  const found = c.calls[m].filter((no) => mentioned.has(no));
  return (
    '<p>' + esc(text) + '</p>' + found.map((no) => button('#call/' + no, 'Call ' + no)).join(' ')
  );
}
function freshAnswers(c) {
  const names = c.reference.parts.map((v) => (typeof v === 'string' ? v : v.requirement));
  const link = (m) => {
    const end = c.calls[m].at(-1);
    return button(
      '#call/' + end,
      (study.calls[end - 1].action === 'work' ? 'Writer' : 'Last step') + ' · ' + end,
    );
  };
  const methods = Object.keys(c.calls);
  const answers = methods
    .map((m) => {
      const pair = c.grades[m],
        reading = c.process[m];
      const why = pair
        .map((v, i) => '<p><b>Reviewer ' + (i + 1) + '</b> ' + esc(v.reason) + '</p>')
        .join('');
      const notes = reading
        ? '<h3>What reached the writer?</h3>' +
          ['request', 'selection', 'use'].map((key) => reviewedCalls(c, m, reading[key])).join('')
        : '';
      return detail(
        attemptName(m) + ' · ' + pair.map((v) => markNames[v.mark]).join(' / '),
        link(m) +
          (c.answers[m] === null ? '<p>No completed answer.</p>' : raw(c.answers[m])) +
          why +
          notes,
      );
    })
    .join('');
  const parts = names
    .map((title, i) =>
      detail(
        'Part ' + (i + 1) + ' · ' + title,
        methods
          .map((m) => {
            const pair = c.grades[m].map(
              (v) => ({ P: 'Passed', F: 'Failed', A: 'Ungradable' })[v.parts[i]],
            );
            const available = c.process[m]?.support[i];
            const suffix = available
              ? ' · ' +
                { Y: 'Evidence present', N: 'Missing evidence or directions', U: 'Uncertain' }[
                  available
                ]
              : '';
            return (
              '<p><b>' + attemptName(m) + '</b> · ' + pair.join(' / ') + suffix + '</p>' + link(m)
            );
          })
          .join(''),
      ),
    )
    .join('');
  return (
    '<section id="answers" class="panel"><h2>After the run</h2><p>Two reviewers assessed the anonymous replies. A separate reader checked the calls without their grades.</p><p>' +
    esc(c.process.summary) +
    '</p>' +
    '<h3>Replies and comments</h3>' +
    answers +
    '<h3>Compare one requirement</h3>' +
    parts +
    detail(
      'Reference and comments',
      json(c.reference) + c.comments.map((v) => '<p>' + esc(v) + '</p>').join(''),
    ) +
    '</section>'
  );
}

function freshEffect(c, r) {
  if (r.failure) return 'This attempt ended without an answer. ' + esc(r.failure);
  if (r.retry) return deepEffects(c, r);
  if (r.action === 'checklist')
    return r.changes.skip_notes
      ? 'The checklist stayed out of the final message.'
      : 'Myrmia added this checklist to the writer’s message.';
  if (r.error) return esc(r.error) + ' The records below show how the reader continued.';
  if (r.changes.invalid)
    return 'The reader rejected this reply as invalid. It remains in the recording.';
  if (r.action === 'work') {
    const after = c.records[r.number];
    const saved = after.find((e) => e.action === 'result');
    const change = after.find((e) => e.action === 'append' && e.kind === 'response');
    if (!saved || !change) return 'There is no completed response append in these records.';
    const trim = saved.text === r.text ? '' : ' Myrmia removed outer whitespace before saving.';
    return (
      'Myrmia saved ' +
      num(change.size) +
      ' bytes in this conversation only.' +
      trim +
      ' No other attempt received the answer.'
    );
  }
  return deepEffects(c, r);
}

function deepStep(r) {
  if (r.action === 'checklist') return 'Prepare a checklist';
  if (r.action === 'work') return attemptName(r.method) + ' answer';
  if (r.action === 'gather') return 'Read ' + r.path.slice(5);
  if (r.action === 'prioritize') return 'Retry with clue numbers';
  if (r.action === 'connect') return 'Compare ' + r.path.slice(8);
  return stepTitle(r);
}
const partLabels = {
  P: 'Pass',
  M: 'Incomplete',
  X: 'Contradiction',
  U: 'Unclear',
  Y: 'Yes',
  N: 'No',
};
function partEvidence(record, method, index) {
  const reviewers = record.checks[method];
  if (!reviewers) return '';
  return ['1', '2']
    .map((id) => {
      const review = reviewers[id][index];
      const quote = (q) => {
        const positions = record.locations[method][q]
          .map(
            (p) =>
              `Entry ${p.entry} · ${esc(p.kind)} · ${esc(p.name)} · bytes ${p.start}–${p.end - 1} · message byte ${p.message}`,
          )
          .join('<br>');
        return raw(q) + '<small>' + positions + '</small>';
      };
      const [d, directions] = review.request;
      const [e, evidence] = review.evidence;
      return detail(
        `Input reader ${id} · Instructions ${partLabels[d]} · Evidence ${partLabels[e]}`,
        `<p>${esc(review.reason)}</p>` +
          (directions.length ? label('Request') + directions.map(quote).join('') : '') +
          (evidence.length ? label('Evidence') + evidence.map(quote).join('') : ''),
      );
    })
    .join('');
}
function partsView(tag, record) {
  const show = (m, j) => {
    const number = record.calls[m];
    const marks = ['1', '2'].map((i) => record.marks[m][i][j]);
    const go = 'UVB'.includes(m) ? 'http://127.0.0.1:47876/' : '';
    return detail(
      deepMethods[m] + ' · ' + marks.map(([v]) => partLabels[v]).join(' / '),
      button(go + '#call/' + number, 'Writer call ' + number) +
        (record.answers[m] === null
          ? '<p>No completed reply.</p>'
          : detail('Full reply', raw(record.answers[m]))) +
        marks.map(([, why], i) => `<p><b>Answer reader ${i + 1}</b> ${esc(why)}</p>`).join('') +
        partEvidence(record, m, j),
    );
  };
  $('#main').innerHTML =
    button('#summary', '← Study') +
    `<h1>${tag.toUpperCase()} · What came through?</h1>
    <p>Compare three whole-input answers and two ordinary Myrmia attempts. The smaller-piece experiment is separate. Two AI readers checked each answer against the originals after the run. Two others checked each short writer’s input without seeing the answers.</p>
    <p>Open a row for both grades and the reply. Follow the writer call to see the exact message, leave a note or ask a question. Each quote lists UTF-8 byte positions in the original entry and writer message, counting from zero. Earlier grades are unchanged.</p>
    <div class="controls">${button('#case/' + tag, 'Original request and recordings')}${study.parts.map((id) => button('#parts/' + id, id.toUpperCase())).join('')}</div>
    <section id="parts" data-case="${tag}">${record.parts
      .map(
        (part, j) =>
          `<section class="panel">${label('Part ' + (j + 1))}<p>${esc(part)}</p>${[...'UVWBO'].map((m) => show(m, j)).join('')}</section>`,
      )
      .join('')}</section>`;
  window.scrollTo(0, 0);
}

function deepHome() {
  const { cases, calls, totals } = study;
  $('#main').innerHTML =
    label(`12 requests · ${calls.length} recorded calls`) +
    `<h1>Did rereading smaller pieces help?</h1>
   <p class="lede">A reader can report six observations at once. When it filled all six slots, Myrmia kept the notes and asked Qwen to read each half separately. The writer still had just one window.</p>
   <div class="controls">${button('#call/1', 'Start at call 1')}${button('#call/246', 'Open a reading that split')}${button('#call/275', 'See what reached the writer')}${study.parts ? button('#parts/h2', 'Check each part of an answer') : ''}</div>
   <h2>Answers that passed</h2>
   <div class="grid smaller">${['W', 'O', 'S'].map((m) => `<div class="score">${deepMethods[m]}<strong class="big">${totals.complete[m]} / 12</strong><small>${totals.substance[m]} on substance</small></div>`).join('')}</div>
   <p>Each score requires two independent reviewers to agree. Substance allows a presentation error. ${study.valid ? '' : 'Some grades are unresolved.'} ${study.advance ? 'The reader qualified for further testing.' : 'The reader missed the requirements for further testing.'} These are development examples.</p>
   ${detail(
     'What was compared',
     `<p>All three runs started at the original request, with separate histories. The same Qwen model had 131,072 tokens for whole input or 4,096 for Myrmia. Nothing was changed during the run. Reviewers saw the originals and shuffled answers only after the recordings were closed and replayed. They also graded three older answers.</p>
   <p>Each row gives complete passes and then substantive passes out of 12. The second pair excludes attempts requesting over 1,024 output tokens on any call. Each grade is from this review round.</p>
   ${Object.entries(deepMethods)
     .map(
       ([m, name]) =>
         `<p><b>${name}</b> · all ${totals.complete[m]} / ${totals.substance[m]} · limited ${study.limited.complete[m]} / ${study.limited.substance[m]}</p>`,
     )
     .join('')}
   <p>${study.over.length ? 'Excluded runs (W whole, O ordinary, S smaller pieces, U and V earlier whole, B earlier ordinary) ' + esc(study.over.join(', ')) + '.' : 'No runs were excluded.'}</p>
   <p>On nine requests with 112 previously marked passages, complete passages in the writer’s input went from ${study.coverage.O} to ${study.coverage.S}. Matching a passage says nothing about using it correctly.</p>
   <p>The first requests for all ${study.matched} top-level readings were byte-for-byte identical in the two Myrmia runs. The replies differed on ${study.changed}. This variability also changes what the writer gets. <a href="#call/246">Compare one pair</a>.</p>`,
   )}
   <h2>Choose a request</h2><div id="items" class="list">${cases.map((c) => `<a href="#case/${c.id}"><b>${c.id.toUpperCase()}</b><span>${family(c.id)}${c.id === 'b3' ? ' · pasted' : ''}<small>${c.splits} splits · ${c.children} extra readings</small></span><b class="pill">Call ${c.first}</b></a>`).join('')}</div>`;
}
function deepRange(c, ref) {
  const original = ref.ordinal > c.sources.length ? c.request : c.sources[ref.ordinal - 1][2];
  const text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(
    new TextEncoder().encode(original).slice(ref.start, ref.end),
  );
  return label(`${ref.ordinal} · ${ref.name} · bytes ${ref.start}–${ref.end - 1}`) + raw(text);
}
function deepEffects(c, r) {
  const d = r.decision;
  if (r.retry)
    return 'Myrmia discarded this attempt and sent the same message again with a higher output limit.';
  if (r.error && !d) return esc(r.error) + ' The next call shows how Myrmia continued.';
  if (r.action === 'gather') {
    const count = r.observations.length;
    let why = 'Ordinary Myrmia made no smaller readings.';
    if (d) {
      why = {
        full: 'All six slots filled.',
        complete: 'The reader left slots open.',
        invalid: 'The reply was malformed.',
        empty: 'The list was empty.',
        incomplete: 'This attempt ended without a complete reply.',
        oversize: 'The prompt exceeded the available space.',
      }[d.reason];
      why += d.split
        ? ' Myrmia divided this group. Each child received original text and the assignment, without the parent’s notes.'
        : d.leaf === 'small'
          ? ` This piece was at the stopping size (${d.tokens} tokens including labels).`
          : d.leaf === 'indivisible'
            ? ' Myrmia could not safely divide the material.'
            : ' Myrmia stopped here.';
    }
    return `The notebook gained ${count} observations. ${why} Conversation history stayed the same.`;
  }
  if (r.action === 'prioritize')
    return 'Myrmia used the returned numbers to prioritize original passages. No new user or assistant turn was stored.';
  if (r.action === 'connect') {
    if (/^\s*\[\s*\]\s*$/.test(r.text))
      return 'Qwen returned an empty list. These clues stayed unranked. Direct clues could still reach the writer.';
    return 'Qwen proposed links. Myrmia checked the clue numbers against this group. The final writer step shows which excerpts were selected.';
  }
  return revisionEffect(r);
}
function deepEvidence(c, r) {
  const trace = c.paths[r.method];
  if (!trace) return '';
  if (r.action === 'gather') {
    return r.observations
      .map((e, i) =>
        detail(
          `Observation ${i + 1} · ${e.matches.length} usable locations`,
          raw(e.quote) + raw(e.relation) + e.matches.map((x) => deepRange(c, x)).join(''),
        ),
      )
      .join('');
  }
  if (r.action !== 'work') return '';
  const links = trace.links
    .map((e) => {
      const origin = trace.lineage.find((t) => JSON.stringify(t.ref) === JSON.stringify(e.parent));
      const getLink = (src, name) =>
        src
          ? button('#call/' + trace.calls[src[0]].at(-1), `${name} · ${src[0]} · row ${src[1]}`)
          : '';
      return detail(
        `${e.ref.ordinal} · ${e.via}`,
        deepRange(c, e.ref) +
          (origin
            ? `<div class="controls">${getLink(origin.clue, 'Clue')}${getLink(origin.hint, 'Hint')}</div>`
            : ''),
      );
    })
    .join('');
  return (
    detail(
      `Recorded selection links · ${trace.links.length}`,
      `<p>Each entry shows the selected text. A matched location can have both a clue and a separate search hint. A supplied phrase can also be a search term. A link alone does not show why the model answered as it did.</p>${links}`,
    ) +
    (!trace.redundant
      ? ''
      : detail(
          'Other routes found during offline replay',
          `<p>${trace.redundant.length} later candidates were already covered when the navigator tried to include them. The data below were collected after the run.</p>` +
            json(trace.redundant),
        ))
  );
}
function deepAnswers(c) {
  const review = c.process;
  return `<section id="answers" class="panel"><h2>Answers and grades</h2>
 <p>Two independent AI reviewers graded shuffled replies after the study. A separate reviewer checked the readings. The text below was never sent to the writers.</p>
 ${Object.entries(deepMethods)
   .map(([m, name]) =>
     detail(
       name + ' · ' + c.grades[m].map((x) => markNames[x.mark]).join(' / '),
       (c.calls[m]
         ? button('#call/' + c.calls[m].at(-1), 'Open writer · ' + c.calls[m].at(-1))
         : button('http://127.0.0.1:47876/#case/' + c.id, 'Earlier recording')) +
         (c.answers[m] === null ? '<p>No completed answer.</p>' : raw(c.answers[m])) +
         c.grades[m].map((x, i) => `<p><b>Grader ${i + 1}</b> ${esc(x.reason)}</p>`).join(''),
     ),
   )
   .join('')}
 ${detail('Reference and grader comments', json(c.reference) + c.comments.map((x) => `<p>${esc(x)}</p>`).join(''))}
 ${detail('After the run · what reached the writer?', `<p>${esc(review.support)}</p><p>${esc(review.changes)}</p><p>${esc(review.basis)}</p>` + (review.trace ? json(review.trace) : ''))}
 </section>`;
}

function deepView(c, r) {
  const n = r.number,
    next = study.calls[n];
  const back = n > 1 ? button('#call/' + (n - 1), '← Call ' + (n - 1)) : '';
  const boundary =
    study.kind === 'fresh' && next && (next.method !== r.method || next.case !== r.case);
  const ahead = next
    ? button(
        '#call/' + next.number,
        `Next · ${next.number} · ${deepStep(next)}${boundary ? ' · Fresh start · ' + next.case.toUpperCase() + ' · ' + attemptName(next.method) : ''} →`,
      )
    : 'Last call in the study.';
  const paths = Object.entries(c.calls)
    .map(([m, nums]) => button('#call/' + nums[0], attemptName(m) + ' · ' + nums[0]))
    .join('');
  const nav = c.calls[r.method]
    .map(
      (no) =>
        `<a class="button" href="#call/${no}" ${no === n ? 'aria-current="step"' : ''}>${no} · ${esc(deepStep(study.calls[no - 1]))}</a>`,
    )
    .join('');
  const writer = c.calls[r.method].at(-1);
  const route =
    (r.parent ? button('#call/' + r.parent, 'Parent · ' + r.parent) : '') +
    (r.children || [])
      .map((no, i) => button('#call/' + no, 'Part ' + (i + 1) + ' · ' + no))
      .join('') +
    (writer !== n
      ? button(
          '#call/' + writer,
          (study.calls[writer - 1].action === 'work' ? 'Final writer · ' : 'Final call · ') +
            writer,
        )
      : '');
  const data = c.records[n];
  $('#main').innerHTML =
    `<div class="row">${button('#summary', '← All requests')}${label(c.id.toUpperCase() + ' · ' + family(c.id))}</div>
 <section id="original" class="panel" data-case="${c.id}"><h2>What the user sent</h2>
 ${c.stream ? detail('Complete pasted message', raw(c.request)) : raw(c.request)}
 ${c.sources.length ? detail('Original entries · ' + c.sources.length, c.sources.map(([kind, name, text], i) => label(i + 1 + ' · ' + kind + ' · ' + name) + raw(text)).join('')) : ''}
 <h2>Choose a run</h2><div class="controls">${paths}<button id="reviews">Answers and grades ↓</button>${study.parts ? button('#parts/' + c.id, 'Review by part') : ''}</div>
 <p>Each run started from scratch. Calls are numbered in the order they happened.</p></section>
 <section id="recording" class="panel" data-run="call-${n}">
 <div class="row">${label(`${c.id.toUpperCase()} · ${attemptName(r.method)} · Call ${n} of ${study.calls.length}`)}<button id="here">Note or question</button></div>
 <h1>${esc(deepStep(r))}</h1>
 <b>${esc(r.model)}</b><p class="muted">${esc(r.time)} · ${num(r.window)} token window · ${num(r.tokens[0])} in · ${num(r.tokens[1])} of ${num(r.limit)} out</p>
 <div class="controls"><button id="up">User request ↑</button>${back}${ahead}</div>
 <div class="controls">${route}</div>
 ${detail('Every call in this run', '<div class="controls">' + nav + '</div>')}
 <h2>What Qwen received</h2><p>One message. No separate tools, files, chat turns or notebook access. ${'UVW'.includes(r.method) ? 'The full request and all entries were in the message.' : r.action === 'gather' ? 'Myrmia included these original passages in the message.' : ''}</p>
 ${r.ranges ? detail('Original passages in this step · ' + r.ranges.length, r.ranges.map((x) => deepRange(c, x)).join('')) : ''}
 ${detail('Exact user message', raw(r.prompt))}${wire('Request body and output format', r.sent)}
 <h2>What Qwen returned${r.status === 'length' ? ' · cut off' : ''}</h2>${raw(r.text)}${wire('Response body', r.received)}
 ${r.repeat ? detail('After the run · same request in the other run', '<p>Both requests were identical down to the model settings. The reply text ' + (r.repeat.text === r.text ? 'matched.' : 'differed.') + '</p><div class="tworeplies"><div>' + label(attemptName(r.method) + ' · ' + n) + raw(r.text) + '</div><div>' + label(attemptName(study.calls[r.repeat.number - 1].method) + ' · ' + r.repeat.number) + raw(r.repeat.text) + '</div></div>' + button('#call/' + r.repeat.number, 'Open call ' + r.repeat.number)) : ''}
 <h2>What changed</h2><p>${study.kind === 'fresh' ? freshEffect(c, r) : deepEffects(c, r)}</p>${changedPages(r)}${deepEvidence(c, r)}
 ${r.initial.length ? detail('Records before the first call', json(r.initial)) : ''}
 ${data.length ? detail('Records before the next call or end of this run', json(data)) : ''}
 <div class="controls">${back}${ahead}</div></section>${study.kind === 'fresh' ? freshAnswers(c) : deepAnswers(c)}`;
  current = 'call-' + n;
  $('#here').onclick = () => feedback(current);
  $('#up').onclick = () => $('#original').scrollIntoView();
  $('#reviews').onclick = () => $('#answers').scrollIntoView();
}
async function deeperRoute(page, key, ticket) {
  if (page === 'parts' && study.parts?.includes(key)) {
    const rec = await event('parts-' + key);
    if (ticket === serial) partsView(key, rec);
    return;
  }
  if (!['case', 'call'].includes(page)) {
    if (study.kind === 'fresh') freshHome();
    else deepHome();
    window.scrollTo(0, 0);
    return;
  }
  const n = page === 'call' ? Number(key) : study.cases.find((c) => c.id === key)?.first;
  const item = study.calls[n - 1];
  if (!item) throw Error('Unknown call.');
  const [c, r] = await Promise.all([event('case-' + item.case), event('call-' + n)]);
  if (ticket !== serial) return;
  deepView(c, r);
  if (page === 'call') $('#recording').scrollIntoView();
  else window.scrollTo(0, 0);
}

function changedPages(r) {
  if (!r.page_lines) return '';
  const text = r.page_lines;
  return detail(
    'After the run · the page swap',
    `<p>The user wanted a caption pointing visitors to a real join. The original plan put it on pages 8–9. A later message swapped those pages with 4–5. Here are the lines from this step’s message that mention the plan or the change.</p>${text.map(raw).join('')}<p>Call 260 received the old page plan. Call 267 received the swap. Both pieces of information reached all three writers, and all three directed visitors to 8–9. Giving the model the right text was only part of the problem.</p><div class="controls">${[
      257, 260, 267, 245, 275, 276,
    ]
      .filter((n) => n !== r.number)
      .map((n) => button('#call/' + n, deepStep(study.calls[n - 1]) + ' · ' + n))
      .join('')}</div>`,
  );
}

// Diagnostic on completed assignments and drafts. No new retrieval.
const editMethods = {
  O: 'Original draft',
  E1: 'Proposed · first',
  C1: 'Checked · first',
  E2: 'Proposed · repeat',
  C2: 'Checked · repeat',
  W: 'Earlier whole input',
};
function editTitle(r) {
  return `${r.case.toUpperCase()} · Pass ${r.method} · Call ${r.number}`;
}
function editHome() {
  const { cases, calls, groups, stability } = study;
  const when = groups.process;
  $('#main').innerHTML =
    label(`44 saved requests · ${calls.length} new calls`) +
    `<h1>Can Qwen fix one mistake?</h1>
 <p class="lede">Myrmia reopened the writer’s message and answer, then asked Qwen for one change. It accepted a change only if Qwen chose it in both orders. A second pass started from the same original.</p>
 <div class="controls">${button('#call/1', 'First call')}${button('#call/2', 'Follow an edit')}${button('#call/15', 'Return to the page swap')}</div>
 <h2>Answers that passed</h2>
 <div class="grid smaller">${['O', 'C1', 'C2'].map((m) => `<div class="score">${editMethods[m]}<strong class="big">${groups.complete.totals[m]} / 44</strong><small>${groups.substance.totals[m]} on substance</small></div>`).join('')}</div>
 <p>Both passes kept exactly the same successes. Reviewers flagged ${when['1'].unsafe_checked} of ${when['1'].adopted} accepted changes on the first pass and ${when['2'].unsafe_checked} of ${when['2'].adopted} on the repeat for weak support, lost details or new errors.</p>
 <p>The earlier whole input passed ${groups.substance.totals.W} on substance. It alone got <a href="#case/ab6">the spell</a> and <a href="#case/ah6">the museum</a> right. Only the short method passed <a href="#case/bb1">the piglet</a> and <a href="#case/bc2">the queue</a>. The totals hide different mistakes.</p>
 ${detail(
   'What was compared',
   `<p>Each accepted change replaced a single, uniquely located span of at most 200 characters. All other characters stayed fixed. No new passages entered the recording. The old whole-input and ordinary answers came from earlier studies. The two passes ran independently from the ordinary answer.</p>
 <p>Two fresh AI readers graded each unique answer against the originals after the study closed. Both had to agree. Substance allows formatting errors. Another reviewer checked proposed edits against the actual writer input. Counts below give complete passes and substantive passes out of 44. The missing draft in AC7 counts as a failure in all short methods.</p>
 ${Object.entries(editMethods)
   .map(
     ([k, title]) =>
       `<p><b>${title}</b> · ${groups.complete.totals[k]} complete · ${groups.substance.totals[k]} on substance</p>`,
   )
   .join('')}
 <p>With ${stability.propose} identical pairs of proposal requests, ${stability.propose_text_changed || 0} returned different text. A repeated judgment had the same exact message on ${stability.compare || 0} pairs. Of those, ${stability.compare_text_changed || 0} differed in text.</p>`,
 )}
 <h2>Choose an example</h2><p>A marks the earlier 32 requests. B marks the later 12. Each row shows the two final decisions.</p>
 <div class="list" id="items">${cases.map((c) => `<a href="#case/${c.id}"><b>${c.id.toUpperCase()}</b><span>${family(c.id.slice(1))}${c.id === 'bb3' ? ' · pasted' : ''}<small>${c.calls['1'].length ? 'Starts at call ' + c.calls['1'][0] : 'No model call'}</small></span><b class="pill">${esc(c.decisions.join(' / '))}</b></a>`).join('')}</div>`;
}
function editAnswers(c) {
  return `<section id="answers" class="panel"><h2>Answers and independent grades</h2>
 <p>These reviews came after the run. The checkers saw none of them.</p>
 ${Object.entries(editMethods)
   .map(([m, title]) =>
     detail(
       title + ' · ' + ['1', '2'].map((i) => markNames[c.grades[i][m].mark]).join(' / '),
       (c.answers[m] === null ? '<p>No completed answer.</p>' : raw(c.answers[m])) +
         ['1', '2'].map((i) => `<p><b>Reader ${i}</b> ${esc(c.grades[i][m].reason)}</p>`).join(''),
     ),
   )
   .join('')}
 ${detail(
   'Earlier reference and comments',
   json(c.reference) +
     Object.values(c.reviews)
       .map((x) => `<p>${esc(x)}</p>`)
       .join(''),
 )}</section>`;
}
function editReview(v) {
  return detail(
    'After the run · independent review of this edit',
    `<p>${esc(v.defect)}</p><p>${esc(v.reason)}</p>
    <p>Supported by writer’s evidence · <b>${esc(v.support)}</b><br>
    Lost correct material · <b>${esc(v.loss)}</b><br>
    New error · <b>${esc(v.error)}</b><br>
    Fixed a substantive problem · <b>${esc(v.repair)}</b></p>
    ${v.quote ? label('From the writer’s message') + raw(v.quote) : ''}`,
  );
}
function editImpact(r, c) {
  const attempt = c.attempts[r.method],
    e = attempt.result,
    question = r.index === 0;
  const edit = e.edit;
  const amendment = edit
    ? `<div class="tworeplies"><div>${label('Original words')}${raw(edit.before)}</div><div>${label('Proposed replacement')}${edit.after ? raw(edit.after) : '<p>Delete these words.</p>'}</div></div>`
    : '';
  const status =
    e.decision === 'adopted'
      ? 'Both decisions favored the change. Myrmia applied it to a copy.'
      : 'Myrmia kept the original draft. Decision · ' + esc(e.decision) + '.';
  const action = question
    ? edit
      ? 'The exact change passed the mechanical checks.'
      : 'No valid change advanced.'
    : `Option ${r.revised} contains the proposed change. ${r.choice === 'A' || r.choice === 'B' ? 'Qwen chose ' + r.choice + '.' : 'There was no preference that could count.'}`;
  return `<p>${action} ${r.last ? status : question ? 'The next call compares the alternatives.' : 'The next call compares them in reverse order without seeing this vote.'}</p>${amendment}
 ${r.last && edit ? detail('Result after the two checks', raw(e.checked)) : ''}
 <p class="muted">Each pass used a separate working copy. The earlier conversation, files and answer stayed unchanged.</p>
 ${r.opening ? detail('Snapshot before this pass', json(r.opening)) : ''}
 ${r.last ? detail('Recorded result', json(e)) : ''}
 ${r.repeat ? button('#call/' + r.repeat, 'Same request · ' + r.repeat) : ''}
 ${r.last && edit ? editReview(attempt.review.review) : ''}`;
}
function editView(c, r) {
  const pasted = c.request.length > 2000;
  const question = pasted ? c.request.split('\n').at(c.id === 'bb3' ? -1 : 0) : '';
  const preview = pasted ? `<p class="pasted-question">${esc(question)}</p>` : '';
  const nav = ['1', '2']
    .map((i) =>
      c.calls[i]
        .map((n, k) =>
          button('#call/' + n, `Pass ${i} · ${['Propose', 'Compare', 'Reverse'][k]} · ${n}`),
        )
        .join(''),
    )
    .join('');
  const head = `<div class="row">${button('#summary', '← All requests')}${label(c.id.toUpperCase() + ' · ' + family(c.id.slice(1)))}</div>
 <section id="original" class="panel" data-case="${c.id}"><h2>Original user request</h2>
 ${pasted ? preview + detail('Complete pasted message', raw(c.request)) : raw(c.request)}
 ${c.sources.length ? detail('Original entries · ' + c.sources.length, c.sources.map(([k, name, text], i) => label(`${i + 1} · ${k} · ${name}`) + raw(text)).join('')) : ''}
 ${detail('Earlier writer’s actual input', raw(c.assignment))}
 ${c.answers.O === null ? '<p>The earlier writer never finished. There was no draft to check. Both passes recorded this failure without a model call.</p>' : detail('Draft used in both passes', raw(c.answers.O))}
 <div class="controls">${nav}<button id="reviews">Answers and grades ↓</button></div></section>`;
  let middle = '';
  if (r) {
    const n = r.number,
      next = study.calls[n];
    const back = n > 1 ? button('#call/' + (n - 1), '← Call ' + (n - 1)) : '';
    const ahead = next
      ? button('#call/' + next.number, 'Next · ' + editTitle(next) + ' →')
      : 'Last call in the study.';
    middle = `<section id="recording" class="panel" data-run="call-${n}"><div class="row">${label(editTitle(r))}<button id="here">Note or question</button></div>
 <h1>${['Propose one change', 'Compare two options', 'Reverse the order'][r.index]}</h1>
 ${pasted ? label('Question from the original message') + preview : ''}
 <b>${esc(r.model)}</b><p class="muted">${esc(r.time)} · ${num(r.window)} token window · ${num(r.tokens[0])} in · ${num(r.tokens[1])} of ${num(r.limit)} out</p>
 <div class="controls"><button id="up">Request and draft ↑</button>${back}${ahead}</div>
 <h2>What Qwen received</h2><p>One message with the saved assignment and ${r.index ? 'the common text plus two alternative inserts. No draft label or prior vote.' : 'the exact draft.'} No other messages, files or tools.</p>
 ${detail('Exact user message', raw(r.prompt))}${wire('Request body and output format', r.sent)}
 <h2>What Qwen returned</h2>${raw(r.text)}${wire('Response body', r.received)}
 <h2>What changed</h2>${editImpact(r, c)}
 <div class="controls">${back}${ahead}</div></section>`;
  }
  $('#main').innerHTML = head + middle + editAnswers(c);
  $('#reviews').onclick = () => $('#answers').scrollIntoView();
  if (r) {
    current = 'call-' + r.number;
    $('#up').onclick = () => $('#original').scrollIntoView();
    $('#here').onclick = () => feedback(current);
  }
}
async function editRoute(page, key, ticket) {
  if (!['case', 'call'].includes(page)) {
    editHome();
    window.scrollTo(0, 0);
    return;
  }
  const row = page === 'case' ? study.cases.find((c) => c.id === key) : null;
  const n = page === 'call' ? Number(key) : row?.calls['1'][0];
  const item = study.calls[n - 1];
  if (!row && !item) throw Error('Unknown recording.');
  const [c, r] = await Promise.all([
    event('case-' + (row || { id: item.case }).id),
    item ? event('call-' + n) : null,
  ]);
  if (ticket !== serial) return;
  editView(c, r);
  if (page === 'call') $('#recording').scrollIntoView();
  else window.scrollTo(0, 0);
}
