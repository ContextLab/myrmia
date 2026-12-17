"""Build a standalone two-run comparison from audited HotpotQA pilot records."""

from benchmarks import study_gate
import argparse
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from . import complete_hotpot as study, hotpot, score_complete_hotpot as scoring


def read_panel(dataset, folder):
    study_gate.legacy_entry("hotpot_report.read_panel")
    summary = scoring.report(dataset, folder)
    items = json.loads((folder / "items.json").read_text())
    usage = folder / "usage.json"
    totals = defaultdict(lambda: dict(calls=0, tokens=0))
    if usage.exists():
        for record in json.loads(usage.read_text()):
            key = record["qid"], record["mode"]
            scoring.require(
                key[0] in {r["id"] for r in items} and key[1] in study.MODES,
                "Unknown server log entry",
            )
            totals[key]["calls"] += 1
            totals[key]["tokens"] += record["input_tokens"] + record["output_tokens"]
        for mode in study.MODES:
            summary["totals"][mode]["measured"] = {
                k: sum(totals[r["id"], mode][k] for r in items) for k in ("calls", "tokens")
            }
    for row in items:
        reader = row["arms"]["reader"]
        path = folder / "state" / "complete" / (reader["id"] + ".db")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            row["nodes"] = [
                dict(n)
                for n in db.execute(
                    "SELECT id,level,role,status,parent,file,summary FROM nodes ORDER BY id"
                )
            ]
        # Diagnostics only. An ID in a note does not establish factual accuracy.
        nodes = {node["id"]: node for node in row["nodes"]}
        writer = next(n for n in row["nodes"] if n["role"] == "write")
        parents = [n for n in row["nodes"] if n["parent"] == writer["id"]]
        row["writer_ids"] = sorted(
            set(reader["gold_ids"])
            & {key for n in parents for key in hotpot.refs(n["summary"] or "")}
        )
        branches = set()
        for node in row["nodes"]:
            if node["role"] != "read":
                continue
            if not any(ord(key[0]) - ord("A") == node["file"] for key in reader["gold_ids"]):
                continue
            while node["parent"] != writer["id"]:
                node = nodes[node["parent"]]
            branches.add(node["id"])
        row["cross_root"] = len(branches) > 1
        for mode, arm in row["arms"].items():
            if usage.exists():
                total = totals[row["id"], mode]
                scoring.require(
                    total["tokens"] >= arm["input_tokens"] + arm["output_tokens"]
                    and total["calls"] == (arm["calls"] if arm["calls"] is not None else 1),
                    "Incomplete server log",
                )
                arm["measured"] = total
    return dict(summary=summary, items=items)


def render(dataset, folders, output):
    study_gate.legacy_entry("hotpot_report.render")
    scoring.require(1 <= len(folders) <= 2, "Supply the primary and optionally the follow-up")
    panels = [read_panel(dataset, folder) for folder in folders]
    rows = study.cases(dataset, panels[0]["summary"]["n"])
    for p in panels:
        scoring.require([i["id"] for i in p["items"]] == [r["id"] for r in rows], "Mismatched IDs")
    payload = dict(panels=panels, contexts=[hotpot.passages(q["context"]) for q in rows])
    text = json.dumps(payload, ensure_ascii=False).replace("<", r"\u003c")
    output.write_text(TEMPLATE.replace("PAYLOAD", text), encoding="utf-8")


