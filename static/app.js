"use strict";
const $=selector=>document.querySelector(selector);
const root=$("#root"), panel=$("#panel"), toast=$("#toast");
const safe=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const icon=(name,size=18)=>`<svg height="${size}" width="${size}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${symbols[name].map(([tag,attrs])=>`<${tag} ${Object.entries(attrs).map(([k,v])=>`${k}="${v}"`).join(' ')}/>`).join("")}</svg>`;
const logo=()=>`<div class="brand"><img src="/assets/hushcrew.png" alt="" width="44" height="44"><div>hushcrew<small>by RahaSec</small></div></div>`;
const bot=(role="chief",cls="")=>sprite(role,"avatar "+cls);
const btn=(action,label,glyph="",cls="secondary",id="")=>state.recoveryHold&&!recoveryControls.has(action)?"":
  `<button type="button" class="${cls}" data-act="${action}" data-id="${safe(id)}">${safe(label)}</button>`;
const send=(text,glyph="ArrowRight")=>`<button class="primary" type="submit">${safe(text)}</button>`;
const input=(name,label,placeholder="",value="",max=100,extra="")=>`<label>${safe(label)}<input name="${name}" maxlength="${max}" placeholder="${safe(placeholder)}" value="${safe(value)}" ${extra} required></label>`;
const area=(name,label,placeholder="",value="",max=600,rows=3,required=true)=>`<label>${safe(label)}<textarea name="${name}" maxlength="${max}" rows="${rows}" placeholder="${safe(placeholder)}" ${required?"required":""}>${safe(value)}</textarea></label>`;
const options=(items,value)=>items.map(x=>{
  const [id,name]=Array.isArray(x)?x:[x,x];
  return `<option value="${safe(id)}" ${value===id?"selected":""}>${safe(name)}</option>`;
}).join("");
const select=(name,label,items,value)=>`<label>${label}<select name="${name}" required>${options(items,value)}</select></label>`;
const when=t=>new Date(t).toLocaleString(undefined,{month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});
const providerLabel={api:"OpenAI API",plan:"ChatGPT plan",ollama:"Local Ollama",guided:"Guided mode"};
const usageLink=`<a href="https://chatgpt.com/settings/usage" target="_blank" rel="noopener noreferrer">Manage usage ↗</a>`;
let state={}, page="desk", activeID="", step=1, selected="", busy=false, toastTimer, filter="All", query="", draftSetup={}, linking=false;
let savedPeek="", serverID="", catalog={}, previousForm={}, attachment=null;
const agent=id=>state.agents.find(a=>a.id===id);
const chief=()=>state.agents.find(a=>a.role==="chief"&&a.active);
const openCases=()=>state.cases.filter(c=>!closed(c));
const closed=c=>["Verified","Risk accepted"].includes(c.state);
const currentCase=()=>state.cases.find(c=>c.id===activeID);
const nameOf=role=>state.roles[role][0];
const caseNumber=c=>"SEC-"+String(c.number).padStart(3,"0");
const workspaceLabel=()=>state.boundary?state.boundary.branch+" / "+state.boundary.department:"Local workspace";
const needsReview=c=>c.state==="Review" || (!closed(c) && c.opinions.some(item=>!item.grade));
const countReview=()=>state.cases.filter(needsReview).length;
const heading=(title,text,actions="")=>`<div class="heading"><div><h1>${safe(title)}</h1><p>${safe(text)}</p></div>${actions}</div>`;

function tell(message) {
  clearTimeout(toastTimer);
  const box=panel.open?$("#dialog-message"):toast;
  box.textContent=message;
  box.hidden=false;
  if(box===toast) toastTimer=setTimeout(()=>toast.hidden=true,5500);
}

async function post(action, values={}) {
  const stopWatch=watchJob(action);
  try {return await sendCommand(action,values);}
  finally {stopWatch();}
}
function hideOwnerView(){
  state={locked:true,exists:true};reset();render();
  tell("Owner access could not be verified. Check your connection and sign in again.");
}
let checkingSession=false;
async function checkSession(){
  if(busy||checkingSession||state.locked)return;
  if(state.member){syncEmployee();return;}
  // /api/live checks the owner cookie and signed identity without extending the session.
  const previous=state;
  checkingSession=true;
  try{
    const reply=await fetch("/api/live",{cache:"no-store",signal:AbortSignal.timeout(12000)});
    if(!reply.ok||!Object.hasOwn(await reply.json(),"stage"))throw Error();
  }catch{
    if(!busy&&state===previous)hideOwnerView();
  }finally{checkingSession=false;}
}
async function sendCommand(action,values) {
  const body=JSON.stringify({...values,rev:state.rev});
  const request=extra=>fetch("/api/"+action,{method:"POST",body,headers:{"Content-Type":"application/json","X-Hushcrew":"1",...extra}});
  const read=async response=>{
    if(!state.locked&&[401,403].includes(response.status)){
      hideOwnerView();throw Error("Owner access ended. Sign in again.");
    }
    return response.json();
  };
  let response=await request({"X-Hushcrew-Preview":"1"}),result=await read(response);
  if(result.approval){
    if(!window.confirm(result.summary))throw Error("Cancelled. No change was made.");
    response=await request({"X-Hushcrew-Approval":result.approval});
    result=await read(response);
  }
  if (!response.ok) {
    const refresh=await fetch("/api/state");
    if(!refresh.ok){hideOwnerView();throw Error("Reload to check workspace access.");}
    const fresh=await refresh.json();
    state=fresh;
    if (state.locked || String(result.error).includes("Workspace changed")) {reset(); render();}
    throw new Error(result.error);
  }
  state=result.state;
  if(action==="teamDesk"||action==="lock")notifyOtherTabs();
  return result;
}

async function openReview(code){
  const response=await fetch("/api/inspectReview",{method:"POST",credentials:"omit",
    headers:{"Content-Type":"application/json","X-Hushcrew":"1"},body:JSON.stringify({code})});
  const result=await response.json();
  if(!response.ok)throw Error(result.error);
  const {name,evidence,expires}=result.review;
  dialog("Read-only evidence",`<div id="case-read"><small>For ${safe(name)} · Expires ${when(expires*1000)}</small>
    <h3>${safe(evidence.title)}</h3><p>${safe(evidence.group)} · ${safe(evidence.priority)}</p>
    <p>Source · ${safe(evidence.source)}</p><p class="pre">${safe(evidence.notes)}</p>
    <small>This view closes in five minutes or at expiry. Enter the code again to reopen.</small></div>
    <div class="actions">${btn("close","Close review")}</div>`);
  const view=$("#case-read");
  const timer=setTimeout(()=>{if(view.isConnected)panel.close();},Math.min(300000,Math.max(0,expires*1000-Date.now())));
  panel.addEventListener("close",()=>clearTimeout(timer),{once:true});
}

