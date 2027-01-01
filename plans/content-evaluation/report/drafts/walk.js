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
  '<details><summary>' +
  esc(name) +
  '</summary><pre><span>' +
  esc(text) +
  '</span></pre></details>';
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
  <pre id="response"><span>${esc(c.text)}</span></pre>
  ${panel('Full response from the model', c.received.body)}
  <h2>What changed</h2>
  <aside><b>${esc(label)}</b>${details}<p>Only the study record changed. No edit to the answer, shared files or history. Other readers received no suggestions from this call.</p></aside>
  ${review[n] ? '<aside class="review"><b>After the run · Commentary</b><p>' + esc(review[n]) + '</p></aside>' : ''}
  ${panel('Original byte ranges and saved checks', JSON.stringify({ ranges: c.ranges, checks: c.items }, null, 2))}
  <div class="bar">${steps(n)}<a href="#summary">All drafts</a></div></section>`;
  controls(c, ticket, 'This second reader saw only the message below.');
}
function controls(c, ticket, comment) {
  const n = c.number;
  $('#jump').onchange = (e) => (location.hash = 'call/' + e.target.value);
  $('#here').onclick = () => feedback(n);
  $('#start').onclick = async () => {
    const d = await fetchOne('start-' + c.tag);
    if (ticket !== version) return;
    $('#original').innerHTML =
      '<h2>Before the original reading</h2><p>These were the inputs to Myrmia. ' +
      esc(comment) +
      '</p><details open><summary>Original user prompt</summary><pre><span>' +
      esc(d.prompt) +
      '</span></pre></details>' +
      d.sources
        .map(([kind, name, text], i) => panel(i + 1 + ' · ' + kind + ' · ' + name, text))
        .join('');
  };
}
function writingHome() {
  const scores = data.writing.changed;
  const percent = (v) => (v * 100).toFixed(2).replace(/\.?0+$/, '') + '%';
  $('#main').innerHTML = `
  <div class="label">Recorded experiment · Qwen · ${data.calls.length} calls</div>
  <h1>Did the extra words help?</h1>
  <p>We replayed 40 readings. Qwen wrote twice from each one. In 30 pairs Myrmia added original words it had found earlier. In 10 pairs both messages stayed identical.</p>
  <aside><b>Required parts answered correctly · 30 changed pairs</b><div class="bar"><p>Ordinary <strong>${percent(scores.parts.ordinary)}</strong> · Expanded <strong>${percent(scores.parts.expanded)}</strong></p><details><summary>All scores</summary><div class="metrics">${[
    'all',
    'changed',
    'unchanged',
  ]
    .map((key, i) => {
      const group = data.writing[key];
      return (
        `<h3>${['All pairs', 'Changed messages', 'Identical messages'][i]} · ${group.pairs}</h3>` +
        ['parts', 'complete', 'substance']
          .map(
            (name, j) =>
              `<p>${['Required parts', 'Complete answers', 'Substantively correct'][j]} · ${percent(group[name].ordinary)} → ${percent(group[name].expanded)}. Difference interval ${percent(group[name].interval[0])} to ${percent(group[name].interval[1])}.</p>`,
          )
          .join('')
      );
    })
    .join(
      '',
    )}<p>Paired 95% intervals resample whole requests within each family. Differences are in percentage points.</p></div></details></div>
  <p>The small overall gain came entirely from identical inputs. Where Myrmia added text, complete answers fell from 7 to 6. One ordinary answer ran out of space twice. We kept the original approach.</p></aside>
  <section class="grid">${[
    [46, 'The missing pearl', 'What did the writer do with the newly visible clue?'],
    [92, 'Two cutoffs', 'The longer retry stopped in mid-sentence.'],
    [1, 'Start at the beginning', 'Follow the actual calls in order.'],
  ]
    .map(
      ([n, a, b]) =>
        `<a href="#call/${n}"><small>Call ${n} →</small><strong>${a}</strong><span>${b}</span></a>`,
    )
    .join('')}</section>
  <h2>Explore all 40 pairs</h2><p>B and O are separate readings. Scores compare ordinary with expanded. The calls appear in their actual order, which varied. Open any pair for both answers and both reviewers’ reasons.</p>
  <div id="items">${Object.entries(data.runs)
    .map(
      ([tag, r]) =>
        `<a href="#call/${r.first}"><b>${tag.toUpperCase()}</b><span>${labels[tag[0]]}<small>Calls ${r.first}–${r.calls.at(-1)} · ${r.kind === 'unchanged' ? 'Identical input' : 'Extra words'}</small></span><small>${change(r)}</small></a>`,
    )
    .join('')}</div>`;
}
function change(r) {
  return (
    ['gain', 'loss']
      .map((kind, i) =>
        r[kind].length
          ? (i ? 'Lost ' : 'Gained ') +
            r[kind].map((key) => esc(key.replace('part', 'part '))).join(', ')
          : '',
      )
      .filter(Boolean)
      .join(' · ') || 'Same scores'
  );
}
function outcome(answer) {
  return answer.grades
    .map(
      (g, i) =>
        `<p><b>Reader ${i + 1} · ${{ P: 'Complete', F: 'Failed', T: 'Presentation error', A: 'Ungradable' }[g.mark]}</b><small>${[...g.parts].map((v, j) => 'Part ' + (j + 1) + ' ' + { P: 'pass', F: 'fail', A: 'ungraded' }[v]).join(' · ')}</small>${esc(g.reason)}</p>`,
    )
    .join('');
}
function inspection(record) {
  if (!record) return '';
  const groups = ['gain', 'loss'].flatMap((k, i) =>
    Object.entries(record[k]).map(
      ([key, v]) =>
        `<p><b>${i ? 'Lost' : 'Gained'} ${esc(key.replace('part', 'part '))}</b> · ${esc(v)}</p>`,
    ),
  );
  return `<details id="trace"><summary>Why the scores changed</summary><div class="metrics"><small>Independent review after grading</small>${groups.join('')}<p>${esc(record.caveat)}</p></div></details>`;
}
function compareAnswers(pair) {
  return `<details id="compare"><summary>Compare finished answers and both reviews</summary><div class="metrics"><h3>What the reviewers checked</h3><ol>${pair.parts.map((v) => '<li>' + esc(v) + '</li>').join('')}</ol>
  <p>Two independent AI reviewers read the originals and anonymous replies after the run. Both must agree for credit. Their comments were never sent to the writers.</p>
  ${Object.entries(pair.answers)
    .map(
      ([m, a]) =>
        `<h3>${!a.calls.length ? 'Earlier answer, graded again' : 'DE'.includes(m) ? 'Expanded' : 'Ordinary'}</h3>${a.calls.map((i) => link(i, 'Call ' + i)).join(' ')}<pre class="answer">${a.text === null ? 'No finished answer' : esc(a.text)}</pre>${outcome(a)}`,
    )
    .join('')}</div></details>`;
}
const writingReview = {
  46: 'Qwen used the newly visible Blue Pearl to explain Inga’s strength. Both reviewers credited all four requested points. The answer still failed overall. It linked a remark about a piglet trick to the wrong scene and overstated what the rowing proved.',
  48: 'The other reading also gained the words naming the Blue Pearl. Qwen left them out. Compare call 46 to see what changed when the sentence had more surrounding text. The two readings differ in other ways as well.',
  83: 'The paper distinguishes development and test results. Qwen transferred a test result into its discussion of the development comparison. Both expanded writers lost credit for this question.',
  92: 'The first attempt stopped at 512 tokens. Qwen started again from the same message, then hit 1,024 while reconsidering its answer. Neither fragment qualified as a finished reply. An apparent gain over this answer cannot establish that the added words helped.',
};
async function writingShow(n, ticket) {
  const c = await fetchOne('call-' + n);
  const pair = await fetchOne('pair-' + c.tag);
  if (ticket !== version) return;
  const r = data.runs[c.tag];
  const cut = c.finish === 'length',
    retry = cut && c.limit === 512;
  current = n;
  const jump = r.calls
    .map((i) => {
      const other = data.calls[i - 1];
      return `<option ${i === n ? 'selected' : ''} value="${i}">Call ${i} · ${other.expanded ? 'Expanded' : 'Ordinary'}${other.limit === 1024 ? ' retry' : ''}</option>`;
    })
    .join('');
  const extra = pair.added
    .map(
      (s) =>
        `<small>Entry ${s.entry} · bytes ${s.start}–${s.end}, end excluded</small><pre class="addition"><mark>${esc(s.text)}</mark></pre>`,
    )
    .join('');
  $('#main').innerHTML = `
  <section id="recording" data-run="call-${n}">
  <div class="bar"><div class="label">${labels[c.tag[0]]} · ${c.tag.toUpperCase()} · ${c.expanded ? 'Expanded' : 'Ordinary'}${c.limit === 1024 ? ' retry' : ''}</div><select aria-label="Choose a call in this pair" id="jump">${jump}</select></div>
  <h1>Call ${n} of ${data.calls.length}</h1>
  <div class="bar"><div><b>${esc(c.model)}</b><small>${c.inputs.toLocaleString('en-US')} input · ${c.outputs} output · 4,096 tokens available</small></div>${steps(n)}</div>
  <div class="links"><button id="start">User request &amp; sources</button><a id="earlier" class="button" href="http://127.0.0.1:47880/#call/${r.writer}">Earlier writer · ${r.writer} ↗</a><button class="primary" id="here">Note or question</button></div>
  <div id="original"></div>
  <h2>What Qwen received</h2>
  <p>One message with the goal and excerpts. No tools, other files, grades or past drafts. ${c.limit === 1024 ? 'The previous reply hit 512 tokens. Myrmia repeated the same message from scratch with room for 1,024.' : 'Myrmia allowed up to 512 output tokens.'}</p>
  <details><summary>Exact prompt</summary><pre id="prompt">${esc(c.prompt)}</pre></details>
  ${extra ? `<details id="extra"><summary>${c.expanded ? 'Added words in this prompt' : 'Words shown only to the expanded writer'} · ${pair.added.length} passages</summary><div class="metrics">${extra}</div></details>` : '<aside>Both writers received exactly the same prompt.</aside>'}
  ${panel('Original byte ranges and shared directions', JSON.stringify({ ranges: c.ranges, shared: c.shared }, null, 2))}
  ${panel('How the expanded text was selected', JSON.stringify(pair.log, null, 2))}
  ${panel('Full request sent to Qwen', c.sent.body)}
  <h2>What Qwen returned${cut ? ' · cut off' : ''}</h2>
  <pre id="response"><span>${esc(c.text)}</span></pre>${panel('Full response from Qwen', c.received.body)}
  <h2>What changed</h2>
  <aside><b>${retry ? 'Recorded a cutoff and scheduled a retry' : cut ? 'Recorded a missing answer' : 'Saved a finished answer'}</b><p>Only the study record changed. No other writer saw this response. Files, shared notes and conversation stayed unchanged.</p></aside>
  <h2>After the run</h2>
  <p>Ordinary to expanded · <b>${change(r)}</b>. Grades apply to the finished answer in each attempt. Two cutoffs count as a failure.</p>
  ${writingReview[n] ? '<aside class="review"><b>Commentary</b><p>' + esc(writingReview[n]) + '</p></aside>' : ''}
  ${inspection(pair.trace)}
  ${compareAnswers(pair)}
  <div class="bar">${steps(n)}<a href="#summary">All pairs</a></div></section>`;
  controls(c, ticket, 'Only the message below was sent to this writer.');
}

async function render() {
  const ticket = ++version;
  const [, where, num] = location.hash.match(/^#(call)\/(\d+)$/) || [];
  try {
    if (where) await (data.writing ? writingShow : show)(Number(num), ticket);
    else if (data.writing) {
      current = null;
      writingHome();
    } else home();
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
    if (data.writing) {
      document.title = 'Myrmia · The writing comparison';
      $('nav span').textContent = '/ The writing comparison';
    }
    window.addEventListener('hashchange', render);
    render();
  })
  .catch((e) => ($('#main').textContent = e.message));
