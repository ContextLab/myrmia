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

function choiceHome() {
  current = null;
  $('#main').innerHTML = `
    <div class="label">Recorded experiment · Qwen · 82 calls</div>
    <h1>Could Qwen pick a better answer?</h1>
    <aside><b>It got 62.5% of the required points.</b><p>The first answer got 63.75%. Both approaches got 6 of 20 requests completely right. We kept the ordinary reader.</p></aside>
    <p>Qwen saw the recovered request and numbered replies. We changed their order and asked again, without giving it any previous votes, grades or extra sources. The most votes won. A tie kept the first ordinary answer.</p>
    <section class="grid">${[
      [
        4,
        'The lone correct sound',
        'Qwen disagreed with three answers and caught a contradiction.',
      ],
      [
        13,
        'The missing paragraphs',
        'It rejected correct numbers because it could not see the source.',
      ],
      [30, 'The wrong explanation', 'It favored a story about ownership over a test of strength.'],
    ]
      .map(
        ([i, title, item]) =>
          `<a href="#call/${i}"><small>Call ${i} →</small><strong>${title}</strong><span>${item}</span></a>`,
      )
      .join('')}</section>
    <div class="bar"><h2>Explore all 20 decisions</h2>${link(1, 'Start at call 1 →')}</div>
    <p>Gains and losses compare the final choice with the first ordinary answer. All grades were hidden from Qwen.</p>
    <div id="items">${Object.entries(data.runs)
      .map(
        ([t, r]) =>
          `<a href="#call/${r.first}"><b>${t.toUpperCase()}</b><span>${labels[t[0]]}<small>${r.calls.length} votes requested · ${voteLabels[r.rule]}</small></span><small>${r.changes ? change(r.changes) : 'Same scores'}</small></a>`,
      )
      .join('')}</div>`;
}
const voteLabels = {
  tie: 'Tie · kept B',
  plurality: 'Most votes',
  unanimous: 'Unanimous',
  'no votes': 'No votes · kept B',
};
const choiceNotes = {
  4: 'Qwen chose the one answer that kept Kit’s story on air and played the right close-up. It still restarted at the second sentence of K4. The first words should have been “I use the side with the nick in it.”',
  13: 'The original E231 gives 180,221 matches out of 231,162. Those numbers were in two of the answers, but the recovered request ended with two captions. Qwen preferred the answer that called the excerpts insufficient.',
  30: 'The chosen explanation assumes the boat is responding to its owner. The original story attributes Inga’s strength to the Blue Pearl. None of the four ordinary replies earned this point.',
};
async function choiceShow(n, ticket) {
  const c = await fetchOne('call-' + n);
  const info = await fetchOne('options-' + c.tag);
  if (ticket !== version) return;
  current = n;
  const r = data.runs[c.tag],
    turn = r.calls.indexOf(n) + 1;
  const mapped = (m) => 'Answer ' + (c.order.indexOf(m) + 1) + ' (' + m + ')';
  const decision = (v) =>
    v.decision
      ? 'Picked ' + (v.order.indexOf(v.decision) + 1) + ' (' + v.decision + ')'
      : 'Abstained';
  const opt = r.calls
    .map(
      (i) =>
        `<option value="${i}" ${i === n ? 'selected' : ''}>Call ${i} · ${decision(data.calls[i - 1])}</option>`,
    )
    .join('');
  const links = [...c.order]
    .map((m, i) => {
      const a = info.candidates[m];
      return `<details class="option"><summary>Answer ${i + 1} · ${m}${m === c.decision ? ' · chosen here' : ''}</summary><div class="metrics"><pre>${esc(a.text)}</pre><p><a class="writer" href="http://127.0.0.1:${a.port}/#call/${a.writer}">Open the original writing call · ${a.writer} ↗</a></p><details><summary>Earlier blind reviews · hidden from Qwen</summary><div class="metrics">${outcome(a)}</div></details></div></details>`;
    })
    .join('');
  const votes = r.calls
    .map((i) => `<a href="#call/${i}">Call ${i} · ${decision(data.calls[i - 1])}</a>`)
    .join(' · ');
  const support = (v) =>
    Object.entries(v.support)
      .map(
        ([k, ids]) =>
          `<p class="support">${esc(k.replace('part', 'Part '))} · Supporting votes · ${ids.length ? ids.map((i) => 'Call ' + Number(i)).join(', ') : 'none'}</p>`,
      )
      .join('');
  const views = info.reviews
    .map(
      (v, i) =>
        `<h3>Reviewer ${i + 1}</h3><p>${esc(v.summary)}</p>${support(v)}${Object.entries(v.ballots)
          .map(([k, b]) => `<p><a href="#call/${Number(k)}">Call ${Number(k)}</a> · ${esc(b)}</p>`)
          .join('')}`,
    )
    .join('');
  $('#main').innerHTML = `
  <section id="recording" data-run="call-${n}">
  <div class="bar"><div class="label">${labels[c.tag[0]]} · ${c.tag.toUpperCase()} · Vote ${turn} of ${r.calls.length}</div><select aria-label="Choose a vote on this request" id="jump">${opt}</select></div>
  <h1>Call ${n} of ${data.calls.length}</h1>
  <div class="bar"><div><b>${esc(c.model)}</b><small>${c.inputs.toLocaleString('en-US')} input · ${c.outputs} output · 4,096 tokens available</small></div>${steps(n)}</div>
  <div class="links"><button id="start">User request &amp; sources</button><button class="primary" id="here">Note or question</button></div><div id="original"></div>
  <h2>What Qwen received</h2><p>${esc(c.instructions)}</p>
  <pre id="goal"><span>${esc(c.goal)}</span></pre>
  <p>The numbers were visible. We added the letters here to follow answers across votes. B and O came from two earlier readings. A and C were fresh replies to the same writer messages. No other files or tools were available.</p>
  ${links}
  <details><summary>Exact prompt</summary><pre id="prompt">${esc(c.prompt)}</pre></details>
  ${panel('Full request and response format', c.sent.body)}
  <h2>What Qwen returned</h2>
  <pre id="response"><span>${esc(c.text)}</span></pre>
  ${panel('Full response from Qwen', c.received.body)}
  <h2>What changed</h2>
  <aside><b id="vote">${decision(c)}</b><p>Myrmia recorded this vote. Each comparison started fresh. No other call saw this choice. Nothing was added to the user’s conversation or shared files.</p></aside>
  <h2>After all the votes</h2>
  <p id="votes">${votes}</p>
  <p><b id="winner">${voteLabels[r.rule]} · ${mapped(r.kept)}</b> in this order. Compared with B · ${r.changes ? change(r.changes) : 'same scores'}.</p>
  <details><summary>Answer kept without changes</summary><pre id="selected">${esc(info.candidates[r.kept].text)}</pre></details>
  ${choiceNotes[n] ? '<aside class="review"><b>After the run · Commentary</b><p>' + esc(choiceNotes[n]) + '</p></aside>' : ''}
  ${views ? '<details id="trace"><summary>Two independent reviews of the decision</summary><div class="metrics">' + views + '</div></details>' : ''}
  <div class="bar">${steps(n)}<a href="#summary">All decisions</a></div></section>`;
  controls(c, ticket, 'Qwen saw only the recovered goal and numbered answers shown below.');
}