function reset(){
  document.body.classList.remove("menu");
  panel.close(); panel.innerHTML=""; inboxQuery=""; inboxOrder="Priority"; inboxGroup=""; savedPeek=""; inboxView="Open"; page="desk"; activeID=""; step=1; selected=""; query="";
  feedReport=null;feedView="All";resetHarbor(); board="Pending";shelf="All";linking=false;toast.hidden=true;toast.textContent="";draftSetup={}; previousForm={}; attachment=null; catalog={}; serverID=""; filter="All";
}
async function run(fn) {
  if (busy) return;
  busy=true;
  const el=panel.open?panel:root;
  el.setAttribute("aria-busy","true");
  const timer=setTimeout(()=>document.body.classList.add("pending"),350);
  try{await fn();}catch(error){tell(error.message||"Unable to complete the action.");}
  finally{el.removeAttribute("aria-busy"); clearTimeout(timer); document.body.classList.remove("pending"); busy=false;}
}
function dialog(title,body) {
  panel.innerHTML=`<div class="dialog-head"><h2 id="dialog-title">${safe(title)}</h2><button class="icon" aria-label="Close" data-act="close">${icon("X")}</button></div><div class="dialog-body">${body}<p id="dialog-message" role="alert" hidden></p></div>`;
  if(!panel.open) panel.showModal();
  panel.scrollTop=0;
  paint();
}
function go(next="desk",id=""){
  toast.hidden=true;
  const returning=next==="desk"&&page==="case"&&savedPeek;
  if(page==="desk"&&next==="case")savedPeek=id;
  else if(!returning){inboxQuery="";inboxGroup="";savedPeek="";}
  caseTab="brief"; page=next; activeID=returning||id; panel.close(); document.body.classList.remove("menu");
  if(next!=="cases"){filter="All";query="";}
  render();
  if(returning){
    savedPeek="";
    const row=$('.inbox-list [aria-pressed="true"]');
    if(row){row.focus({preventScroll:true});row.scrollIntoView({block:"nearest",inline:"nearest"});return;}
  }
  window.scrollTo(0,0);
  const title=$(".content h1");
  if(title?.focus){title.tabIndex=-1;title.focus({preventScroll:true});}
}
function launch(content) {return introLayout(content,true);}
function login() {
  const first=!state.exists;
  return launch(`<div class="eyebrow">${first?"Local workspace":"Private workspace"}</div>
    <h1>${state.restore?"Restore workspace":first?"Create your workspace":"Welcome back"}</h1>
    <p>${state.restore?"Found restore.hcrew. Enter its original passphrase. Connections and monitoring will be off. Check restored memory in Settings before reuse.":first?"Choose a passphrase to encrypt your cases and saved connections on this device.":"Enter your passphrase to open your local workspace."}</p>
    ${state.location?`<p><strong>${safe(state.location.join(" / "))}</strong></p>`:""}
    ${state.teamDesk?"<p><strong>Team sign-in is open.</strong> Owner sign-in ends current employee sessions.</p>":""}
    <form data-form="unlock">
    ${state.upgrade?'<label class="check"><input name="upgrade" type="checkbox" required> I stopped monitoring and saved a backup. Upgrade this private workspace. Older apps will no longer open it.</label>':""}
    ${input("password","Passphrase","At least 10 characters","",512,`type="password" minlength="10" autocomplete="${first?"new":"current"}-password"`)}
    ${first?input("again","Confirm passphrase","Enter it again","",512,'type="password" minlength="10" autocomplete="new-password"'):""}
    <div class="pass-help"><label><input type="checkbox" id="show-secret"> Show passphrase</label>
      ${first?'<small id="pass-match" aria-live="polite">10 characters minimum</small>':""}</div>
    ${send(state.restore?"Restore workspace":first?"Create workspace":"Unlock workspace")}
    ${first?'<small>Save this passphrase somewhere safe. It can’t be reset.</small>':""}</form>
    ${first||state.upgrade?"":btn("employeeLogin","Employee sign-in","","secondary")+btn("enterReview","Open a case with a review code","","bare")}`);
}
const modelTasks={cases:"Case reviews and to-dos",chat:"Chief chat",learning:"Lesson suggestions",setup:"Setup question"};
const modelModes=[["selected","Selected provider"],["local","Local Ollama only"],["off","No model"]];
function modelEnabled(task){
  if(state.recoveryHold||state.budgetReview&&["api","plan"].includes(state.provider))return false;
  const mode=state.modelAccess?.[task]||"selected";
  return mode!=="off"&&(state.provider==="ollama"||mode==="selected"&&["api","plan"].includes(state.provider));
}
function modelAccessCard(){
  const p=state.modelAccess;
  if(!p)return "";
  return `<section class="card"><div class="bar"><h2>Model access</h2>${btn("editAccess","Edit access")}</div>
    <div class="pad"><dl class="model-routes">${Object.entries(modelTasks).map(([k,label])=>
      `<div><dt>${label}</dt><dd>${modelModes.find(opt=>opt[0]===p[k])[1]}</dd></div>`).join("")}</dl>
      <small>${p.notes?"Long-term notes allowed":"Long-term notes off"} · ${p.notes&&p.embeddings&&p.cases!=="off"?"Local ranking allowed":"Vector ranking off"}</small>
      ${!guidedMode()&&!modelEnabled("cases")?"<p>Case generation is paused for this provider. Change your connection or permissions to resume.</p>":""}
    </div></section>`;
}
function editAccess(){
  const p=state.modelAccess;
  dialog("Model access",`<form data-form="modelAccess">
    <p>Choose where each task can send a prompt. The selected provider can be a cloud service. Hushcrew never switches models automatically.</p>
    <div class="actions">${btn("localAccess","Limit all to local models","","secondary")}</div>
    <div class="model-fields">${Object.entries(modelTasks).map(([k,label])=>select(k,label,modelModes,p[k])).join("")}</div>
    <small>When blocked, chat and setup use local templates. Case generation and lesson suggestions wait. Guided mode always works without a model.</small>
    <label class="check"><input type="checkbox" name="notes" ${p.notes?"checked":""}> Include long-term notes in case prompts</label>
    <label class="check"><input type="checkbox" name="embeddings" ${p.embeddings?"checked":""}> Allow local vector ranking when configured</label>
    <small>Ranking needs notes and local Ollama. Turning notes off leaves case history, approved rules and earlier drafts in place.</small>
    <p id="permission-impact" role="status" hidden>Saving will pause sources and automatic reviews, cancel scheduled reviews and hold queued work until you approve it again.</p>
    ${send("Save access")}</form>`);
  const form=panel.querySelector('form[data-form="modelAccess"]');
  const update=()=>{
    const inputs=form.elements;
    inputs.embeddings.disabled=!inputs.notes.checked||inputs.cases.value==="off";
    $("#permission-impact").hidden=inputs.cases.value===p.cases&&inputs.notes.checked===p.notes&&inputs.embeddings.checked===p.embeddings;
  };
  form.addEventListener("change",update);
  update();
}
function connections() {
  const choices=[
    ["guided","Guided mode","Use local checklists without a model."],
    ["plan","ChatGPT subscription","Sign in with an eligible ChatGPT plan."],
    ["api","OpenAI API key","Use your own key and API billing."],
    ["ollama","Local Ollama","Choose a model installed on this device."]
  ];
  return `<div class="choices">${choices.map(([id,label,sub])=>`<button type="button" class="choice ${id===selected?"selected":""}" data-act="choose" data-id="${id}" aria-pressed="${id===selected}">
    <span><strong>${label}</strong><small>${sub}</small></span>
    ${id===selected?icon("Check",18):""}</button>`).join("")}</div>
    <div id="connection-form">${providerFields()}</div>
    ${!state.profile.name&&state.modelAccess?btn("editAccess","Set model access before setup","","bare"):""}`;
}
function providerFields(){
  if(state.budgetReview&&["api","plan"].includes(selected)){
    return `<p role="status">Cloud connections are paused. Check this month’s usage before connecting.</p>
      ${btn("openSetting","Review monthly budget","","secondary","budget")}`;
  }
  if(selected==="guided") return `<form data-form="provider">${send("Use guided mode")}</form>`;
  if(selected==="plan"&&!state.plan) return `<button data-oai-siwc-button class="primary full" data-act="oauth">Continue with ChatGPT ${icon("ArrowUpRight")}</button>`;
  return `<form data-form="provider">
  ${selected==="api"?`<label>OpenAI API key<input type="password" name="apiKey" maxlength="500" autocomplete="off" placeholder="${state.hasKey?"Saved · leave blank to reuse":"sk-…"}" ${state.hasKey?"":"required"}></label>`:""}
  ${selected==="plan"?`<small>Using ChatGPT plan · ${safe(state.account)} · ${usageLink}</small>`:""}
  ${selected==="ollama"?"<small>Looking for local models at 127.0.0.1:11434.</small>":""}
  ${btn("models","Load models","RefreshCw")}
  <div id="model-choice"></div></form>`;
}
function briefFields(p){
  return `<div class="pair">${input("name","Your name","Sam",p.name,60)}${input("job","Your role","Founder",p.job)}</div>
  ${input("company","Workspace name","Acme Studio",p.company,80)}
  ${area("business","What do you do, and what needs protecting?","We run a small payroll app and protect employee records.",p.business,600,2)}
  ${area("focus","What should we work on first?","Review access approvals and report follow-ups.",p.focus,600,2)}`;
}
function setup(){return welcome();}
const nav=[["desk","Inbox"],["cases","All cases"],["chiefchat","Chief chat"],["team","Team"],["runs","Agent runs"],["activity","Activity"],["learning","Learning"],["integrations","Integrations"],["market","Marketplace"],["servers","MCP servers"],["settings","Settings"]];
const availablePages=()=>state.recoveryHold?nav.filter(([id])=>!["desk","chiefchat","integrations","servers"].includes(id)):nav;
const addCase=()=>btn("new","New case","Plus","primary");
const addAgent=()=>btn("hire","Hire specialist","UserPlus","secondary");
function shell(content) {
  const p=state.profile, current=page==="case"?"cases":page;
  const groups={[state.recoveryHold?"cases":"desk"]:"Workspace",runs:"Records",[state.recoveryHold?"market":"integrations"]:"Manage"};
  return `<div class="shell" data-view="${safe(page)}"><aside class="side" id="navigation">
    <div class="wordmark">hushcrew<span>.</span><small>by RahaSec</small></div>
    <nav aria-label="Workspace">${availablePages().map(([id,label])=>`${groups[id]?`<small class="section-title">${groups[id]}</small>`:""}<button class="nav ${current===id?"here":""}" ${current===id?'aria-current="page"':""} data-act="nav" data-id="${id}">${label}${id==="desk"&&countReview()?`<em>${countReview()}</em>`:""}</button>`).join("")}</nav>
    <div class="spacer"></div>
    <button class="model-tag" data-act="change" ${state.recoveryHold?"disabled":""}><b>${providerLabel[state.provider]}</b><small>${safe(state.model||"Local templates")}</small></button>
    <div class="user"><span class="initial">${safe(p.name.trim().slice(0,1).toUpperCase())}</span><div><b>${safe(p.name)}</b><small>${safe(p.job)}</small></div><button data-act="lock" aria-label="Lock workspace">Lock</button></div>
    </aside><button class="scrim" aria-label="Close menu" data-act="menu"></button>
    <div class="body"><header><button class="hamburger" data-act="menu" aria-controls="navigation" aria-expanded="false">Menu</button>
      <div class="crumb">${safe(p.company)}</div>
      <span class="trail">/ &nbsp; ${safe(nav.find(([id])=>id===current)?.[1])}</span>
      <div class="spacer"></div><button data-act="jump" class="jump" aria-label="Quick search" aria-keyshortcuts="Control+k Meta+k">${icon("Search",16)}<span>Quick search</span><kbd>⌘ / Ctrl K</kbd></button>${state.provider==="plan"?`<small>ChatGPT · ${usageLink}</small>`:""}
      ${themeControl()}${btn("walk","Guide","","bare","0")}
      <button class="bare run-budget" data-act="limits" title="Monthly request budget"><progress value="${state.usage.runs}" max="${Math.max(state.limit,1)}" aria-label="Requests used"></progress>${state.usage.runs} / ${state.limit} runs</button></header>
      <div class="content">${state.recoveryHold?`<section class="card hold-notice wing" aria-label="Recovery status">
        <div><b>Recovery · Work paused</b><small>${safe(workspaceLabel())} · Sharing, connections and reviews are off.</small></div>
        ${btn("openSetting",page==="settings"?"Show restored cases":"Return to access review","","secondary","restored-access")}</section>`:guidePanel()}${content}</div></div></div>`;
}
function events(n){
  // Resolve references only in the unlocked owner's view. Audit records keep their original IDs.
  const refs=new Map();
  for(const a of state.agents)refs.set(a.id,a.name);
  for(const c of state.cases){
    refs.set(c.id,caseNumber(c));
    for(const t of c.followups||[])refs.set(t.id,caseNumber(c)+" · Follow-up");
  }
  for(const r of state.rules||[])refs.set(r.id,r.name);
  const label=text=>safe(String(text).replace(/\b[a-f0-9]{20}\b/g,key=>refs.get(key)||key));
  return `<div class="events">${state.log.slice(0,n).map(row=>{
    const detail=refs.has(row.detail)?`<span title="${safe(row.detail)}">${label(row.detail)}</span>`:label(row.detail);
    return `<div class="event"><i></i><div><strong>${label(row.action)}</strong><p>${detail}</p><small>${when(row.at)}</small></div></div>`;
  }).join("")}</div>`;
}
function desk(){return overview();}
function member(a) {
  return `<button class="member" data-act="agent" data-id="${a.id}">${bot(a.role)}<div><strong>${safe(a.name)}</strong><small>${nameOf(a.role)}</small></div>${icon("ChevronRight",16)}</button>`;
}
function chip(label){
  return `<span class="chip c-${label.replace(" ","-")}">${safe(label)}</span>`;
}
function rows(items) {
  if(!items.length) return `<div class="empty">${icon("FolderOpen",35)}<h3>${state.cases.length?"No matching cases":"Your queue is clear"}</h3>
    <p>${state.cases.length?"Try a different filter.":"Start with an internal security record or explore a sample access review."}</p>
    ${state.cases.length?btn("filter","Clear filters","","secondary","All"):btn("sample","Try a sample case","FileText")}</div>`;
  return `<div class="cases">${items.map(c=>`<button class="row" data-act="case" data-id="${c.id}">
    <span class="priority p-${c.priority}" title="${c.priority} priority"></span>
    <span class="text"><strong>${safe(c.title)}</strong><small>${caseNumber(c)} &nbsp;·&nbsp; ${c.group} &nbsp;·&nbsp; ${safe(c.owner)}</small></span>
    ${chip(c.state)}<span class="row-agent">${safe(agent(c.agent).name)}</span></button>`).join("")}</div>`;
}
function matching(){
  return state.cases.filter(c=>(filter==="All" || (filter==="Review"&&needsReview(c)) || c.state===filter || (filter==="Open"&&!closed(c))) &&
    [c.title,c.owner,c.source,caseNumber(c),c.group,agent(c.agent).name].join(" ").toLowerCase().includes(query.toLowerCase()));
}
function casesPage(){
  return `${heading("Cases","Track evidence, assignments and human decisions.",addCase())}
    <section class="card"><div class="bar filters"><div class="search">${icon("Search",17)}<input id="query" placeholder="Search cases" aria-label="Search cases" value="${safe(query)}"></div>
    <select aria-label="Filter by case status" id="filter">${options(["All","Open","Assigned","Review","Ready","Verified","Risk accepted"],filter)}</select></div><div id="results">${rows(matching())}</div></section>`;
}


