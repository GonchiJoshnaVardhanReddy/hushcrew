"use strict";

// New UI state is ephemeral unless it is explicitly saved to the local workspace.
let intakeAt=null, composing="ask", chatDraft="", introEdit=false;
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
  dialog("Customize "+nameOf(a.role),`${room(a.role,a.persona.color)}
    <div class="signature"><strong id="name-preview">${safe(a.name)}</strong><span id="voice-preview">${safe(voiceHello[a.persona.voice])}</span></div>
    ${identityForm(a)}`);
}
function introLayout(content,title="Your security chief",label="",withBot=true){
  const a=withBot?chief():null;
  const ink=a?.persona.color||0;
  return `<section class="entry">
    <div class="entryhead">${logo()}<div class="entry-status">${icon("LockKeyhole",14)} Local workspace</div></div>
    <div class="airlock">
      <aside class="nightbox">
        <div class="telemetry"><span class="signal-pin"></span> HUSHCREW &nbsp; / &nbsp; STATION 01</div>
        ${room("chief",ink,true)}
        <div class="roombase"><div><small>${safe(title)}</small><h2 id="name-preview">${safe(label||a?.name||"Night shift")}</h2></div>
          ${withBot?btn("motion4",motionLabel(),"Pause","airbutton"):icon("ShieldCheck",27)}</div>
        <p id="voice-preview">${withBot?safe(voiceHello[a.persona.voice]):"Your personal security desk. A small crew, one clear queue and a human decision at the end."}</p>
      </aside>
      <div class="entrycontent">${content}</div>
    </div><div class="entryfoot">hushcrew by rahasec &nbsp; • &nbsp; 0.5 <span>Review desk &nbsp; / &nbsp; Single owner</span></div>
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
  if(!u.named||introEdit){
    return introLayout(`<div class="eyebrow">01 &nbsp; / &nbsp; MEET YOUR CREW</div>
    <h1>Let’s give your chief a name.</h1><p>Pick a voice and a suit. You can change these for every agent later.</p>
    ${identityForm(a,true)}`,"Head of cybersecurity",!u.named&&a.name==="Nova"?"Lora":a.name);
  }
  if(!state.provider||linking){
    selected ||= state.provider||"guided";
    return introLayout(`<div class="eyebrow">02 &nbsp; / &nbsp; CONNECTION</div>
      <h1>How should I work?</h1><p>Start with local checklists or connect a model for conversational answers.</p>
      ${connections()}${btn("firstEdit","Edit chief","ArrowLeft","bare")}`);
  }
  const data={...state.onboarding,...draftSetup};
  const n=intakeAt??u.step, [key,phrase,label,tip,length,chips]=introQuestions[n];
  const question=n===5?data.question:phrase;
  const greeting=n===0?`Hi, I’m ${chiefName()}. `:n===1?`Nice to meet you, ${safe(data.name)}. `:"";
  const prior=introQuestions.slice(0,n).map(([k,q,l],i)=>`<button type="button" data-act="introAt" data-id="${i}"><b>${safe(l)}</b><span>${safe(data[k])}</span>${icon("Pencil",14)}</button>`).join("");
  return introLayout(`<div class="eyebrow">03 &nbsp; / &nbsp; YOUR BRIEF &nbsp; · &nbsp; ${n+1} OF 6</div>
    <div class="stair">${introQuestions.map((v,i)=>`<i class="${i<=n?"lit":""}"></i>`).join("")}</div>
    ${prior?`<details class="answers"><summary>Your previous answers</summary>${prior}</details>`:""}
    <div class="greet">${bot("chief","big performing")}<div><small>${chiefName()} · Security chief</small><h1>${greeting}${safe(question)}</h1></div></div>
    <form data-form="intake4" data-index="${n}">
      ${length>100?area("value",label,tip,data[key],length,4):input("value",label,tip,data[key],length,'autocomplete="off"')}
      ${chips?`<div class="prompt-chips">${chips.map(ch=>btn("prefill",ch,"","quick",ch)).join("")}</div>`:""}
      <small>${n===4&&!guidedMode()?"Your brief and the chief’s profile go to "+safe(state.model)+" for one follow-up. Leave out secrets.":n===5?"You can edit your brief any time in Settings.":"Keep sensitive details out of your workspace brief."}</small>
      <div class="wing">${btn(n?"introAt":"switch-setup",n?"Back":"Connection","ArrowLeft","bare",String(n-1))}${send(n===5?"Open my desk":"Continue")}</div>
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
  target.querySelector(".city").dataset.ink=data.get("color");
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
 ["desk","Get your bearings","Your chief sits above the review queue. Click a name to inspect that agent. The room animation is a preview. A live status card appears during longer requests."],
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
    <div class="plugbar">${btn("identity","Customize "+chief().name,"Pencil","secondary",chief().id)}
    ${btn("walk","Replay guide","CircleHelp","secondary","0") }${btn("motion4",motionLabel(),"Pause","bare")}</div></div></section>`;
}
function overview(){
  const a=chief(),p=state.profile,open=openCases(),review=countReview();
  const active=state.agents.filter(a=>a.active).length;
  const recent=open.slice().sort((a,b)=>["Urgent","High","Normal","Low"].indexOf(a.priority)-["Urgent","High","Normal","Low"].indexOf(b.priority));
  const cards=[["Open",open.length,"Open cases"],["Review",review,"To review"],["Verified",state.cases.filter(c=>c.state==="Verified").length,"Verified"],["Team",active,"On duty"]];
  return `<div class="commandhead"><div><div class="eyebrow morning">${safe(p.company)} &nbsp; / &nbsp; OPERATIONS</div>
    <h1>Welcome back, ${safe(p.name.split(" ")[0])}</h1></div><div class="plugbar">${autoButton()}${addCase()}</div></div>
  <section class="focal"><div class="briefing">
    <div class="telemetry"><span class="signal-pin"></span> ${chiefName()} &nbsp; / &nbsp; SECURITY CHIEF</div>
    <h2>${review?review+" case"+(review===1?" needs":"s need")+" your review.":open.length?"Let’s look at the queue.":"Ready for our first review?"}</h2>
    <p>${recent.length?safe(recent[0].priority+" priority · "+caseNumber(recent[0])+" · "+recent[0].title):safe(p.focus)}</p>
    <div class="plugbar">${btn("nav","Chat with "+a.name,"MessageSquareText","accent","chiefchat")}
    ${review?btn("filter","Open reviews","ArrowRight","airbutton","Review"):recent.length?btn("case","Open priority case","ArrowRight","airbutton",recent[0].id):btn("sample","Try a sample case","FileText","airbutton")}</div>
  </div>${room("chief",a.persona.color,true)}</section>
  <div class="ledger">${cards.map(([id,count,label])=>`<button data-act="filter" data-id="${id}"><b>${String(count).padStart(2,"0")}</b><span>${label}</span>${icon("ArrowUpRight",16)}</button>`).join("")}</div>
  ${pluginStrip()}
  <div class="columns cockpit"><div class="stack"><section class="card"><div class="bar"><h2>Priority queue</h2>${btn("nav","All cases","ArrowUpRight","bare","cases")}</div>
  ${recent.length?rows(recent.slice(0,5)):state.cases.length?'<div class="pad"><p>All your cases have a decision.</p></div>':rows([])}</section>
  ${dueWork()}<section class="card"><div class="bar"><h2>Recent activity</h2>${btn("nav","View all","","bare","activity")}</div>${events(3)}</section></div>
  <section class="card watch"><div class="bar"><h2>On duty</h2>${btn("nav","Crew","ArrowUpRight","bare","team")}</div>
    ${state.agents.filter(a=>a.active).map(a=>{
      const last=state.runs.find(r=>r.agent===a.id);
      const count=a.role==="chief"?open.length:workCount(a);
      return `<button data-act="agent" data-id="${a.id}" class="member pilot-mini">${bot(a.role,"big")}<span class="text"><b>${safe(a.name)}</b><small>${nameOf(a.role)}</small><small>${count} open · ${last?safe(last.kind)+" / "+safe(last.status):"Ready"}</small></span></button>`;
    }).join("")}<div class="pad">${addAgent()}</div></section></div>`;
}

const prompts4=["What needs review first?","Who’s on the team?","How much budget is left?","Show learning checks"];
function inferredWorkflow(text){
  for(const [match,group] of [[/\b(ai|llm|model|consent)\b/i,"AI security"],[/access|permission|approval|account/i,"Access review"],[/handoff|incident|timeline/i,"Incident handoff"],[/alert|notification|triage/i,"Alert review"],[/release|fix|remediation/i,"Fix verification"],[/control|backup|attestation/i,"Control review"]]){
    if(match.test(text))return group;
  }
  return "Report follow-up";
}
function chiefPage(){
  const a=chief(),turns=a.thread||[],delegate=composing==="delegate";
  const latest=turns.at(-1);
  return `<div class="commandhead"><div><div class="eyebrow morning">DIRECT LINE &nbsp; / &nbsp; SECURITY CHIEF</div>
    <h1>${chiefName()}</h1></div><div class="plugbar">${btn("identity","Customize","Pencil","secondary",a.id)}
      ${turns.length?btn("eraseThread","Clear chat","Trash2","bare"):""}</div></div>
    <div class="talk-grid">
    <section class="talk card">
      <div class="history" id="transcript" aria-label="Chief conversation" tabindex="0">
      <div class="speech">${bot("chief")}<div><b>${chiefName()}</b><p>Hi ${safe(state.profile.name)}. ${safe(voiceHello[a.persona.voice])} Ask about your queue, or delegate a record for the team to review.</p></div></div>
      ${turns.map(t=>`<div class="speech mine"><div><small>You · ${when(t.at)}</small><p>${safe(t.question)}</p></div></div>
        <div class="speech">${bot("chief")}<div><b>${safe(t.by)}</b><small>${safe(t.method)} · v${t.version}</small>
          <p>${safe(t.answer)}</p>${t.case&&workflowCase(t.case)?btn("case","View "+caseNumber(workflowCase(t.case)),"ArrowUpRight","secondary",t.case):""}</div></div>`).join("")}</div>
      <div class="compose">
        ${switches([["ask","Ask"],["delegate","Delegate"]],composing,"compose")}
        ${!delegate?`<div class="prompt-chips">${prompts4.map(v=>btn("suggest",v,"","quick",v)).join("")}</div>`:""}
        <form data-form="chief4">
        ${area("message",delegate?"Record to review":"Message to "+a.name,delegate?"Paste sanitized evidence and what needs checking.":"What should I focus on today?",chatDraft,delegate?4000:1200,delegate?4:2)}
        ${delegate?`<div class="pair">${select("group","Workflow",["Auto-select",...Object.keys(state.groups)])}
           ${input("source","Record reference","Example · register Q4","",250)}</div>
           <small id="matched">Suggested workflow · ${inferredWorkflow(chatDraft)}</small>`:""}
        <div class="sendrow"><small>${delegate?`Assign, draft, get a second opinion and prepare a handoff. ${guidedMode()?"Uses local checklists.":"Up to three model requests with your profile, record and relevant agent context."} You sign off.`:
          guidedMode()?"Guided mode · Local queue, team, learning and budget summaries.":"One model request with your profile, chief preferences, queue summary and last six exchanges."}</small>
          ${send(delegate?"Delegate review":"Send","Send")}</div>
        </form>
      </div>
    </section>
    <aside class="stack"><section class="captain card">${room("chief",a.persona.color)}
      <div class="pad"><div class="wing"><h2>${chiefName()}</h2>${badge(a.persona.voice)}</div><p>${nameOf("chief")} · ${guidedMode()?"Guided mode":safe(modelFor(a))}</p>
        <div class="numbers"><span>Open <b>${openCases().length}</b></span><span>Review <b>${countReview()}</b></span>
          <span>Score <b>${a.score}</b></span></div>
        <div class="plugbar">${btn("agent","Agent profile","UserRound","secondary",a.id)}</div></div></section>
      <section class="card pad"><h3>New cases</h3><p>Let the team prepare the whole review when you create a case. Your decision stays separate.</p><div class="plugbar">${autoButton()}</div>
        ${latest?.case&&workflowCase(latest.case)?`<div class="plugbar">${btn("case","Last handoff","ArrowUpRight","bare",latest.case)}</div>`:""}</section>
      <small>Up to 50 exchanges stay with this chief. Clearing chat leaves cases and activity records intact.</small></aside></div>`;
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
      if(n>=0)go(guideSteps[n][0]);else {render();tell("You can replay the guide from the top bar.");}
      break;
    }
    case "autoPrompt":showMode();break;
    case "autoSave":await post("autoReview",{enabled:!preferences().auto});panel.close();render();break;
    case "eraseThread":confirmAction("Clear this conversation?","Remove all saved messages for this chief. Cases and review records stay in the workspace.","clearChat","");break;
    case "clearChat":await post("clearChat");chatDraft="";panel.close();render();break;
    case "compose":{
      if(id===composing)break;
      const text=$('[name="message"]').value;
      if(id==="ask"&&text.length>1200){tell("Shorten the record before switching to Ask.");break;}
      chatDraft=text;composing=id;render();$('[name="message"]').focus();break;
    }
    case "suggest":{const message=$('[name="message"]');message.value=id;message.focus();break;}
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