const modes = {
  G: 'Myrmia · reopen sources',
  D: 'Keep direct matches',
  T: 'Group ordinary excerpts',
  C: 'Check against all originals',
  R: 'Check existing excerpts only',
  U: 'Whole input · attempt U',
  V: 'Whole input · attempt V',
  B: 'First draft',
  A: 'Second draft',
};
const activities = {
  extract: 'Find the user’s directions',
  author: 'Check who gave the instruction',
  gather: 'Read original text',
  connect: 'Compare leads',
  prioritize: 'Rank leads',
  checklist: 'Prepare a checklist',
  work: 'Write an answer',
  alternate: 'Draft again from the same prompt',
  questions: 'Decide what to check',
  investigate: 'Check one point',
  compose: 'Write with checked quotations',
};
function titleFor(c) {
  if (c.action === 'work' && ['G', 'C', 'R'].includes(c.method)) return modes.B;
  return activities[c.action];
}
const caseName = (id) => id.toUpperCase() + ' · ' + labels[id[0]];
const percent = (v) => (100 * v).toFixed(1) + '%';
const objPanel = (label, value) => panel(label, JSON.stringify(value, null, 2));
function claimsHome() {
  current = null;
  const rates = data.score.primary?.rates;
  const table = rates
    ? ['G', 'whole', 'B', 'A', 'longer', 'R']
        .map((id) => {
          const row = rates[id];
          const title =
            { whole: 'Whole input · mean of U and V', longer: 'Longer draft' }[id] || modes[id];
          return `<tr><th scope="row">${title}</th><td>${percent(row.parts)}</td><td>${percent(row.complete)}</td><td>${percent(row.substance)}</td><td>${percent(row.extra)}</td></tr>`;
        })
        .join('')
    : '';
  $('#main').innerHTML =
    `<div class="label">Recorded experiment · ${data.calls.length} calls · Qwen</div>
    <h1>Did checking the source change the answer?</h1>
    <p>Select a request to begin with the exact user message. Follow Myrmia through its drafts, the questions it chose to check and its final answer. Each step shows the actual exchange.</p>
    <aside class="review"><b>After the run</b>
    <p>On ${data.empty_plans.length} of ${data.cases.length} requests, Myrmia had no questions to check. It returned the first draft on ${data.checks.G.fallback || 0} of ${data.cases.length} requests.</p>
    <div class="links">${data.oz_notes[394] ? link(394, 'Trace two lost Oz clues') : ''}${data.empty_plans.length ? link(data.empty_plans[0], 'No questions') : ''}
    ${data.rejections.length ? link(data.rejections[0], 'Right words, wrong number') : ''}
    ${data.rewrites.length ? link(data.rewrites[0], 'Completed rewrite') : ''}</div></aside>
    <div class="grid">${data.cases
      .filter((c) => c.id[1] === '1' && c.id[0] !== 'p')
      .map(
        (c) =>
          `<a href="#case/${c.id}"><small>${caseName(c.id)}</small><strong>${{ b: 'Read across two stories', h: 'Follow a correction', c: 'Trace a code path' }[c.id[0]]}</strong><span>Open request →</span></a>`,
      )
      .join('')}</div>
    ${
      table
        ? `<h2>How often was Qwen right?</h2><div class="scroll"><table><thead><tr><th>Approach</th><th>Required parts</th><th>Complete</th><th>Substance</th><th>Extra errors</th></tr></thead><tbody>${table}</tbody></table></div>
    <small>Average by request. Complete includes format. Substance allows format mistakes. Either reviewer can flag an unsupported addition. The two whole-input attempts use the same model and settings. Twelve requests cannot establish a general match.</small>`
        : `<aside>Comparison withheld. Graders could not assess ${esc(data.score.invalid.join(', '))}.</aside>`
    }
    <h2>All twelve requests</h2>
    <div id="items">${data.cases.map((c) => `<a href="#case/${c.id}"><b>${c.id.toUpperCase()}</b><span>${labels[c.id[0]]}${c.stream ? ' · pasted into the prompt' : ''}</span><small>${c.tokens.toLocaleString('en-US')} whole-input tokens →</small></a>`).join('')}</div>
    ${link(1, 'Start in recorded order →')}
    ${objPanel('Physical calls, retries and checks', { activity: data.activity, checks: data.checks })}
    ${objPanel('Paired scores and evidence review', { scores: data.score, decision: data.decision, paperMetrics: data.native })}`;
}
function lastAttempt(ids, action) {
  const tries = ids.filter((n) => data.calls[n - 1].action === action);
  if (!tries.length) return;
  const first = data.calls[tries[0] - 1].path;
  return tries.filter((n) => data.calls[n - 1].path === first).at(-1);
}
function grades(c, m) {
  const reply = c.answers[m];
  const marks = c.grades[m];
  const verdict = { P: 'Complete', T: 'Format error', F: 'Failed', A: 'Ungradable' };
  const decision = c.delivery[m];
  const physical = data.decisions
    ? ['C', 'R'].includes(m) && decision?.fallback
      ? lastAttempt(c.calls[m], 'work')
      : c.calls[m].at(-1)
    : m === 'A'
      ? lastAttempt(c.shared, 'alternate')
      : m === 'B' || (['G', 'R'].includes(m) && (!decision || decision.fallback))
        ? lastAttempt(c.shared, 'work') || c.shared.at(-1)
        : lastAttempt(c.calls[m], m === 'G' || m === 'R' ? 'compose' : 'work');
  const terminal = data.decisions ? c.decision_step?.[m] : c.calls[m]?.at(-1);
  const source = physical
    ? link(
        physical,
        data.decisions
          ? 'View step ' + physical
          : (reply ? 'Source call ' : 'Last attempt ') + physical,
      )
    : 'No writing call.';
  const outcome = decision?.fallback
    ? terminal
      ? link(terminal, (data.decisions ? 'Decision at step ' : 'Decision after call ') + terminal)
      : '<button id="see-replay">Replay decision</button>'
    : '';
  return `<details data-answer="${m}" ${['G', 'D'].includes(m) ? 'open' : ''}><summary>${modes[m]} · ${marks.map((r) => verdict[r.mark]).join(' / ')}</summary>
    <div class="metrics">${decision?.fallback ? (decision.fallback === 'direct overflow' ? '<b>Sent ordinary excerpts to the writer</b>' : decision.fallback === 'ordinary overflow' ? '<b>Replayed the ordinary writer</b>' : '<b>Returned the first draft</b>') : ''}<pre><span>${esc(reply ?? 'No finished reply.')}</span></pre>
    <div class="links">${source}${outcome}</div>
    ${marks.map((r, i) => `<h3>Blind review ${i + 1} · ${r.parts}${r.extra ? ' · unsupported addition' : ''}</h3><p>${esc(r.reason)}</p>`).join('')}</div></details>`;
}
async function claimCase(id, ticket, compare) {
  const [orig, c] = await Promise.all([fetchOne('start-' + id), fetchOne('case-' + id)]);
  if (ticket !== version) return;
  current = null;
  const calls = c.calls.G;
  const index = data.cases.find((x) => x.id === id);
  const jump = (action) => lastAttempt(calls, action);
  const shortcuts = [
    ['work', 'First draft'],
    ['alternate', 'Second draft'],
    ['questions', 'What to check'],
    ['investigate', 'First check'],
    ['compose', 'Rewrite'],
  ].filter(([a]) => jump(a));
  $('#main').innerHTML =
    `<section data-case="${id}"><div class="label">${caseName(id)} · ${index.tokens.toLocaleString('en-US')} tokens with all inputs</div>
    <h1>${compare ? 'What did each attempt deliver?' : 'What did the user send?'}</h1>
    <div class="links">${link(calls[0], 'Start Myrmia →')} <a class="button" href="#${compare ? 'case' : 'compare'}/${id}">${compare ? 'User prompt & sources' : 'Compare answers'}</a></div>
    ${
      compare
        ? `<p>Two independent readers graded each distinct reply anonymously. The letters show which parts passed (P), failed (F) or could not be judged (A).</p>
      <div id="answers">${[...'GBARUV'].map((m) => grades(c, m)).join('')}</div>
      ${objPanel('Answer key and comments after closure', { reference: c.reference, comments: c.comments })}
      <h2>What the reviewers traced afterward</h2>
      ${c.reviews
        .map(
          (
            r,
            i,
          ) => `<details><summary>Independent review ${i + 1}</summary><div class="metrics"><p>${esc(r.summary)}</p>
      ${r.parts.map((p, j) => `<h3>Part ${j + 1}</h3><p><b>Reopened sources</b> · ${esc(p.G)}</p><p><b>Existing excerpts</b> · ${esc(p.R)}</p>`).join('')}</div></details>`,
        )
        .join('')}
      ${objPanel('Packed quotes, new byte ranges and votes', { audit: c.audit, grades: c.marks, inspections: c.reviews })}`
        : `<div id="original"><h2>Original user prompt</h2><pre><span>${esc(orig.prompt)}</span></pre><h2>Earlier inputs · ${orig.sources.length}</h2>
      ${orig.sources.map(([k, name, text], i) => panel(i + 1 + ' · ' + k + ' · ' + name, text)).join('') || (index.stream ? '<p>All the material was in the current message.</p>' : '')}</div>
      ${c.goal ? panel('Directions Myrmia recovered after reading', c.goal) : ''}`
    }
      <h2>Follow the recorded calls</h2><div class="links">${shortcuts.map(([a, l]) => link(jump(a), l)).join('')}</div>
      <p>The restricted run replayed ${c.shared.length} calls from Myrmia in a separate conversation. ${c.calls.R.length ? 'Its own calls start after that replay.' : 'There were no further calls in that run.'}</p>
      ${Object.entries(c.calls)
        .map(
          ([m, ns]) =>
            `<details><summary>${modes[m]} · ${ns.length} model calls</summary><div class="metrics"><div class="links">${ns.map((n) => link(n, n + ' · ' + titleFor(data.calls[n - 1]))).join('') || 'No additional call.'}</div>${objPanel('Initial records and stored inputs', c.initial[m])}</div></details>`,
        )
        .join('')}
      <div id="replay">${objPanel('Calls replayed and transition to restricted checking', { calls: c.shared, after: c.split })}</div>
      </section>`;
  if ($('#see-replay'))
    $('#see-replay').onclick = () => {
      $('#replay details').open = true;
      $('#replay').scrollIntoView();
    };
}
function consequences(c, after) {
  const event = (key) => after.find((e) => e.action === key);
  const result = event('result'),
    decision = event('delivery');
  const stored = after.some((e) => e.action === 'append' && e.kind === 'response');
  const words = [];
  if (c.error)
    words.push(
      (c.status === 'length' ? 'The reply was cut off. ' : 'The reply was discarded. ') +
        (c.retry ? 'Myrmia retried with a larger allowance.' : c.error),
    );
  if (event('failure'))
    words.push('The attempt ended without an answer. ' + event('failure').reason);
  if (event('task'))
    words.push('Myrmia assembled the user directions from exact slices of the message.');
  const collected = event('collect');
  if (collected)
    words.push(
      collected.fallback
        ? 'Used fallback · ' + collected.fallback
        : collected.include_direct
          ? 'Myrmia gathered ' +
            collected.direct.length +
            ' direct matches. It dropped ' +
            collected.lost.reduce((n, r) => n + r.end - r.start, 0) +
            ' bytes of ordinary excerpts.'
          : 'Myrmia grouped the ordinary excerpts under one heading per entry.',
    );
  if (event('plan'))
    words.push(
      'Drafts in the planning prompt · ' +
        event('plan').drafts +
        '. Myrmia accepted ' +
        event('plan').points.length +
        ' questions to check.',
    );
  for (const finding of after.filter((e) => e.action === 'finding')) {
    const packed = after.find((e) => e.action === 'pack' && e.path === finding.path);
    const history = finding.result?.evidence.every((q) => q.ref.kind === 'response');
    words.push(
      finding.path +
        ' · ' +
        finding.status +
        '. ' +
        (packed?.included
          ? history
            ? 'The writer received the earlier replies without the checker’s interpretation.'
            : 'Myrmia included the quotes and interpretation in the rewrite prompt.'
          : packed
            ? 'The finding did not fit.'
            : 'No finding was packed.'),
    );
  }
  if (decision)
    words.push(
      decision.fallback ? 'Myrmia kept the first draft.' : 'Myrmia chose the completed rewrite.',
    );
  if (!c.error) {
    if (c.action === 'gather') {
      const notes = after.filter((e) => e.action === 'anchor');
      const matched = notes.filter((e) => e.matches.length > 0).length;
      words.push(
        'Separate reading notebook · ' +
          notes.length +
          ' observations. ' +
          matched +
          ' with locations available for selection.',
      );
    }
    if (c.action === 'work' && ['G', 'C', 'R'].includes(c.method) && !result)
      words.push(
        'This is the first draft. It stayed outside the conversation while Myrmia tried a second draft.',
      );
    if (c.action === 'alternate')
      words.push('Myrmia considered this draft for the planning prompt.');
    if (c.action === 'checklist')
      words.push(
        event('skip_notes')
          ? 'This checklist did not reach the writer.'
          : 'This checklist went into the writer’s prompt.',
      );
  }
  if (!words.length)
    words.push(
      {
        extract: 'Myrmia checked the suggested directions against the original message.',
        author: 'Myrmia used this classification to decide which instructions to retain.',
        connect: 'Myrmia checked the reply for links to the numbered leads in this group.',
        prioritize: 'Myrmia checked the reply for rankings of the numbered leads.',
      }[c.action] || 'The harness recorded the reply.',
    );
  words.push(
    stored
      ? 'Myrmia appended one answer to this attempt’s private history.'
      : 'No answer was added to conversation history here.',
  );
  return words.join(' ');
}
function lookBack(c) {
  const notes = [];
  const oz = data.oz_notes[c.number];
  if (oz) notes.push(oz);
  if (data.empty_plans.includes(c.number) && c.text.trim() === '[]')
    notes.push(
      'Qwen returned a valid empty list. The prompt explicitly allowed this. No checker saw the originals for another look. An empty list tells us nothing about whether the draft was correct.',
    );
  if (data.rewrites.includes(c.number))
    notes.push(
      'The writer now had the first draft, checked quotations and nearby words. Finding the words establishes where they appeared. It does not establish that the writer used them correctly. Compare the anonymous reviews to see how the answer held up.',
    );
  for (const q of c.later_locations || []) {
    if (q.matches !== 1 || q.named === q.original) continue;
    const words = JSON.parse(c.text).quotes[q.index - 1].quote;
    notes.push(
      'Quote ' +
        q.index +
        ' matched once, in excerpt ' +
        q.excerpt +
        ' from entry ' +
        q.original +
        '. Qwen named entry ' +
        q.named +
        '. ' +
        (q.named === q.excerpt
          ? 'That number is the position of the excerpt in this prompt. '
          : '') +
        '“' +
        words +
        '”',
    );
  }
  if (!notes.length) return '';
  return (
    '<aside class="review" id="commentary"><b>After the run · Commentary</b>' +
    notes.map((p) => '<p>' + esc(p) + '</p>').join('') +
    (oz
      ? '<div class="links" id="oz-path">' +
        Object.keys(data.oz_notes)
          .map((n) =>
            Number(n) === c.number
              ? '<b>Here · ' + n + '</b>'
              : link(
                  n,
                  {
                    394: 'Mombi',
                    409: 'Retelling',
                    445: 'Both clues',
                    447: 'Ranking',
                    448: 'First draft',
                    450: 'Decision',
                  }[n] +
                    ' · ' +
                    n,
                ),
          )
          .join('') +
        '</div>'
      : '') +
    '</aside>'
  );
}
function guide(tag, n) {
  const ids = data.guides[tag];
  if (!ids) return '';
  return `<aside class="review" id="guided"><b>After the run</b><p>${esc(data.notes[n]?.[1] || (tag === 'h3' ? 'Follow the correction from the first draft to the rewrite.' : 'Follow the same attribution error across two writing methods.'))}</p><div class="links">${ids
    .filter((i) => i !== n)
    .map((i) => link(i, data.notes[i][0] + ' · ' + i))
    .join('')}</div></aside>`;
}
function decisionsHome() {
  current = null;
  const rates = { ...data.score.C.primary?.rates, ...data.score.D.primary?.rates };
  const table = Object.keys(rates).length
    ? `<h2>Required parts and complete answers</h2>
    <div class="scroll"><table><thead><tr><th>Method</th><th>Parts</th><th>Complete</th><th>Substance</th><th>Extra errors</th></tr></thead>
    <tbody>${['whole', ...'DTCRBA', 'longer'].map((m) => `<tr><th scope="row">${modes[m] || (m === 'whole' ? 'Whole input · two attempts' : 'Longer draft')}</th>${['parts', 'complete', 'substance', 'extra'].map((k) => `<td>${percent(rates[m][k])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
    <small>Each request counts equally. Substance allows a formatting error. Complete requires the requested format too. Either reviewer can flag an unsupported addition.</small>`
    : '<p>Unable to grade every request. The comparison was withheld.</p>';
  $('#main').innerHTML =
    `<div class="label">Qwen · 12 development requests · ${data.activity.new} new calls</div>
  <h1>Which clues reached the writer?</h1>
  <p>Follow one reading into two experiments. Keep the words Qwen marked directly relevant, or let Qwen check its drafts against the original sources. Compare each answer to what Qwen wrote with the entire input.</p>
  <div class="grid">${['h3', 'b3', 'c1'].map((t) => `<a href="#case/${t}"><small>${caseName(t)}</small><strong>${{ b3: 'Follow two Oz books', h3: 'Track a correction', c1: 'Read source code' }[t]}</strong><span>Open request →</span></a>`).join('')}</div>
  ${table}
  <h2>Start with the user’s message</h2>
  <div id="items">${data.cases.map((c) => `<a href="#case/${c.id}"><b>${c.id.toUpperCase()}</b><span>${labels[c.id[0]]}${c.stream ? ' · in the prompt' : ''}</span><small>Open →</small></a>`).join('')}</div>
  <p>Each branch has its own history. Steps include calls from an earlier study and exact replays. The same physical reply can appear in several branches. These requests helped shape the experiments.</p>
  ${objPanel('Steps by origin and paired results', { activity: data.activity, scores: data.score, decision: data.decision, papers: data.native })}`;
}
function stepLabel(c) {
  if (!data.decisions) return 'Call ' + c.number;
  const kind = { new: 'New call', previous: 'Earlier recording · call', shared: 'Reused new call' }[
    c.source
  ];
  return 'Step ' + c.number + ' · ' + kind + ' ' + c.physical;
}
async function decisionCase(id, ticket, compare) {
  const [orig, c] = await Promise.all([fetchOne('start-' + id), fetchOne('case-' + id)]);
  if (ticket !== version) return;
  current = null;
  const first = (m, action) => lastAttempt(c.calls[m], action);
  const shortcuts = [
    ['D', 'work', 'Collected excerpts'],
    ['T', 'work', 'Ordinary excerpts'],
    ['C', 'work', 'First draft'],
    ['C', 'alternate', 'Second draft'],
    ['C', 'questions', 'Questions'],
    ['C', 'investigate', 'First check'],
    ['C', 'compose', 'Rewrite attempt'],
    ['R', 'investigate', 'Restricted check'],
    ['U', 'work', 'Whole input'],
  ];
  const diff = c.delivery.D;
  $('#main').innerHTML = `<section data-case="${id}"><div class="label">${caseName(id)}</div>
   <h1>${compare ? 'What did each method deliver?' : 'What did the user send?'}</h1>
   <div class="links">${link(c.calls.D[0], 'Follow the reading →')}<a class="button" href="#${compare ? 'case' : 'compare'}/${id}">${compare ? 'User prompt & sources' : 'Compare answers'}</a></div>
   ${
     compare
       ? `<p>Two independent readers graded each distinct reply without knowing its method. P means pass, F means fail, A means ungradable.</p>
    <div id="answers">${[...'DTCRBAUV'].map((m) => grades(c, m)).join('')}</div>
    <h2>Independent observations after grading</h2>
    ${c.reviews.map((v, i) => `<details><summary>Review ${i + 1}</summary><div class="metrics"><p>${esc(v.summary)}</p>${v.parts.map((p, j) => `<h3>Part ${j + 1}</h3>${['D', 'C'].map((m) => `<b>${modes[m]}</b><p>${esc(p[m].detail)}</p><p>Control · ${esc(p[m].control)}</p>`).join('')}`).join('')}</div></details>`).join('')}
    ${objPanel('Reference and grader comments', { reference: c.reference, comments: c.comments })}
    ${objPanel('Checked quotes, newly exposed byte ranges and reviews', { evidence: c.evidence, reviews: c.reviews })}`
       : `<div id="original"><h2>Original user prompt</h2><pre><span>${esc(orig.prompt)}</span></pre><h2>Earlier inputs · ${orig.sources.length}</h2>${orig.sources.map(([k, name, text], i) => panel(i + 1 + ' · ' + k + ' · ' + name, text)).join('') || '<p>All material was in the user message.</p>'}</div>
    ${c.goal ? panel('Recovered directions', c.goal) : ''}`
   }
   ${guide(id, 0)}
   <h2>Jump to a decision</h2>
   <div class="links">${shortcuts.map(([m, a, t]) => (first(m, a) ? link(first(m, a), t) : '')).join('')}</div>
   <p>${diff.direct.length} direct matches. ${diff.lost.reduce((n, r) => n + r.end - r.start, 0).toLocaleString('en-US')} bytes of the ordinary excerpts left out.${diff.fallback ? ' Fallback · ' + esc(diff.fallback) : ''}</p>
   ${objPanel('Selection order, exact matches and discarded ranges', diff)}
   <h2>Every step in each branch</h2>
   ${[...'DTCRUV'].map((m) => `<details><summary>${modes[m]} · ${c.calls[m].length} steps</summary><div class="metrics">${objPanel('Initial records', c.initial[m])}<div class="links">${c.calls[m].map((n) => link(n, n + ' · ' + titleFor(data.calls[n - 1]))).join('')}</div></div></details>`).join('')}</section>`;
}

async function claimShow(n, ticket) {
  const [c, after, segments] = await Promise.all(
    ['call-', 'after-', 'ranges-'].map((p) => fetchOne(p + n)),
  );
  if (ticket !== version) return;
  current = n;
  const jump = data.calls
    .filter((v) => v.case === c.tag)
    .map(
      (v) =>
        `<option ${v.number === n ? 'selected' : ''} value="${v.number}">${v.number} · ${v.method} · ${titleFor(v)}</option>`,
    )
    .join('');
  const later = data.calls[n];
  const prev = data.calls[n - 2];
  const path = (next) => next && next.case === c.tag && next.method === c.method;
  const advance = `<div class="links">${path(prev) ? link(n - 1, '← Previous') : `<a href="#case/${c.tag}">Original request</a>`}${path(later) ? link(n + 1, 'Next step →') : `<a class="button" href="#compare/${c.tag}">Compare answers →</a>`}</div>`;
  const findings = after.filter((e) => e.action === 'finding' && e.result);
  const selected = after.find((e) => e.action === 'result');
  $('#main').innerHTML = `<section data-run="call-${n}">
      <div class="bar"><div class="label">${caseName(c.tag)} · ${modes[c.method]}</div><select aria-label="Choose a call" id="jump">${jump}</select></div>
      <h1>${titleFor(c)}</h1>
      <div class="bar"><div><b>${esc(c.model)}</b><small>${stepLabel(c)} · ${esc(c.path)} · ${c.tokens[0].toLocaleString('en-US')} in · ${c.tokens[1]} out · ${c.window.toLocaleString('en-US')} window</small></div>${advance}</div>
      <div class="links"><button id="start">User request &amp; sources</button><a href="#compare/${c.tag}" class="button">Compare replies</a><button class="primary" id="here">Note or question</button></div>
      <div id="original"></div>
      <h2>What Qwen received</h2>
      <p>One message. No tools or access to files beyond this input.${data.decisions && c.source !== 'new' ? (c.method === 'U' || c.method === 'V' ? ' Original whole-input attempt.' : ' Myrmia reused the exact recorded reply for this step.') : ''}${c.method === 'R' ? ' This comparison can search only the writer’s excerpts.' : ''}</p>
      ${panel('Exact prompt', c.prompt)}
      ${
        segments.length
          ? `<details id="excerpts"><summary>${segments.length} original range${segments.length === 1 ? '' : 's'} in this prompt</summary><div class="metrics">${segments
              .map((s, i) => {
                const r = c.ranges[i];
                return panel(
                  'Entry ' +
                    r.ordinal +
                    ' · ' +
                    r.kind +
                    ' · ' +
                    r.name +
                    ' · bytes ' +
                    r.start +
                    '–' +
                    (r.end - 1),
                  s,
                );
              })
              .join('')}</div></details>`
          : ''
      }
      ${panel('Complete request and settings', c.sent.body)}
      <h2>How Qwen replied</h2>
      <pre id="response"><span>${esc(c.text)}</span></pre>
      ${panel('Complete provider response', c.received.body)}
      <h2>What changed</h2>
      <aside>${esc(consequences(c, after))}</aside>
      ${findings.map((e) => `<b>Checker’s interpretation</b><p>${esc(e.result.finding)}</p>` + e.result.evidence.map((x) => `<small>Entry ${x.ref.ordinal} · ${esc(x.ref.name)} · bytes ${x.ref.start}–${x.ref.end - 1}</small><pre class="quote"><span>${esc(x.before)}<mark>${esc(x.quote)}</mark>${esc(x.after)}</span></pre>`).join('')).join('')}
      ${selected ? panel('Answer actually stored', selected.text) : ''}
      ${data.decisions ? (data.notes[n] ? guide(c.tag, n) : '') : lookBack(c)}
      ${objPanel('All records between this call and the next', after)}
      ${advance}
      <small>${data.decisions ? 'All branches in the walkthrough' : 'All attempts in physical order'}</small>${steps(n)}
    </section>`;
  controls(c, ticket, 'The exact message for this step is shown separately below.');
}

async function render() {
  const ticket = ++version;
  const [, where, num] = location.hash.match(/^#(call)\/(\d+)$/) || [];
  try {
    if (data.claims || data.decisions) {
      const m = location.hash.match(/^#(case|compare)\/([pbch][1-3])$/);
      if (m) await (data.decisions ? decisionCase : claimCase)(m[2], ticket, m[1] === 'compare');
      else if (where) await claimShow(Number(num), ticket);
      else if (data.decisions) decisionsHome();
      else claimsHome();
    } else if (where)
      await (data.choosing ? choiceShow : data.writing ? writingShow : show)(Number(num), ticket);
    else if (data.choosing) choiceHome();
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
          `<article><a href="#call/${Number(d.run.slice(5))}">${data.decisions ? 'Step' : 'Call'} ${Number(d.run.slice(5))} · ${esc(d.kind)}</a><p>${esc(d.text)}</p>${d.reply ? '<small>Later local reply</small><p>' + esc(d.reply) + '</p>' : ''}</article>`,
      )
      .join('') || 'No saved notes yet.';
}
function feedback(n) {
  active = n;
  $('#where').textContent = n ? (data.decisions ? 'Step ' : 'Call ') + n : 'Saved feedback';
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
    if (data.decisions) {
      document.title = 'Myrmia · Following the clues';
      $('nav span').textContent = '/ Following the clues';
    }
    if (data.claims) {
      document.title = 'Myrmia · Checking sources';
      $('nav span').textContent = '/ Checking sources';
    }
    if (data.choosing) {
      document.title = 'Myrmia · Choosing an answer';
      $('nav span').textContent = '/ Choosing an answer';
    }
    if (data.writing) {
      document.title = 'Myrmia · The writing comparison';
      $('nav span').textContent = '/ The writing comparison';
    }
    window.addEventListener('hashchange', render);
    render();
  })
  .catch((e) => ($('#main').textContent = e.message));