function teamPage(){
  const active=state.agents.filter(a=>a.active).sort((a,b)=>(b.role==="chief")-(a.role==="chief"));
  const retired=state.agents.filter(a=>!a.active);
  const vacancies=Object.keys(state.roles).filter(role=>!stages(role));
  return `${heading("Team","Open a profile to edit its voice, instructions, memory or tools.",addAgent())}
    <div class="directory">
    ${active.map(a=>{
      const last=state.runs.find(r=>r.agent===a.id);
      return `<button class="teammate pilot" data-act="agent" data-id="${a.id}">
        ${bot(a.role)}<span><strong>${safe(a.name)}</strong><small>${nameOf(a.role)}</small></span>
        <span class="last-job">${last?safe(last.kind)+" · "+safe(last.status):"Available"}<small>${a.role==="chief"?openCases().length:workCount(a)} open cases</small></span>
        <span class="score">Score ${a.score}</span>
      </button>`;
    }).join("")}</div>
    ${vacancies.length?`<details class="directory-more"><summary>Available roles (${vacancies.length})</summary>${vacancies.map(r=>btn("staff",nameOf(r),"","bare",r)).join("")}</details>`:""}
    ${retired.length?`<details class="directory-more"><summary>Retired agents (${retired.length})</summary>${retired.map(member).join("")}</details>`:""}`;
}
function agentDialog(id) {
  const a=agent(id);
  dialog(a.name+" · "+nameOf(a.role),`<div class="hello">${bot(a.role,"big")}<div><b>${a.active?"On duty":"Retired"}</b><small>Appointment ${a.generation} · ${when(a.hired)}</small></div></div>
    ${a.active?`<div class="plugbar">${btn("identity","Customize","Pencil","primary",a.id)}${a.role==="chief"?btn("nav","Open chat","MessageSquareText","secondary","chiefchat"):""}</div><small>${safe(a.persona.voice)} · Identity v${a.persona.version} · ${swatches[a.persona.color]} suit</small>`:""}
    <h3>Role instructions</h3><p>${safe(state.roles[a.role][1])}</p>
    <dl><dt>Specialty</dt><dd>${state.roles[a.role][2]}</dd><dt>Access</dt><dd>${a.role==="chief"?"Assign approved roles":"Read assigned notes and draft briefs"}</dd><dt>Score</dt><dd>${a.score} points</dd>
    <dt>Role budget</dt><dd>${state.usage.roles[a.role]||0} / ${state.caps[a.role]} monthly runs</dd></dl>
    ${agentControls(a)}
    <small>Grades affect scores. Only the workspace owner can replace an agent.</small>
    ${a.active?`<div class="actions">${btn("replace","Replace agent","RefreshCw","secondary",id)}${a.role!=="chief"&&!openCases().some(c=>c.agent===id)?btn("dismiss","Dismiss","","bare",id):""}</div>`:`<p>${safe(a.reason)}</p>`}`);
}
const reviewLabels={work:"Review brief", decisions:"Rate assignment", messages:"Rate reply", opinions:"Review second opinion"};
function record(item,kind){
  const a=agent(item.author), grade=item.grade;
  const labels={correct:"Correct +2",escalate:"Useful escalation +1",blocked:"Blocked · 0",error:"Material error −2"};
  return `<article class="record">
    ${item.question?`<div class="case-question">${safe(item.question)}</div>`:""}
    <div class="inline"><div><b>${item.method==="Owner override"?"Owner assignment":safe(a.name)+" · "+nameOf(a.role)}</b>
    <small>${safe(item.method)} · ${when(item.at)}</small></div></div><p class="pre">${safe(item.text)}</p>
    ${item.method==="Owner override"?"":grade?`<div class="verdict"><b>${labels[grade.verdict]}</b> · ${safe(grade.reason)}<small>${safe(grade.reviewer)} · ${when(grade.at)}</small></div>`:
      btn("grade",reviewLabels[kind],"ClipboardCheck","secondary",kind+"."+item.id)}
    ${item.run?btn("trace","Inspect run","Workflow","bare trace-link",item.run):""}
  </article>`;
}
function caseView(){
  const c=currentCase(),a=agent(c.agent);
  const pending=c.work.length&&!c.work.at(-1).grade;
  const signoffs=(c.signoffs||[]).slice().reverse();
  return `<div class="case-path">${state.recoveryHold?"":btn("nav","Inbox","","bare","desk")+" / "}${btn("nav","All cases","","bare","cases")} / ${caseNumber(c)}</div>
    ${heading(c.title,caseNumber(c)+" · "+c.group+" · "+c.priority+" priority",chip(c.state))}
    ${state.recoveryHold?`<section class="card hold-notice"><b>Owner · ${safe(c.owner)} · Evidence v${(c.evidenceVersion||0)+1}</b>${caseControls(c)}</section>`:reviewHoldCard(c)}
    <div class="columns"><div class="stack">
    <section class="card"><div class="bar"><h2>Evidence</h2>${!closed(c)&&!pending?btn("amend","Add note","Plus","bare"):""}</div>
      <div class="pad"><small>${safe(c.source)}</small><p class="pre">${safe(c.notes)}</p></div></section>
    ${c.related?.length?`<section class="card pad"><h2>Possibly related</h2><small>Similar titles in the same workflow and source. Check each record separately.</small>
      ${c.related.map(workflowCase).filter(Boolean).map(x=>btn("case",caseNumber(x)+" · "+x.title,"","bare",x.id)).join("")}</section>`:""}
    ${caseNavigation(c)}
    ${workPanel(c)}
    ${signoffs.length?`<section class="card"><div class="bar"><h2>Human decisions</h2></div>${signoffs.map(x=>`<article class="record"><b>${safe(x.outcome)} · ${safe(x.by)}</b><p>${safe(x.detail)} · ${safe(x.evidence)}</p><small>Recorded by ${safe(x.recordedBy)} · ${when(x.at)}${Number.isInteger(x.evidenceVersion)?" · Evidence v"+(x.evidenceVersion+1):""}${x.checkedClaims?.length?" · "+x.checkedClaims.length+" findings checked":""}</small></article>`).join("")}</section>`:""}</div>
    <div class="stack"><section class="card"><div class="bar"><h2>Case owner</h2></div><div class="pad">
    <b>${safe(c.owner)}</b><small>Assigned to ${safe(a.name)} · ${nameOf(a.role)}</small>
    <div class="actions">${state.recoveryHold?"":closed(c)?btn("reopen","Reopen","RotateCcw"):pending?'<small>Review the brief to continue.</small>':btn("resolve","Record decision","BadgeCheck")}</div>
    ${state.protectionVersion&&!state.recoveryHold?caseControls(c):""}</div></section>
    ${c.feed&&c.feed!=="sample"&&!closed(c)?`<div class="card pad">${c.acknowledged?"Acknowledged by "+safe(c.acknowledged.by):btn("acknowledge","Acknowledge alert","","secondary",c.id)}</div>`:""}
    ${verificationCard(c)}
    ${planCard(c)}
    <section class="card"><div class="bar"><h2>Assignments</h2>${!closed(c)&&!pending?btn("assign","Change","","bare"):""}</div>
    ${c.decisions.slice().reverse().map(x=>record(x,"decisions")).join("")}</section></div></div>`;
}

