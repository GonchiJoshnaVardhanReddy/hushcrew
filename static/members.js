"use strict";

let sessionChannel;
function notifyOtherTabs(){sessionChannel?.postMessage("signed-out");}

const employeeRoles={reviewer:"Case reviewer",learning:"Learning approver",delivery:"Notification operator"};

function directoryCard(){
  const people=state.teamAccess.directory;
  if(!people)return "";
  return `<section class="card employees"><div class="bar"><h2>Branch directory</h2>
    ${btn("newLink","Approve link")}</div><div class="pad">
    <p>Group branch accounts under one person. Revocation covers linked accounts on this computer. Independent accounts stay separate.</p>
    ${people.map(p=>`<div class="employee-row"><div><b>${safe(p.name)}</b>
      ${p.links.map(l=>`<small>${safe(l.branch)} / ${safe(l.department)} · ${safe(l.handle)}</small>`).join("")}</div>
      ${p.revoked?`<small>Revoked ${when(p.revoked)}</small>`:btn("revokeLinks","Revoke all links","","secondary",p.id)}</div>`).join("")}
    ${people.length?"":"<small>Start in a named workspace. Open Employee access and choose Link account.</small>"}</div></section>`;
}
function linkForm(){
  const people=state.teamAccess.directory.filter(p=>!p.revoked).map(p=>[p.id,p.name]);
  dialog("Approve a branch account",`<form data-form="approveLink">
    ${input("linkRequest","Branch request","Paste the branch owner’s request","",400,'autocomplete="off"')}
    <small id="link-preview"></small>
    ${select("id","Directory person",[["new","Create a new person"],...people])}
    <div id="directory-name">${input("name","New employee label","For example, Priya · 104","",64)}</div>
    <label class="check"><input type="checkbox" required> I verified the branch, login and person with the branch owner.</label>
    ${send("Approve link")}</form>`);
}
document.addEventListener("input",e=>{
  if(e.target.name!=="linkRequest")return;
  const parts=e.target.value.trim().split("|");
  $("#link-preview").textContent=parts.length===9?`Requested account · ${parts.slice(2,5).join(" / ")}`:"Paste a complete request.";
});
document.addEventListener("change",e=>{
  if(e.target.name==="id"&&e.target.closest('form[data-form="approveLink"]')){
    $("#directory-name").innerHTML=e.target.value==="new"?input("name","New employee label","For example, Priya · 104","",64):"";
  }
});
function shareableCases(){
  return state.cases.filter(c=>c.protection==="Standard"&&c.sharing!=="Owner");
}
function sharingDialog(id){
  const list=shareableCases().filter(c=>!id||c.id===id);
  if(!list.length)throw Error("Evidence sharing is unavailable for this case.");
  dialog("Evidence sharing",`<form data-form="restrictSharing">
    ${select("id","Case",list.map(c=>[c.id,caseNumber(c)+" · "+c.title]))}
    <p>This permanently disables case codes, exports, employee review and delegation of linked proposals, including cases that used this evidence as guidance. It won’t stop agent work, model requests or notifications.</p>
    <label class="check"><input type="checkbox" required> I understand past copies and decisions remain.</label>
    ${send("Disable evidence sharing")}</form>`);
}

// Keep local inspection and restriction controls available during recovery.
// The server independently enforces recovery.LOCAL_REVIEW on each request.
const recoveryControls=new Set([
  "nav","case","filter","caseTab","agent","trace","memory","board","shelf","close",
  "findSetting","openSetting","backup","tighten","sharingDialog","editAccess","localAccess","limits",
  "reconcileBudget","forget","clearContext","rejectRule","archiveRule","deletePack",
  "removeSkill","uninstall","removeBook","motion4"
]);
function recoveryReview(){
  const review=state.recoveryMatrix;
  if(!review)return '<p role="alert">Work is paused. Reload to check the restored permission register.</p>';
  return `<section class="card station" id="restored-access">
    <div class="bar"><h2 tabindex="-1">Review restored access</h2><strong>Recovery pending</strong></div>
    <form class="pad" data-form="reconcileRecovery" data-stamp="${safe(review.stamp)}" data-rev="${safe(state.rev)}">
      <div><b>${safe(workspaceLabel())} · Minimum protection ${safe(state.defaultProtection)}</b>
        <p>Check each case against the current permission register. Open a case to tighten protection or restrict sharing. Leave this review pending if anything is uncertain.</p></div>
      <div class="scope-summary"><b>${review.cases} restored · ${review.queued} queued for separate approval</b>
        <small>Register ${safe(review.stamp.slice(0,16))} · Changes to permissions update this reference.</small></div>
      <ul class="access-register">${state.cases.map(c=>`<li>
        ${btn("case",caseNumber(c),"","secondary",c.id)}
        <div><b>${safe(c.group)} · Evidence v${(c.evidenceVersion||0)+1}</b>
          <small>Owner · ${safe(c.owner)}</small></div>
        <div><b>${safe(c.protection)}</b><small>${c.sharing==="Owner"||c.protection!=="Standard"?"Owner only":"Delegation allowed"}</small></div>
      </li>`).join("")}</ul>
      <label class="check"><input type="checkbox" name="confirmed" required>I checked current permissions and applied later restrictions.</label>
      <small>Confirmation keeps accounts, sharing codes and worker permissions disabled.${state.budgetReview?" Cloud connections also require a budget review.":""}</small>
      ${send("Confirm access review","Check")}
    </form></section>`;
}

