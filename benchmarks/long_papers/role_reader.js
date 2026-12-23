const variants = {C:"Original instructions", S:"Separate role", F:"Role and full paper"};
const timeline = records.calls;
const names = timeline.map((r,i) => "Call " + (i+1) + " · " + r.name);
const end = records.error ? "Collection stopped" : "Collection complete";
const steps = ["Starting request", ...names, end];
const jumpTo = (n) => move("trial",n);

function context(parent,r) {
  add(parent,"p",r.history
    ? "Saved draft from " + r.key + ". Its original reviewer began at call " + r.history.call + "."
    : "Constructed control draft. No original caller received this text.","sub");
  add(parent,"strong","Original user request");
  literal(parent,r.question,"prompt goal");
  add(parent,"strong","Candidate under review");
  literal(parent,r.candidate,"prompt draft");
}

function outcome(r) {
  if (r.stats.flags.length) return "Flagged response. No decision credited.";
  return r.stats.tool ? "Tool request recorded. No command ran." :
    "Parser result · " + r.stats.verdict + ". Independent support checks are separate.";
}

function renderTrial() {
  const [id,pos] = location.hash.slice(1).split("/");
  const n = id === "trial" && /^\d+$/.test(pos) && Number(pos)<steps.length ? Number(pos) : 0;
  startStep("trial",n,steps,i=>steps[i]);
  document.querySelectorAll(".rail span").forEach((badge,i)=>{
    badge.textContent = i>0 && i<steps.length-1 ? i : "·";
    step.options[i].text = steps[i];
  });
  document.querySelector("#meter").textContent=timeline.length+" verified calls";
  document.querySelector("footer").textContent =
    "Private replay · One independent request per call. No reply entered a later prompt.";
  if (n===0) {
    const intro=box(panel,"First-turn reviewer experiment","intro");
    add(intro,"p","The experiment reused saved candidates. Each call checks one draft in isolation. Next follows the actual order of sends. No command, repair or publication followed a reply.");
    if(timeline.length) context(intro,timeline[0]);
    return;
  }
  if(n===steps.length-1) {
    const last=box(panel,end,"intro");
    field(last,"Verified calls",timeline.length+" of "+records.planned);
    const fault=records.stop;
    if (fault) {
      field(last,"Interrupted",fault.case+" · "+fault.dispatch+" · excluded from scoring");
      if(fault.before && fault.after)
        field(last,"Connected endpoints",fault.before.connected+" before · "+fault.after.connected+" after");
      field(last,"Never started",String(records.planned-timeline.length-1));
      if(fault.record) {
        field(last,"Model",fault.model);
        raw(last,"Exact unclosed request",fault.record.payload);
        literal(details(last,"Unclosed response"),fault.record.content,"answer");
      }
      raw(last,"Interrupted record",fault);
    }
    if(records.error) field(last,"Stop record",records.error+" · no paired comparison or advancement");
    field(last,"Caller outcome","No user run was made in this experiment.");
    return;
  }
  const r=timeline[n-1];
  panel.querySelector("h1").textContent="Review "+n+" · "+variants[r.arm];
  add(panel,"p",r.name+" · "+(r.history?"Saved candidate":"Constructed control")+" · independent first turn","route");
  const send={call:r.name,payload:r.record.payload,role:{kind:"verify"}};
  const {payload,...receipt}=r.record;
  const view=callView(send,{...receipt,model:r.model},"Reviewer · isolated diagnostic");
  const {input,effects}=view;
  effects.querySelector(".sub").remove();
  const slot=field(input,"Messages","","input");
  const transcript=details(slot,"Exact prompt · "+payload.messages.length+" message"+(payload.messages.length===1?"":"s"));
  transcript.className="transcript";
  payload.messages.forEach((m,i)=>{
    add(transcript,"strong",(i+1)+" · "+m.role);
    literal(transcript,m.content,"prompt message");
  });
  field(input,"Text commands","Guidance from the original review is present. This collector runs no tools.","input");
  const preview=add(input,"div",null,"preview");
  input.querySelector("h2").after(preview);
  add(preview,"p","User question within the review request","excerpt-label");
  const question=r.question.split("\n")[0];
  add(preview,"div",question,"snippet");
  btn(preview,"Locate in prompt",()=>{
    transcript.open=true;
    const message=Array.from(transcript.querySelectorAll(".message")).at(-1);
    const start=message.textContent.lastIndexOf("\nREQUEST: "+r.question);
    if(start<0) return;
    const offset=start+"\nREQUEST: ".length;
    const range=new Range();
    range.setStart(message.firstChild,offset);
    range.setEnd(message.firstChild,offset+question.length);
    const selection=window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    message.tabIndex=-1;
    message.focus({preventScroll:true});
    message.scrollIntoView({block:"center"});
    message.scrollTop+=range.getBoundingClientRect().top-message.getBoundingClientRect().top-24;
  },"preview-link");
  accessView(input,send,r.arm==="F"?"Complete paper.txt inline, excerpts and summary":"Excerpts and summary from paper.txt");
  const draft=details(input,"Original request and draft");
  preview.after(draft);
  context(draft,r);
  responseView(panel.querySelector(".reply"),receipt.tools);
  effects.querySelector("h2").after(add(effects,"p",outcome(r),"result-line"));
  field(effects,"Shared storage","No workspace operation or shared note.");
  field(effects,"Other nodes","No reply forwarded. Each call starts independently.");
  field(effects,"Artifacts","No draft changed or published.");
  field(effects,"Records","Saved receipt, service checks and usage for "+r.name+".");
  field(effects,"Cost",r.stats.input+" input · "+r.stats.generated+" generated · "+r.stats.seconds.toFixed(2)+" seconds · $0");
  const compare=add(effects,"div",null,"choices");
  timeline.forEach((other,i)=>{
    if(other.key===r.key && i+1!==n) btn(compare,"Same draft · "+variants[other.arm],()=>jumpTo(i+1));
  });
}
example.add(new Option("Reviewer experiment","trial"));
step.onchange=()=>jumpTo(step.value);
window.addEventListener("hashchange",renderTrial);
window.addEventListener("DOMContentLoaded",renderTrial);