function servers(){
  const servers=[...(hasPack("handbook")?[{id:"builtin",name:"hushcrew handbook",url:"Built-in · local review templates"}]:[]),...state.connectors];
  return `${heading("MCP servers","Browse resources and preview text before adding it to a case.",btn("addServer","Add server","Plus","primary"))}
    <section class="card">${servers.length?servers.map(x=>`<div class="server">${icon("Server",23)}<div class="text"><strong>${safe(x.name)}</strong><small>${safe(x.url)}</small>${x.id==="builtin"?"":`<small>${x.identity?safe(x.identity.name+" · "+x.identity.version):"Reconnect to verify server identity"}</small>`}</div>
      ${btn("browse","Browse","BookOpen","secondary",x.id)}${x.id==="builtin"?"":btn("removeServer","Remove","","bare",x.id)}</div>`).join(""):'<p class="pad">No servers connected. Add one to browse its resources.</p>'}</section>
    <p class="hint">Supports Streamable HTTP and optional bearer authorization. Agents can call the bundled review checklist when enabled. External tools are listed for visibility. Only attached text enters a case.</p>`;
}
function accessCard(){
  if(!state.boundary)return "";
  return `<section class="card" id="workspace-access"><div class="bar"><h2 tabindex="-1">Workspace access</h2>
    ${!state.identityProxy&&shareableCases().length?btn("newReview","Share evidence"):""}</div>
    <div class="pad"><b>${safe(workspaceLabel())}</b>
    <p>${state.recoveryHold?"Owner access · Restored records stay local while you check permissions.":state.identityProxy?"Signed workspace · Owner access. Evidence codes are disabled.":"Private workspace · Owner access. A review code opens only the selected case’s evidence on this local server."}</p>
    ${shareableCases().length?btn("sharingDialog","Restrict sharing"):""}
    ${state.cases.filter(c=>c.sharing==="Owner").map(c=>`<small>${caseNumber(c)} · Employee sharing disabled</small>`).join("")}
    ${state.quarantined?`<p>${state.quarantined} unlinked notes were set aside during upgrade.</p>`:""}
    ${queueConsent()}
    ${state.reviewAccess.map(r=>`<div class="bar"><div><b>${safe(r.name)}</b>
      <small>${caseNumber(state.cases.find(c=>c.id===r.case))} · Expires ${when(r.expires*1000)}</small></div>
      ${btn("revokeReview","Revoke","","secondary",r.id)}</div>`).join("")}
    </div></section>`+employeeCard();
}

