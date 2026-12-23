"use strict";

let caseTab = "brief";
const workflowCase = id => state.cases.find(c => c.id === id);
const roleSettings = a => state.policies[a.role];
const guidedMode = () => state.provider === "guided";

const modelFor = a => a.models?.[state.provider] || state.model;

function agentSummary(a) {
  const count = Object.keys(a.working).length;
  return `<div class="summary-tags">
    <span>${icon("BrainCircuit",14)} ${a.lessons.length} saved notes</span>
    <span>${icon("Wrench",14)} ${roleSettings(a).tools.length} tools</span>
    <span>${icon("History",14)} ${count} case${count === 1 ? "" : "s"}</span>
  </div>`;
}

function agentControls(a) {
  const settings = roleSettings(a);
  return `${agentSummary(a)}
    <div class="actions">
      ${btn("memory","Memory","BrainCircuit","secondary",a.id)}
      ${a.active ? btn("configure","Prompt & tools","SlidersHorizontal","secondary",a.id) : ""}
    </div>
    ${a.active&&!guidedMode()?`<div class="actions">${btn("override","Model · "+modelFor(a),"Cpu","bare",a.id)}</div>`:""}
    <details class="trace"><summary>Review settings</summary>
      <p>${safe(settings.format)} format · Role policy v${settings.version}</p>
      <p>${settings.tools.map(k=>safe(state.toolNames[k])).join(" · ") || "All tools disabled"}</p>
    </details>`;
}

function configDialog(id) {
  const a = agent(id), policy = roleSettings(a);
  const controls = state.eligibleTools[a.role].filter(k=>k!=="checklist"||hasPack("handbook")).map(key=>`<label class="check">
    <input type="checkbox" value="${key}" name="tools" ${policy.tools.includes(key)?"checked":""}>${safe(state.toolNames[key])}</label>`);
  dialog(a.name + " · Prompt & tools", `<form data-form="configure" data-id="${id}">
    <details class="trace" open><summary>Current system instructions · v${policy.version}</summary>
      <p class="pre">${safe(state.prompts[id])}</p>
    </details>
    ${select("format","Response style",state.formats,policy.format)}
    <div class="stack compact"><h3>Enabled tools</h3>${controls.join("")}</div>
    <small>Changes apply to this role and its successors. Each tool reads a fixed set of case fields. The bundled MCP checklist receives only the workflow name.</small>
    ${send("Save role settings","Check")}</form>`);
}

function noteDialog(id, note=null) {
  const a = agent(id);
  const scopes = Object.keys(state.groups).filter(group=>a.role==="chief"||state.groups[group].includes(a.role));
  const source = note?.sourceCase && workflowCase(note.sourceCase);
  const version = source ? (source.evidenceVersion??0) : 0;
  dialog((note?"Review note for ":"Save a note for ") + a.name, `<form data-form="${note?"reviseNote":"remember"}" data-id="${safe(id)}">
    ${note?`<input type="hidden" name="lesson" value="${safe(note.id)}">`:""}
    ${source?`<details class="trace" open><summary>${safe(note.source)} · Evidence v${version+1}</summary>
      <p class="pre">${safe(source.notes)}</p></details>
      <small>Check the note against this evidence before approving it again.</small>`:""}
    ${area("text","Long-term note","Example: Include the approval date in every access review.",note?.text??"",600)}
    ${select("scope","Recall for",[...scopes,"All workflows"],note?.scope)}
    <label>Optional expiry · start of day UTC<input name="expires" type="date" value="${safe(note?.expires)}"></label>
    <label class="check"><input type="checkbox" name="pinned" ${note?.pinned?"checked":""}>Prioritize this note</label>
    <small>This agent may send the note to the selected model when the scope matches. Keep sensitive case details in the case.</small>
    ${note?"<small>Approval replaces this note for future reviews. Replies and excerpts that relied on the old note leave working memory. Case history stays intact.</small>":""}
    ${send(note?"Approve revision":"Approve and save","Check")}</form>`);
}

