// Source for the chief's work queue. Build with node tests/build-shift.mjs.
type Priority = "Urgent" | "High" | "Normal" | "Low";
type ShiftItem = {id:string,number:number,title:string,priority:Priority,agent:string};
type Deadline = {id:string,deadline:number};
type ShiftRun = {agent:string,kind:string,status:string};
declare const state:{
  cases:InboxCase[], operations?:{attention:Deadline[],health?:{status:string},queued?:number,held?:string[]},
  plans?:Record<string,{next?:{owner:string,title:string}}>,runs:ShiftRun[]
};
declare function openCases():InboxCase[];
declare function needsReview(c:ShiftItem):boolean;
declare function caseNumber(c:ShiftItem):string;
declare function safe(text:string):string;
declare function agent(id:string):{name:string,role:string};
declare function btn(action:string,title:string,glyph?:string,style?:string,id?:string):string;
declare function preferences():{continuous?:string};
function rankShift<T extends ShiftItem>(items:T[], deadlines:Deadline[]):T[] {
  const rank: Record<Priority,number> = {Urgent:0,High:1,Normal:2,Low:3};
  const due = new Map(deadlines.map(d=>[d.id,d.deadline] as const));
  const time=(c:ShiftItem)=>due.get(c.id)??Number.MAX_SAFE_INTEGER;
  return [...items].sort((a,b)=>rank[a.priority]-rank[b.priority]||time(a)-time(b)||a.number-b.number);
}

function shiftPanel():string {
  const ops=state.operations;
  const cases=rankShift(openCases(),ops?.attention||[]);
  const urgent=cases.filter(c=>c.priority==="Urgent").length;
  const waiting=cases.filter(needsReview).length;
  const runs:ShiftRun[]=state.runs.slice(0,3);
  const top=cases[0], step=top&&state.plans?.[top.id]?.next;
  const status=ops?.health?.status||"Off";
  const numbers=[["Open",cases.length],["Urgent",urgent],["For review",waiting]];
  return `<aside class="shift-panel" aria-label="Current shift">
    <div class="wing"><h2>Current shift</h2><button data-act="nav" data-id="integrations" class="shift-status" aria-label="Monitoring · ${safe(status)}">${safe(status)}</button></div>
    <dl>${numbers.map(([key,n])=>`<div><dt>${key}</dt><dd>${n}</dd></div>`).join("")}</dl>
    <div class="shift-next">
    ${top?`<small>${caseNumber(top)} · ${top.priority}</small><h3>${safe(top.title)}</h3>
      <p>${top.watchJob?.held?"On hold · Check permissions and budget":step?safe(step.owner)+" · "+safe(step.title):safe(agent(top.agent).name)}</p>
      ${btn("case","Open case","","secondary",top.id)}`:
      `<h3>No open cases</h3><p>${ops?.queued?"Queued alerts are waiting for assignment.":"Delegate a record or connect an alert source."}</p>${btn("nav",ops?.queued?"Check queue":"Connect alerts","","secondary","integrations")}`}</div>
    <div class="wing"><h2>Agent activity</h2>${btn("nav","View runs","","bare","runs")}</div>
    ${runs.map(r=>`<div class="shift-run"><div><b>${safe(agent(r.agent)?.name||"Previous agent")}</b><small>${safe(r.kind)}</small></div><small>${safe(r.status)}</small></div>`).join("")||"<p>Recent reviews will appear here.</p>"}
    <div class="shift-mode">${btn("nav",preferences().continuous?"Continuous review on":"Review settings","","bare","settings")}</div>
  </aside>`;
}

// Only the search results are replaced while typing, keeping focus and IME state intact.
type CaseUpdate = {at:string, author:string, text:string};
type InboxCase = ShiftItem & {
  owner:string, source:string, notes:string, state:string, group:string,
  protection?:"Standard"|"Local"|"Sealed", automation?:string,
  watchJob?:{held?:boolean},
  messages:CaseUpdate[], work:CaseUpdate[], opinions:CaseUpdate[]
};
type InboxView = "Open" | "Needs review" | "Urgent";
declare let inboxView:InboxView, activeID:string;
declare function chief():{name:string,role:string};
declare function chiefName():string;
declare function chip(label:string):string;
declare function sprite(role:string):string;
declare function when(at:string):string;
declare function drawCrew():void;
declare function horizon():string;
declare function addCase():string;
declare function monitorCard():string;
declare function dueWork():string;
declare function pluginStrip():string;
declare function events(count:number):string;

