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
  return item
    ? {
        url: link(Number(item), which),
        label: 'Call ' + call + ' · Question ' + item + ' · ' + titles[which],
      }
    : { url: '#call/' + Number(call), label: 'Call ' + Number(call) };
}
async function notes() {
  const data = await get('feedback');
  $('#threads').innerHTML =
    data
      .map(
        (note) =>
          `<div><a href="${esc(reference(note.run).url)}">${esc(reference(note.run).label)} · ${esc(note.kind)}</a><p class="copy">${esc(note.text)}</p>${note.reply ? '<b>Local Qwen reply</b><p class="copy">' + esc(note.reply) + '</p>' : ''}</div>`,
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
    window.addEventListener('hashchange', render);
    render();
  })
  .catch((e) => ($('#error').textContent = e.message));
