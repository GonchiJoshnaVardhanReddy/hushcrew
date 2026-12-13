// Source for the chief's work queue. Build with node tests/build-shift.mjs.
type Priority = "Urgent" | "High" | "Normal" | "Low";
type ShiftItem = {id:string,number:number,title:string,priority:Priority,agent:string};
type Deadline = {id:string,deadline:number};
type ShiftRun = {agent:string,kind:string,status:string};
declare const state:{
  operations?:{attention:Deadline[],health?:{status:string}},
  plans?:Record<string,{next?:{owner:string,title:string}}>,runs:ShiftRun[]
};
declare function openCases():ShiftItem[];
declare function needsReview(c:ShiftItem):boolean;
declare function caseNumber(c:ShiftItem):string;
declare function safe(text:string):string;
declare function agent(id:string):{name:string};
declare function btn(action:string,title:string,glyph:string,style:string,id:string):string;
declare function preferences():{continuous?:string};
function rankShift(items:ShiftItem[], deadlines:Deadline[]):ShiftItem[] {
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