let inboxQuery="", inboxOrder="Priority", inboxGroup="";
function inboxGroups(){
  const open=openCases();
  return {Open:open,"Needs review":open.filter(needsReview),Urgent:open.filter(c=>c.priority==="Urgent")};
}
function selectQueue(cases:InboxCase[],query:string,order:string):InboxCase[]{
  const terms=query.toLowerCase().trim().split(/\s+/);
  const shown=cases.filter(c=>{
    if(inboxGroup && c.group!==inboxGroup)return false;
    const text=[caseNumber(c),c.title,c.owner,c.source,c.group,c.priority,c.state,c.protection,agent(c.agent)?.name].join(" ").toLowerCase();
    return terms.every(term=>text.includes(term));
  });
  if(order==="Newest")return shown.sort((a,b)=>b.number-a.number);
  if(order==="Oldest")return shown.sort((a,b)=>a.number-b.number);
  return rankShift(shown,state.operations?.attention||[]);
}
function queueControls(groups:ReturnType<typeof inboxGroups>):string{
  const workflows=Array.from(new Set(groups.Open.map(c=>c.group))).sort();
  return `<div class="queue-bar"><div class="queue-tabs" role="group" aria-label="Filter inbox">
    ${Object.entries(groups).map(([key,items])=>`<button data-act="inbox" aria-pressed="${key===inboxView}" data-id="${key}">
      <span>${key}</span><b>${items.length}</b></button>`).join("")}
    </div><div class="queue-tools"><label>
    <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="M15 15l6 6"/></svg>
    <input type="search" id="queue-search" autocomplete="off" aria-label="Search this queue by case, owner or agent" placeholder="Search queue" value="${safe(inboxQuery)}"></label>
    ${workflows.length>1?`<select id="queue-workflow" aria-label="Filter by workflow"><option value="">All workflows</option>${workflows.map(w=>`<option${w===inboxGroup?" selected":""}>${safe(w)}</option>`).join("")}</select>`:""}
    <select aria-label="Sort cases" id="queue-order">${["Priority","Newest","Oldest"].map(x=>`<option${x===inboxOrder?" selected":""}>${x}</option>`).join("")}</select></div></div>`;
}
function excerptPanel(value:string, name:string):string{
  const first=value.split("\n").slice(0,4).join("\n").slice(0,240);
  if(first===value)return `<p class="preview-text">${safe(value)}</p>`;
  return `<details class="read-more"><summary><span class="preview-text">${safe(first)}…</span><b>Show full ${name}</b></summary><p class="preview-text">${safe(value)}</p></details>`;
}
function queueBody(group:InboxCase[]):string{
  const items=selectQueue(group,inboxQuery,inboxOrder);
  const c=items.find(c=>c.id===activeID)||items[0];
  if(!c){
    if(inboxQuery.trim()||inboxGroup)return `<div class="clear" role="status"><h2>No matching cases</h2>${btn("clearQueue","Clear filters")}</div>`;
    return `<div class="clear"><h2>${inboxView==="Urgent"?"No urgent cases":"No cases waiting for review"}</h2>
      ${btn("inbox","Show open cases","","secondary","Open")}</div>`;
  }
  const last=[...c.messages,...c.work,...c.opinions].sort((a,b)=>b.at.localeCompare(a.at))[0];
  const person=agent(c.agent);
  const next=state.plans?.[c.id]?.next;
  const position=items.indexOf(c);
  const rowLabel=(row:InboxCase)=>row.watchJob?.held?"On hold":row.automation==="Paused"?"Paused":needsReview(row)?"Needs review":row.state;
  const pageButton=(diff:number,label:string)=>`<button type="button" data-act="peek" aria-label="${label} case" data-id="${safe(items[position+diff]?.id||"")}" ${items[position+diff]?"":"disabled"}>${diff<0?"‹":"›"}</button>`;
  const nextText=c.watchJob?.held?"On hold · Check permissions and budget before resuming":
    c.automation==="Paused"?"Review paused · Check the last completed step":
    next?next.title:needsReview(c)?"Check the evidence and review the brief":
    c.state==="Ready"?"Review the evidence and record your decision":"Prepare the first brief";
  return `<div class="inbox">
    <div class="queue-left"><div class="queue-count"><b>${items.length} ${items.length===1?"case":"cases"}</b><span>${inboxQuery||inboxGroup?"Filtered":inboxOrder==="Priority"?"Priority first":inboxOrder+" first"}</span></div>
    <div class="inbox-list" role="group" aria-label="Case list">${items.map(item=>`<button data-act="peek" data-id="${safe(item.id)}" aria-pressed="${item===c}">
      <small class="case-key">${caseNumber(item)} <span data-priority="${safe(item.priority)}">${safe(item.priority)}</span></small>
      <strong>${safe(item.title)}</strong>
      <small class="queue-meta">${safe(agent(item.agent)?.name)}<span>${safe(rowLabel(item))}</span></small>
    </button>`).join("")}</div></div>
    <article class="reading" aria-live="polite" aria-label="Case preview">
      <div class="preview-line"><small>${caseNumber(c)} &nbsp; / &nbsp; ${safe(c.group)}</small>
      <div class="pager">${pageButton(-1,"Previous")}<span>${position+1} of ${items.length}</span>${pageButton(1,"Next")}</div></div>
      <h2>${safe(c.title)}</h2>
      <div class="case-byline">${person?sprite(person.role):""}<span>${safe(person?.name)}</span><span>Owner <b>${safe(c.owner)}</b></span>
        ${c.protection?`<span class="protection">${safe(c.protection)}</span>`:""}${chip(c.state)}</div>
      <div class="queue-next"><div><small>Next step${c.watchJob?.held?" · Workspace owner":next?.owner?" · "+safe(next.owner):""}</small><b>${safe(nextText)}</b></div>
        ${btn("case",needsReview(c)?"Review case":"Open case","","primary",c.id)}</div>
      <h3>Evidence <span>${safe(c.source)}</span></h3>${excerptPanel(c.notes,"evidence")}
      ${last?`<section class="recent"><div class="note-heading">${sprite(agent(last.author)?.role||chief().role)}
        <b>${safe(agent(last.author)?.name||"Previous agent")}</b><small>Latest update · ${when(last.at)}</small></div>${excerptPanel(last.text,"update")}</section>`:""}
    </article></div>`;
}
function updateQueue(){
  const body=document.querySelector("#queue-body");
  if(!body)return;
  activeID="";
  body.innerHTML=queueBody(inboxGroups()[inboxView]);
  drawCrew();
}
document.addEventListener("input",event=>{
  const target=event.target;
  if(target instanceof HTMLInputElement && target.id==="queue-search"){
    inboxQuery=target.value;
    updateQueue();
  }
});
document.addEventListener("change",event=>{
  const target=event.target;
  if(!(target instanceof HTMLSelectElement))return;
  if(target.id==="queue-order")inboxOrder=target.value;
  else if(target.id==="queue-workflow")inboxGroup=target.value;
  else return;
  updateQueue();
});
document.addEventListener("keydown",event=>{
  if(event.defaultPrevented||event.altKey||event.metaKey||event.ctrlKey||event.isComposing||
     document.querySelector("dialog[open],body.menu")||!document.querySelector("#queue-body"))return;
  const target=event.target;
  if(!(target instanceof HTMLElement)||target.closest("textarea,select,[contenteditable]"))return;
  const selected=document.querySelector<HTMLButtonElement>('.inbox-list [aria-pressed="true"]');
  if(target.id==="queue-search"){
    if(event.key==="ArrowDown") {event.preventDefault();selected?.focus();}
    return;
  }
  if(target.closest("input"))return;
  if(event.key==="/"){event.preventDefault();document.querySelector<HTMLInputElement>("#queue-search")?.focus();return;}
  if(!target.closest(".inbox-list")||!selected)return;
  if(event.key==="Enter"){
    event.preventDefault();
    document.querySelector<HTMLButtonElement>('.reading [data-act="case"]')?.click();
    return;
  }
  const forward=event.key==="ArrowDown"||event.key==="ArrowRight";
  if(!forward&&event.key!=="ArrowUp"&&event.key!=="ArrowLeft")return;
  event.preventDefault();
  const dest=forward?selected.nextElementSibling:selected.previousElementSibling;
  if(dest instanceof HTMLButtonElement)dest.click();
});