function employeeCard(){
  if(!state.teamAccess||state.recoveryHold)return "";
  const {accounts,history}=state.teamAccess;
  const rows=accounts.map(m=>{
    const canAssign=["Local","Linked"].includes(m.directory)&&["Active","Completed","Needs reassignment"].includes(m.status);
    const target=m.role==="reviewer"?state.cases.find(c=>c.id===m.target):null;
    const title=target?caseNumber(target):m.role==="learning"?state.rules.find(r=>r.id===m.target)?.name:"Slack";
    return `<div class="employee-row"><div><b>${safe(m.handle)}</b><small>${employeeRoles[m.role]} · ${safe(title)} · ${safe(m.status)} · ${safe(m.directory)}</small></div>
      <div class="actions">${m.directory==="Local"&&!state.teamAccess.directory?btn("linkAccount","Link account","","bare",m.id):""}${canAssign?btn("editMember","Reassign","","bare",m.id):""}${btn("removeMember","Revoke","","secondary",m.id)}</div></div>`;
  });
  return directoryCard()+`<section class="card employees"><div class="bar"><h2>Employee access</h2>${btn("newMember","Invite employee")}</div>
    <div class="pad"><p>Each login gets one assignment at a time. Owner lock ends all employee sessions.</p>
    ${rows.join("")}
    <div class="actions">${btn("refreshTeam","Refresh access","","bare")}${accounts.length?btn("switchDesk","Switch to team sign-in"):""}</div>
    ${history.length?`<details><summary>Recent decisions (${history.length})</summary>${history.map(r=>`<div class="employee-row"><div>
      <b>${safe(r.label)} · ${safe(r.decision)}</b><small>${safe(r.handle)} · ${when(r.at)} · Account ${safe(r.member)}</small>
      ${r.note?`<p class="pre">${safe(r.note)}</p>`:""}</div></div>`).join("")}</details>`:""}</div></section>`;
}

function assignmentForm(account){
  const choices=[
    ...shareableCases().map(c=>["reviewer:"+c.id,`Case reviewer · ${caseNumber(c)} · ${c.title}`]),
    ...state.rules.filter(r=>r.state==="Pending"&&!r.sources.some(src=>state.cases.some(c=>c.id===src.case&&c.sharing==="Owner"))).map(r=>["learning:"+r.id,`Learning approver · ${r.name} v${r.version}`]),
    ...(state.teamAccess.deliveryReady?[["delivery:slack","Notification operator · Disconnect Slack"]]:[])
  ];
  if(!choices.length){
    dialog("No assignments available","<p>Create a case, propose a rule or connect Slack before inviting an employee.</p>");
    return;
  }
  dialog(account?"Reassign "+account.handle:"Invite an employee",`<form data-form="saveMember" data-id="${safe(account?.id)}">
    ${account?"":input("handle","Employee login","e.g. sam.lee","",40,'minlength="3" autocomplete="off"')}
    ${select("assignment","Role and assignment",choices,account?account.role+":"+account.target:"")}
    <p id="assignment-help"></p>
    <small>${account?"Saving ends the employee’s session. They can sign back in with the same passphrase.":"Share the one-time invitation privately. It expires in 30 minutes."}</small>
    ${send(account?"Save assignment":"Create invitation")}</form>`);
  describeAssignment();
}