function memoryBody(a) {
  const today = new Date().toISOString().slice(0,10);
  const notes = a.lessons.slice().reverse().map(note=>{
    const source = note.sourceCase && workflowCase(note.sourceCase);
    const stale = note.sourceCase && (!source || (note.sourceVersion??0)!==(source.evidenceVersion??0));
    const expired = note.expires && note.expires <= today;
    const id = a.id+"."+note.id;
    return `<section class="lesson">
      <small>${note.pinned?"Priority · ":""}${safe(note.scope)} · ${safe(note.source)}${source?" v"+safe((note.sourceVersion??0)+1):""} · ${when(note.at)}${note.expires?" · "+(expired?"Expired ":"Expires ")+safe(note.expires):""}</small>
      ${note.needsReview?"<p><strong>Recall paused after restore</strong> · Check for later corrections or removal before approving this note.</p>":""}
      ${stale?"<p><strong>Recall paused</strong> · Source evidence changed or was withdrawn. Check whether the note is still permitted before approving again.</p>":""}
      ${expired?"<p><strong>Recall paused · expired</strong> · Review the expiry before approving again.</p>":""}
      ${!note.needsReview&&!stale&&!expired?"<p><strong>Approved for recall</strong> · Still subject to current scope and permissions.</p>":""}
      <p class="pre">${safe(note.text)}</p>
      <div class="actions">
        ${a.active?btn("editNote",note.needsReview||stale||expired?"Review note":"Edit","Pencil","secondary",id):""}
        ${btn("forget","Remove","Trash2","bare",id)}
      </div>
    </section>`;
  });
  const working = Object.entries(a.working).reverse().map(([id,items])=>{
    const c=workflowCase(id);
    if(!c) return "";
    return `<details class="trace"><summary>${caseNumber(c)} · ${safe(c.title)} (${items.length})</summary>
      ${Object.entries(a.digests?.[id]||{}).map(([k,v])=>`<p class="pre"><small>Earlier · ${safe(k)} · Evidence v${safe((a.excerptSources?.[id]?.[k]?.version??0)+1)}</small>${safe(v)}</p>`).join("")}
      ${items.map(t=>`<p class="pre"><b>${safe(t.kind)}</b> · ${t.historyOnly?"History only · ":""}${safe(t.text)}</p>`).join("")}
      ${btn("clearContext","Clear this context","RotateCcw","bare",a.id+"."+id)}
    </details>`;
  });
  return `<div class="memory-heading"><h3>Long-term memory</h3>${a.active?btn("note","Add note","Plus","secondary",a.id):""}</div>
    <p>Up to ${state.recall} approved notes per run, ranked by scope, priority, related terms and recency. Potentially conflicting pairs are withheld.</p>
    ${notes.join("")||'<p class="quiet">No approved notes yet.</p>'}
    <div class="memory-heading"><h3>Working memory</h3></div>
    <p>Last ${state.window} entries per case, plus short excerpts of older entries. A changed or withdrawn source removes dependent context. Clearing context keeps the original case records.</p>
    ${working.join("")||'<p class="quiet">No recent context.</p>'}
    ${a.memory.length?`<details class="trace"><summary>Previous release · archived feedback</summary><p>${a.memory.map(safe).join("<br>")}</p></details>`:""}
    <div class="actions">${btn("agent","Agent profile","ArrowLeft","bare",a.id)}</div>`;
}

function executionList(runs) {
  if(!runs.length) return '<div class="pad"><p>No runs yet. Start a case to see the first assignment.</p></div>';
  return runs.map(r=>{
    const who = agent(r.agent), c=workflowCase(r.case);
    const label = c ? caseNumber(c) : "Unassigned";
    return `<button class="row" data-act="trace" data-id="${r.id}">${bot(who.role)}
      <span class="text"><strong>${safe(r.agentName||who.name)} · ${safe(r.kind)}</strong>
      <small>${label} · ${when(r.at)} · ${r.tools.length} tools · ${r.calls} model requests</small></span>
      <span class="chip ${r.status==="Complete"?"c-Verified":"c-Review"}">${safe(r.status)}</span>
      ${icon("ChevronRight",16)}</button>`;
  }).join("");
}

