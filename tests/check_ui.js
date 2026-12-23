// Node 20+ smoke tests of templates and animation frames. No browser dependencies.
const fs = require('node:fs'), vm = require('node:vm'), path = require('node:path'), assert = require('node:assert/strict');
const base = path.resolve(__dirname,'../static');
const source = name=>fs.readFileSync(path.join(base,name),'utf8');
const scripts=[...source('index.html').matchAll(/src="\/assets\/(.*?\.js)"/g)].map(m=>m[1]);
const dom={};
const document={
  querySelector(id){return dom[id]??={open:false,showModal(){this.open=true;},close(){this.open=false;},addEventListener(){}};},
  querySelectorAll(){return [];}, body:{classList:{remove(){},toggle(){}}},addEventListener(){}
};
const fixture=JSON.parse(fs.readFileSync(path.join(__dirname,"sample.json"),"utf8"));
const ctx=vm.createContext({document,console,window:{scrollTo(){}},fixture});
const run=src=>vm.runInContext(src,ctx);
for (const js of scripts) run(source(js).split("\nrun(async()=>{")[0]);
run('state=fixture');
const views=run('nav.map(n=>n[0])');
for (const page of views){
  run(`go("${page}")`);
  const out=dom['#root'].innerHTML;
  assert.ok(out.includes('hushcrew') && !/undefined|\[object Object\]|NaN/.test(out),page);
}
for (const expr of ['register()','workload()','editRule(state.rules[1].id)','configDialog(chief().id)','agentDialog(chief().id)','noteDialog(chief().id)','newCase()']){
  run(expr);
  assert.ok(!/undefined|NaN/.test(dom['#panel'].innerHTML),expr);
}
const recovered=run('({...chief(),lessons:[{text:"private <img>",id:"n1",needsReview:true,scope:"Access review",at:new Date().toISOString()}]})');
ctx.recovered=recovered;
const paused=run('memoryBody(recovered)');
assert.ok(paused.includes("Recall paused after restore")&&paused.includes("Review note")&&!paused.includes("private <img>"));
assert.ok(run('state.memoryRestoredAt=new Date().toISOString(); settings()').includes("Memory after restore"));
run('delete state.memoryRestoredAt');
assert.ok(paused.includes("Recall paused after restore")&&!paused.includes("Approved for recall"));
const expired=run('memoryBody({...chief(),lessons:[{id:"expired",text:"Historical note",scope:"Access review",expires:"2000-01-01",at:new Date().toISOString()}]})');
assert.ok(expired.includes("Recall paused · expired")&&!expired.includes("Approved for recall"));
const stale=run('memoryBody({...chief(),lessons:[{id:"withdrawn",text:"Historical note",scope:"Access review",sourceCase:"absent",at:new Date().toISOString()}]})');
assert.ok(stale.includes("changed or was withdrawn")&&!stale.includes("Approved for recall"));
const caseTabs=run('caseNavigation(state.cases[0])');
assert.equal((caseTabs.match(/aria-pressed="true"/g)||[]).length,1);
assert.ok(caseTabs.includes('aria-label="Case sections"'));
assert.ok(source('index.html').includes('aria-labelledby="dialog-title"'));
assert.ok(dom['#panel'].innerHTML.includes('id="dialog-title"'));
const heldVerification=run('state.verification={[state.cases[0].id]:{blockers:[],checks:[]}}; verificationCard({...state.cases[0],state:"Review",watchJob:{held:true}})');
assert.ok(heldVerification.includes("Verification blocked")&&!heldVerification.includes("Ready for your decision"));
const pendingVerification=run('verificationCard({...state.cases[0],state:"Review",watchJob:{held:false}})');
assert.ok(pendingVerification.includes("Human review pending"));
run('delete state.verification');
const example={checks:[{stage:"Brief",text:"Claim <script>",refs:["E1"],id:"abc.0"}],passages:{E1:"<img onerror=bad>"}};
ctx.example=example;
const checkRows=run("findingRows(example,true)");
assert.ok(!checkRows.includes("<script>")&&!checkRows.includes("<img"));
assert.ok(checkRows.includes('name="checkedClaims" value="abc.0" required'));
assert.ok(!run("findingRows(example,false)").includes("checkbox"));
assert.equal(run('lineup(true).split("data-puppet").length-1'),10);
for (const tab of ['Active','History','Pending']){
  assert.ok(run(`board="${tab}";learning()`).includes('Reusable checks'));
}
for (const tab of ['All','Skill','Plugin','MCP','Installed']){
  assert.ok(run(`shelf="${tab}";market()`).includes('Marketplace'));
}
let dx=0,dy=0,stack=[],frame=[];
ctx.drawing={save(){stack.push([dx,dy]);},restore(){[dx,dy]=stack.pop();},translate(x,y){dx+=x;dy+=y;},
  fillRect(x,y,w,h){frame.push([x+dx,y+dy,w,h,this.fillStyle]);}};
const frames=[];
for(let id=0;id<10;id++){
  frame=[];run(`puppet(drawing,${id},0,false)`);frames.push(frame);
  assert.ok(frame.length>40);assert.equal(stack.length,0);
  frame=[];run(`puppet(drawing,${id},1,true)`);assert.notDeepEqual(frame,frames.at(-1));
}
assert.equal(new Set(frames.map(x=>JSON.stringify(x))).size,10);
if(process.argv.includes("--frames")) console.log(JSON.stringify(frames));
else console.log(views.length+" views, 7 dialogs, 8 tabs, 10 unique crew and working frames passed.");

// Filtering works across fields and sorting must preserve the source records.
const before=run('JSON.stringify(state.cases)');
assert.equal(run('selectQueue(openCases(),"VEGA sec-003","Priority").length'),1);
assert.equal(run('selectQueue(openCases(),"missing-search-term","Newest").length'),0);
assert.equal(run('selectQueue(openCases(),"","Newest")[0].number'),4);
assert.equal(run('selectQueue(openCases(),"","Oldest")[0].number'),2);
assert.equal(run('selectQueue(openCases(),"","Priority")[0].priority'),"High");
assert.equal(run('JSON.stringify(state.cases)'),before);
