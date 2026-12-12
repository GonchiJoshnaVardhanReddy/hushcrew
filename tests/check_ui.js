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
