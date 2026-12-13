// Node 20+. Run after building the offline sample. Exercise its UI and handlers.
const vm=require("node:vm"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const html=fs.readFileSync(path.join(__dirname,"../docs/hushcrew-Preview.html"),"utf8");
const js=html.split("<script>")[1].split("</script>")[0];
assert.ok(!js.includes("fetch(") && !html.includes("src=\"/assets"));
const dom={};
const fake=()=>({classList:{add(){},remove(){},toggle(){}},open:false,addEventListener(event,callback){this[event]=callback;},
    showModal(){this.open=true;},close(){this.open=false;},append(){},remove(){},focus(){},setAttribute(){},removeAttribute(){}});
const document={querySelector(id){return dom[id]??=fake();},querySelectorAll(){return [];},body:fake(),createElement:fake,addEventListener(){}};
const env=vm.createContext({document,console,window:{scrollTo(){}},setTimeout:cb=>cb(),clearTimeout(){},
    FormData:class {constructor(form){return Object.entries(form.values)}}});
const run=s=>vm.runInContext(s,env);
const screen=()=>dom['#root'].innerHTML;
run(js);
async function exercise(){
 assert.ok(screen().includes("Open sample inbox") && screen().includes("entry-art"));
 await run('click("sampleSetup","")');
 assert.ok(screen().includes("Connect your team") && screen().includes("entry-art"));
 await run('submit({dataset:{form:"provider"},values:{}})');
 assert.ok(screen().includes("Name your security chief"));
 await run('harborSubmit({dataset:{id:chief().id,first:"true"}},"identify",{name:"Amara",soul:"Be helpful",user:"Concise",voice:"Direct",color:"4"})');
 assert.ok(screen().includes("Amara") && !screen().includes("entry-art"));
 for(const [i,answer] of ["Casey","Lead","Example Studio","Scheduling","Confirm sign-offs","Manager decides"].entries()){
   assert.ok(screen().includes(`${i+1} OF 6`),i);
   await run(`submit({dataset:{form:"intake4",index:"${i}"},values:{value:"${answer}"}})`);
 }
 assert.ok(screen().includes("Inbox") && !screen().includes("entry-art"));
 for(let i=0;i<8;i++){
   await run(`click("walk","${i}")`);
   assert.ok(screen().includes(`${i+1} / 8`));
 }
 await run('click("walk","-1")');
 assert.ok(!screen().includes("First-run guide"));
 await run('click("nav","chiefchat")');
 await run('submit({dataset:{form:"chief4"},values:{message:"Budget"}})');
 assert.ok(screen().includes("no model requests"));
 run('composing="delegate";render()');
 await run('submit({dataset:{form:"chief4"},values:{message:"Access approvals exercise",group:"Auto-select",source:"Sample"}})');
 assert.equal(run("state.cases[0].group"),"Access review");
 assert.equal(run("state.cases[0].opinions.length"),1);
 assert.ok(screen().includes("simulated review"));
 await run('click("case",state.cases[0].id)');
 assert.ok(screen().includes("Demo checklist"));
 await run('click("nav","integrations")');
 assert.ok(screen().includes("Grafana"));
 await run('click("testAlert","")');
 assert.ok(screen().includes("Review plan"));
 assert.equal(run("state.cases[0].followups.length"),2);
 await run('click("identity",state.agents[1].id)');
 assert.ok(dom["#panel"].innerHTML.includes("SOUL.md"));
 assert.ok(dom["#panel"].innerHTML.includes("USER.md"));
 await run('click("autoSave","")');
 assert.equal(run('state.studio.auto'),true);
 await run('click("motion4","")');
 assert.equal(run('state.studio.paused'),true);
 run("sampleStart(true)");
 assert.ok(screen().includes("Connect your team"));
 console.log("Playground interaction checks passed for naming, six answers, all guide steps, chief chat, delegation, case, editing, preferences and reset.");
}
exercise().catch(e=>{console.error(e);process.exitCode=1;});
