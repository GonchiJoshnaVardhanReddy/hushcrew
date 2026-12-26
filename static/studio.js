"use strict";

let shelf="All", board="Pending", paused=false;
const hasPack=id=>state.installed.includes(id);
const stages=role=>state.agents.find(a=>a.active&&a.role===role);
const badge=(txt,cls="")=>`<span class="tag ${cls}">${safe(txt)}</span>`;
const workCount=a=>openCases().filter(c=>c.agent===a.id).length;
function lineup(all=false){
  return `<section class="roster"><div class="bar"><h2>${all?"Role directory":"On duty"}</h2><div>
  ${btn("motion",paused?"Resume motion":"Pause motion","","bare")}
  ${!all?btn("nav","All roles","ArrowUpRight","bare","team"):""}</div></div>
  <div class="lineup">${Object.keys(state.roles).map((role,n)=>{
    const a=stages(role);
    if(!all&&!a)return "";
    const r=a&&state.runs.find(run=>run.agent===a.id);
    const summary=r?`${r.status==="Complete"?"Last":r.status} · ${safe(r.kind)}${r.number&&workflowCase(r.case)?" #"+r.number:""}`:"Ready for a case";
    return `<button class="pilot ${a?"":"vacant"}" data-act="${a?"agent":"staff"}" data-id="${a?a.id:role}">
    <span class="portrait">${sprite(role)}<span>${a?(role==="chief"?openCases().length+" in team":workCount(a)+" open"):"Available"}</span></span>
    <span class="caption"><strong>${a?safe(a.name):nameOf(role)}</strong><small>${a?nameOf(role):"View role & hire"}</small><small class="talent">${roleMoves[n]}</small>
    ${a?`<small class="last">${summary}</small>`:""}</span></button>`;
  }).join("")}</div></section>`;
}
function pluginStrip(){
  const urgent=openCases().filter(c=>c.priority!=="Normal"&&c.priority!=="Low");
  const expired=state.cases.filter(c=>c.state==="Risk accepted"&&c.signoffs.at(-1).detail<=new Date().toISOString().slice(0,10));
  const failed=openCases().filter(c=>["Failed","Interrupted"].includes(state.runs.find(r=>r.case===c.id)?.status));
  const pending=state.rules.filter(r=>r.state==="Pending").length;
  return `<div class="plugbar">${pending?btn("pending",pending+(pending===1?" learning suggestion":" learning suggestions"),"BrainCircuit"):""}
  ${hasPack("workload")?btn("workload","Workload","Gauge"):""}
  ${hasPack("decisions")?btn("decisions","Decision register","BookOpen"):""}</div>
  ${hasPack("attention")?`<section class="card queue"><div class="bar"><h2>Attention queue</h2>${badge(urgent.length+failed.length+expired.length+" flags")}</div>
  <div class="alerts">${[[urgent,"Priority"],[failed,"Run interrupted"],[expired,"Decision expired"]].flatMap(([cases,kind])=>cases.map(c=>btn("case",kind+"  ·  "+caseNumber(c)+"  "+c.title,"ArrowUpRight","bare",c.id))).join("")||"<small>No flags for high priority, interrupted runs or expired decisions.</small>"}</div></section>`:""}`;
}
function register(){
  const records=state.cases.flatMap(c=>(c.signoffs||[]).map(d=>({c,d}))).sort((a,b)=>b.d.at.localeCompare(a.d.at));
  dialog("Decision register",`<label>Search all recorded decisions<input type="search" id="find-signoff" placeholder="Case, signer or evidence"></label>
  ${records.map(({c,d})=>`<section class="sign"><h3>${safe(d.outcome)} · ${safe(c.title)}</h3><p>${safe(d.by)} · ${when(d.at)} · ${safe(d.detail)}</p><p>${safe(d.evidence)}</p>${btn("case",caseNumber(c),"ArrowUpRight","bare",c.id)}</section>`).join("")}
  <p id="no-sign" ${records.length?"hidden":""}>No decisions to display.</p>`);
}
function workload(){
  dialog("Workload monitor",`<p>Open assignments and failed or interrupted runs by appointment. Monthly requests include all appointments in the role.</p>${state.agents.filter(a=>a.active).map(a=>{
    const errors=state.runs.filter(r=>r.agent===a.id&&["Interrupted","Failed"].includes(r.status)).length;
    const used=state.usage.roles[a.role]||0, cap=state.caps[a.role];
    return `<div class="server">${bot(a.role)}<div class="text"><strong>${safe(a.name)} · ${nameOf(a.role)}</strong><small>${workCount(a)} assigned · ${errors} interrupted · ${used} requests · ${Math.max(0,cap-used)} left</small></div></div>`;
  }).join("")}`);
}
function switches(items,chosen,action){
  return `<div class="switches">${items.map(([id,label])=>`<button data-act="${action}" aria-pressed="${id===chosen}" data-id="${id}">${safe(label)}</button>`).join("")}</div>`;
}
function market(){
  const items=state.catalog.filter(i=>shelf==="All"||shelf===i.category||shelf==="Installed"&&hasPack(i.id));
  return heading("Marketplace","Choose exactly what your team can use.",btn("writeSkill","Create skill","Plus","primary"))+
  `<section class="pitch grid-bg"><div>${icon("Cable",28)}<h2>Connect a custom MCP server</h2><p>Preview a resource, then decide which text belongs in your case.</p></div>
    ${btn("addServer","Add MCP server","Plus","accent")}</section>
    ${switches([["All","All"],["Skill","Skills"],["MCP","MCPs"],["Plugin","Plugins"],["Installed","Installed"]],shelf,"shelf")}
    <div class="shelves">${items.map(i=>{
      const on=hasPack(i.id);
      const local=i.origin==="Local owner", kept=local&&state.catalog.some(p=>p.previous===i.id);
      const label=local?(i.approvedAt?"Restore version":"Approve and install"):"Install";
      return `<section class="card pack"><div class="pack-top"><span class="stamp ${i.category}">${icon({Skill:"BookOpen",Plugin:"LayoutDashboard",MCP:"Cable"}[i.category],22)}</span>
        <small>${i.category} · v${i.version}</small>${on?badge("Installed","on"):""}</div><h2>${safe(i.name)}</h2>
        <p>${safe(i.text)}</p><small>${safe(i.origin)} · ${i.category==="Plugin"?"Inbox":i.groups.length===Object.keys(state.groups).length?"All workflows":safe(i.groups.join(" / "))}</small>
        ${local?`<small>${i.approvedAt?"Owner approval · "+when(i.approvedAt):"Private draft"} · SHA-256 ${safe(i.checksum?.slice(0,12))}</small>`:""}
        <div class="plugbar">${btn(on?"uninstall":"install",on?"Uninstall":label,on?"":"Plus",on?"secondary":"primary",i.id)}
        ${local&&on?btn("reviseSkill","Revise","Pencil","secondary",i.id):""}
        ${local&&!on&&!kept?btn("deletePack",i.approvedAt?"Delete":"Reject","","bare",i.id):""}
        ${on&&i.category==="Plugin"?btn("nav","Inbox","ArrowUpRight","bare","desk"):on&&i.category==="MCP"?btn("browse","Browse","ArrowUpRight","bare","builtin"):""}</div></section>`;
    }).join("")}
    ${["All","Installed","MCP"].includes(shelf)?state.connectors.map(c=>`<section class="card pack"><div class="pack-top"><span class="stamp MCP">${icon("Cable",22)}</span>${badge("Custom MCP")}</div><h2>${safe(c.name)}</h2><p>${safe(c.url)}</p><small>Resource preview only</small><div class="plugbar">${btn("browse","Browse","BookOpen","secondary",c.id)}${btn("removeServer","Remove","","bare",c.id)}</div></section>`).join(""):""}
    ${!items.length&&!state.connectors.length?"<p>No installed extensions.</p>":""}</div>
    <p class="hint">Up to three skills per workflow. Skills add text to reviews. Plugins are bundled features. External server tools cannot run.</p>`;
}
function sourceFor(src){
  return workflowCase(src.case)?.[src.kind].find(row=>row.id===src.item)?.grade;
}
function learnCard(r){
  const a=agent(r.agent), g=r.outcomes, active=r.state==="Active", pending=r.state==="Pending";
  return `<section class="card rule"><div class="pack-top">${bot(a.role,"big")}<div><h2>${safe(r.name)}</h2>
  <small>${safe(a.name)} · ${safe(r.origin)} · v${r.version} · ${safe(r.trigger)}</small></div>${badge(r.state,active?"on":"")}</div>
  <p>${safe(r.text||r.proposal)}</p>
  <details class="trace"><summary>${r.sources.length} linked review${r.sources.length===1?"":"s"} · ${r.uses} uses${r.pinned?" · Pinned":""}</summary>
    ${r.sources.map(src=>`<div class="sign">${btn("case","SEC-"+String(src.number).padStart(3,"0"),"ArrowUpRight","bare",src.case)}
    <small>${when(src.at)} · ${safe(sourceFor(src)?.reason)}</small></div>`).join("")}
    ${r.approvedBy?`<p>Approved by ${safe(r.approvedBy)} · ${when(r.approvedAt)}</p><small>Original suggestion · ${safe(r.proposal)}</small>`:""}</details>
    ${r.text?`<small>${g.correct} correct · ${g.escalate} escalated · ${g.blocked} blocked · ${g.error} disputed${r.lastUsed?" · Last used "+when(r.lastUsed):""}</small>`:""}
    <div class="plugbar">${!a.active?badge("Retired appointment"):pending?
      btn("editRule","Review & edit","Pencil","primary",r.id)+btn("rejectRule","Reject","","bare",r.id):
      active?btn("pinRule",r.pinned?"Unpin":"Pin","","secondary",r.id)+btn("archiveRule","Archive","","bare",r.id):
      r.text?btn("restoreAsk","Restore version","History","secondary",r.id)+(r.state==="Paused"?btn("archiveRule","Archive","","bare",r.id):""):""}</div></section>`;
}
function learning(){
  const on=state.curation.enabled;
  const section=r=>["Pending","Active"].includes(r.state)?r.state:"History";
  const rules=state.rules.filter(r=>section(r)===board).reverse();
  return heading("Learning","Reusable checks from your feedback. You decide what becomes active.",btn("curate",on?"Pause suggestions":"Resume suggestions","Settings2"))+
  `<div class="pitch grid-bg">${sprite("quality")}<div><h2>Grade → review → reuse</h2>
  <p>Checks belong to one agent, workflow and task. A disputed result pauses the check. ${on?"Unused checks archive after 30 days unless pinned.":"Suggestions and aging are paused. Active checks still apply."}</p></div></div>
  ${switches(["Pending","Active","History"].map(k=>[k,k+"  "+state.rules.filter(r=>section(r)===k).length]),board,"board")}
  <div class="notebook">${rules.map(learnCard).join("")||`<section class="card empty">${icon("BrainCircuit",34)}<h3>No ${board==="History"?"past":board.toLowerCase()} checks</h3><p>Grade an agent’s output in a case to start. A blocker alone won’t create a suggestion.</p>${btn("nav","Open cases","ArrowUpRight","secondary","cases")}</section>`}</div>`;
}
function editRule(id){
  const r=state.rules.find(row=>row.id===id);
  dialog("Review proposed check",`<p>${safe(agent(r.agent).name)} · ${safe(r.name)} · v${r.version}</p>
    <div class="sign"><strong>Latest human feedback</strong><p>${safe(sourceFor(r.sources.at(-1))?.reason)}</p></div>
    ${guidedMode()?"":`<p>Send the saved proposal and latest feedback to this role’s model for one revision. Costs one request and replaces unsaved edits.</p>${btn("reflectRule","Suggest revision","BrainCircuit","secondary",id)}`}
    <form data-form="approveRule" data-id="${id}">${area("text","Reusable instruction","Short check without case details",r.proposal,450,5)}
    <small>Exclude names, secrets and evidence. Approval replaces the active version for this scope. Past versions remain in History.</small>
    ${send("Approve for future runs","BadgeCheck")}</form>`);
}
async function studioClick(action,id){
  switch(action){

    case "staff":dialog(nameOf(id),`<div class="hello">${sprite(id,"avatar big")}<p>${safe(state.roles[id][1])}</p></div>
      <form data-form="hire"><input type="hidden" name="role" value="${id}">${send("Hire specialist","UserPlus")}</form>`);break;
    case "pending":board="Pending";go("learning");break;
    case "shelf":shelf=id;render();break;
    case "board":board=id;render();break;
    case "decisions":register();break;
    case "workload":workload();break;
    case "writeSkill":dialog("Create local skill",`<form data-form="addSkill">
      ${input("name","Name","Review checklist","",60)}${select("group","Workflow",Object.keys(state.groups))}
      ${area("text","Guidance for the reviewer","One repeatable procedure, without case details.","",450,5)}
      <small>Text only. Once installed, the selected model may receive this guidance.</small>${send("Save to marketplace","Plus")}</form>`);break;
    case "reviseSkill":{
      const item=state.catalog.find(p=>p.id===id);
      dialog("Revise local skill",`<form data-form="reviseSkill" data-id="${safe(id)}">
        <p>${safe(item.name)} · ${safe(item.groups[0])} · v${item.version}</p>
        ${area("text","Revised guidance","Check the source",item.text,450,5)}
        <small>Saving leaves the installed version active. Approval replaces it for this workflow only.</small>
        ${send("Save draft","Check")}</form>`);break;
    }
    case "deletePack":confirmAction("Delete this local skill?","This removes the saved guidance. Existing run summaries remain.","removeSkill",id);break;
    case "editRule":editRule(id);break;
    case "reflectRule":await post(action,{id});editRule(id);break;
    case "curate":await post("curation",{enabled:!state.curation.enabled});render();break;
    case "restoreAsk":confirmAction("Restore this procedure?","This replaces any active version in the same scope. Check the original feedback first.","restoreRule",id);break;
    case "uninstall":if(id==="handbook"){confirmAction("Uninstall handbook?","This also disables the checklist for every role. Reinstall and enable each grant manually.","removeBook",id);break;}
    case "removeBook":case "install":case "removeSkill":case "pinRule":case "archiveRule":case "rejectRule":case "restoreRule":
      await post(action==="removeBook"?"uninstall":action,{id});panel.close();
      if(action==="restoreRule")board="Active";
      render();break;
    default:return false;
  }
  return true;
}
document.addEventListener("input",e=>{
  if(e.target.id!=="find-signoff")return;
  let count=0;
  panel.querySelectorAll(".sign").forEach(el=>{
    el.hidden=!el.textContent.toLowerCase().includes(e.target.value.toLowerCase());
    if(!el.hidden)count++;
  });
  $("#no-sign").hidden=!!count;
});
function stageCard(s){
  return `${sprite(s.role,"performing")}<div><strong>${safe(s.agent)} · ${safe(s.phase)}</strong><small>${s.number?"SEC-"+String(s.number).padStart(3,"0")+" · ":""}${safe(duties[roles4.indexOf(s.role)])}</small></div>`;
}
function watchJob(action){
  if(!["testAlert","checkAlerts","pollAlerts","planTasks","create","draft","ask","peer","teamReview","reflectRule","chiefChat"].includes(action))return ()=>{};
  const box=document.createElement("div");
  box.setAttribute("role","status");box.className="pulse";box.hidden=true;
  (panel.open?panel:document.body).append(box);
  let done=false,last="",timer;
  async function refresh(){
    try{
      const res=await fetch("/api/live",{cache:"no-store"});
      if(!res.ok)return;
      const {stage:s}=await res.json();
      if(done)return;
      if(s?.agent&&last!==JSON.stringify(s)){
        last=JSON.stringify(s);box.innerHTML=stageCard(s);box.hidden=false;
        document.body.classList.add("streaming");drawCrew();
      }
    }catch{}finally{if(!done)timer=setTimeout(refresh,350);}
  }
  timer=setTimeout(refresh,150);
  return ()=>{done=true;clearTimeout(timer);box.remove();document.body.classList.remove("streaming");};
}