function describeAssignment(){
  const [role,id]=$('[name="assignment"]').value.split(":");
  const rule=state.rules.find(r=>r.id===id);
  $("#assignment-help").textContent={
    reviewer:"Shares the full evidence and source for this case. The employee may return one private note and decision. Check for sensitive details first.",
    learning:"Allows approval or rejection of this exact proposal. Approval may replace an active rule. "+(rule?.proposal||""),
    delivery:"Allows disconnection of this Slack webhook. Only the owner can reconnect it. The employee cannot read or change the URL."
  }[role];
}

function employeeLogin(enroll){
  dialog(enroll?"Activate your account":"Employee sign-in",`<form data-form="${enroll?"memberEnroll":"memberLogin"}">
    <p>Use the local server your owner opened for this workspace.</p>
    ${input("handle","Employee login","e.g. sam.lee","",40,'autocomplete="username"')}
    ${enroll?input("invite","One-time invitation","Paste your invitation","",43,'autocomplete="off" type="password"'):""}
    ${input("password",enroll?"Choose a passphrase":"Passphrase","At least 15 characters","",256,
       `type="password" minlength="15" autocomplete="${enroll?"new":"current"}-password"`)}
    ${enroll?input("confirm","Confirm passphrase","","",256,'type="password" autocomplete="new-password"'):""}
    ${send(enroll?"Activate and sign in":"Sign in")}
    ${enroll?btn("employeeLogin","Already activated? Sign in","","bare"):btn("activateMember","Use a one-time invitation","","bare")}</form>`);
}

function employeeTask(m){
  const t=m.task;
  if(!t)return m.completed?
    "<h2>Decision recorded</h2><p>Your work is saved. Sign out before leaving this device.</p>":
    "<h2>Assignment withdrawn</h2><p>The original item changed. Ask the owner for a new assignment.</p>";
  if(m.role==="reviewer")return `<small>${caseNumber(t)} · ${safe(t.group)} · ${safe(t.priority)}</small><h2>${safe(t.title)}</h2>
    <p>Source · ${safe(t.source)}</p><div class="employee-evidence pre">${safe(t.notes)}</div>
    <form data-form="memberReview">${select("decision","Your assessment",["Reviewed","Missing evidence","Escalate"])}
    ${area("note","Note to the owner","What did you confirm or find missing?","",600,3)}
    <small>This goes to the owner for review. It won’t change the case or train an agent.</small>${send("Submit review")}</form>`;
  if(m.role==="learning")return `<small>${safe(t.origin)} · Version ${Number(t.version)}</small><h2>${safe(t.name)}</h2>
    <div class="employee-evidence pre">${safe(t.proposal)}</div>
    <p>Approval applies this rule to future matching work.${t.replaces?" It will replace an existing rule.":""}</p>
    <form data-form="memberRule">${select("decision","Your decision",[["","Choose a decision"],"Approve","Reject"])}${send("Submit decision")}</form>`;
  return `<h2>Slack notifications</h2><form data-form="memberDisconnect">
    <label class="check"><input type="checkbox" required> Stop future Slack notifications. The owner will need to reconnect the webhook.</label>
    ${send("Disconnect Slack")}</form>`;
}

function employeeWorkspace(m){
  return `<div class="employee-workspace"><div class="employee-head">${logo()}${btn("employeeExit","Sign out")}</div>
    ${heading(employeeRoles[m.role],m.handle+" · "+(m.location[0]==="private"?"Private workspace":m.location.join(" / ")))}
    <section class="card"><div class="pad">${employeeTask(m)}</div></section>
    <small>One assignment · Your session ends after 15 minutes of inactivity or one hour in total.</small></div>`;
}