function settings(){
  const p=state.profile;
  return `${heading("Settings","Manage your model, workspace memory and monthly limits.")}
  <div class="find-settings"><label><span>Find a setting</span><input type="search" id="settings-search" placeholder="Search settings" autocomplete="off"></label>
    <div class="actions">${["Access","Model","Budget","Recovery"].map(x=>btn("findSetting",x,"","bare",x)).join("")}</div>
    <output id="settings-found" aria-live="polite"></output></div>
  <div class="stack settings-grid">${state.recoveryHold?recoveryReview():""}${accessCard()}${modelAccessCard()}${state.protectionVersion?protectionPanel():""}${state.recoveryHold?"":settingsTools()}<section class="card"><div class="bar"><h2>Model connection</h2>${btn("change","Change","RefreshCw")}</div>
  <div class="pad"><b>${providerLabel[state.provider]} · ${safe(state.model||"Local templates")}</b>
  ${state.plan?`<p>ChatGPT · ${safe(state.account)} · ${usageLink}</p>${btn("disconnect","Disconnect ChatGPT","","bare","plan")}`:""}
  ${state.hasKey?btn("disconnect","Remove saved API key","","bare","api"):""}</div></section>
  <section class="card"><div class="bar"><h2>Security brief</h2>${btn("edit","Edit","Pencil")}</div><div class="pad">
  <strong>${safe(p.name)} · ${safe(p.job)} · ${safe(p.company)}</strong><p>${safe(p.business)}</p><h3>Current priority</h3><p>${safe(p.focus)}</p><h3>${safe(p.question)}</h3><p>${safe(p.detail)}</p></div></section>
  <section class="card" id="recovery"><div class="bar"><h2 tabindex="-1">Recovery</h2>${btn("backup","Create recovery copy")}</div>
  <div class="pad">Monitoring keeps seven daily encrypted copies. Manual copies remain until removed. Store one off this device.
  ${state.recoveryDecision?`<p role="status">Owner checked access for ${state.recoveryDecision.cases} restored cases on ${when(state.recoveryDecision.at)}.</p>
    <small>Register ${safe(state.recoveryDecision.stamp.slice(0,16))} · Queued work and cloud usage have separate approvals.</small>
    <div class="actions">${state.budgetReview?btn("openSetting","Review monthly budget","","secondary","budget"):""}${state.operations.awaitingConsent?btn("openSetting","Review queued records","","secondary","workspace-access"):""}</div>`:""}
  ${state.memoryRestoredAt?`<h3>Memory after restore</h3>
    <p>Restored ${when(state.memoryRestoredAt)}. Check for later changes before approving notes, restoring procedures in Learning or reinstalling local skills.</p>
    ${state.agents.filter(a=>a.lessons.some(n=>n.needsReview)).map(a=>`<div class="bar">
      <span>${safe(a.name)} · ${a.lessons.filter(n=>n.needsReview).length} paused</span>
      ${btn("memory","Review notes","","secondary",a.id)}</div>`).join("")||"<small>No restored notes waiting for review.</small>"}`:""}</div></section>
  <section class="card" id="budget"><div class="bar"><h2 tabindex="-1">Monthly budget</h2>${btn("limits","Edit limits","SlidersHorizontal")}</div>
  <div class="pad"><progress class="budget" aria-label="Monthly requests used" value="${state.usage.runs}" max="${Math.max(1,state.limit)}"></progress><b>${state.usage.runs} of ${state.limit} model requests · ${state.usage.tokens.toLocaleString()} tokens reported</b>
  <p>API allowance · ${state.usage.allocatedCents||0} US cents reserved this month · ${state.allocation?.enabled?state.allocation.cents+" cent limit":"off"}</p>
  <p>Team job · up to ${state.allocation?.jobLimit??9} model requests including worker retries. Local embedding batches · ${state.usage.embeddingAttempts||0} attempted, ${state.usage.embeddingResults||0} scored.</p>
  <p>API estimates · ${state.usage.estimatedCents??"Unknown"}${state.usage.estimatedCents!=null?" US cents":""}${state.usage.unestimated?" · "+state.usage.unestimated+" attempts without an estimate":""}</p>
  <p>Owner-reported API charges · ${state.usage.actualCents==null?"Unknown":state.usage.actualCents+" US cents as of "+when(state.usage.reconciledAt)} · ${state.usage.unknownCharges||0} attempts awaiting reconciliation.</p>
  ${state.budgetReview?"<p>Cloud connections are paused after recovery. Reconcile this month’s totals against trusted records first.</p>":""}
  ${btn("reconcileBudget","Reconcile usage","Check")}
  <p>Limits count requests, including interrupted attempts. They reset on the first day of each month (UTC). Provider charges vary.</p></div></section></div>`;
}
function focusSetting(id){
  const title=document.getElementById(id)?.querySelector("h2");
  if(title){title.focus({preventScroll:true});title.scrollIntoView({block:"start"});}
}
function filterSettings(field){
  const q=field.value.trim().toLowerCase(),terms=q.split(/\s+/);
  let count=0;
  document.querySelectorAll(".settings-grid > section").forEach(card=>{
    const label=card.textContent.toLowerCase();
    card.hidden=!terms.every(w=>label.includes(w));
    if(!card.hidden)count++;
  });
  document.querySelectorAll(".find-settings button").forEach(el=>el.setAttribute("aria-pressed",String(el.dataset.id.toLowerCase()===q)));
  $("#settings-found").textContent=!q?"":count?count+(count===1?" section":" sections"):"No results. Try a shorter word.";
}
document.addEventListener("input",event=>{
  const field=event.target;
  if(field.id==="settings-search")filterSettings(field);
  if(field.form?.dataset.form!=="unlock")return;
  const {password,again}=field.form.elements;
  if(field.id==="show-secret"){
    for(const box of [password,again])if(box)box.type=field.checked?"text":"password";
  }
  if(again){
    const help=$("#pass-match"),short=password.value.length<10;
    help.textContent=short?"10 characters minimum":!again.value?"Confirm passphrase":password.value===again.value?"Passphrases match":"Passphrases differ";
    help.classList.toggle("mismatch",!short&&!!again.value&&password.value!==again.value);
  }
});
function render(){
  paused=preferences().paused;
  if(state.locked) root.innerHTML=login();
  else if(state.member) root.innerHTML=employeeWorkspace(state.member);
  else if(!state.profile.name) root.innerHTML=setup();
  else {
    if(state.recoveryHold&&page!=="case"&&!availablePages().some(([id])=>id===page))page="settings";
    const view={desk,integrations,chiefchat:chiefPage,market,learning,runs:runsPage,cases:casesPage,case:caseView,team:teamPage,servers,settings,activity:()=>heading("Activity","Local history of assignments, reviews and connection changes.")+`<section class="card">${events(state.log.length)}</section>`};
    root.innerHTML=shell(view[page]());
  }
  rendered4();paint();
}
function newCase(data={}){
  const p=state.profile;
  dialog("New security case",`<form data-form="create">
    ${input("title","Case title","Quarterly access review",data.title,130)}
    <div class="pair">${select("group","Security workflow",Object.keys(state.groups),data.group||"Report follow-up")}
    ${select("priority","Priority",["Low","Normal","High","Urgent"],data.priority||"Normal")}</div>
    ${input("owner","Human owner","Responsible person or team",data.owner||p.name)}
    ${input("source","Source reference","Report name, ticket or record ID",data.source,250)}
    ${area("notes","Evidence and task","Paste sanitized case notes. Leave out credentials and secrets.",data.notes,12000,5)}
    ${state.protectionVersion?protectSelect(data.protection||state.defaultProtection,state.defaultProtection):""}
    ${data.preview?`<input type="hidden" name="preview" value="${safe(data.preview)}"><small>Resource attached. Keep the original text in the evidence.</small>`:hasPack("handbook")||state.connectors.length?btn("attach","Add MCP resource","BookOpen","bare"):""}
    <small>${safe(chief().name)} assigns a specialist locally using the workflow and review history.</small>
    ${caseAuto(data)}${send("Create and assign","ArrowRight")}</form>`);
}
function catalogDialog(){
  dialog(catalog.server||"MCP resources",`<p>Choose a resource to preview. Check the source before adding its text to a case.</p>
    ${catalog.resources.length?catalog.resources.map((r,i)=>btn("resource",r.name,"FileText","choice",String(i))).join(""):"<small>No resources listed.</small>"}
    ${catalog.tools.length?`<h3>Advertised tools · display only</h3><p>${safe(catalog.tools.join(", "))}</p>`:""}
    ${attachment?btn("backCase","Back to case","ArrowLeft","bare"):""}`);
}
function decisionFields(outcome){
  if(outcome==="Risk accepted")return input("detail","Expiry date","","",10,'type="date"');
  const report=state.verification?.[activeID];
  const confirm=outcome==="Verified"&&report?.checks.length;
  return input("detail",outcome==="Verified"?"Reviewed release or assessed state":"Next review step","", "",200)+
    (confirm?`<h3>Check the cited evidence</h3><p>Confirm each finding only if the passage supports it. If a claim is disputed, choose Needs work.</p>${findingRows(report,true)}`:"");
}
function manage(){
  dialog("Choose your model",connections());
}
async function exportCase(){
  const c=currentCase();
  const {record}=await post("exportCase",{id:c.id,version:c.evidenceVersion||0});
  const link=document.createElement("a");
  link.download=caseNumber(c)+".json";
  link.href=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:"application/json"}));
  link.click(); setTimeout(()=>URL.revokeObjectURL(link.href),2000);
}
function confirmAction(title,description,action,id){
  dialog(title,`<p>${safe(description)}</p><div class="actions">${btn(action,"Confirm","","primary",id)}${btn("close","Cancel")}</div>`);
}
async function click(action,id,origin) {
  if(await employeeClick(action,id))return;
  if(await glassAction(action,id))return;
  if(await harborClick(action,id,origin))return;
  if(await studioClick(action,id))return;
  const c=state.cases?currentCase():null;
  switch(action) {
    case "editAccess":editAccess();break;
    case "localAccess":{
      const form=panel.querySelector('form[data-form="modelAccess"]');
      for(const input of form.querySelectorAll("select"))if(input.value==="selected")input.value="local";
      form.dispatchEvent(new Event("change"));
      break;
    }
    case "enterReview":
      dialog("Open a shared case",`<form data-form="inspectReview">
        ${input("code","Review code","Paste the code from the owner","",43,'type="password" autocomplete="off"')}
        ${send("View evidence")}</form>`);break;
    case "newReview":
      dialog("Share evidence",`<form data-form="issueReview">
        ${select("case","Case",shareableCases().map(c=>[c.id,caseNumber(c)+" · "+c.title]))}
        ${input("name","Recipient label","Who is reviewing this?","",60)}
        ${select("hours","Access duration",[["1","1 hour"],["4","4 hours"],["24","24 hours"]],"1")}
        <p>Anyone with the code and access to this server can read the title, source, workflow, priority and full evidence. Check for sensitive details first. The label does not verify identity.</p>
        ${send("Create review code")}</form>`);break;
    case "revokeReview":
      await post(action,{id});render();tell("Access revoked for future reads.");break;
    case "openSetting":
      go("settings");focusSetting(id);break;
    case "findSetting":{
      const field=$("#settings-search");
      field.value=field.value===id?"":id;field.focus();filterSettings(field);break;
    }
    case "jump": openJump(); break;
    case "menu": {
      const open=document.body.classList.toggle("menu");
      $(".hamburger").setAttribute("aria-expanded",String(open));
      (open?$(".side .here"):$(".hamburger")).focus();
      break;
    }
    case "close": panel.close(); break;
    case "nav": go(id); break;
    case "case": go("case",id); break;
    case "lock": await post("lock"); reset(); render(); break;
    case "change": selected=state.provider; manage(); break;
    case "choose":
      if(selected===id)break;
      selected=id;
      for(const choice of document.querySelectorAll('[data-act="choose"]')){
        const active=choice.dataset.id===id;
        choice.classList.toggle("selected",active);
        choice.setAttribute("aria-pressed",String(active));
        choice.querySelector("svg")?.remove();
        if(active)choice.insertAdjacentHTML("beforeend",icon("Check",18));
      }
      $("#connection-form").innerHTML=providerFields();
      break;
    case "switch-setup": linking=true; render(); break;
    case "previous": step=1; render(); break;
    case "oauth": location.assign((await post("connect")).url); break;
    case "welcome": await post("welcome"); if(!state.profile.name){panel.close(); render();}else manage(); break;
    case "models": {
      const form=(panel.open?panel:root).querySelector('form[data-form="provider"]');
      const data=Object.fromEntries(new FormData(form));
      const result=await post("models",{...data,provider:selected});
      form.querySelector("#model-choice").innerHTML=result.models.length?
        select("model","Model",result.models.map(m=>[m.id,m.name]),state.model)+send("Use this model"):
        "<p>No models available. Check your account or install a local model in Ollama.</p>";
      break;
    }
    case "filter":
      if(id==="Team"){go("team"); break;}
      query=""; filter=id; go("cases"); break;
    case "backup":{
      const result=await post("backup");
      dialog("Verified recovery copy",`<p class="recovery-path">${safe(result.path)}</p><p>Keep a copy off this device. Restore with your original passphrase in an empty workspace.</p>`);
      break;
    }
    case "start": newCase({title:state.profile.focus.slice(0,130)}); break;
    case "new": newCase(); break;
    case "sample": newCase({title:"Review support access approvals",group:"Access review",source:"Sample · access register Q4",notes:"The support lead reviewed four workspace members. Three approvals are dated. One record is awaiting a manager’s response. Document the next step for the owner."}); break;
    case "hire": {
      const available=Object.keys(state.roles).filter(role=>!state.agents.some(a=>a.active&&a.role===role));
      dialog("Hire a specialist",available.length?`<form data-form="hire">${select("role","Role",available.map(r=>[r,nameOf(r)]))}
        <p id="role-help">${state.roles[available[0]][1]}</p>${send("Hire specialist","UserPlus")}</form>`:"<p>All specialist roles are staffed.</p>");
      break;
    }
    case "agent": agentDialog(id); break;
    case "configure": configDialog(id); break;
    case "override":{
      const result=await post("models",{provider:state.provider});
      const a=agent(id);
      dialog("Model for "+a.name,`<form data-form="modelOverride" data-id="${id}">
        ${select("model","Current provider",[["default","Workspace default · "+state.model],...result.models.map(m=>[m.id,m.name])],a.models[state.provider]||"default")}
        <small>This appointment uses your current provider. A successor starts with the workspace default.</small>
        ${send("Save model","Check")}</form>`);
      break;
    }
    case "trace": dialog("Run details",traceBody(state.runs.find(r=>r.id===id)));break;
    case "memory": dialog(agent(id).name+" · Memory",memoryBody(agent(id)));break;
    case "note": noteDialog(id);break;
    case "editNote":{
      const [who,key]=id.split(".");
      const note=agent(who).lessons.find(n=>n.id===key);
      if(!note) throw Error("Note changed. Reopen the agent’s memory.");
      noteDialog(who,note);break;
    }
    case "forget": case "clearContext":{
      const [who,key]=id.split(".");
      await post(action,{id:who,lesson:key,case:key});
      render();dialog(agent(who).name+" · Memory",memoryBody(agent(who)));break;
    }
    case "caseTab":caseTab=id;render();break;
    case "due":go("case",id);caseTab="followups";render();break;
    case "schedule":
      dialog("Schedule one review",`<form data-form="scheduleReview" data-id="${safe(c.id)}">
      <p>Choose a local time within 90 days. Keep monitoring running on this computer. Stopping monitoring or changing the assignment cancels eligibility. A connected review may use up to three requests per attempt.</p>
      <label>Local date and time<input name="at" type="datetime-local" required></label>${send("Schedule review")}</form>`);break;
    case "cancelSchedule":await post("scheduleReview",{id:c.id,cancel:true});render();break;
    case "teamReview":
      if(c.watchJob?.held||c.automation==="Paused"){resumeReview(c);break;}
      try{await post("teamReview",{id:c.id});}finally{render();}
      break;
    case "peer":await post("peer",{id:c.id});render();break;
    case "task":
      dialog("New follow-up",`<form data-form="task">${input("title","Action","Confirm and record the sign-off","",160)}
        ${input("owner","Responsible person","",c.owner)}
        ${c.followups.length?`<label>Requires<select name="requires"><option value="">No prerequisite</option>${c.followups.map(t=>`<option value="${safe(t.id)}">${safe(t.title)}</option>`).join("")}</select></label>`:""}
        ${input("due","Due date","","",10,'type="date"')}${send("Create follow-up","Plus")}</form>`);break;
    case "dismissSuggestion":case "toggleTask":await post(action,{id:c.id,task:id});render();break;
    case "dismiss": confirmAction("Dismiss "+agent(id).name+"?","Your chief can hire a new specialist later. Past grades stay in history.","release",id);break;
    case "release": await post("dismiss",{id}); go("team");break;
    case "replace": dialog("Replace "+agent(id).name,`<form data-form="replace" data-id="${id}"><p>A new agent will inherit open cases and the remaining role budget. The previous reviews stay in history.</p>${input("reason","Reason for replacement","","",200)}${send("Retire and replace","RefreshCw")}</form>`); break;
    case "draft": case "reopen": await post(action,{id:c.id}); render(); break;
    case "assign": dialog("Reassign specialist",`<form data-form="assign">${select("role","Qualified role",state.groups[c.group].map(r=>[r,nameOf(r)]),agent(c.agent).role)}${send("Assign specialist")}</form>`); break;
    case "amend": dialog("Add evidence",`<form data-form="amend">${input("owner","Human owner","",c.owner)}${area("note","Additional notes","New evidence and reference","",3000,6)}${send("Save evidence")}</form>`); break;
    case "grade": dialog(reviewLabels[id.split(".")[0]],`<form data-form="review" data-id="${id}">
      ${select("verdict","Your assessment",[["correct","Correct · +2"],["escalate","Useful escalation · +1"],["blocked","Blocked or missing information · 0"],["error","Confirmed material error · −2"]])}
      ${area("reason","What supports your decision?","Include the relevant record or correction.","",400)}
      <label class="check"><input type="checkbox" name="saveLesson">Save a separate lesson for this agent and workflow</label>
      <div id="lesson-field"></div>
      <small>Each grade is final. Grading keeps the current agent assigned.</small>${send("Record review","Check")}</form>`); break;
    case "resolve": dialog("Record a human decision",`<form data-form="resolve">
      ${c.watchJob?.held||state.verification?.[c.id]?.blockers.length?
        select("outcome","Decision",["Needs work","Inconclusive","Risk accepted"])+"<small>Complete the verification checklist before choosing Verified.</small>":
        select("outcome","Decision",["Needs work","Inconclusive","Verified","Risk accepted"])}
      ${input("signer","Human reviewer","Person who made this decision")}
      <div id="decision-extra">${decisionFields("Needs work")}</div>
      ${area("evidence","Decision and evidence reference","Dated review record or sign-off reference")}
      <label class="check"><input type="checkbox" required>I confirm the human decision and evidence above.</label>
      ${send("Save decision","Check")}</form>`); break;
    case "export": await exportCase(); break;
    case "edit": dialog("Edit security brief",`<form data-form="profile">${briefFields(state.profile)}${area("detail",state.profile.question,"",state.profile.detail)}${send("Save brief","Check")}</form>`); break;
    case "limits": dialog("Monthly run limits",`<form data-form="limits"><small>Each model request uses one run. Set zero to pause. Replacement agents share their role's budget.</small>
      ${input("limit","Workspace","",""+state.limit,6,'type="number" min="0" max="100000"')}
      <label class="check"><input name="enableAllocation" type="checkbox" ${state.allocation?.enabled?"checked":""}>Limit OpenAI API allocations</label>
      <small>Each API attempt reserves a fixed allowance, including failed attempts. Actual charges may differ. Set a separate provider limit.</small>
      <div class="pair">${input("cents","Monthly allowance (US cents)","",state.allocation?.cents??1000,9,'type="number" min="0" max="100000000"')}
      ${input("perCall","Reserve per attempt (US cents)","",state.allocation?.perCall??5,7,'type="number" min="1" max="1000000"')}</div>
      <small>A full team review needs three requests. Automatic retries share the job limit. An owner can start a new attempt after a hold.</small>
      <div class="pair">${input("jobLimit","Requests per team job","",state.allocation?.jobLimit??9,1,'type="number" min="1" max="9"')}
      <label>Estimated cents per API attempt (optional)<input name="estimate" type="number" min="0" max="1000000" placeholder="Unknown" value="${state.allocation?.estimate??""}"></label></div>
      <div class="pair">${Object.keys(state.roles).map(role=>input(role,nameOf(role)+" · "+(state.usage.roles[role]||0)+" used","",state.caps[role],6,'type="number" min="0" max="100000"')).join("")}</div>${send("Save limits","Check")}</form>`);break;
    case "reconcileBudget":{
      const used=state.usage;
      dialog("Reconcile usage",`<form data-form="reconcileBudget" data-rev="${safe(state.rev)}">
        <p>Use verified totals for ${safe(state.budgetPeriod)} UTC. Include retries and requests since the last backup. Keep every reservation, including interrupted attempts.</p>
        ${input("actual","API charges to date (US cents)","From provider records","",9,'type="number" min="0" max="100000000"')}
        ${input("reserved","Internal cents reserved to date","",used.allocatedCents||0,9,'type="number" min="'+(used.allocatedCents||0)+'" max="100000000"')}
        <div class="pair">${Object.keys(state.roles).map(role=>input(role,nameOf(role)+" · requests","",used.roles[role]||0,6,'type="number" min="'+(used.roles[role]||0)+'" max="100000"')).join("")}</div>
        <label class="check"><input name="confirmed" type="checkbox" required>I checked the totals and outstanding attempts against trusted records.</label>
        ${send("Record usage","Check")}</form>`);break;
    }
    case "disconnect":confirmAction("Remove connection?","Saved credentials for this provider will be cleared.","clear",id);break;
    case "clear":{
      const res=await post("disconnect",{provider:id});go("settings");
      if(!res.revoked) tell("Cleared locally. Check ChatGPT settings to finish revoking access.");break;
    }
    case "addServer": dialog("Add MCP server",`<form data-form="addServer">
      ${input("name","Name","Team handbook","",60)}
      ${input("url","Streamable HTTP endpoint","https://example.org/mcp","",600,'type="url"')}
      <label>Bearer token · optional<input type="password" name="bearer" autocomplete="off" maxlength="2000"></label>
      <small>Use a trusted HTTPS address or http://127.0.0.1 with a port above 1023. Use a token issued for this server only.</small>
      ${send("Connect and browse","Cable")}</form>`);break;
    case "removeServer":confirmAction("Disconnect MCP server?","This removes its saved endpoint and bearer token.","remove",id);break;
    case "remove":await post("removeServer",{id}); go("servers");break;
    case "attach":
      previousForm=Object.fromEntries(new FormData($('form[data-form="create"]'))); previousForm.auto=!!previousForm.auto;attachment={};
      dialog("Choose a server",[...(hasPack("handbook")?[{id:"builtin",name:"hushcrew handbook"}]:[]),...state.connectors].map(x=>btn("browse",x.name,"Server","choice",x.id)).join("")+btn("backCase","Back","ArrowLeft","bare"));break;
    case "browse":
      if(!panel.open) attachment=null;
      catalog=(await post("browse",{id})).catalog;serverID=id;catalogDialog();break;
    case "backCase":newCase(previousForm);attachment=null;break;
    case "backCatalog":catalogDialog();break;
    case "resource":{
      const resource=catalog.resources[+id];
      const item=(await post("browse",{id:serverID,uri:resource.uri,stamp:resource.stamp})).catalog;
      if(attachment===null) previousForm={};
      attachment=item;
      dialog(item.name,`<small>${safe(resource.uri)} · Treat this text as unverified evidence. If attached, your model may receive it.</small><p class="pre">${safe(item.text)}</p>${item.truncated?"<small>Preview limited to 12,000 characters.</small>":""}
        <div class="actions">${btn("useResource","Use in case","FilePlus2","primary") }${btn("backCatalog","Back")}</div>`);break;
    }
    case "useResource": {
      const notes=[previousForm.notes,attachment.text].filter(Boolean).join("\n\n");
      if(notes.length>12000) throw Error("The combined text exceeds 12,000 characters. Shorten the case first.");
      newCase({...previousForm,notes,preview:attachment.preview,source:previousForm.source||attachment.name});
      attachment=null; break;
    }
  }
}


