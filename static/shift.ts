// Source for the chief's work queue. Build with node tests/build-shift.mjs.
type Priority = "Urgent" | "High" | "Normal" | "Low";
type ShiftItem = {id:string,number:number,title:string,priority:Priority,agent:string};
type Deadline = {id:string,deadline:number};
type ShiftRun = {agent:string,kind:string,status:string};
declare const state:{
  cases:InboxCase[], operations?:{attention:Deadline[],health?:{status:string}},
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
      <p>${step?safe(step.owner)+" · "+safe(step.title):safe(agent(top.agent).name)}</p>
      ${btn("case","Open case","","secondary",top.id)}`:
      `<h3>No open cases</h3><p>Delegate a record or connect an alert source.</p>${btn("nav","Connect alerts","","secondary","integrations")}`}</div>
    <div class="wing"><h2>Agent activity</h2>${btn("nav","View runs","","bare","runs")}</div>
    ${runs.map(r=>`<div class="shift-run"><div><b>${safe(agent(r.agent)?.name||"Previous agent")}</b><small>${safe(r.kind)}</small></div><small>${safe(r.status)}</small></div>`).join("")||"<p>Recent reviews will appear here.</p>"}
    <div class="shift-mode">${btn("nav",preferences().continuous?"Continuous review on":"Review settings","","bare","settings")}</div>
  </aside>`;
}

// Only the search results are replaced while typing, keeping focus and IME state intact.
type CaseUpdate = {at:string, author:string, text:string};
type InboxCase = ShiftItem & {
  owner:string, source:string, notes:string, state:string, group:string,
  messages:CaseUpdate[], work:CaseUpdate[], opinions:CaseUpdate[]
};
type InboxView = "Open" | "Needs review" | "Urgent";
declare let inboxView:InboxView, activeID:string;
declare function chief():{name:string};
declare function chiefName():string;
declare function chip(label:string):string;
declare function sprite(role:string):string;
declare function when(at:string):string;
declare function drawCrew():void;
declare function addCase():string;
declare function monitorCard():string;
declare function dueWork():string;
declare function pluginStrip():string;
declare function events(count:number):string;