const protectionChoices=[["Standard","Standard · workspace permissions"],["Local","Local · Guided or local Ollama"],["Sealed","Sealed · Guided only"]];
function protectSelect(value,minimum){
  return select("protection","Case protection",protectionChoices.slice(protectionChoices.findIndex(([k])=>k===minimum)),value);
}
function caseControls(c){
  const share=c.sharing!=="Owner"&&c.protection==="Standard";
  const release=share&&!state.recoveryHold;
  return `<hr><b>${safe(c.protection)} protection</b>
    ${c.attachment?"<small>Includes a verified MCP preview. Treat its contents as untrusted.</small>":""}
    <div class="actions">${c.protection!=="Sealed"?btn("tighten","Tighten protection","","bare",c.id):""}
    ${share?btn("sharingDialog","Restrict sharing","","bare",c.id):""}
    ${release?btn("export","Export evidence","","bare"):""}
    ${release&&state.boundary.branch!=="private"?btn("publishCheck","Share checklist","","bare",c.id):""}</div>
    ${!share?"<small>Owner only · Sharing and export unavailable</small>":state.recoveryHold?"<small>Delegation allowed in the backup · Sharing and export paused</small>":""}`;
}
function protectionPanel(){
  return `<section class="card"><div class="bar"><h2>Case protection</h2></div><div class="pad">
    <form data-form="defaultProtection">${protectSelect(state.defaultProtection,"Standard")}
    <small>Minimum for new cases and alerts. Local and Sealed keep evidence out of cloud models, shared reviews, downloads and Slack. An incompatible model pauses review.</small>
    ${send("Save minimum")}</form>
    ${state.recoveryHold||state.boundary.branch==="private"?"":`<h3>Branch checklists</h3>
    <p>Share a standard workflow check from its case. Codes expire after 15 minutes.</p>
    ${btn("openCheck","Open a checklist")}
    ${state.bulletins.map(item=>`<div class="employee-row"><div><b>${safe(item.destination)}</b>
    <small>${caseNumber(state.cases.find(c=>c.id===item.case))} · Until ${when(new Date(item.expires*1000).toISOString())}</small></div>
    ${btn("revokeChecklist","Revoke","","secondary",item.id)}</div>`).join("")}`}</div></section>`;
}
async function employeeClick(action,id){
  switch(action){
    case "tighten":{
      const c=state.cases.find(c=>c.id===id),next=c.protection==="Local"?"Sealed":"Local";
      dialog("Tighten protection",`<form data-form="protectCase" data-id="${safe(id)}">${protectSelect(next,next)}
        <p>This also restricts cases that used this case’s notes or procedures. Shared reviews and exports stop. Previously sent copies remain outside Hushcrew.</p>
        <label class="check"><input required type="checkbox"> I understand this cannot be undone.</label>${send("Apply protection")}</form>`);break;
    }
    case "publishCheck":{
      const c=state.cases.find(c=>c.id===id);
      dialog("Share checklist",`<form data-form="shareChecklist" data-id="${safe(id)}">
        ${input("destination","Destination branch / department","west/soc","",65)}
        <p>Only this workflow and its fixed check will be visible for 15 minutes.</p>
        <b>${safe(c.group)}</b><p>${safe(state.checklistTemplates[c.group])}</p>
        <label class="check"><input required type="checkbox"> I approve this checklist and destination.</label>
        ${send("Create code")}</form>`);break;
    }
    case "openCheck":
      dialog("Open a checklist",`<form data-form="inspectChecklist">${input("code","Checklist code","HC2…","",140)}${send("View checklist")}</form>`);break;
    case "revokeChecklist":await post(action,{id});render();tell("Checklist revoked.");break;
    case "sharingDialog":sharingDialog(id);break;
    case "newLink":linkForm();break;
    case "linkAccount":{
      const row=state.teamAccess.accounts.find(m=>m.id===id);
      dialog("Link "+row.handle+" to the directory?",`<p>Access stops immediately until the private workspace owner approves this account. Both workspaces must use the same local base folder. Linking cannot be undone.</p>
        ${btn("requestLink","Create branch request","","primary",id)}`);break;
    }
    case "requestLink":{
      const row=state.teamAccess.accounts.find(m=>m.id===id);
      const result=await post(action,{id,grant:row.grant});
      render();
      dialog("Branch request",`<p>Send this request privately to the directory owner for approval in Settings → Branch directory. It expires in 30 minutes. Keep the employee invitation separate.</p>
        <label>Copy request now<input readonly id="branch-request" value="${safe(result.linkRequest)}"></label>
        <small>If you lose it or it expires, revoke the account and invite again.</small>${btn("close","Done")}`);
      $("#branch-request").select();break;
    }
    case "revokeLinks":{
      const p=state.teamAccess.directory.find(person=>person.id===id);
      dialog("Revoke all links for "+p.name+"?",`<p>This permanently blocks the ${p.links.length} linked accounts or invitations. Independent logins and evidence codes are separate.</p>
        ${btn("revokePerson","Confirm revocation","","primary",id)}`);break;
    }
    case "revokePerson":await post(action,{id});panel.close();render();tell("All approved links revoked.");break;
    case "employeeLogin":case "activateMember":employeeLogin(action==="activateMember");break;
    case "employeeExit":await employeeRequest("memberLogout");break;
    case "newMember":assignmentForm();break;
    case "editMember":assignmentForm(state.teamAccess.accounts.find(m=>m.id===id));break;
    case "refreshTeam":await post("syncWatch");render();break;
    case "removeMember":{
      const row=state.teamAccess.accounts.find(m=>m.id===id);
      dialog("Revoke access for "+row.handle+"?",`<p>This removes their login and assignment. Previous decisions stay in history.</p>
        ${btn("confirmRevoke","Revoke employee access","","primary",id)}`);break;
    }
    case "confirmRevoke":{
      const row=state.teamAccess.accounts.find(m=>m.id===id);
      await post("revokeMember",{id,grant:row.grant});panel.close();render();tell("Employee access revoked.");break;
    }
    case "switchDesk":
      dialog("Switch to team sign-in?",`<p>Signs you out while keeping the workspace key on this local server for up to one hour. Close your other tabs first. Use Lock instead to end all employee sessions.</p>
        ${btn("teamDesk","Continue to team sign-in","","primary")}`);break;
    case "teamDesk":
      await post(action);reset();render();employeeLogin(false);break;
    default:return false;
  }
  return true;
}