async function submit(form) {
  const data=Object.fromEntries(new FormData(form)), action=form.dataset.form;
  if(form.dataset.rev&&form.dataset.rev!==String(state.rev)){
    panel.close();render();
    throw Error("Workspace changed. Check the current permissions and limits before approving.");
  }
  if(await employeeSubmit(form,action,data))return;
  if(await harborSubmit(form,action,data))return;
  switch(action){
    case "authorizeQueue":
      await post("authorizeQueue");render();focusSetting("workspace-access");
      tell("Matching records approved. "+state.operations.awaitingConsent+" still awaiting approval.");break;
    case "resumeReview":
      try{await post("teamReview",{id:form.dataset.id});}
      finally{panel.close();render();}
      tell("Handoff ready for human review.");break;
    case "scheduleReview":
      await post(action,{id:form.dataset.id,at:Math.floor(new Date(data.at).getTime()/1000)});panel.close();render();break;
    case "notifications":
      await post(action,{enabled:true,url:data.url});panel.close();render();tell("Notifications enabled for future alerts during background monitoring.");break;
    case "pager":
      await post("pager",{...data,enabled:true});panel.close();render();tell("PagerDuty verified. Start monitoring to import incidents.");break;
    case "approveRule":
      await post(action,{id:form.dataset.id,text:data.text});board="Active";panel.close();render();tell("Approved for future matching runs.");break;
    case "addSkill":
    case "reviseSkill":
      await post(action,{...data,id:form.dataset.id});shelf="Skill";panel.close();render();tell("Draft saved. Review and approve it before use.");break;
    case "modelAccess":{
      const policy=Object.fromEntries(Object.keys(modelTasks).map(k=>[k,data[k]]));
      for(const name of ["notes","embeddings"])policy[name]=form.elements[name].checked;
      const result=await post(action,{policy});
      panel.close();render();
      tell(result.paused?"Access saved. Reconnect sources and check paused work in Settings.":"Model access saved.");
      break;
    }
    case "inspectReview":
      form.reset();await openReview(data.code.trim());break;
    case "issueReview":{
      const {code}=await post(action,{...data,hours:Number(data.hours)});
      render();
      dialog("Review code",`<p>Copy this once and share it privately. Lock the owner workspace before handing over this device.</p>
        <label>Code<input readonly id="review-code" value="${safe(code)}"></label>
        <p>On the locked page, choose “Open a case with a review code”. Changes to the evidence invalidate this code.</p>
        ${btn("close","Done")}`);
      $("#review-code").select();break;
    }
    case "unlock":
      if(!state.exists&&data.password!==data.again)throw Error("Passphrases don’t match.");
      await post("unlock",{password:data.password,create:!state.exists,restore:!!state.restore,upgrade:!!data.upgrade});
      draftSetup=state.onboarding||{};
      step=draftSetup.question?2:1;
      if(state.recoveryHold){go("settings");break;}
      go();break;
    case "provider":
      if(selected!=="guided"&&!data.model){await click("models");break;}
      await post("provider",{...data,provider:selected});linking=false;panel.close();render();break;
    case "question":
      draftSetup=data;
      await post("question",data);draftSetup=state.onboarding;step=2;render();break;
    case "profile":
      await post("profile",{...(state.profile.name?state.profile:draftSetup),...data});
      go("settings");break;
    case "limits":
      await post(action,{limit:+data.limit,allocation:{enabled:!!data.enableAllocation,cents:+data.cents,perCall:+data.perCall,jobLimit:+data.jobLimit,estimate:data.estimate===""?null:+data.estimate},caps:Object.fromEntries(Object.keys(state.roles).map(r=>[r,+data[r]]))});
      panel.close();render();break;
    case "reconcileRecovery":
      await post(action,{stamp:form.dataset.stamp,confirmed:!!data.confirmed});
      render();focusSetting("recovery");tell("Access review recorded. Monitoring remains off.");break;
    case "reconcileBudget":
      await post(action,{period:state.budgetPeriod,confirmed:!!data.confirmed,actual:+data.actual,reserved:+data.reserved,roles:Object.fromEntries(Object.keys(state.roles).map(r=>[r,+data[r]]))});
      panel.close();render();focusSetting("budget");break;
    case "modelOverride":
      await post(action,{id:form.dataset.id,model:data.model==="default"?"":data.model});
      render();agentDialog(form.dataset.id);break;
    case "configure":
      await post("configure",{id:form.dataset.id,format:data.format,tools:new FormData(form).getAll("tools")});
      render();agentDialog(form.dataset.id);break;
    case "remember":case "reviseNote":
      await post(action,{...data,id:form.dataset.id,pinned:!!data.pinned});
      render();dialog(agent(form.dataset.id).name+" · Memory",memoryBody(agent(form.dataset.id)));break;
    case "ask":case "task":
      await post(action,{...data,id:activeID});panel.close();render();break;
    case "hire": case "replace":
      await post(action,{...data,id:form.dataset.id});go("team");break;
    case "create":{
      const result=await post("create",{...data,auto:!!data.auto});
      go("case",result.case);if(result.paused)tell("Review paused. Your case was saved. Check limits or connection before resuming.");break;
    }
    case "review": case "resolve": case "assign": case "amend":{
      const proposals=state.rules.length;
      const [kind,item]=(form.dataset.id||"").split(".");
      if(action==="resolve"&&data.outcome==="Verified")data.checkedClaims=new FormData(form).getAll("checkedClaims");
      await post(action,{...data,kind,item,id:activeID,saveLesson:!!data.saveLesson});panel.close();render();
      if(state.rules.length>proposals)tell("New suggestion ready in Learning.");break;
    }
    case "addServer":{
      const result=await post(action,data); catalog=result.catalog;serverID=result.id;attachment=null;
      render();catalogDialog();break;
    }
  }
}

