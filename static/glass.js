"use strict";
let appearance="light",feedView="All",feedReport=null;
try{appearance=localStorage.getItem("hushcrew-theme")||(window.matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");}catch{}
function applyAppearance(){
  if(document.documentElement)document.documentElement.dataset.theme=appearance;
}
applyAppearance();
function themeControl(){
  return `<button type="button" class="theme-control" data-act="theme" aria-label="Switch to ${appearance==="dark"?"light":"dark"} mode"><i></i><span>${appearance==="dark"?"Light":"Dark"}</span></button>`;
}
function glow(){
  let dots="";
  for(let q=-4;q<=4;q++)for(let r=-4;r<=4;r++){
    const d=Math.max(Math.abs(q),Math.abs(r),Math.abs(q+r));
    if(d>4||(d===4&&q*r===0))continue;
    dots+=`<path class="ring-${d}" transform="translate(${(q+r/2)*10} ${8.75*r})" d="M0 -5.1 4.4 -2.5 4.4 2.5 0 5.1 -4.4 2.5 -4.4 -2.5Z"/>`;
  }
  return `<svg class="honey" viewBox="-50 -46 100 92" aria-hidden="true">${dots}</svg>`;
}
function chiefWelcome(){
  const time=new Date().getHours(),greeting=time<12?"Good morning":time<18?"Good afternoon":"Good evening";
  return `<div class="welcome-chief">${glow()}<h1>${greeting}, <b>${safe(state.profile.name.split(" ")[0])}</b></h1>
    <p>${chiefName()} here. ${countReview()?countReview()+" awaiting review.":"You’re up to date."} What would you like to work on?</p></div>`;
}
function planCard(c){
  const p=state.plans?.[c.id];
  if(!p)return "";
  return `<section class="card case-plan"><div class="bar"><h2>Review plan</h2><small>Evidence v${p.version}</small></div>
    <ol>${p.steps.map(x=>`<li class="${x.done?"done":""}"><i aria-label="${x.done?"Done":"Pending"}">${x.done?"✓":""}</i><div>${safe(x.title)}<small>${safe(x.owner)}</small></div></li>`).join("")}</ol>
    <div class="bar">${btn("caseTab",p.outstanding+(p.outstanding===1?" open to-do":" open to-dos"),"","bare","followups")}</div></section>`;
}
function reportText(){
  if(!feedReport)return "One alert per check, highest priority first.";
  const r=feedReport;
  return `Checked ${when(r.checked)} · ${r.waiting} waiting · ${r.invalid} file errors${r.errors.length?" · "+r.errors.join(", "):""}`;
}
function integrations(){
  const feeds=state.alertSources||[],connected=feeds.filter(x=>x.enabled).length;
  const sources=[...feeds.map(x=>({...x,type:"Alerts",info:{
    app:"Receive a short JSON record from your app or an existing export job.",
    grafana:"Review firing alerts from saved Grafana notification files.",
    alertmanager:"Track new incidents from saved Alertmanager notifications."
  }[x.id]})),{id:"servers",name:"MCP servers",type:"Resources",info:"Browse approved resources and attach context to a case.",enabled:!!state.connectors.length},
    {id:"new",name:"Manual intake",type:"Alerts",info:"Paste a sanitized alert and choose the review workflow.",enabled:false},
    {id:"market",name:"Review skills",type:"Resources",info:"Choose the checklists reviewers use when preparing a brief.",enabled:!!state.installed.length}];
  const filters=["All","Connected","Alerts","Resources"];
  const match=(x,f)=>f==="All"||(f==="Connected"?x.enabled:x.type===f);
  return heading("Integrations","Connect applications and choose what your crew reviews.",btn("tryAlert","Send test alert","","primary"))+`
    <div class="feed-layout"><div class="feed-side"><h3>Overview</h3>
    ${filters.map(f=>`<button data-act="feedView" data-id="${f}" aria-pressed="${f===feedView}">${f}<small>${sources.filter(x=>match(x,f)).length}</small></button>`).join("")}
    <div class="feed-watch"><h3>${connected?"Watching "+connected+" source"+(connected===1?"":"s"):"Monitoring off"}</h3>
      <small>${connected?"Checks every 30 seconds while unlocked and idle.":"Choose an alert source to get started."}</small>
      ${connected?btn("checkAlerts","Check now"):""}</div></div>
    <div class="stack"><div class="feed-grid">${sources.filter(x=>match(x,feedView)).map(x=>`
      <section class="card feed"><div class="feed-title"><i class="glyph-${x.id}">${({app:"{ }",grafana:"G",alertmanager:"A",servers:"M",market:"S",new:"+"})[x.id]}</i>
      <h2>${safe(x.name)}</h2></div><p>${safe(x.info)}</p><div class="wing">
      <small class="${x.enabled?"connected":""}">${x.id==="new"?"Ready":x.enabled?(x.type==="Alerts"?"Watching · "+x.count:"Connected"):x.paused?"Paused":x.path?"Disconnected":"Available"}</small>
      ${btn(x.path?"feedDetails":x.id==="new"?"new":"nav",x.path?"View details":"Open","","secondary",x.id)}</div></section>`).join("")}</div>
      <small id="feed-status" role="status">${safe(reportText())}</small>
      <p>Alerts create cases and owner to-dos automatically. Your team prepares the review. You decide when to close it.</p>
    </div></div>`;
}
function consentText(){
  return guidedMode()?"Guided mode uses local templates. No model requests.":`Up to three requests per alert. ${providerLabel[state.provider]} receives the alert, profile and relevant reviewer context. Workspace and role limits apply.`;
}
function sourceDialog(id){
  const x=state.alertSources.find(f=>f.id===id);
  dialog(x.name,`<div class="stack">
    ${x.preview?"<p>Preview only. Use Send test alert to simulate intake. Install the app to watch folders.</p>":""}
    <p>${x.paused?"Model settings changed. Reconnect to resume. ":""}Connect to create a private folder on this device. Have your exporter save one sanitized JSON file there per notification.</p>
    <div class="feed-path"><code>${safe(x.path)}</code>${!x.preview?btn("copyFolder","Copy","","bare",id):""}</div>
    <details open><summary>Example JSON</summary><pre>${safe(JSON.stringify(x.sample,null,2))}</pre></details>
    <small>Use a unique ${x.id==="app"?"id":"fingerprint and start time"} for each event. Files stay on disk as plaintext. Only use sanitized records without secrets. Archive processed files yourself.</small>
    <p>${safe(consentText())}</p>
    ${!x.preview?btn("toggleFeed",x.enabled?"Disconnect":"Connect and watch","","primary",id):btn("tryAlert","Send test alert","","primary")}</div>`);
}
async function glassAction(action,id){
  switch(action){
    case "theme":
      appearance=appearance==="dark"?"light":"dark";
      try{localStorage.setItem("hushcrew-theme",appearance);}catch{}
      applyAppearance();
      document.querySelectorAll(".theme-control").forEach(b=>{b.outerHTML=themeControl();});
      break;
    case "feedView":feedView=id;render();break;
    case "feedDetails":sourceDialog(id);break;
    case "copyFolder":
      try{await navigator.clipboard.writeText(state.alertSources.find(f=>f.id===id).path);tell("Folder path copied.");}
      catch{tell("Select the path and copy it manually.");}break;
    case "toggleFeed":{
      const enabled=!state.alertSources.find(f=>f.id===id).enabled;
      await post("alertSource",{feed:id,enabled});panel.close();feedReport=null;feedView="All";render();
      tell(enabled?"Watching the folder. Open View details to copy its path.":"Source disconnected. Existing cases are kept.");break;
    }
    case "tryAlert":dialog("Send a test alert",`<p>This creates a sample case, two to-dos and a team handoff. ${safe(consentText())}</p><div class="actions">${btn("testAlert","Run test","","primary")}${btn("close","Cancel")}</div>`);break;
    case "testAlert":case "checkAlerts":case "pollAlerts":{
      const r=await post(action);
      if(action!=="testAlert")feedReport=r.report;
      if(r.case&&action!=="pollAlerts")go("case",r.case);
      else if(r.case){
        if(["desk","integrations","cases","runs","team","activity"].includes(page)&&!document.querySelector("input:focus,textarea:focus,select:focus"))render();
        tell(r.paused?"Alert saved. Review paused.":"New alert review in Inbox.");
      }else if($("#feed-status"))$("#feed-status").textContent=reportText();
      if(action==="checkAlerts"&&!r.case)tell(r.report.invalid?"Check the file errors below.":"No new alerts.");
      break;
    }
    case "planTasks":await post(action,{id:activeID});caseTab="followups";render();tell("Review the suggested to-dos before acting.");break;
    default:return false;
  }
  return true;
}
function pollSources(){
  if(busy||state.locked||panel.open||!state.alertSources?.some(f=>f.enabled))return;
  if(document.querySelector("input:focus,textarea:focus,select:focus")||Date.now()-lastInteraction<3500)return;
  run(()=>glassAction("pollAlerts"));
}
let lastInteraction=Date.now();