async function employeeSubmit(form,action,data){
  if(action==="protectCase"||action==="defaultProtection"){
    if(action==="protectCase")data.id=form.dataset.id;
    await post(action,data);panel.close();render();tell("Case protection saved.");return true;
  }
  if(action==="shareChecklist"){
    const id=form.dataset.id,workflow=state.cases.find(c=>c.id===id).group;
    const {code}=await post(action,{id,workflow,destination:data.destination.trim()});
    render();
    dialog("Checklist code",`<label>Copy code for ${safe(data.destination)}<input id="check-code" readonly value="${safe(code)}"></label>
      <p>Share privately with the destination owner. Revoke in Settings → Case protection.</p>${btn("close","Done")}`);
    $("#check-code").select();return true;
  }
  if(action==="inspectChecklist"){
    const {bulletin:b}=await post(action,{code:data.code.trim()});
    dialog("Branch checklist",`<b>${safe(b.workflow)}</b><p>${safe(b.check)}</p><small>Expires ${when(new Date(b.expires*1000).toISOString())}</small>${btn("close","Done")}`);return true;
  }
  if(action==="approveLink"){
    if(data.id==="new")delete data.id;
    await post(action,data);panel.close();render();tell("Branch link approved.");return true;
  }
  if(action==="restrictSharing"){
    await post(action,data);panel.close();render();tell("Evidence sharing disabled.");return true;
  }
  if(action==="saveMember"){
    const account=state.teamAccess.accounts.find(m=>m.id===form.dataset.id);
    const [role,target]=data.assignment.split(":");
    const result=account?await post("assignMember",{role,target,id:account.id,grant:account.grant}):
      await post("inviteMember",{role,target,handle:data.handle});
    panel.close();render();
    if(result.invite){
      dialog("Invitation for "+data.handle,`<p>Copy this once. It expires in 30 minutes. Share it privately with the employee.</p>
        <label>One-time invitation<input readonly id="invite-code" value="${safe(result.invite)}"></label>
        <p>Choose Switch to team sign-in, then Use a one-time invitation. The employee sets their own passphrase.</p>${btn("close","Done")}`);
      $("#invite-code").select();
    }else tell("Assignment updated. The employee needs to sign in again.");
    return true;
  }
  if(!action.startsWith("member"))return false;
  if(action==="memberEnroll"&&data.password!==data.confirm)throw Error("Passphrases don’t match.");
  delete data.confirm;
  if(data.invite)data.invite=data.invite.trim();
  if(state.member)data.grant=state.member.grant;
  await employeeRequest(action,data);
  return true;
}

async function employeeRequest(action,data={}){
  const sync=action==="memberSync",active=state.member;
  try{
    const response=await fetch("/api/"+action,{method:"POST",headers:{"Content-Type":"application/json","X-Hushcrew":"1"},
      body:JSON.stringify(data),signal:AbortSignal.timeout(12000)});
    const result=await response.json();
    if(sync&&active!==state.member)return;
    if(!response.ok){
      if(active&&[401,403].includes(response.status)){state={locked:true,exists:true};reset();render();}
      throw Error(result.error);
    }
    if(sync&&JSON.stringify(active)===JSON.stringify(result.state.member))return;
    state=result.state;
    if(action==="memberLogout")notifyOtherTabs();
    reset();render();
  }catch(error){
    if((sync||action==="memberLogout")&&active===state.member){state={locked:true,exists:true};reset();render();}
    throw error;
  }
}

function syncEmployee(){
  if(!busy&&state.member)run(()=>employeeRequest("memberSync"));
}