let inboxQuery="", inboxOrder="Priority";
function inboxGroups(){
  const open=openCases();
  return {Open:open,"Needs review":open.filter(needsReview),Urgent:open.filter(c=>c.priority==="Urgent")};
}
function selectQueue(cases:InboxCase[],query:string,order:string):InboxCase[]{
  const terms=query.toLowerCase().trim().split(/\s+/);
  const shown=cases.filter(c=>{
    const text=[caseNumber(c),c.title,c.owner,c.source,c.group,c.priority,c.state,agent(c.agent)?.name].join(" ").toLowerCase();
    return terms.every(term=>text.includes(term));
  });
  if(order==="Newest")return shown.sort((a,b)=>b.number-a.number);
  if(order==="Oldest")return shown.sort((a,b)=>a.number-b.number);
  return rankShift(shown,state.operations?.attention||[]);
}
function queueControls(groups:ReturnType<typeof inboxGroups>):string{
  const icons=[
    "M3 7l9-4 9 4-9 4z M3 12l9 4 9-4 M3 17l9 4 9-4",
    "M5 4h14v16H5z M9 12l2 2 4-5",
    "M12 3L2 20h20z M12 10v4 M12 17v.2"
  ];
  return `<div class="queue-tabs" role="group" aria-label="Filter inbox">
    ${Object.entries(groups).map(([key,items],i)=>`<button data-act="inbox" aria-pressed="${key===inboxView}" data-id="${key}">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[i]}"/></svg>
      <span>${key}</span><b>${items.length}</b></button>`).join("")}
    </div><div class="queue-tools"><label>
    <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="M15 15l6 6"/></svg>
    <input type="search" id="queue-search" autocomplete="off" aria-label="Search this queue by case, owner or agent" placeholder="Search queue" value="${safe(inboxQuery)}"></label>
    <select aria-label="Sort cases" id="queue-order">${["Priority","Newest","Oldest"].map(x=>`<option${x===inboxOrder?" selected":""}>${x}</option>`).join("")}</select></div>`;
}
function queueBody(group:InboxCase[]):string{
  const items=selectQueue(group,inboxQuery,inboxOrder);
  const c=items.find(c=>c.id===activeID)||items[0];
  if(!c){
    if(inboxQuery.trim())return `<div class="clear" role="status"><h2>No matching cases</h2>${btn("clearQueue","Clear search")}</div>`;
    return `<div class="clear"><h2>${inboxView==="Urgent"?"No urgent cases":"No cases waiting for review"}</h2>
      ${btn("inbox","Show open cases","","secondary","Open")}</div>`;
  }
  const last=[...c.messages,...c.work,...c.opinions].sort((a,b)=>b.at.localeCompare(a.at))[0];
  const person=agent(c.agent);
  const next=state.plans?.[c.id]?.next;
  return `<div class="inbox">
    <div class="inbox-list" aria-label="Case list">${items.map(item=>`<button data-act="peek" data-id="${safe(item.id)}" aria-pressed="${item===c}">
      <small class="case-key">${caseNumber(item)} <span data-priority="${safe(item.priority)}">${safe(item.priority)}</span></small>
      <strong>${safe(item.title)}</strong>
      <small>${safe(agent(item.agent)?.name)} · ${safe(item.state)}</small>
    </button>`).join("")}</div>
    <article class="reading" aria-live="polite">
      <div class="wing"><small>${caseNumber(c)} &nbsp; / &nbsp; ${safe(c.group)}</small>${chip(c.state)}</div>
      <h2>${safe(c.title)}</h2>
      <div class="case-byline">${person?sprite(person.role):""}<span>Assigned to <b>${safe(person?.name)}</b></span><span>Owner <b>${safe(c.owner)}</b></span></div>
      <h3>${safe(c.source)}</h3><p class="excerpt">${safe(c.notes)}</p>
      ${next?`<div class="queue-next"><b>Next · ${safe(next.owner)}</b> ${safe(next.title)}</div>`:""}
      ${last?`<div class="recent"><b>${safe(agent(last.author)?.name||"Previous agent")}</b> <small>${when(last.at)}</small><p class="excerpt">${safe(last.text)}</p></div>`:""}
      <div class="actions">${btn("case",needsReview(c)?"Review case":"Open case","","primary",c.id)}
      ${btn("nav","Chat with "+chief().name,"","bare","chiefchat")}</div>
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
  if(target instanceof HTMLSelectElement && target.id==="queue-order"){
    inboxOrder=target.value;
    updateQueue();
  }
});

function overview():string{
  const groups=inboxGroups(),open=groups.Open,review=groups["Needs review"];
  const top=`<div class="heading"><div><h1>Inbox</h1><p>${review.length?review.length+(review.length===1?" case needs":" cases need")+" your review.":open.length?"Open cases in priority order.":"No pending reviews."}</p></div>${addCase()}</div>`;
  let content;
  if(open.length){
    content=queueControls(groups)+'<div id="queue-body">'+queueBody(groups[inboxView])+'</div>';
  }else{
    content=`<div class="clear"><h2>${state.cases.length?"You’re all caught up.":"Start with a sample review"}</h2>
      <p>${state.cases.length?"Open All cases to see past decisions.":"One of four access approvals is missing. See how "+chiefName()+" assigns a specialist and prepares the record for review."}</p>
      <div class="actions">${state.cases.length?btn("nav","All cases","","secondary","cases"):btn("sample","Try sample case")}
      ${btn("nav","Chat with "+chief().name,"","bare","chiefchat")}</div></div>`;
  }
  return top+monitorCard()+content+
    dueWork()+pluginStrip()+
    `<section class="recents"><div class="wing"><h2>Recent activity</h2>${btn("nav","View all","","bare","activity")}</div>${events(3)}</section>`;
}
