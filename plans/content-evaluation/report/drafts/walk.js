'use strict';
const $ = (s) => document.querySelector(s);
const esc = (v) =>
  String(v).replace(
    /[&<>"'\r]/g,
    (c) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;', '\r': '&#13;' })[c],
  );
const link = (n, t) => '<a class="button" href="#call/' + n + '">' + esc(t) + '</a>';
const panel = (name, text) =>
  '<details><summary>' + esc(name) + '</summary><pre>' + esc(text) + '</pre></details>';
const labels = { p: 'Pasted paper', b: 'Two Oz books', c: 'Python modules', h: 'Conversation' };
const review = {
  55: 'Qwen caught the contradiction. The draft correctly kept the bakery story playing, then named the pool sound. The quote identifies Kit’s two scraper strokes. The writer had already seen those words.',
  56: 'Compare call 55. This portion does not describe the whole device. The suggestion that the user invented it goes beyond the evidence.',
  61: 'The request compares CLSTM with BERT. The first quote compares CLSTM with LSTM. Qwen also returned the number of a paper paragraph where Myrmia needed the number of a stored entry.',
  95: 'The addition code and the documentation are both present. Qwen did not flag that the line terminator applies to control lines. We counted the original answer as incomplete even though its practical fix helped.',
  112: 'Qwen saw both the documentation and the code that yields the added line without adding a terminator. It proposed no correction.',
  161: 'Search the exact prompt for “strength to row”. The White Pearl supplied the boat and the Blue Pearl supplied the strength. Successful rowing alone cannot prove ownership. Qwen proposed no change.',
  181: 'The earlier reader found the Blue Pearl. Its writer lost that detail. This second reader got the original passage and the draft together. It returned an empty list, as it did on call 161.',
  203: 'The first quote verifies the change of year, but Qwen itself acknowledges that the draft’s main point is correct. A verified location can still lead to a weak objection.',
  226: 'Entry 21 changed the schedule. This earlier entry really does mention six in the evening, but that no longer governs the user’s request.',
  329: 'The first proposal cites a canceled line. The second adds a useful one-beat timing detail. The previous grades stand.',
  498: 'The reader recovered the change to one copy for Inez and five for the next chairs. It then started the list at Lotte. Starting at Inez’s chair gives Tom, Dev, Lotte, Cal and Etta. The quotation establishes the split. It cannot settle the chair order by itself.',
};
let data,
  current = null,
  version = 0;
async function get(path, options) {
  const res = await fetch('/' + path, options);
  if (!res.ok) throw Error('Could not load this record.');
  return res.json();
}
async function fetchOne(id) {
  return (await get('events?run=' + encodeURIComponent(id)))[0];
}
function home() {
  current = null;
  $('#main').innerHTML = `
  <div class="label">Recorded experiment · Qwen · 499 calls</div>
  <h1>What did the reader catch?</h1>
  <p>Qwen saw a draft beside each portion of the original text. We checked its quotations against the source. The drafts stayed unchanged.</p>
  <p><strong>3 of 58</strong> missing or incomplete passages received a quote that reached new text. In 440 calls Qwen suggested no change.</p>
  <section class="grid">${[
    [55, 'The wrong sound', 'A useful correction from words the writer had already seen.'],
    [161, 'The missing pearl', 'The key sentence was in the prompt. The reply was empty.'],
    [498, 'Counting chairs', 'A correct quotation followed by the wrong names.'],
  ]
    .map(
      ([n, a, b]) =>
        `<a href="#call/${n}"><small>Call ${n} →</small><strong>${a}</strong><span>${b}</span></a>`,
    )
    .join('')}</section>
  <div class="bar"><h2>Explore all 40 drafts</h2>${link(1, 'Start at call 1 →')}</div>
  <p>B and O are separate attempts on the same request. The counts show how many proposed quotes matched exactly in the named entry. Matching the text says nothing about the proposed change being correct.</p>
  <div id="items">${Object.entries(data.runs)
    .map(
      ([tag, r]) =>
        `<a href="#call/${r.first}"><b>${tag.toUpperCase()}</b><span>${labels[tag[0]]}<small>Calls ${r.first}–${r.first + r.pages - 1}</small></span><small>${r.reported ? r.kept + ' of ' + r.reported + ' quotes matched' : 'No suggestions'}</small></a>`,
    )
    .join('')}</div>`;
}
function steps(n) {
  return `<div class="links">${n > 1 ? link(n - 1, '← Previous') : ''}${n < data.calls.length ? link(n + 1, 'Next call →') : '<a class="button" href="#summary">End · Back to overview</a>'}</div>`;
}
async function show(n, ticket) {
  const c = await fetchOne('call-' + n);
  if (ticket !== version) return;
  const r = data.runs[c.tag];
  current = n;
  const details = c.items
    .map((x, i) =>
      x.error
        ? `<p><b>Proposal ${i + 1}</b> · Rejected (${esc(x.error)}). No location saved.</p>`
        : `<p><b>Proposal ${i + 1}</b> · Exact match in entry ${x.ordinal}, bytes ${x.start}–${x.end} (end excluded).</p>${panel('Matched words', x.quote)}`,
    )
    .join('');
  const label =
    c.status === 'empty' ? 'No suggestion' : c.kept + ' of ' + c.reported + ' quotes matched';
  const jump = data.calls
    .slice(r.first - 1, r.first - 1 + r.pages)
    .map(
      (v) =>
        `<option ${v.number === n ? 'selected' : ''} value="${v.number}">Call ${v.number} · ${v.reported ? v.reported + ' proposed' : 'empty'}</option>`,
    )
    .join('');
  $('#main').innerHTML = `
  <section id="recording" data-run="call-${n}">
  <div class="bar"><div class="label">${labels[c.tag[0]]} · ${c.tag.toUpperCase()} · portion ${c.page} of ${r.pages}</div><select aria-label="Choose call within this draft" id="jump">${jump}</select></div>
  <h1>Call ${n} of ${data.calls.length}</h1>
  <div class="bar"><div><b>${esc(c.model)}</b><small>${c.inputs.toLocaleString('en-US')} input · ${c.outputs} output · 4,096 token window</small></div>${steps(n)}</div>
  <div class="links"><button id="start">User request &amp; sources</button><a class="button" href="http://127.0.0.1:47880/#call/${r.writer}">Earlier writer · ${r.writer} ↗</a><button class="primary" id="here">Note or question</button></div><div id="original"></div>
  <h2>What Qwen received</h2>
  <p>One message with the request as the writer understood it, its draft and ${c.ranges.length} original excerpt${c.ranges.length === 1 ? '' : 's'}. No other calls, tools or files. Myrmia requested a list of up to two corrections.</p>
  ${panel('Exact prompt including draft and excerpts', c.prompt)}
  ${panel('Full request sent to the model', c.sent.body)}
  <h2>What Qwen returned</h2>
  <pre id="response">${esc(c.text)}</pre>
  ${panel('Full response from the model', c.received.body)}
  <h2>What changed</h2>
  <aside><b>${esc(label)}</b>${details}<p>Only the study record changed. No edit to the answer, shared files or history. Other readers received no suggestions from this call.</p></aside>
  ${review[n] ? '<aside class="review"><b>After the run · Commentary</b><p>' + esc(review[n]) + '</p></aside>' : ''}
  ${panel('Original byte ranges and saved checks', JSON.stringify({ ranges: c.ranges, checks: c.items }, null, 2))}
  <div class="bar">${steps(n)}<a href="#summary">All drafts</a></div></section>`;
  $('#jump').onchange = (e) => (location.hash = 'call/' + e.target.value);
  $('#here').onclick = () => feedback(n);
  $('#start').onclick = async () => {
    const d = await fetchOne('start-' + c.tag);
    if (ticket !== version) return;
    $('#original').innerHTML =
      '<h2>Before the original reading</h2><p>These were the inputs to Myrmia. This second reader saw only the message below.</p><details open><summary>Original user prompt</summary><pre>' +
      esc(d.prompt) +
      '</pre></details>' +
      d.sources
        .map(([kind, name, text], i) => panel(i + 1 + ' · ' + kind + ' · ' + name, text))
        .join('');
  };
}
async function render() {
  const ticket = ++version;
  const [, where, num] = location.hash.match(/^#(call)\/(\d+)$/) || [];
  try {
    if (where) await show(Number(num), ticket);
    else home();
    if (ticket === version) window.scrollTo(0, 0);
  } catch (e) {
    if (ticket === version) $('#main').textContent = e.message;
  }
}
const box = $('#feedback'),
  drafts = new Map();
let active;
async function notes() {
  const all = await get('feedback');
  $('#threads').innerHTML =
    all
      .map(
        (d) =>
          `<article><a href="#call/${Number(d.run.slice(5))}">Call ${Number(d.run.slice(5))} · ${esc(d.kind)}</a><p>${esc(d.text)}</p>${d.reply ? '<small>Later local reply</small><p>' + esc(d.reply) + '</p>' : ''}</article>`,
      )
      .join('') || 'No saved notes yet.';
}
function feedback(n) {
  active = n;
  $('#where').textContent = n ? 'Call ' + n : 'Saved feedback';
  $('#entry').hidden = !n;
  $('textarea').value = drafts.get(n) || '';
  $('#saved').textContent = '';
  box.showModal();
  notes().catch((e) => ($('#threads').textContent = e.message));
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
  if (!n || !text) return;
  const buttons = Array.from($('#entry').querySelectorAll('button'));
  buttons.forEach((b) => (b.disabled = true));
  $('#saved').textContent = kind === 'note' ? 'Saving…' : 'Waiting for local Qwen…';
  try {
    await get('feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run: 'call-' + n, step: 0, kind, text, location: 'walk' }),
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
    buttons.forEach((b) => (b.disabled = false));
  }
};
get('challenge')
  .then((d) => {
    data = d;
    window.addEventListener('hashchange', render);
    render();
  })
  .catch((e) => ($('#main').textContent = e.message));