function qualityPanel(){
  const m=state.measurements;
  if(!m)return "";
  const g=m.grades;
  return `<section class="card pad">
    <h2>Review quality</h2>
    <p>${m.completed} completed runs · ${m.interrupted} failed or interrupted · ${m.disputed} runs with conflicting notes</p>
    <p>${m.cited} of ${m.checked} checked outputs cite known passages without unknown IDs. Read the passages to verify each claim.</p>
    <small>Owner grades · ${g.correct||0} correct · ${g.escalate||0} escalations · ${g.blocked||0} blocked · ${g.error||0} material errors</small>
  </section>`;
}
function evidenceTrace(r,a){
  const e=r.evidence;
  const conflicts=(r.conflicts||[]).map(id=>a.lessons.find(n=>n.id===id)?.text||"Note removed");
  return (conflicts.length?`<details open class="trace"><summary>Potential conflict · notes withheld</summary>
    ${conflicts.map(n=>`<p>${safe(n)}</p>`).join("")}</details>`:"")+
    (e?`<details open class="trace"><summary>${safe(e.status)} · Evidence v${e.version}</summary>
     <p>${safe(e.source)}</p><small>Verify each claim against its passage. Only reference IDs are checked automatically.</small>
     ${e.invalid.length?`<p>Unknown IDs · ${safe(e.invalid.join(", "))}</p>`:""}
     ${Object.entries(e.references).map(([id,text])=>`<p class="pre"><b>[${safe(id)}]</b> ${safe(text)}</p>`).join("")}</details>`:"");
}
function runsPage(){
  return `${heading("Agent runs","Inspect case assignments, tool results and model use.")}
    ${qualityPanel()}<section class="card">${executionList(state.runs)}</section>`;
}

function traceBody(r) {
  const a=agent(r.agent), c=workflowCase(r.case);
  const tools=r.tools.map(item=>`<details class="trace" open>
    <summary>${safe(state.toolNames[item.name])} · ${safe(item.status)}</summary>
    <p class="pre">${safe(item.result||"No result returned.")}</p></details>`);
  const notes=r.notes.map(id=>a.lessons.find(n=>n.id===id)?.text || "Note removed");
  return `<div class="inline">${bot(a.role)}<div><strong>${safe(r.agentName||a.name)} · ${safe(r.kind)}</strong>
    <small>${safe(r.status)} · ${when(r.at)}</small></div></div>
    ${r.sourceOnly?"<p>Independent assessment · This reviewer received the current source without the specialist’s draft or agent memory.</p>":""}
    ${evidenceTrace(r,a)}<dl><dt>Identity</dt><dd>${r.identityVersion?"v"+r.identityVersion:"Earlier release"}</dd><dt>Source</dt><dd>${safe(r.model||"Local rules")}</dd>
      <dt>Model use</dt><dd>${r.calls} requests · ${r.tokens} reported tokens</dd>
      <dt>Recall</dt><dd>${safe(r.retrieval||"Earlier run")}</dd><dt>Context</dt><dd>${r.working} recent entries · ${r.excerptCount||0} excerpts · ${r.notes.length} approved notes${r.historyOnly?" · History only":""}</dd>
      <dt>Skills</dt><dd>${(r.skillPacks||[]).map(i=>safe(i.name)+" v"+i.version).join(", ")||"None"}</dd>
      <dt>Learned checks</dt><dd>${(r.procedures||[]).map(id=>{const v=state.rules.find(x=>x.id===id);return v?safe(v.name)+" v"+v.version:"Archived";}).join(", ")||"None"}</dd></dl>
    ${notes.length?`<details class="trace"><summary>Recalled notes</summary>${notes.map(t=>`<p>${safe(t)}</p>`).join("")}</details>`:""}
    <h3>Tool results</h3>${tools.join("")||"<p>No tools executed.</p>"}
    <details class="trace"><summary>Role instructions · v${r.version}</summary>
      <small>${r.model?"Sent with the case context":"Configured for model use. This run used local rules."}</small>
      <p class="pre">${safe(r.instructions)}</p>
      ${r.selectionPrompt?`<h3>Tool selection</h3><p class="pre">${safe(r.selectionPrompt)}</p>`:""}
    </details>
    ${c?`<div class="actions">${btn("case","Open "+caseNumber(c),"ArrowRight","secondary",c.id)}</div>`:"" }`;
}

function caseNavigation(c) {
  const tabs=[["brief","Briefs"],["discussion","Case room"],["followups","Follow-ups"],["trace","Run history"]];
  return `<div class="case-tabs" role="group" aria-label="Case sections">${tabs.map(([k,label])=>`<button type="button" class="${k===caseTab?"tab chosen":"tab"}" data-act="caseTab" data-id="${k}" aria-pressed="${k===caseTab}">${safe(label)}</button>`).join("")}</div>`;
}

