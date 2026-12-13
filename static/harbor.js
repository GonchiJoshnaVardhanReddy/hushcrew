"use strict";

// New UI state is ephemeral unless it is explicitly saved to the local workspace.
let inboxView="Open", intakeAt=null, composing="ask", chatDraft="", introEdit=false;
const voiceLabels={Calm:"Steady and reassuring",Direct:"Decision first",Coach:"Explain in plain language",Analytical:"Facts and uncertainties"};
const voiceHello={Calm:"We can take this one step at a time.",Direct:"I’ll give you the decision first.",Coach:"I’ll explain why each step matters.",Analytical:"I’ll separate the facts from what’s still uncertain."};
const chiefName=()=>safe(chief().name);
const preferences=()=>state.studio||{named:true,guide:-1,auto:false,paused:false,step:0};
const motionLabel=()=>paused?"Resume motion":"Pause motion";
const autoButton=()=>btn("autoPrompt",preferences().auto?"Auto-review on":"Auto-review off","Zap",preferences().auto?"auto-on":"secondary");
function resetHarbor(){
  composing="ask";chatDraft="";intakeAt=null;introEdit=false;
}
function identityForm(a,first=false){
  const p=a.persona, name=first&&!preferences().named&&a.name==="Nova"?"Lora":a.name;
  const choose=Object.keys(voiceLabels).map(v=>`<label class="tone"><input type="radio" name="voice" value="${v}" ${p.voice===v?"checked":""}><span><b>${v}</b><small>${voiceLabels[v]}</small></span></label>`).join("");
  const md=(name,label,tip)=>`<div class="md-field">
    ${area(name,label+".md",tip,p[name],1400,4,false)}
    <div><label class="import-md">${icon("ArrowDownToLine",14)} Import .md<input type="file" accept=".md,.txt,text/plain,text/markdown" data-file="${name}"></label>
      ${btn("saveMD","Download "+label+".md","Download","bare",name)}</div></div>`;
  return `<form data-form="identify" data-id="${a.id}" data-first="${first}">
    ${input("name",first?"Name your security chief":"Display name","Lora",name,32,'autocomplete="off"')}
    <fieldset><legend>Suit color</legend><div class="paints">${swatches.map((s,i)=>`<label class="dye tone-${i}" title="${s}"><input type="radio" name="color" value="${i}" aria-label="${s}" ${p.color===i?"checked":""}><span>${icon("Check",15)}</span></label>`).join("")}</div></fieldset>
    <fieldset><legend>How should I speak?</legend><div class="tones">${choose}</div></fieldset>
    <details class="traits" ${first?"":"open"}><summary>Personality &amp; preferences</summary>
      <p>Only this appointment uses these notes. Connected models can receive them. Keep them free of private records and secrets.</p>
      ${md("soul","SOUL","How should this agent communicate and approach reviews?")}
      ${md("user","USER","What should this agent know about your working preferences?")}
      <small>Markdown is read as text. These notes cannot add tools or permissions. Guided mode uses the voice preset only.</small>
    </details>
    ${send(first?"Meet my chief":"Save identity",first?"ArrowRight":"Check")}
  </form>`;
}
function identityDialog(id){
  const a=agent(id);
  dialog("Customize "+nameOf(a.role),`
    <div class="signature">${bot(a.role)}<strong id="name-preview">${safe(a.name)}</strong><span id="voice-preview">${safe(voiceHello[a.persona.voice])}</span></div>
    ${identityForm(a)}`);
}
// Reserve the window-edge illustration for sign-in and first connection.
function introLayout(content,illustrated=false){
  return `<section class="entry ${illustrated?"illustrated":"plain"}">
    <div class="entry-main">${themeControl()}
      ${illustrated?logo():'<div class="wordmark">hushcrew<small>by rahasec</small></div>'}
      <div class="entrycontent">${content}</div>
    </div>
    ${illustrated?'<div class="entry-art" aria-hidden="true"><img width="904" height="850" src="/assets/lora-welcome.png" alt=""></div>':""}
  </section>`;
}
const introQuestions=[
  ["name","What should I call you?","Name","Sam",60],
  ["job","What’s your role?","Your job","Founder",100,["Founder","Security lead","Engineer"]],
  ["company","Where are we working?","Company or team","Kepler Studio",80],
  ["business","What does your team do, and what do you protect?","Business and records","We build payroll software and protect employee records.",600],
  ["focus","Which review should we focus on first?","First priority","Check our access approval records.",600,["Access approvals","Alert handoffs","AI oversight"]],
  ["detail","","Your answer","Our operations lead records the decision.",600]
];
function welcome(){
  const a=chief(),u=preferences();
  if(!state.provider||linking){
    selected ||= state.provider||"guided";
    return introLayout(`<div class="eyebrow">Model connection</div>
      <h1>Connect your team</h1><p>Start with local checklists or connect a model. You can switch in Settings at any time.</p>
      ${connections()}${state.provider?btn("cancelProvider","Back","","bare"):btn("lock","Lock workspace","","bare")}`,true);
  }
  if(!u.named||introEdit){
    const name=!u.named&&a.name==="Nova"?"Lora":a.name;
    return introLayout(`<div class="eyebrow">Your team</div>
    <h1>Meet your security chief</h1>
    <div class="signature">${bot(a.role)}<strong id="name-preview">${safe(name)}</strong><span id="voice-preview">${safe(voiceHello[a.persona.voice])}</span></div>
    ${identityForm(a,true)}${btn("switch-setup","Change connection","","bare")}`);
  }
  const data={...state.onboarding,...draftSetup};
  const n=intakeAt??u.step, [key,phrase,label,tip,length,chips]=introQuestions[n];
  const question=n===5?data.question:phrase;
  const greeting=n===0?`Hi, I’m ${chiefName()}. `:n===1?`Nice to meet you, ${safe(data.name)}. `:"";
  const prior=introQuestions.slice(0,n).map(([k,q,l],i)=>`<button type="button" data-act="introAt" data-id="${i}"><b>${safe(l)}</b><span>${safe(data[k])}</span>${icon("Pencil",14)}</button>`).join("");
  return introLayout(`<div class="eyebrow">Workspace brief &nbsp; / &nbsp; ${n+1} OF 6</div>
    <div class="stair">${introQuestions.map((v,i)=>`<i class="${i<=n?"lit":""}"></i>`).join("")}</div>
    ${prior?`<details class="answers"><summary>Your previous answers</summary>${prior}</details>`:""}
    <div class="greet"><div><small>${chiefName()} · Security chief</small><h1>${greeting}${safe(question)}</h1></div></div>
    <form data-form="intake4" data-index="${n}">
      ${length>100?area("value",label,tip,data[key],length,4):input("value",label,tip,data[key],length,'autocomplete="off"')}
      ${chips?`<div class="prompt-chips">${chips.map(ch=>btn("prefill",ch,"","quick",ch)).join("")}</div>`:""}
      <small>${n===4&&!guidedMode()?"Your brief and the chief’s profile go to "+safe(state.model)+" for one follow-up. Leave out secrets.":n===5?"You can edit your brief any time in Settings.":"Keep sensitive details out of your workspace brief."}</small>
      <div class="wing">${btn(n?"introAt":"firstEdit",n?"Back":"Edit chief","ArrowLeft","bare",String(n-1))}${send(n===5?"Open my desk":"Continue")}</div>
    </form>`);
}
function previewPose(target){
  const container=target.closest(".lookout")||document;
  const el=container.querySelector("canvas.city");
  if(!el)return;
  el.dataset.until=tick+32;
  if(paused||window.matchMedia("(prefers-reduced-motion: reduce)").matches){
    tell("Motion is paused. Enable motion in the app and device settings to play this action.");
  }else drawCrew(tick);
}
function previewIdentity(form){
  const target=form.closest("dialog,.entry");
  const data=new FormData(form);
  target.querySelector("#name-preview").textContent=data.get("name").trim()||"Your agent";
  target.querySelector("#voice-preview").textContent=voiceHello[data.get("voice")];
  target.querySelector(".signature canvas").dataset.ink=data.get("color");
  drawCrew(tick);
}
document.addEventListener("input",e=>{
  const form=e.target.closest('form[data-form="identify"]');
  if(form&&e.target.name==="name")previewIdentity(form);
});
document.addEventListener("change",async e=>{
  const el=e.target,form=el.closest('form[data-form="identify"]');
  if(!form)return;
  if(el.matches("[data-file]")){
    const f=el.files?.[0];
    if(!f)return;
    const dest=form.elements[el.dataset.file];
    try{
      if(f.size>6000||!/\.(md|txt)$/i.test(f.name))throw Error("Choose a short Markdown or text file.");
      const value=new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer());
      if(value.length>1400||value.includes("\u0000"))throw Error("Use plain text up to 1,400 characters.");
      dest.value=value;dest.focus();
    }catch(error){tell(error.message||"Could not open this file.");}
    el.value="";
  }else previewIdentity(form);
});
const guideSteps=[
 ["desk","Start in your inbox","Select a case to preview the evidence. Needs review shows work waiting for your decision. Try the sample to see how a review works."],
 ["chiefchat","Talk or delegate","Ask about priorities, the team or budget. Choose Delegate to turn a sanitized record into a case and run a complete team review. Guided replies use local summaries."],
 ["team","Make the team yours","Open a crew member and choose Customize. Set their name, voice, color, SOUL.md and USER.md. Memory, model and tool access are separate controls."],
 ["cases","Review your first case","Try a sample or create a case. Check the evidence, grade each output and record the human decision. Three confirmed material errors retire an appointment."],
 ["learning","Teach one check","Grades can suggest a check for later work. Read the source, edit it and approve or reject. History lets you restore an earlier version."],
 ["market","Add a capability","Install text skills and dashboard plugins. Add MCP sources for previewing selected text. Only the bundled checklist can execute as an MCP tool."],
 ["runs","Follow the work","Agent runs shows tools, model use and memory counts for each case step. Activity records wider team changes. Check these before retrying a partial review."],
 ["settings","Set your limits","Choose a model and request caps. Switch on automatic team review for new cases if you want. Grading and sign-off remain yours. Replay the guide from the top bar."]
];
function guidePanel(){
  const n=preferences().guide;
  if(n<0)return "";
  const [where,title,desc]=guideSteps[n];
  return `<section class="compass" aria-label="First-run guide"><div class="guide-count">${icon("CircleHelp",18)} ${n+1} / 8</div>
    <div><h3>${title}</h3><p>${desc}</p></div><div class="steps">
      ${n?btn("walk","Back","ArrowLeft","bare",String(n-1)):""}
      ${page!==where?btn("jumpGuide","Show me","ArrowUpRight","secondary",where):""}
      ${btn("walk",n===7?"Finish":"Next","ArrowRight","primary",String(n===7?-1:n+1))}
      ${btn("walk","Skip","","bare","-1")}</div></section>`;
}
function settingsTools(){
  return `<section class="card station"><div class="bar"><h2>Chief &amp; review mode</h2>${autoButton()}</div>
  <div class="pad"><p>${preferences().auto?"New cases automatically run the specialist, peer and chief handoff unless you opt out.":"New cases stop after assignment unless you select team review. Delegate always runs all three stages."}</p>
    <p>Continuous review adds owner to-dos, revisits new evidence and corrects a material error once per evidence version. Background monitoring retries interrupted reviews.</p>
    ${btn("continuousPrompt",preferences().continuous?"Stop continuous review":"Enable continuous review")}
    <div class="plugbar">${btn("identity","Customize "+chief().name,"Pencil","secondary",chief().id)}
    ${btn("walk","Replay guide","CircleHelp","secondary","0") }${btn("motion4",motionLabel(),"Pause","bare")}</div></div></section>`;
}
function overview(){
  const open=openCases(), review=open.filter(needsReview);
  const group={"Open":open,"Needs review":review,"Urgent":open.filter(c=>c.priority==="Urgent")};
  const items=group[inboxView].slice().sort((a,b)=>{
    const rank=["Urgent","High","Normal","Low"];
    return rank.indexOf(a.priority)-rank.indexOf(b.priority)||b.number-a.number;
  });
  const c=items.find(c=>c.id===activeID)||items[0];
  const tabs=Object.entries(group).map(([key,all])=>[key,key+"  "+all.length]);
  const top=`<div class="heading"><div><h1>Inbox</h1><p>${review.length?review.length+(review.length===1?" case needs":" cases need")+" your review.":open.length?"Open cases in priority order.":"No pending reviews."}</p></div>${addCase()}</div>`;
  let content;
  if(c){
    const updates=[...c.messages,...c.work,...c.opinions].sort((a,b)=>b.at.localeCompare(a.at));
    const last=updates[0];
    content=`<div class="inbox">
      <div class="inbox-list" aria-label="Case list">${items.map(item=>`<button data-act="peek" data-id="${item.id}" aria-pressed="${item===c}">
        <small>${caseNumber(item)} · ${safe(item.priority)}</small>
        <strong>${safe(item.title)}</strong>
        <small>${safe(agent(item.agent).name)} · ${safe(item.state)}</small>
      </button>`).join("")}</div>
      <article class="reading" aria-live="polite">
        <div class="wing"><small>${caseNumber(c)} &nbsp; / &nbsp; ${safe(c.group)}</small>${chip(c.state)}</div>
        <h2>${safe(c.title)}</h2>
        <p>Owner &nbsp; ${safe(c.owner)} &nbsp; · &nbsp; Assigned to ${safe(agent(c.agent).name)}</p>
        <h3>${safe(c.source)}</h3><p class="excerpt">${safe(c.notes)}</p>
        ${last?`<div class="recent"><b>${safe(agent(last.author).name)}</b> <small>${when(last.at)}</small><p class="excerpt">${safe(last.text)}</p></div>`:""}
        <div class="actions">${btn("case",needsReview(c)?"Review case":"Open case","","primary",c.id)}
        ${btn("nav","Chat with "+chief().name,"","bare","chiefchat")}</div>
      </article></div>`;
  }else if(open.length){
    content=`<div class="clear"><h2>${inboxView==="Urgent"?"No urgent cases":"No cases waiting for review"}</h2>
      ${btn("inbox","Show open cases","","secondary","Open")}</div>`;
  }else{
    content=`<div class="clear"><h2>${state.cases.length?"You’re all caught up.":"Start with a sample review"}</h2>
      <p>${state.cases.length?"Open All cases to see past decisions.":"One of four access approvals is missing. See how "+chiefName()+" assigns a specialist and prepares the record for review."}</p>
      <div class="actions">${state.cases.length?btn("nav","All cases","","secondary","cases"):btn("sample","Try sample case")}
      ${btn("nav","Chat with "+chief().name,"","bare","chiefchat")}</div></div>`;
  }
  return top+monitorCard()+(open.length?switches(tabs,inboxView,"inbox"):"")+content+
    dueWork()+pluginStrip()+
    `<section class="recents"><div class="wing"><h2>Recent activity</h2>${btn("nav","View all","","bare","activity")}</div>${events(3)}</section>`;
}

