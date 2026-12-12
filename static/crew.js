"use strict";

const uniforms = [
  ["#CAFA78","#81b641","#fff0a9"], ["#71E5F0","#319AA8","#ffe281"],
  ["#CEACFF","#9872CA","#87F6F0"], ["#FFB370","#d97842","#FEF4BB"],
  ["#72E2BB","#309873","#ffee93"], ["#FFD279","#CB8634","#bbf4ff"],
  ["#9EAFFF","#686DC6","#eff48e"], ["#FFADC9","#d05e90","#fff0b4"],
  ["#6CBCFF","#437AC8","#A5FFDB"], ["#FC956F","#bb6043","#fdf3ab"]
];
const callsigns=["Nova","Pico","Echo","Atlas","Rook","Mira","Rune","Vega","Orion","Vale"];
const duties=["Directing reviews","Sorting records","Checking timelines","Preparing handoffs","Checking approvals",
  "Organizing evidence","Checking sign-offs","Reviewing AI policy","Tracking controls","Reading policies"];

// Pixel coordinates are shared by full portraits, case badges and the login constellation.
function puppet(ctx, id, frame=0, working=false,color=id) {
  const [suit,shadow,light]=uniforms[color],ink="#152D34",glass="#193C48",ice="#E9FFFF";
  const r=(x,y,w,h,col=ink)=>{ctx.fillStyle=col;ctx.fillRect(x,y,w,h);};
  const box=(x,y,w,h,col)=>{
    r(x+1,y,w-2,h,col);
    r(x,y+1,w,h-2,col);
  };
  const blink=(frame+id*7)%43===11;
  const lift=(working?frame%4===1:(frame+id)%16===6)?1:0;
  const tap=working&&frame%4<2?2:0;
  r(5,32,23,2,"#10242B35");
  box(9,27,6,6,ink);box(18,27,6,6,ink);
  r(10,28,4,3,shadow);r(19,28,4,3,shadow);
  box(7,19,19,11,ink);box(8,20,17,9,suit);
  r(8,26,17,2,shadow);r(11,20,11,3,shadow);
  box(4,22+tap,5,6,ink);box(5,23+tap,3,4,suit);
  box(24,22-tap,5,6,ink);box(25,23-tap,3,4,suit);
  r(10,24,4,1,ink);r(10,25,3,1,ice);
  if(id===0){r(15,22,3,6,ink);r(16,23,1,4,light);r(19,24,3,1,shadow);}
  else{r(17,23,5,4,ink);r(18,24,3,1,light);}
  ctx.save();ctx.translate(0,-lift);
  const helm=id===8||id===3;
  if(id===0){r(14,2,5,5);r(15,1,3,3,light);r(16,0,1,5,light);r(14,2,5,1,light);}
  if(id===1||id===4){r(7,3,2,6);r(6,2,4,3,light);r(7,2,2,1,ice);}
  if(id===2){box(11,2,11,6,ink);r(12,3,9,3,shadow);r(14,3,2,2,light);r(17,3,2,2,light);}
  if(id===5||id===9){r(9,3,15,4,ink);r(10,3,12,3,suit);r(11,3,10,1,ice);}
  if(id===6){r(14,2,2,5);box(12,1,6,4,light);r(14,2,2,2,ink);}
  if(id===7){
    for(const x of [6,21]){r(x,2,5,7);r(x+1,3,3,5,suit);r(x+2,2,1,4,light);}
  }
  box(4,7,25,13,ink);box(6,5,21,17,ink);
  box(5,8,23,11,suit);box(7,6,19,15,suit);
  r(8,6,14,1,ice);r(7,19,19,1,shadow);
  if(helm){
    box(6,3,21,7,ink);box(7,4,19,5,suit);r(4,8,25,2,shadow);
    r(14,4,5,4,shadow);r(15,4,3,3,light);
  }
  box(7,10,19,9,glass);r(9,10,15,1,ink);
  r(8,12,1,4,"#326073");
  for(const x of [11,19]){
    if(blink){r(x,14,3,1,light);continue;}
    if(id===3||id===6){r(x,13,4,2,light);r(x===11?x:x+3,12,1,1,light);}
    else if(id===7){r(x,12,2,5,light);r(x-1,13,4,2,light);r(x,13,1,1,ice);}
    else {r(x,12,3,4,light);r(x,12,1,1,ice);}
  }
  r(15,16,3,1,shadow);
  if([0,1,3].includes(id)){
    for(const x of [2,27]){box(x,10,4,7,ink);r(x+1,11,2,5,shadow);}
    r(28,16,1,4);r(22,19,7,1);r(20,18,4,2);
  }
  if(id===2||id===9){
    for(const x of [9,18]){r(x,11,7,1,light);r(x,16,7,1,light);r(x,11,1,5,light);r(x+6,11,1,5,light);}
    r(15,12,3,1,light);
  }
  if(id===5){r(6,6,22,3,shadow);r(4,8,17,2,suit);r(13,5,5,2,ice);}
  if(id===8){r(8,16,16,3,shadow);r(11,17,10,1,ink);}
  ctx.restore();
  ctx.save();ctx.translate(0,-tap);
  if([1,2,5,6,9].includes(id)){
    box(20,21,10,10,ink);r(21,22,8,8,id===2?glass:ice);
    if(id===2){for(let i=0;i<3;i++)r(22+i*2,28-(i+frame%3)%4,1,1+(i+frame%3)%4,suit);}
    else{r(23,21,4,2,shadow);r(22,24,6,1,shadow);r(22,26,4,1,shadow);r(22,28,5,1,shadow);}
  }
  if(id===4){box(21,20,9,11,ink);r(22,21,7,9,ice);r(24,22,3,3,shadow);r(23,25,5,2,suit);r(23,28,5,1,ink);}
  if(id===8){box(21,21,10,8,ink);box(22,26,8,5,ink);r(24,30,4,2);r(22,22,8,5,suit);r(23,27,6,2,suit);r(25,28,2,2,suit);r(25,23,2,4,shadow);r(24,24,4,1,light);}
  if(id===7){r(25,20,3,7,light);r(23,22,7,3,light);r(26,22,1,2,ice);}
  if(id===3){box(23,20,7,11,ink);r(25,21,3,2,light);r(27,17,1,4);for(let j=0;j<3;j++)r(25,24+j*2,3,1,shadow);}
  ctx.restore();
  if(working)moveCrew(ctx,id,frame,color);
}
function sprite(role,mode=""){
  const index=roles4.indexOf(role);
  return `<span class="pixel pixel-${index} ${mode}"><canvas data-puppet="${index}" data-ink="${suitFor(role)}" width="132" height="140" aria-hidden="true"></canvas></span>`;
}
function drawCrew(frame=0){
  drawRooms(frame);
  document.querySelectorAll("canvas[data-puppet]").forEach(node=>{
    if(!node.getClientRects().length) return;
    const ctx=node.getContext("2d");
    ctx.clearRect(0,0,node.width,node.height);
    ctx.save();
    ctx.scale(4,4);
    const i=+node.dataset.puppet;
    const lively=node.closest(".performing,.pilot:hover,.pilot:focus-visible,.hello,.dispatch");
    puppet(ctx,i,frame,!!lively||!!node.closest(".pilot")&&(frame+i*7)%72<10,+node.dataset.ink);
    ctx.restore();
  });
}
let tick=0;
if(typeof window!=="undefined" && window.matchMedia){
  const still=window.matchMedia("(prefers-reduced-motion: reduce)");
  setInterval(()=>{
    if(!document.hidden&&!still.matches&&!document.body.classList.contains("paused"))drawCrew(++tick);
  },110);
}