function caseRoom(c){
  const a=agent(c.agent);
  const note=guidedMode() ? "Guided mode returns a checklist. Connect a model for conversation." :
      "Your case, profile and relevant memory go to the selected agent’s model. "+a.name+" uses "+modelFor(a)+". "+chief().name+" uses "+modelFor(chief())+".";
  const composer=`<form data-form="ask" class="pad">
    ${select("to","Ask", [["agent",a.name+" · "+nameOf(a.role)],["chief",chief().name+" · Security chief"]])}
    ${area("question","Question about this case","Which approval is still missing from the record?", "",800,3)}
    <small>${safe(note)}</small>
    <small>Hushcrew runs only the checks enabled for this role and step.</small>
    ${send(guidedMode()?"Run checklist":"Ask agent","Send")}
  </form>`;
  return `<section class="card"><div class="bar"><h2>Case room</h2></div>
    ${closed(c)?"":composer}
    ${c.messages.slice().reverse().map(item=>record(item,"messages")).join("")}</section>`;
}

function followupList(c){
  const controls=closed(c)?"":btn("task","Add follow-up","Plus","secondary");
  return `<section class="card"><div class="bar"><h2>Follow-ups</h2>${controls}</div>
    <div class="pad">${!closed(c)&&!c.followups.some(t=>t.plannedVersion===(c.evidenceVersion||0))?btn("planTasks","Plan to-dos","","secondary"):""}
    <small>${guidedMode()?"Guided plans use local checklists.":"Planning uses one chief model request with case context."} Check suggestions before acting.</small></div>
    ${c.followups.map(t=>{
      const parent=c.followups.find(other=>other.id===t.requires);
      return `<div class="server">${icon(t.done?"CheckCircle2":"Clock",19)}
      <div class="text"><strong>${safe(t.title)}</strong><small>${safe(t.origin?t.origin+" · ":"")}${safe(t.owner)} · Due ${safe(t.due)} · ${t.done?"Complete":parent&&!parent.done?"Waiting":"Open"}</small>
        ${parent?`<small>Requires · ${safe(parent.title)}</small>`:""}</div>
      ${!closed(c)&&t.origin==="Chief suggestion"&&!t.done?btn("dismissSuggestion","Dismiss","","bare",t.id):""}
      ${closed(c)||(parent&&!parent.done)?"":btn("toggleTask",t.done?"Reopen":"Complete","","secondary",t.id)}</div>`;}).join("")||'<div class="pad"><p>Add an owner and deadline for each outstanding decision.</p></div>'}
  </section>`;
}

function verificationCard(c) {
  const report = state.verification?.[c.id];
  if(!report || closed(c)) return "";
  const {blockers, checks} = report;
  const held = c.watchJob?.held;
  const heldReason = c.watchJob?.holdReason || "This review is paused. Check the queued record before continuing.";
  const blocked = held || blockers.length > 0;
  return `<section class="card review-checks">
    <div class="bar"><h2>Verification</h2><small>Evidence v${(c.evidenceVersion||0)+1}</small></div>
    <div class="pad">
      <p role="status"><strong>${blocked?"Verification blocked":"Human review pending"}</strong></p>
      ${held?`<p>${safe(heldReason)}</p>`:""}
      ${blockers.length?`<ul>${blockers.map(line=>`<li>${safe(line)}</li>`).join("")}</ul>`:""}
      ${!blocked?`<p>Ready for your decision. ${checks.length?"Compare each finding with its cited evidence before verification.":"Check the original evidence before signing."}</p>`:""}
      ${checks.length?`<details class="trace"><summary>Compare findings with evidence (${checks.length})</summary>
        ${findingRows(report, false)}</details>`:""}
    </div>
  </section>`;
}

function findingRows(report, confirm) {
  return report.checks.map(row=>`<div class="finding">
    <small>${safe(row.stage)}</small><p>${safe(row.text)}</p>
    ${row.refs.map(ref=>`<blockquote><b>[${safe(ref)}]</b> ${safe(report.passages[ref])}</blockquote>`).join("")}
    ${confirm?`<label class="check"><input type="checkbox" name="checkedClaims" value="${safe(row.id)}" required>I checked this finding against the source.</label>`:""}
  </div>`).join("");
}