function inferredWorkflow(text){
  for(const [match,group] of [[/\b(ai|llm|model|consent)\b/i,"AI security"],[/access|permission|approval|account/i,"Access review"],[/handoff|incident|timeline/i,"Incident handoff"],[/alert|notification|triage/i,"Alert review"],[/release|fix|remediation/i,"Fix verification"],[/control|backup|attestation/i,"Control review"]]){
    if(match.test(text))return group;
  }
  return "Report follow-up";
}
function chiefPage(){
  const a=chief(),turns=a.thread||[],delegate=composing==="delegate";

  return `<div class="commandhead"><div><div class="eyebrow">Security chief</div>
    <h1>${chiefName()}</h1></div><div class="plugbar">${btn("identity","Customize","Pencil","secondary",a.id)}
      ${turns.length?btn("eraseThread","Clear chat","Trash2","bare"):""}</div></div>
    <div class="chief-workspace"><div class="talk-grid ${turns.length?"":"chat-start"}">
    <section class="talk card">
      <div class="history" id="transcript" aria-label="Chief conversation" tabindex="0">
      ${turns.map(t=>`<div class="speech mine"><div><small>You · ${when(t.at)}</small><p>${safe(t.question)}</p></div></div>
        <div class="speech"><div><b>${safe(t.by)}</b><small>${safe(t.method)} · v${t.version}</small>
          <p>${safe(t.answer)}</p>${t.case&&workflowCase(t.case)?btn("case","View "+caseNumber(workflowCase(t.case)),"ArrowUpRight","secondary",t.case):""}</div></div>`).join("")}</div>
      <div class="compose">
        ${switches([["ask","Ask"],["delegate","Delegate"]],composing,"compose")}
        <form data-form="chief4">
        ${area("message",delegate?"Record to review":"Message to "+a.name,delegate?"Paste sanitized evidence and what needs checking.":"Ask about an alert, deadline or team decision…",chatDraft,delegate?4000:1200,delegate?4:2)}
        ${delegate?`<div class="pair">${select("group","Workflow",["Auto-select",...Object.keys(state.groups)])}
           ${input("source","Record reference","Example · register Q4","",250)}</div>
           <small id="matched">Suggested workflow · ${inferredWorkflow(chatDraft)}</small>`:""}
        <div class="sendrow"><small>${delegate?`Assign, draft, get a second opinion and prepare a handoff. ${guidedMode()?"Uses local checklists.":"Up to three model requests with your profile, record and relevant agent context."} You sign off.`:
          guidedMode()?"Guided mode · Local queue, team, learning and budget summaries.":"One model request with your profile, chief preferences, queue summary and last six exchanges."}</small>
          ${send(delegate?"Delegate review":"Send","Send")}</div>
        </form>
      </div>
    </section>
    </div>
    ${shiftPanel()}
    </div>`;
}
function updateMatch(form){
  const node=$("#matched");
  if(node&&form)node.textContent=form.elements.group.value==="Auto-select"?"Suggested workflow · "+inferredWorkflow(form.elements.message.value):"Using your selection · "+form.elements.group.value;
}
document.addEventListener("input",e=>{if(e.target.name==="message")updateMatch(e.target.form);});
document.addEventListener("change",e=>{if(e.target.name==="group")updateMatch(e.target.form);});
document.addEventListener("keydown",e=>{
  if(e.target.name==="message"&&e.key==="Enter"&&(e.metaKey||e.ctrlKey)){e.preventDefault();e.target.form.requestSubmit();}
});
function rendered4(){
  paused=preferences().paused;
  if(document.body.classList.toggle)document.body.classList.toggle("paused",paused);
  if(page==="chiefchat"&&!state.locked){
    const transcript=$("#transcript");
    if(transcript)transcript.scrollTop=transcript.scrollHeight;
  }
}
function caseAuto(data){
  const on=data.auto===undefined?preferences().auto:!!data.auto;
  return `<label class="check reviewopt"><input type="checkbox" name="auto" ${on?"checked":""}><span><b>Run team review on creation</b><small>Specialist, peer and chief. ${guidedMode()?"Local templates.":"Adds up to three model requests with the record, profile and relevant context."} You grade and sign off.</small></span></label>`;
}
function showMode(){
  const on=preferences().auto;
  dialog(on?"Pause automatic reviews?":"Automate new case reviews?",`<p>${on?"New cases will stop after assignment until you enable team review again. You can still delegate from chat.":"On every new case, the chief will assign or hire a specialist, request a second opinion and prepare the handoff. You can opt out on an individual case."}</p>
    ${on?"":`<div class="stepslog"><b>1 &nbsp; Assign and draft</b><b>2 &nbsp; Ask a qualified peer</b><b>3 &nbsp; Prepare a handoff</b></div>
      <p>${guidedMode()?"Guided mode uses local templates.":"Each new case can use three model requests for this review, plus one for optional model routing. Each reviewer can receive the supplied case, profile and relevant memory."} Existing cases are unchanged. The team stops before grading, approving lessons or signing off.</p>`}
    <div class="actions">${btn("autoSave",on?"Pause auto-review":"Enable auto-review","Zap","primary") }${btn("close","Cancel","","bare")}</div>`);
}
async function harborClick(action,id,origin){
  switch(action){
    case "motion4":case "motion":{
      await post("motion",{paused:!paused});paused=preferences().paused;
      document.body.classList.toggle("paused",paused);
      document.querySelectorAll('[data-act="motion"],[data-act="motion4"]').forEach(el=>{el.textContent=motionLabel();});
      drawCrew(tick);break;
    }
    case "inbox":inboxView=id;activeID="";render();break;
    case "peek":{
      activeID=id;
      const offset=$(".inbox-list").scrollTop;
      render();
      $(".inbox-list").scrollTop=offset;
      $('.inbox-list [aria-pressed="true"]').focus({preventScroll:true});
      break;
    }
    case "cancelProvider":linking=false;selected=state.provider;render();break;
    case "firstEdit":introEdit=true;render();break;
    case "identity":identityDialog(id);break;
    case "introAt":intakeAt=Number(id);render();break;
    case "prefill":{const box=$('[data-form="intake4"] [name="value"]');box.value=id;box.focus();break;}
    case "saveMD":{
      const form=origin.closest("form");
      const anchor=document.createElement("a");anchor.download=id.toUpperCase()+".md";
      anchor.href=URL.createObjectURL(new Blob([form.elements[id].value],{type:"text/markdown"}));
      anchor.click();setTimeout(()=>URL.revokeObjectURL(anchor.href),2500);break;
    }
    case "emote":previewPose(origin);break;
    case "jumpGuide":go(id);break;
    case "walk":{
      const n=Number(id);await post("guide",{step:n});
      if(n>=0)go(guideSteps[n][0]);else {render();}
      break;
    }
    case "autoPrompt":showMode();break;
    case "continuousPrompt":
      if(preferences().continuous){await post("continuous",{enabled:false});render();break;}
      dialog("Enable continuous review?",`<p>Future owner-created cases, new evidence and one correction per version run automatically. Each attempt may send case data to your model and use three requests. Background monitoring can retry twice. You grade and close cases. Connected alerts have separate controls.</p><div class="actions">${btn("continuousStart","Enable continuous review")}${btn("close","Cancel")}</div>`);break;
    case "continuousStart":await post("continuous",{enabled:true});panel.close();render();break;
    case "autoSave":await post("autoReview",{enabled:!preferences().auto});panel.close();render();break;
    case "eraseThread":confirmAction("Clear this conversation?","Remove all saved messages for this chief. Cases and review records stay in the workspace.","clearChat","");break;
    case "clearChat":await post("clearChat");chatDraft="";panel.close();render();break;
    case "compose":{
      if(id===composing)break;
      const text=$('[name="message"]').value;
      if(id==="ask"&&text.length>1200){tell("Shorten the record before switching to Ask.");break;}
      chatDraft=text;composing=id;render();$('[name="message"]').focus();break;
    }
    default:return false;
  }
  return true;
}
async function harborSubmit(form,action,data){
  switch(action){
    case "identify":{
      const first=form.dataset.first==="true";
      await post("identify",{...data,id:form.dataset.id,color:Number(data.color)});
      if(first){introEdit=false;render();window.scrollTo(0,0);}else{panel.close();render();tell("Agent identity saved for future work.");}
      break;
    }
    case "intake4":{
      const i=+form.dataset.index, key=introQuestions[i][0],value=data.value.trim();
      if(!value)throw Error("Enter your answer to continue.");
      draftSetup={...state.onboarding,...draftSetup,[key]:value};
      if(i<4)await post("intake",{step:i,value});
      if(i===4){
        const {question,detail,...first}=draftSetup;
        await post("question",first);draftSetup=state.onboarding;
      }
      if(i===5){
        await post("profile",draftSetup);draftSetup={};intakeAt=null;
        go("desk");break;
      }
      intakeAt=i+1;render();
      $('[data-form="intake4"] [name="value"]')?.focus();
      break;
    }
    case "chief4":{
      const message=data.message.trim();
      if(!message)throw Error("Type a message first.");
      let r;
      if(composing==="delegate"){
        const group=data.group==="Auto-select"?inferredWorkflow(message):data.group;
        r=await post("create",{title:group+" · "+data.source.trim().slice(0,96),owner:state.profile.name,
          source:data.source,notes:message,priority:"Normal",group,auto:true,fromChief:true,smart:false});
      }else await post("chiefChat",{question:message});
      chatDraft="";composing="ask";render();if(r?.paused)tell("Review paused. Open the saved case to resume.");
      break;
    }
    default:return false;
  }
  return true;
}
