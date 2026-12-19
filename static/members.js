"use strict";

let sessionChannel;
function notifyOtherTabs(){sessionChannel?.postMessage("signed-out");}

const employeeRoles={reviewer:"Case reviewer",learning:"Learning approver",delivery:"Notification operator"};

function employeeCard(){
  if(!state.teamAccess)return "";
  const {accounts,history}=state.teamAccess;
  const rows=accounts.map(m=>{
    const canAssign=["Active","Completed","Needs reassignment"].includes(m.status);
    const target=m.role==="reviewer"?state.cases.find(c=>c.id===m.target):null;
    const title=target?caseNumber(target):m.role==="learning"?state.rules.find(r=>r.id===m.target)?.name:"Slack";
    return `<div class="employee-row"><div><b>${safe(m.handle)}</b><small>${employeeRoles[m.role]} · ${safe(title)} · ${safe(m.status)}</small></div>
      <div class="actions">${canAssign?btn("editMember","Reassign","","bare",m.id):""}${btn("removeMember","Revoke","","secondary",m.id)}</div></div>`;
  });
  return `<section class="card employees"><div class="bar"><h2>Employee access</h2>${btn("newMember","Invite employee")}</div>
    <div class="pad"><p>Each login gets one assignment at a time. Owner lock ends all employee sessions.</p>
    ${rows.join("")}
    <div class="actions">${btn("refreshTeam","Refresh access","","bare")}${accounts.length?btn("switchDesk","Switch to team sign-in"):""}</div>
    ${history.length?`<details><summary>Recent decisions (${history.length})</summary>${history.map(r=>`<div class="employee-row"><div>
      <b>${safe(r.label)} · ${safe(r.decision)}</b><small>${safe(r.handle)} · ${when(r.at)} · Account ${safe(r.member)}</small>
      ${r.note?`<p class="pre">${safe(r.note)}</p>`:""}</div></div>`).join("")}</details>`:""}</div></section>`;
}

function assignmentForm(account){
  const choices=[
    ...state.cases.map(c=>["reviewer:"+c.id,`Case reviewer · ${caseNumber(c)} · ${c.title}`]),
    ...state.rules.filter(r=>r.state==="Pending").map(r=>["learning:"+r.id,`Learning approver · ${r.name} v${r.version}`]),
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

async function employeeClick(action,id){
  switch(action){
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
      if(active&&response.status===401){state={locked:true,exists:true};reset();render();}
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