function overview():string{
  const groups=inboxGroups(),open=groups.Open,review=groups["Needs review"];
  const queued=state.operations?.queued||0, held=state.operations?.held?.length||0;
  if(inboxGroup&&!open.some(c=>c.group===inboxGroup))inboxGroup="";
  const top=`<section class="watchline">${horizon()}<div>
    <h1>Inbox</h1>
    <p>${held?held+(held===1?" review is":" reviews are")+" on hold.":review.length?review.length+(review.length===1?" case needs":" cases need")+" your review.":queued?"Alerts are waiting for assignment.":open.length?"No cases waiting for review.":"Your queue is clear."}</p>
    <div class="actions">${addCase()}${btn("nav","Ask "+chief().name,"","secondary","chiefchat")}</div></div></section>`;
  let content;
  if(open.length){
    content=queueControls(groups)+'<div id="queue-body">'+queueBody(groups[inboxView])+'</div>';
  }else if(queued){
    content=`<div class="clear"><h2>Waiting for assignment</h2>
      <p>Check monitoring and source permissions for the queued alerts.</p>
      ${btn("nav","Check queue","","secondary","integrations")}</div>`;
  }else{
    content=`<div class="clear first-case"><div>${sprite(chief().role)}</div><div><h2>${state.cases.length?"You’re all caught up.":"Try a review with "+chiefName()}</h2>
      <p>${state.cases.length?"Your past reviews and decisions are in All cases.":"One access approval is missing. Start with sample evidence or connect your first alert source."}</p>
      <div class="actions">${state.cases.length?btn("nav","All cases","","secondary","cases"):btn("sample","Try sample case","","primary")}
      ${btn("nav","Connect alerts","","secondary","integrations")}</div></div></div>`;
  }
  return top+monitorCard()+content+
    dueWork()+pluginStrip()+
    `<section class="recents"><div class="wing"><h2>Recent activity</h2>${btn("nav","View all","","bare","activity")}</div>${events(3)}</section>`;
}
