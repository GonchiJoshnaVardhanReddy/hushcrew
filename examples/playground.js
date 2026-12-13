// Offline sample adapter. No credentials, remote requests, disk persistence or live actions.
let serial=0;
const localID=()=>"try"+(++serial);
const stamp=()=>new Date().toISOString();
const clone=x=>JSON.parse(JSON.stringify(x));
const pauseDemo=ms=>new Promise(ok=>setTimeout(ok,ms));
const localOnly=()=>{throw Error("This action is available in the full local application. The playground uses sample data only.");};
function sampleAgent(role){
  let a=stages(role);
  if(!a){
    const i=roles4.indexOf(role);
    let name=callsigns[i];if(state.agents.some(a=>a.name===name))name+=" 2";
    a={name,id:localID(),role,generation:1,active:true,score:0,strikes:0,lessons:[],memory:[],working:{},models:{},hired:stamp(),
      persona:{color:i,version:1,voice:"Calm",soul:state.roles[role][1],user:""}};
    state.agents.push(a);
    state.prompts[a.id]=state.roles[role][1];
  }
  return a;
}
function localResponse(q){
  const voice=voiceHello[chief().persona.voice];
  if(/team|crew|staff|hire/i.test(q))return voice+"\n\n"+state.agents.filter(a=>a.active).map(a=>a.name+" · "+nameOf(a.role)).join("\n");
  if(/budget|cost|requests/i.test(q))return "This offline preview uses no model requests. The sample workspace has a limit of "+state.limit+" requests.";
  if(/due|to-do|task/i.test(q))return openCases().reduce((n,c)=>n+c.followups.filter(t=>!t.done).length,0)+" open follow-ups in this sample.";
  if(/learn|memory/i.test(q))return state.rules.filter(r=>r.state==="Pending").length+" pending check(s). Open Learning to see the source.";
  if(/review|case|priorit|queue|next|today/i.test(q))return voice+"\n\n"+countReview()+" case(s) need review. "+openCases().length+" are open.\n"+openCases().map(c=>caseNumber(c)+" · "+c.group+" · "+c.state).join("\n");
  return voice+"\n\nIn the playground, try a suggested prompt or choose Delegate to simulate a team review. The installed app can connect to a model for free-form replies.";
}
function sampleReply(question,answer,cid=null){
  const a=chief();
  a.thread.push({id:localID(),at:stamp(),by:a.name,question,answer,method:"Offline example",version:a.persona.version,case:cid});
}
function sampleItem(a,text){
  return {id:localID(),at:stamp(),author:a.id,method:"Sample only",grade:null,text};
}
async function demoCase(d){
  const team=state.groups[d.group],a=sampleAgent(team[0]),head=chief();
  const c={...d,number:state.cases.length+1,id:localID(),agent:a.id,created:stamp(),updated:stamp(),state:"Assigned",
    work:[],opinions:[],followups:[],messages:[],decisions:[sampleItem(head,"Assigned to "+a.name)]};
  state.cases.unshift(c);
  if(d.auto){
    const peer=sampleAgent(team[1]);
    const box=document.createElement("div");
    box.className="pulse";box.setAttribute("role","status");
    (panel.open?panel:document.body).append(box);
    document.body.classList.add("streaming");
    try{
      for(const [person,phase] of [[a,"Sample brief"],[peer,"Sample second opinion"],[head,"Sample handoff"]]){
        box.innerHTML=stageCard({role:person.role,agent:person.name,phase,number:c.number});drawCrew(tick);
        await pauseDemo(1150);
      }
    }finally{box.remove();document.body.classList.remove("streaming");}
    const brief=sampleItem(a,"Demo checklist for "+d.source+"\n"+state.roles[a.role][1]+"\nConfirm the current owner and date.");
    c.work.push(brief);
    c.opinions.push({...sampleItem(peer,"Compare the supplied record with the brief. Flag missing sign-off."),draft:brief.id});
    c.messages.push({...sampleItem(head,"Review both sample opinions and confirm who can sign off."),handoff:brief.id});
    c.state="Review";
    sampleReply(d.title,caseNumber(c)+" · "+a.name+" and "+peer.name+" prepared a simulated review. Open the case to inspect it.",c.id);
  }
  return {case:c.id};
}
async function post(action,d={}){
  const u=state.studio;
  switch(action){
    case "identify":{
      if(!/^[\p{L}\p{N}][\p{L}\p{N} ._’'-]{0,31}$/u.test(d.name.trim()))throw Error("Use a short display name starting with a letter or number.");
      if(state.agents.some(a=>a.active&&a.id!==d.id&&a.name.toLowerCase()===d.name.trim().toLowerCase()))throw Error("That name is taken. Pick another one.");
      const a=agent(d.id);a.name=d.name.trim();
      a.persona={color:d.color,voice:d.voice,soul:d.soul,user:d.user,version:a.persona.version+1};
      u.named=true;break;
    }
    case "provider":state.provider="guided";break;
    case "intake":state.onboarding[introQuestions[d.step][0]]=d.value;u.step=d.step+1;break;
    case "question":state.onboarding={...d,question:"Who signs off on security decisions at "+d.company+"?"};u.step=5;break;
    case "profile":state.profile={...d};u.named=true;break;
    case "chiefChat":sampleReply(d.question,localResponse(d.question));break;
    case "guide":u.guide=d.step;break;
    case "clearChat":chief().thread=[];break;
    case "autoReview":u.auto=d.enabled;break;
    case "motion":u.paused=d.paused;break;
    case "hire":sampleAgent(d.role);break;
    case "testAlert":{
      const result=await demoCase({group:"Alert review",source:"Sample app · billing-42",title:"[Test] Audit export delayed",notes:"The reporting window is unconfirmed.",priority:"High",owner:state.profile.name,auto:true});
      const c=state.cases[0];
      for(const title of ["Confirm the source and time window","Compare both reviews and record a decision"])c.followups.push({id:localID(),title,origin:"Alert plan",done:null,due:stamp().slice(0,10),owner:c.owner});
      state.plans={[c.id]:{version:1,outstanding:2,steps:["Assign a reviewer","Prepare a brief","Check the brief","Prepare handoff","Review the evidence","Record a decision"].map((title,i)=>({title,done:i<4,owner:[chief().name,agent(c.agent).name,agent(c.opinions[0].author).name,chief().name,c.owner,c.owner][i]}))}};
      return result;
    }
    case "dismissSuggestion":{
      const c=currentCase();
      c.followups=c.followups.filter(t=>t.id!==d.task);
      if(state.plans?.[d.id])state.plans[d.id].outstanding--;
      break;
    }
    case "toggleTask":{
      const t=currentCase().followups.find(x=>x.id===d.task);
      t.done=t.done?null:stamp();
      if(state.plans?.[d.id])state.plans[d.id].outstanding=currentCase().followups.filter(t=>!t.done).length;
      break;
    }
    case "planTasks":{
      const c=currentCase();
      c.followups.push({id:localID(),title:"Check the record and confirm the owner",plannedVersion:c.evidenceVersion||0,origin:"Chief suggestion",due:stamp().slice(0,10),owner:c.owner});
      if(state.plans?.[d.id])state.plans[d.id].outstanding++;
      break;
    }
    case "create":return demoCase(d);
    case "install":if(!hasPack(d.id))state.installed.push(d.id);break;
    case "uninstall":state.installed=state.installed.filter(k=>k!==d.id);break;
    case "curation":state.curation.enabled=d.enabled;break;
    default:localOnly();
  }
  return {};
}
function sampleStart(first){
  reset();state=clone(fixture);chief().thread=[];
  state.alertSources=["Custom app","Grafana","Alertmanager"].map((name,i)=>({name,id:["app","grafana","alertmanager"][i],preview:true,path:"Example local folder",sample:i?{alerts:[{status:"firing",labels:{alertname:"Audit export delayed"},annotations:{summary:"No receipt"},startsAt:stamp(),fingerprint:"test-42"}]}:{id:"billing-42",title:"Audit export delayed",summary:"No receipt",priority:"High"}}));
  if(first){
    state.provider="";state.studio.named=false;state.studio.step=0;state.studio.guide=0;state.profile={};state.onboarding={};chief().thread=[];
  }
  go();
}
function providerFields(){
  if(selected!=="guided")return `<p>This preview has no external connections. Select Guided mode to continue.</p>`;
  return `<form data-form="provider">${send("Use guided mode")}</form>`;
}
function sampleLanding(){
  reset();
  state=clone(fixture);
  root.innerHTML=launch(`<div class="eyebrow">Interactive preview</div>
    <h1>Meet your security team</h1>
    <p>Follow a case from the first assignment to the final review. Use the sample inbox or set up your own team with fictional details.</p>
    <div class="actions">${btn("sampleInbox","Open sample inbox","","primary")}${btn("sampleSetup","Try setup","","secondary")}</div>
    <p class="hint">This preview stays in your browser. No sign-in or API key required.</p>`);
}
document.addEventListener("click",event=>{
  if(busy)return;
  const button=event.target.closest("button");
  if(!button||busy)return;
  if(button.id==="restart")sampleLanding();
  if(button.id==="jump")sampleStart(false);
  if(button.dataset.act==="sampleSetup")sampleStart(true);
});
sampleLanding();