TEMPLATE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>HotpotQA · Myrmia paired pilot</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:24px;max-width:1120px;background:#f6f5ed;color:#153a36;font:14px/1.45 system-ui,sans-serif}
h1{font-size:1.9rem;letter-spacing:-.04em;margin:4px 0}h2{font-size:1.12rem;margin:0 0 10px}p{max-width:92ch}
h3{margin:8px 0;font-size:1rem}small,.muted{color:#506b65}a{color:#125648}section{background:#fffef9;border:1px solid #d1ded4;border-radius:16px;margin:14px 0;padding:16px}
button,select{font:inherit;color:inherit;background:#fffef9;border:1px solid #81a098;border-radius:7px;padding:6px 11px;cursor:pointer;max-width:100%}
button[aria-pressed=true]{color:white;background:#15423a}button:hover,a:hover{outline:1px solid #336258}
.tools{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;white-space:nowrap}
td,th{font-size:13px;padding:8px;text-align:right;border-bottom:1px solid #dfe8e1}th:first-child,td:first-child{text-align:left}
td.focus{font-weight:750;background:#d4f4e5}.selector{display:flex;flex-wrap:wrap;gap:5px}.selector button{width:46px;padding:6px}
.answers{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
article{border-radius:10px;background:#f0f3ec;padding:12px;overflow-wrap:anywhere}.bad{background:#ffe9d6;color:#693814}
pre{font:13px/1.55 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:600;margin:8px 0}
details{border-top:1px solid #d6e2db;padding:4px 0}.fact{margin:8px 0;padding:8px 10px;border-left:3px solid #619884}
.trace{display:grid;gap:4px;grid-template-columns:8rem 1fr;margin:8px 0;overflow-wrap:anywhere}
@media(max-width:720px){body{padding:10px}.answers{grid-template-columns:1fr}.trace{grid-template-columns:1fr}}
</style>
<main>
<small>MYRMIA &nbsp; / &nbsp; HOTPOTQA DISTRACTOR &nbsp; / &nbsp; DEVELOPMENT SET</small>
<h1>Can a small reader keep the evidence?</h1>
<p>One local Llama 3.2 3B model. The reader has 1,024 tokens per call. Prefix gets one 1,024-token call with as many initial lines as fit. Full gets one 8,192-token call with every article.</p>
<div class="tools" id="panels"></div>
<section id="overall"></section>
<section><h2>Inspect a question</h2><div id="list" class="selector"></div><div id="item"></div></section>
<p class="muted">Scores run from 0 to 100. EM means exact match. Joint F1 requires both answer overlap and evidence overlap on the same question. Each failed run earns zero. Token and time totals cover the displayed run only. Both configurations use the same questions. Answers and notes show the original model text.</p>
<p><a href="https://hotpotqa.github.io/">HotpotQA</a> by Yang et al. (EMNLP 2018), distractor validation sample. Questions, Wikipedia passages and adapted records under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. This local pilot is not a leaderboard submission.</p>
</main>
<script>
const data=PAYLOAD;
const byId=id=>document.getElementById(id), names={reader:"Complete reader",prefix:"One shot · prefix",full:"One shot · full"};
const esc=x=>String(x??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const fmt=x=>(100*x).toFixed(1), count=n=>n.toLocaleString("en-US");
let index=0,panel=0;
function openSelection(){
 const params=new URLSearchParams(location.hash.slice(1));
 panel=params.get("run")==="followup"&&data.panels.length===2?1:0;
 const n=Number(params.get("q"));
 index=Number.isInteger(n)&&n>0&&n<=data.panels[panel].items.length?n-1:0;
 display()
}
function select(i,j){
 location.hash='run='+(i?'followup':'primary')+'&q='+(j+1);
}
function makeButton(name,active,onclick){
 const b=document.createElement("button");b.textContent=name;b.setAttribute("aria-pressed",active);b.onclick=onclick;return b
}
function display(){
 const p=data.panels[panel], s=p.summary;
 byId("panels").replaceChildren(...data.panels.map((_,i)=>makeButton(i?"Whitespace preserved · follow-up":"Original server · primary",i===panel,()=>select(i,index))));
 const t=Object.entries(names).map(([key,name])=>{
 const v=s.totals[key];
 return '<tr><td>'+name+'</td><td>'+v.complete+'/'+s.n+'</td>'+["em","f1","sp_em","sp_f1","joint_em","joint_f1"].map(k=>'<td class="'+(k==="joint_f1"?"focus":"")+'">'+fmt(v[k])+'</td>').join("")+
 '<td>'+count(v.measured?.calls??v.calls)+'</td><td>'+count(v.measured?.tokens??(v.input_tokens+v.output_tokens))+'</td><td>'+v.seconds.toFixed(1)+'</td></tr>'
 }).join("");
 const d=s.joint_f1_reader_minus.prefix;
 const finished=p.items.filter(q=>q.arms.reader.status==="complete");
 const all=finished.filter(q=>q.writer_ids.length===q.arms.reader.gold_ids.length);
 const crosses=p.items.filter(q=>q.cross_root);
 const reader=s.totals.reader;
 byId("overall").innerHTML='<h2>'+s.n+' matched questions</h2><div class="scroll"><table><thead><tr><th>Method</th><th>Complete</th><th>Answer EM</th><th>Answer F1</th><th>Fact EM</th><th>Fact F1</th><th>Joint EM</th><th>Joint F1</th><th>Calls</th><th>Tokens</th><th>Seconds</th></tr></thead><tbody>'+t+'</tbody></table></div>'+
 '<p><b>Reader minus prefix</b> &nbsp; '+fmt(d.difference)+' joint F1 points · 95% paired bootstrap interval ['+fmt(d.low)+', '+fmt(d.high)+'] · '+d.wins+' wins, '+d.losses+' losses, '+d.ties+' ties'+(d.paired_p==null?'':' · paired p = '+Number(d.paired_p.toPrecision(3)))+'.</p>'+
 '<p><b>Evidence flow</b> &nbsp; The reader verified '+count(reader.bytes)+' of '+count(reader.total_bytes)+' labeled bytes. In '+all.length+' of '+finished.length+' completed runs, the notes sent to the writer mentioned every reference ID. Of those, '+all.filter(q=>q.arms.reader.scores.em).length+' had an exact answer.</p>'+
 '<p>In '+crosses.length+' questions, the annotated articles span both branches of the final merge. The reader answered '+crosses.filter(q=>q.arms.reader.scores.em).length+' of these exactly. It made '+p.items.reduce((n,q)=>n+q.arms.reader.questions.length,0)+' scratchpad requests overall.</p>'+
 '<small>'+(panel?'The server preserves space before punctuation. The model, prompts and questions are unchanged.':'When the server changed whitespace in its prompt echo, the delivery check rejected the call. This affected both the reader and direct controls.')+
 (s.totals.reader.measured?" Server logs include rejected calls.":" Token totals include verified receipts only and are lower bounds.")+'</small>';
 byId("list").replaceChildren(...p.items.map((row,i)=>makeButton(String(i+1).padStart(2,"0"),i===index,()=>select(panel,i))));
 const q=p.items[index], a=q.arms.reader, context=data.contexts[index];
 const facts=a.gold_ids.map(key=>{const [title,_,text]=context[key];return '<div class="fact"><b>'+key+' · '+esc(title)+'</b> '+esc(text)+'</div>'}).join("");
 const answers=Object.entries(names).map(([key,label])=>{
 const r=q.arms[key];return '<article class="'+(r.status==="complete"?"":"bad")+'"><b>'+label+'</b><pre>'+esc(r.response||r.error)+'</pre><small>Answer F1 '+fmt(r.scores.f1)+' · Fact F1 '+fmt(r.scores.sp_f1)+' · Joint F1 '+fmt(r.scores.joint_f1)+'<br>'+count(r.bytes)+' / '+count(r.total_bytes)+' labeled bytes verified</small></article>'
 }).join("");
 const tree=[...new Set(q.nodes.map(n=>n.level))].reverse().map(level=>{
 const nodes=q.nodes.filter(n=>n.level===level);
 return '<details><summary>Level '+level+' · '+nodes[0].role+' × '+nodes.length+'</summary>'+nodes.map(n=>'<div class="trace"><b>#'+n.id+(n.file==null?'':' · Article '+String.fromCharCode(65+n.file))+(n.parent?' → #'+n.parent:'')+'</b><div>'+esc(n.summary??n.status)+'</div></div>').join("")+'</details>'
 }).join("");
 const pad=a.questions.map(m=>'<pre>'+esc(m.question)+'\n'+esc(m.reply||"Unresolved")+'</pre>').join("");
 const ids=Object.entries(a.retained_ids).map(([k,v])=>'Level '+k+' &nbsp; '+(v.join(", ")||'none')).join(" &nbsp; → &nbsp; ");
 byId("item").innerHTML='<p class="muted">'+esc(q.type)+' · '+esc(q.id)+(q.cross_root?' · Evidence spans both final branches':'')+'</p><h2>'+esc(q.question)+'</h2><p>Reference answer &nbsp; <strong>'+esc(q.gold)+'</strong></p><div class="answers">'+answers+'</div><h3>Annotated supporting sentences</h3>'+facts+
 '<h3>Reference IDs mentioned in reader notes</h3><p>'+ids+'</p><small>An ID can disappear while the fact survives, or be copied with an incorrect claim. Open a level to check the actual notes.</small><h3>Reader trace</h3>'+tree+
 '<details><summary>Scratchpad · '+a.questions.length+' shared requests</summary>'+pad+'</details>'+
 '<details><summary>All labeled sentences · '+a.documents+' articles</summary>'+Object.entries(context).map(([id,[title,_,sentence]])=>'<p><b>'+id+' · '+esc(title)+'</b> '+esc(sentence)+'</p>').join("")+'</details>';
}
window.addEventListener("hashchange",openSelection);
openSelection();
</script></html>"""


if __name__ == "__main__":
    study_gate.legacy_entry("hotpot_report.main")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    render(args.dataset, args.folders, args.output)
