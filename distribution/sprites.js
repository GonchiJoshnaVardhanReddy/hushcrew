// Render the project's vector and pixel artwork into native Qt sprite sheets.
const fs=require('node:fs'), vm=require('node:vm'), path=require('node:path');
const {createCanvas,loadImage}=require('@napi-rs/canvas');
process.chdir(path.resolve(__dirname,'../static'));
const source=n=>fs.readFileSync(n+'.js','utf8');
const box=vm.createContext({});
vm.runInContext(source('crew')+'\n'+source('sky')+'\n'+source('icons')+';this.icons=symbols;',box);
let sheet=createCanvas(34*16,36*100), ctx=sheet.getContext('2d');
for(let role=0;role<10;role++) for(let suit=0;suit<10;suit++) for(let i=0;i<16;i++){
  ctx.save();ctx.translate(i*34,(role*10+suit)*36+1);
  box.puppet(ctx,role,i<12?i:i===12?0:i===13?(97-role*7)%43:i===14?(22-role)%16:7,i<12,suit);
  ctx.restore();
}
fs.writeFileSync('crew.png',sheet.toBuffer('image/png'));
sheet=createCanvas(240*6,136*4); ctx=sheet.getContext('2d');
box.puppet=()=>{};
for(let i=0;i<24;i++){ctx.save();ctx.translate((i%6)*240,Math.floor(i/6)*136);ctx.beginPath();ctx.rect(0,0,240,136);ctx.clip();box.world(ctx,0,0,i,false);ctx.restore();}
fs.writeFileSync('sky.png',sheet.toBuffer('image/png'));
(async()=>{
 const names=Object.keys(box.icons);
 const atlas=createCanvas(48*names.length,96);const c=atlas.getContext('2d');
 for(let i=0;i<names.length;i++){
  const lines=box.icons[names[i]].map(([tag,attrs])=>'<'+tag+' '+Object.keys(attrs).map(k=>k+'="'+attrs[k]+'"').join(' ')+'/>').join('');
  for(let j=0;j<2;j++){
    const svg='<svg width="48" height="48" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="'+(j?'#c3fa86':'#a7b3cb')+'" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8">'+lines+'</svg>';
    const img=await loadImage(Buffer.from(svg));c.drawImage(img,48*i,48*j);
  }
 }
 fs.writeFileSync('marks.png',atlas.toBuffer('image/png'));fs.writeFileSync('marks.json',JSON.stringify(names));
})().catch(e=>{console.error(e);process.exitCode=1;});