document.addEventListener("keydown",e=>{
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"&&!panel.open&&!busy&&$(".shell")){
    e.preventDefault();openJump();return;
  }
  if(e.key==="Escape" && document.body.classList.contains("menu") && !panel.open)click("menu");
});
document.addEventListener("click",e=>{
  const button=e.target.closest("button[data-act]");
  if(!busy&&button?.closest("#jump-results"))panel.close();
  if(button)run(()=>click(button.dataset.act,button.dataset.id,button));
});
document.addEventListener("submit",e=>{
  e.preventDefault();run(()=>submit(e.target));
});
document.addEventListener("change",e=>{
  const el=e.target;
  if(el.name==="assignment")describeAssignment();
  if(el.name==="saveLesson")$("#lesson-field").innerHTML=el.checked?
    area("lesson","Long-term lesson","Save only guidance suitable for other cases.", "",600,2):"";
  if(el.name==="outcome")$("#decision-extra").innerHTML=decisionFields(el.value);
  if(el.name==="role"&&$("#role-help"))$("#role-help").textContent=state.roles[el.value][1];
  if(el.id==="filter"){filter=el.value;$("#results").innerHTML=rows(matching());paint();}
});
document.addEventListener("input",e=>{
  if(e.target.name==="apiKey")$("#model-choice").innerHTML="";
  if(e.target.id==="query"){query=e.target.value;$("#results").innerHTML=rows(matching());paint();}
});
panel.addEventListener("cancel",event=>{if(busy)event.preventDefault();});
panel.addEventListener("close",()=>{if(!panel.open)panel.innerHTML="";});
run(async()=>{
  if(typeof BroadcastChannel!=="undefined"){
    sessionChannel=new BroadcastChannel("hushcrew-session");
    sessionChannel.onmessage=()=>{root.replaceChildren();panel.close();location.reload();};
  }
  window.addEventListener("pageshow",event=>{if(event.persisted)location.reload();});
  state=await (await fetch("/api/state")).json();
  const flag=new URLSearchParams(location.search).get("connection");
  // Clear the browser view even when no further commands are sent.
  let idleSince=Date.now();
  for(const event of ["pointerdown","keydown","wheel"])document.addEventListener(event,()=>{lastInteraction=idleSince=Date.now();},{passive:true});
  async function idleLock(){
    if(state.locked||state.member||busy||Date.now()-idleSince<55*60000)return;
    await run(async()=>{
      try{await post("lock");}
      finally{state={locked:true,exists:true};reset();render();}
    });
  }
  setInterval(idleLock,15000);
  setInterval(pollSources,30000);
  setInterval(checkSession,15000);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)checkSession();});
  document.addEventListener("visibilitychange",idleLock);
  history.replaceState(null,"","/");
  if(!state.locked&&!state.member){
    draftSetup=state.onboarding;
    step=draftSetup.question?2:1;
  }
  if(state.member){render();return;}
  if(flag){selected="plan";linking=true;}
  render();
  if(flag==="ok"&&state.plan&&!state.welcomed){
    dialog("ChatGPT plan connected",`<p>Eligible requests in hushcrew use your ChatGPT plan or credits. You can manage usage in ChatGPT settings.</p>${usageLink}<div class="actions">${btn("welcome","Choose model","ArrowRight","primary")}</div>`);
  } else if(flag==="ok"&&state.plan){if(state.profile.name)manage();}
  else if(flag)tell("ChatGPT connection incomplete. Check consent and plan eligibility, then reconnect.");
});
