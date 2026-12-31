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
function reviewScope(group){
  const budget=state.allocation;
  const overrides=state.agents.filter(a=>a.active&&a.models?.[state.provider]&&
    (!group||a.role==="chief"||state.groups[group]?.includes(a.role)));
  return `<div class="scope-summary">
    <b>${safe(workspaceLabel())} · ${safe(providerLabel[state.provider])}</b>
    ${guidedMode()?"<small>Local checklists · No model requests</small>":`
      <small>Default model · ${safe(state.model)}</small>
      ${overrides.map(a=>`<small>${safe(a.name)} · ${safe(modelFor(a))}</small>`).join("")}
      <small>${Math.max(0,state.limit-state.usage.runs)} workspace requests left this month · ${budget?.jobLimit??9} per team job</small>
      ${state.provider==="api"?`<small>${budget?.enabled?budget.perCall+" US cents reserved per attempt · "+Math.max(0,budget.cents-(state.usage.allocatedCents||0))+" US cents left":"Internal API allowance off"}. Provider charges may differ.</small>`:""}
      <small>Up to three requests per attempt. The model can receive case evidence, your profile and permitted reviewer context. Role limits apply.</small>`}
  </div>`;
}
function queueConsent(){
  const {awaitingConsent:pending,matchingQueued:matching,matchingSources:sources}=state.operations;
  if(!pending)return "";
  const counts=Object.entries(sources||{});
  const valid=Number.isInteger(matching)&&matching>0&&matching<=pending&&
    counts.every(([,n])=>Number.isInteger(n)&&n>0)&&counts.reduce((sum,[,n])=>sum+n,0)===matching;
  return `<div class="queue-consent">
    <h3>${pending} queued ${pending===1?"record needs":"records need"} approval</h3>
    ${state.recoveryHold?"<p>Review restored access before reconnecting any source.</p>":`
      ${valid?`<form data-form="authorizeQueue" data-rev="${safe(state.rev)}">
        <p>${matching} of ${pending} match the current source and model settings. ${pending-matching} will remain paused.</p>
        <ul>${counts.map(([label,n])=>`<li>${safe(label)} · ${n}</li>`).join("")}</ul>
        ${reviewScope("Alert review")}
        <small>${state.operations.enabled?"Monitoring is enabled. Approved records can run immediately.":"Monitoring is stopped. Start it separately to process these records."}</small>
        <label class="check"><input type="checkbox" name="confirmed" required>I checked these sources, model permissions and limits.</label>
        ${send("Approve matching queued records")}
      </form>`:""}
      ${!valid||matching<pending?`<p>Reconnect the original source and model for the remaining records. Check permissions first.</p>
        ${btn("nav","Check integrations","","secondary","integrations")}`:""}`}
  </div>`;
}
function reviewHoldCard(c){
  if(closed(c)||(!c.watchJob?.held&&c.automation!=="Paused"))return "";
  const job=c.watchJob;
  const attempts=job?.attempts||0;
  const waiting=job&&!job.held&&state.operations?.enabled;
  const reason=job?.holdReason||(attempts>=3?"Retry limit reached.":waiting?
    "The worker may retry after "+when(job.next*1000)+".":"Check the evidence, assignment and model permissions before resuming.");
  return `<section class="card hold-notice wing" aria-label="Review status">
    <div><b>${job?.held?"Review on hold":waiting?"Review interrupted":"Review paused"} · ${caseNumber(c)}</b>
      <p>${safe(reason)}</p>
      <small>Evidence v${(c.evidenceVersion||0)+1} · ${safe(c.protection)}${job?" · "+attempts+" of 3 attempts used":""}</small>
    </div>
    <div class="wing">${btn("openSetting","Check budget","","secondary","budget")}
      ${btn("nav","Check connections","","secondary","integrations")}</div>
  </section>`;
}
function resumeReview(c){
  dialog("Resume team review?",`<form data-form="resumeReview" data-rev="${safe(state.rev)}" data-id="${safe(c.id)}">
    <b>${caseNumber(c)} · Evidence v${(c.evidenceVersion||0)+1} · ${safe(c.protection)}</b>
    <p>Assigned to ${safe(agent(c.agent).name)} · Owner ${safe(c.owner)}</p>
    ${reviewScope(c.group)}
    <p>Only unfinished steps run when saved results are still valid.${guidedMode()?"":" Interrupted requests may be billed again."} You still grade and sign off.</p>
    <label class="check"><input type="checkbox" required>I checked the evidence, permissions and budget for this attempt.</label>
    <div class="actions">${send("Resume this review")}${btn("close","Cancel")}</div>
  </form>`);
}
function monitorCard(full=false){
  const o=state.operations;
  if(!o?.health)return "";
  const h=o.health,first=o.attention[0],canStart=state.studio?.continuous||state.alertSources.some(x=>x.enabled)||o.connected;
  if(!full&&!o.enabled&&!first&&!o.held.length&&!o.queued)return "";
  const held=o.held.map(id=>workflowCase(id)).filter(Boolean);
  const needsRestart=["Stale","Offline","Error"].includes(h.status);
  const warnings=[h.queueOverdue?h.queueOverdue+" overdue before assignment":"",h.backupError?"Recovery copy failed":"",o.slack?.uncertain?"Check Slack delivery":o.slack?.blocked?"Slack delivery held":o.slack?.attempts?"Slack retry scheduled":"",h.invalid?h.invalid+" file errors":"",h.pagerError?"PagerDuty unavailable":"",h.capacity?"Queue or page limit reached":"",
    h.suspended&&!o.awaitingConsent?h.suspended+" queued alerts paused":"",held.length?held.length+(held.length===1?" review on hold":" reviews on hold"):"",
    o.enabled&&!canStart?"Reconnect a source":"",o.attention.filter(x=>x.overdue).length?o.attention.filter(x=>x.overdue).length+" overdue":""].filter(Boolean);
  const rows=full?o.attention.slice(0,5):o.attention.slice(0,1);
  return `<section class="card monitor">
    <div class="wing"><div><h2>Background reviews · ${safe(h.status)}</h2>
    <small>${h.checked?"Last update "+when(h.checked*1000)+" · ":""}${o.queued} queued${o.queued&&Number.isFinite(h.oldestWait)?" · Oldest wait "+Math.floor(h.oldestWait/60)+" min":""} · ${o.attention.length} awaiting acknowledgment</small></div>
    <div class="wing">${btn("syncWatch","Refresh","","bare")}
    ${full?o.enabled?btn("stopWatch","Stop monitoring","","secondary"):canStart?btn("startWatch","Start monitoring","","primary"):"":btn("nav","Manage","","secondary","integrations")}</div></div>
    ${full?`<p>Reviews can continue after lock or close while this computer is awake. ${o.signIn?"Windows sign-in restart is on.":"Restart monitoring after reboot."}</p>`:""}
    ${needsRestart?"<p role='status'>Worker status needs attention. Check the source separately. Stop the old authorization before restarting monitoring.</p>":""}
    ${o.awaitingConsent?`<div class="wing scope-summary">
      <b>${o.awaitingConsent} queued ${o.awaitingConsent===1?"record needs":"records need"} approval</b>
      ${btn("openSetting","Review queued records","","secondary","workspace-access")}</div>`:""}
    ${full&&o.signIn!=null&&(o.enabled||o.signIn)?`<div class="wing"><small>Windows sign-in · ${o.signIn?"Enabled":"Off"}</small>${btn(o.signIn?"disableSignIn":"showSignIn",o.signIn?"Disable sign-in restart":"Set up sign-in restart")}</div>`:""}
    ${warnings.length?`<strong>${safe(warnings.join(" · "))}</strong>`:""}
    ${rows.length&&full?"<small>Acknowledgment records a local receipt. You still grade the work and decide the case.</small>":""}
    ${rows.map(r=>`<div class="wing watch-row">${btn("case","SEC-"+String(r.number).padStart(3,"0")+" · "+r.priority,"","bare",r.id)}
      <small>${r.overdue?"Overdue":"Acknowledge by"} · ${when(r.deadline*1000)}</small>
      <button type="button" class="secondary" data-act="acknowledge" data-id="${safe(r.id)}" aria-label="Acknowledge SEC-${String(r.number).padStart(3,"0")}">Acknowledge</button></div>`).join("")}
    ${held.length?`<div class="held-list">${held.slice(0,4).map(c=>btn("case","Review held · "+caseNumber(c),"","secondary",c.id)).join("")}
      ${held.length>4?`<details><summary>Show ${held.length-4} more</summary>${held.slice(4).map(c=>btn("case","Review held · "+caseNumber(c),"","secondary",c.id)).join("")}</details>`:""}</div>`:""}
  </section>`;
}
function slackDialog(){
  const x=state.operations.slack;
  dialog("Slack notifications",`<div class="stack">
    <p>Send case numbers and status labels for new urgent, overdue and held alerts while background monitoring runs. Titles, evidence and customer names stay out of the message.</p>
    ${x.enabled?`<p>${x.sent} updates sent · ${x.pending} pending · ${x.attempts} failed attempts</p>
    ${x.uncertain?`<b>Delivery unconfirmed · ${when(x.uncertain.at)}</b>
      <p>Check Slack for these updates before retrying. A retry may duplicate a delivered message.</p>
      ${x.uncertain.events.map(([id,event])=>`<small>${caseNumber(state.cases.find(c=>c.id===id))} · ${safe(event)}</small>`).join("")}
      <div class="actions">${btn("markSent","Already delivered","","primary",x.uncertain.id)}${btn("allowRetry","Allow retry","","secondary",x.uncertain.id)}</div>`:""}
    <div class="wing">${x.blocked?btn("retryNotifications","Retry held updates","","primary"):""}${btn("removeSlack","Disconnect")}</div>`:
    `<form data-form="notifications">${input("url","Incoming webhook URL","https://hooks.slack.com/services/…","",512,'type="password" autocomplete="off"')}
    <small>Use an approved Slack channel. The URL is stored in your encrypted workspace. Only future cases are eligible. Connecting sends no test message.</small>
    ${send("Enable Slack notifications")}</form>`}
  </div>`);
}
function pagerDialog(){
  const o=state.operations;
  dialog("PagerDuty",`<form data-form="pager"><p>Read open incidents for one service. We use IDs, titles, status, urgency and creation times. Background monitoring must be on for automatic import.</p>
    ${select("region","Account region",["US","EU"],o.region)}
    ${input("service","Service ID","Service ID",o.service,48)}
    ${input("token","Read-only API key","","",512,'type="password" autocomplete="off"')}
    <small>Stored in your encrypted workspace. ${safe(consentText())}</small>
    <div class="wing">${send("Verify and connect")}${o.pager?btn("removePager","Disconnect"):""}</div></form>`);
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
  if(state.operations?.health)sources.unshift({id:"pager",type:"Alerts",name:"PagerDuty",
    info:"Read open incidents directly from one service during background monitoring.",
    enabled:state.operations.connected,paused:state.operations.pager&&!state.operations.connected});
  if(state.operations?.slack)sources.splice(1,0,{id:"slack",type:"Alerts",name:"Slack",
    info:"Notify an approved channel about urgent alerts and reviews that need attention.",
    enabled:state.operations.slack.enabled});
  const filters=["All","Connected","Alerts","Resources"];
  const match=(x,f)=>f==="All"||(f==="Connected"?x.enabled:x.type===f);
  return heading("Integrations","Connect applications and choose what your crew reviews.",btn("tryAlert","Send test alert","","primary"))+monitorCard(true)+`
    <div class="feed-layout"><div class="feed-side"><h3>Overview</h3>
    ${filters.map(f=>`<button data-act="feedView" data-id="${f}" aria-pressed="${f===feedView}">${f}<small>${sources.filter(x=>match(x,f)).length}</small></button>`).join("")}
    <div class="feed-watch"><h3>${connected?"Configured · "+connected+" source"+(connected===1?"":"s"):"Local folders"}</h3>
      <small>${state.operations?.enabled?"Background mode selected. Check status above.":connected?"Checks every 30 seconds while unlocked and idle.":"Choose an alert source to get started."}</small>
      ${connected&&!state.operations?.enabled?btn("checkAlerts","Check now"):""}</div></div>
    <div class="stack"><div class="feed-grid">${sources.filter(x=>match(x,feedView)).map(x=>`
      <section class="card feed"><div class="feed-title"><i class="glyph-${x.id}">${({app:"{ }",pager:"P",slack:"S",grafana:"G",alertmanager:"A",servers:"M",market:"S",new:"+"})[x.id]}</i>
      <h2>${safe(x.name)}</h2></div><p>${safe(x.info)}</p><div class="wing">
      <small class="${x.enabled?"connected":""}">${x.id==="new"?"Ready":x.enabled?(["pager","slack"].includes(x.id)?"Connected":x.type==="Alerts"?"Watching · "+x.count:"Connected"):x.paused?"Paused":x.path?"Disconnected":"Available"}</small>
      ${btn(["pager","slack"].includes(x.id)?x.id:x.path?"feedDetails":x.id==="new"?"new":"nav",x.path?"View details":"Open","","secondary",x.id)}</div></section>`).join("")}</div>
      ${state.operations?.enabled?"":`<small id="feed-status" role="status">${safe(reportText())}</small>`}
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
    <p>${x.paused?"Check permissions and model settings before reconnecting. ":""}Connect to create a private folder on this device. Have your exporter save one sanitized JSON file there per notification.</p>
    <div class="feed-path"><code>${safe(x.path)}</code>${!x.preview?btn("copyFolder","Copy","","bare",id):""}</div>
    <details open><summary>Example JSON</summary><pre>${safe(JSON.stringify(x.sample,null,2))}</pre></details>
    <small>Use a unique ${x.id==="app"?"id":"fingerprint and start time"} for each event. Files stay on disk as plaintext. Only use sanitized records without secrets. Archive processed files yourself.</small>
    <p>${safe(consentText())}</p>
    ${!x.preview?btn("toggleFeed",x.enabled?"Disconnect":"Connect and watch","","primary",id):btn("tryAlert","Send test alert","","primary")}</div>`);
}
async function glassAction(action,id){
  switch(action){
    case "slack":slackDialog();break;
    case "removeSlack":await post("notifications",{enabled:false});panel.close();render();break;
    case "markSent":case "allowRetry":
      await post("reconcileDelivery",{id,decision:action==="markSent"?"delivered":"retry"});panel.close();render();break;
    case "retryNotifications":await post(action);panel.close();render();break;
    case "showSignIn":
      dialog("Restart after Windows sign-in?",`<p>Windows will protect a copy of the workspace key for your account. Anyone with access to this Windows session could access workspace data. Use a private, trusted computer.</p>
      <p>Hushcrew will add a visible Startup shortcut. The worker starts after sign-in and keeps the dashboard locked. Stop monitoring to remove this permission.</p>
      <div class="actions">${btn("enableSignIn","Enable sign-in restart","","primary")}${btn("close","Cancel")}</div>`);break;
    case "enableSignIn":case "disableSignIn":
      await post("signIn",{enabled:action==="enableSignIn"});panel.close();render();break;
    case "pager":pagerDialog();break;
    case "removePager":await post("pager",{enabled:false});panel.close();render();break;
    case "startWatch":
      dialog("Enable background reviews?",`<p>A separate process keeps the workspace key in memory and reads connected sources while the app is closed or locked. Monitoring keeps seven daily encrypted recovery copies on this device. Stop monitoring before updating.</p>
        ${reviewScope()}
        <p>Approved sources · ${safe([...state.alertSources.filter(f=>f.enabled).map(f=>f.name),...(state.operations.connected?["PagerDuty · "+state.operations.service]:[]),...(state.studio.continuous?["Continuous review"]:[])].join(", "))}</p>
        <p>Failed reviews can retry twice under your limits. You still grade and sign off.</p>
        <div class="actions">${btn("confirmWatch","Enable background reviews","","primary")}${btn("close","Cancel")}</div>`);break;
    case "confirmWatch":case "stopWatch":
      await post("background",{enabled:action==="confirmWatch"});panel.close();render();break;
    case "syncWatch":await post("syncWatch");render();break;
    case "acknowledge":await post("acknowledge",{id});render();tell(caseNumber(workflowCase(id))+" acknowledged locally. The case stays open.");break;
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
      if(r.synced){if(["desk","integrations","cases","activity","runs"].includes(page))render();break;}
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
  if(busy||state.locked||panel.open||(!state.operations?.enabled&&!state.alertSources?.some(f=>f.enabled)))return;
  if(document.querySelector("input:focus,textarea:focus,select:focus")||Date.now()-lastInteraction<3500)return;
  if(state.operations?.enabled){
    run(async()=>{await post("syncWatch");if(["desk","integrations","cases","activity","runs"].includes(page))render();});
  }else run(()=>glassAction("pollAlerts"));
}
let lastInteraction=Date.now();