function workPanel(c) {
  if(caseTab==="discussion")return caseRoom(c);
  if(caseTab==="followups")return followupList(c);
  if(caseTab==="trace")return `<section class="card">${executionList(state.runs.filter(r=>r.case===c.id))}</section>`;
  const last=c.work.at(-1);
  const ready=!closed(c)&&(!last||last.grade);
  const hasHandoff=last&&c.messages.some(m=>m.handoff===last.id);
  const staleReview=state.verification?.[c.id]?.staleMemory;
  const resumeDraft=last&&!staleReview&&(!last.grade||(last.grade.verdict==="correct"&&c.state==="Ready"&&last.checkpoint));
  const canResume=resumeDraft&&c.opinions.some(o=>o.draft===last.id);
  const teamButton = !closed(c)&&(!staleReview||ready)&&(!hasHandoff||!resumeDraft)?
    `<div class="review-launch">
      ${c.watchJob?.scheduled?btn("cancelSchedule","Cancel scheduled review · "+when(c.watchJob.next*1000),"","secondary"):
        state.operations?.enabled&&!c.feed&&!last&&!c.watchJob&&c.decisions.length===1?btn("schedule","Schedule review","","secondary"):""}
      ${btn("teamReview",canResume?"Finish team handoff":"Run team review","Workflow","primary")}
      <small>Two roles assess the source separately. The chief compares both reviews. ${guidedMode()?"Uses local checklists.":"Up to three model requests. Completed steps are saved."}</small>
    </div>`:"";
  const drafts=c.work.slice().reverse().map(item=>{
    const peer=c.opinions.find(o=>o.draft===item.id);
    const handoff=c.messages.find(m=>m.handoff===item.id);
    const current=(item.evidenceVersion||0)===(c.evidenceVersion||0);
    const askPeer=!closed(c)&&item===last&&!peer&&current&&!staleReview;
    return `<div class="draft">${!current?badge("Earlier evidence"):""}${record(item,"work")}
      ${peer?`<div class="second"><h3>${peer.sourceOnly?"Independent review":"Second opinion"}</h3>${record(peer,"opinions")}</div>`:""}
      ${handoff?`<div class="second handoff"><h3>Chief’s handoff</h3>${record(handoff,"messages")}</div>`:""}
      ${askPeer?`<div class="peer">${btn("peer","Get a second opinion","UsersRound")}
        <small>A different role sees the source without the draft, earlier conversations or saved notes. ${guidedMode()?"Local checklist.":"Uses one model request."}</small></div>`:""}
    </div>`;
  });
  return `<section class="card"><div class="bar"><h2>Specialist briefs</h2>${btn("agent",agent(c.agent).name,"Bot","bare",c.agent)}</div>
    ${teamButton}
    ${ready?`<div class="pad"><small>${guidedMode()?"Local checklist with enabled tools.":`Sends your profile, case, relevant memory and tool results to ${safe(modelFor(agent(c.agent)))}. Uses one model request.`}</small>
      <div class="actions">${btn("draft",last?"Draft again":"Draft review brief","Sparkles","secondary")}</div>
    </div>`:""}${drafts.join("")}</section>`;
}

function dueWork(){
  const today=new Date().toISOString().slice(0,10);
  const items=[];
  for(const c of state.cases){
    if(c.state==="Risk accepted"&&c.signoffs?.at(-1)?.detail<=today)
      items.push([c,"Risk acceptance expired",c.owner,c.signoffs.at(-1).detail]);
    for(const t of c.followups.filter(x=>!x.done)) items.push([c,t.title,t.owner,t.due]);
  }
  if(!items.length)return "";
  items.sort((a,b)=>a[3].localeCompare(b[3]));
  return `<section class="card"><div class="bar"><h2>Follow-ups · ${items.length}</h2></div>
    ${items.map(([c,title,owner,date])=>`<button data-act="due" data-id="${c.id}" class="row">
       ${icon("Clock",16)}<span class="text"><strong>${safe(title)}</strong><small>${caseNumber(c)} · ${safe(owner)}</small></span>
       <span class="chip ${date<today?"c-Review":""}">${safe(date)}</span></button>`).join("")}</section>`;
}

