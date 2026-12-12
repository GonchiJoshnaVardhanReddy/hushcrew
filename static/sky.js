"use strict";

// The control room is drawn in a 240 × 136 world. The sky, water and crew
// have separate clocks so the whole scene can pause on a meaningful frame.
const roleMoves=["Route a handoff","Sort the queue","Plot the timeline","Send an update","Stamp a record","File a record","Check the evidence","Map AI oversight","Raise the shield","Turn the page"];
const roles4=["chief","triage","analyst","lead","access","evidence","quality","ai","blue","policy"];
const swatches=["Lime","Ice","Lilac","Apricot","Mint","Gold","Iris","Pink","Blue","Coral"];
function room(role="chief",color=null,wide=false){
  const id=Math.max(0,roles4.indexOf(role));
  return `<div class="lookout ${wide?"wide":""}"><canvas class="city" width="720" height="408" data-role="${id}" data-ink="${color??id}" aria-label="${roleMoves[id]} · animated character preview"></canvas>
    <button class="replay" type="button" data-act="emote" title="Play this role’s animation">${icon("Zap",14)} Preview · ${roleMoves[id]}</button></div>`;
}
function world(c,id,ink,t,doing=false){
  const r=(x,y,w,h,col)=>{c.fillStyle=col;c.fillRect(Math.round(x),Math.round(y),w,h);};
  const star=(x,y,col)=>{r(x-1,y,3,1,col);r(x,y-1,1,3,col);};
  const rnd=n=>{const m=Math.sin(n*99.159)*31414.91;return m-Math.floor(m);};
  const [suit,mid,light]=uniforms[ink], night="#101635",steel="#273255",edge="#57659b",glow="#7df7f1";
  const clouds=(x,y,w,color)=>{r(x,y,w,2,color);r(x+5,y-2,Math.floor(w*.6),3,color);r(x+9,y-4,8,3,color);};
  const sky=["#141b49","#1b2459","#222d6c","#27387f","#414090","#604c9d","#7854a4","#a061ab","#cb76ad","#ef8faf","#ffa990","#ffc688"];
  for(let i=0;i<sky.length;i++)r(0,i*6,240,6,sky[i]);
  for(let i=0;i<49;i++){
    const x=rnd(i+1)*240,y=1+rnd(412+i)*38;
    if((t+i*13)%65<3)star(x,y,"#fff3c3");
    else r(x,y,1,1,i%3?"#8795d0":"#f9dca9");
  }
  const moon=(x,y,radius,col)=>{
    for(let d=-radius;d<=radius;d++){
      const w=Math.round(Math.sqrt(radius*radius-d*d));r(x-w,y+d,w*2+1,1,col);
    }
  };
  moon(181,30,21,"#ffffff0c");moon(181,30,17,"#ffc197");moon(181,29,16,"#ffe8b4");
  r(178,17,7,1,"#ffda9e");r(185,21,5,2,"#ffda9e");r(187,23,3,1,"#ffda9e");
  for(let i=0;i<10;i++){
    const x=((i*71+Math.floor(t/(i%3+4)))%316)-60;
    clouds(x,15+(i*17)%37,18+i*3,i%2?"#574a9a":"#9362ab");
  }
  // Three depths of skyline, including windows and rooftop beacons.
  for(let layer=0;layer<3;layer++){
    let x=-4;
    for(let j=0;x<240;j++){
      const n=30*layer+j,w=5+Math.floor(rnd(n+4)*10),h=9+Math.floor(rnd(n+28)*24)-layer*2,top=77-h;
      const col=["#7c568f","#41457b","#242f61"][layer];
      r(x,top,w,h,col); r(x,top,1,h,["#ba7da3","#95669d","#566098"][layer]);
      if(n%3===0){r(x+2,top-3,3,3,col);r(x+4,top-8,1,8,col);r(x+4,top-8,1,1,(t+n)%19<9?"#ffc073":"#cb5d93");}
      if(layer>0)for(let u=2;u<w-1;u+=3)for(let v=top+2;v<76;v+=4)
        if(rnd(n*11+u*17+v)>.48)r(x+u,v,2,1,(u+v+n)%4?"#7981b9":"#ffb477");
      x+=w+1;
    }
  }
  r(0,77,240,22,"#303e71");r(0,77,240,1,"#6476bb");
  for(let i=0;i<106;i++){
    const x=(rnd(i+196)*240+t/(i%4+3))%240;
    r(x,78+i%18,1+i%6,1,x>160&&x<201&&i%2?"#ea93a0":"#5369a2");
  }
  const flight=(t*1.2)%285-26;
  r(flight,31,13,2,night);r(flight+3,29,6,2,steel);r(flight+6,29,3,1,glow);
  r(flight-5,32,5,1,"#ffb278");r(flight+13,31,1,1,"#fff7ae");
  // Window supports and the lower deck.
  for(const x of [9,72,207,231]){
    r(x-2,0,5,96,night);r(x-2,0,1,96,edge);r(x+1,0,1,96,"#303960");
    r(x-3,66,7,9,steel);r(x-2,68,5,1,glow);
  }
  r(0,0,240,5,night);r(0,5,240,1,steel);r(0,89,240,4,night);r(0,90,240,1,edge);
  r(0,96,240,40,"#252c54");r(0,97,240,3,"#485480");
  for(let i=0;i<6;i++)r(0,101+i*7,240,1,night);
  for(let i=-4;i<=4;i++)for(let y=0;y<36;y++)r(120+i*(26+y*.25),100+y,2,1,night);
  // Hanging ivy, hot drink and banks of diagnostic displays.
  for(let j=0;j<6;j++){
    let x=[6,13,22,213,224,232][j],length=[24,33,14,10,22,35][j];
    r(x,4,1,length,"#142d44");
    for(let y=6;y<length+3;y+=4){
      const sign=(y+j)%3?1:-1,dx=x+(sign>0?0:-4);
      r(dx,y,5,3,"#1c5460");r(dx+1,y+2,3,2,"#1c5460");r(dx,y,4,1,"#55af95");
    }
  }
  function consoleScreen(x,y,w,h,mode){
    r(x+Math.floor(w/2)-2,y+h,5,10,night);r(x,y,w,h,night);r(x+2,y+2,w-4,h-4,"#12304e");
    r(x+2,y+2,w-4,1,mode?suit:"#71d5ee");r(x+4,y+5,5,1,"#8cead6");
    for(let k=0;k<6;k++){
      let bar=3+Math.round((Math.sin(t*.35+k*8)+1)*(h-15)/2);
      if(mode){r(x+4+k*4,y+h-4-bar,3,bar,k%2?"#5290cd":glow);}
      else r(x+4,y+8+k*3,(k*17+Math.floor(t/3))%(w-12)+3,1,k%2?"#80b4db":"#cd8fe2");
    }
  }
  consoleScreen(24,59,39,29,0);consoleScreen(177,63,34,24,1);
  r(5,94,67,5,night);r(5,94,67,1,"#7891c2");r(164,94,71,5,night);r(164,94,71,1,"#7891c2");
  r(12,99,49,17,night);r(183,99,49,17,night);
  for(const x of [17,191])for(let j=0;j<3;j++){
    r(x,101+j*4,34,3,"#2c375f");r(x+4,102+j*4,17,1,edge);r(x+28,102+j*4,3,1,(t+j)%7<4?glow:"#f89a83");
  }
  r(215,86,9,8,"#ff9967");r(222,87,5,5,"#ff9967");r(223,88,3,3,"#722e55");r(216,86,7,1,"#ffdb92");
  for(let k=0;k<3;k++)r(217+(t+k)%3,83-((t+k*2)%7),2,1,"#ffe5d5");
  // Raised plinth with beveled sides and light strips.
  for(let j=0;j<=12;j++){
    const off=Math.min(12,j*2,(12-j)*2);
    r(81-off,107+j,78+2*off,8,night);r(81-off,106+j,78+2*off,2,"#6776b5");
  }
  r(81,118,78,1,suit);r(81,120,78,3,"#35416a");r(102,121,36,1,glow);
  r(88,110,64,3,"#233056");r(94,113,52,1,"#37416d");
  const bob=doing?Math.round(2*Math.sin(t*.6)):Math.round(Math.sin(t*.22));
  c.save();c.translate(87,45+bob);c.scale(2,2);puppet(c,id,t,doing,ink);c.restore();
  const pulse=(x,y,col)=>{r(x-1,y-4,3,9,col);r(x-4,y-1,9,3,col);r(x,y-1,1,3,"#ffffff");};
  if(doing){
    const x=143+Math.floor(t%18),y=48-Math.round(8*Math.sin(t*.34));
    pulse(x,y,light);star(78,59+Math.round(Math.cos(t*.5)*4),suit);
    for(let j=0;j<6;j++)r(81+j*15,115-((j*17+t)%16),1,2,suit);
  }
}
function suitFor(role){
  return state.agents?.find(p=>p.role===role&&p.active)?.persona?.color??roles4.indexOf(role);
}
function drawRooms(frame){
  document.querySelectorAll(".city").forEach(el=>{
    if(!el.getClientRects().length)return;
    const ctx=el.getContext("2d");
    ctx.save();ctx.scale(3,3);
    world(ctx,+el.dataset.role,+el.dataset.ink,frame,el.closest(".performing")!==null||+el.dataset.until>frame||frame%88<16);
    ctx.restore();
  });
}
function moveCrew(ctx,id,frame,color){
  const r=(x,y,w,h,col)=>{ctx.fillStyle=col;ctx.fillRect(x,y,w,h);};
  const [s,mid,l]=uniforms[color];
  const n=frame%12,b=Math.round(Math.sin(n*.53)*2),shine="#fff7c3",iodine="#183451";
  function mark(x,y){r(x,y,2,2,l);r(x+1,y+1,2,2,l);r(x+3,y,2,2,l);r(x+4,y-1,2,2,l);}
  switch(id){
    case 0: { // wave to the operator and pass a dispatch light
      const x=2+Math.abs(b);
      r(4,19+b,3,6,iodine);r(x,17+b,5,4,iodine);r(x+1,17+b,3,3,s);
      for(let i=0;i<3;i++)r(1+i*2,13+b+(i===1?-2:0),1,2,l);
      r(26+n%5,4+n%4,2,2,shine);break;
    }
    case 1:for(let j=0;j<3;j++){r(1+j,27-j*4-n%4,6,3,iodine);r(2+j,28-j*4-n%4,4,1,[s,l,"#fe8c8a"][j]);}break;
    case 2:r(8,9+n%9,17,1,l);for(let x=1;x<=5;x++)r(x,27-Math.abs((x+n)%7-3),1,1,s);break;
    case 3:for(let k=1;k<=1+n%3;k++){r(29-k*2,14-k,1,k+1,l);r(28-k*2,13-k,2,1,l);}break;
    case 4:r(21,19+Math.abs(b),7,2,iodine);r(23,17+Math.abs(b),3,3,mid);if(n>4)mark(21,26);break;
    case 5:r(2,22+b,6,6,shine);r(3,24+b,4,1,mid);r(1,26,8,4,mid);r(1,27,8,2,s);break;
    case 6:{const x=4+n%6;r(x,21,5,6,mid);r(x-1,22,7,4,mid);r(x,22,5,4,l);r(x-2,26,3,3,iodine);break;}
    case 7:for(let k=0;k<4;k++){const a=n*.53+k*1.57;r(15+Math.round(13*Math.sin(a)),14+Math.round(11*Math.cos(a)),2,2,k%2?l:shine);}break;
    case 8:for(let i=0;i<4;i++)r(18+i,18+i+b,14-i*2,1,i%2?s:l);break;
    case 9:{const x=3+Math.abs(b);r(1,21,10,7,iodine);r(2,22,8,5,shine);r(x,22,1,5,mid);r(x+1,23,2,1,mid);break;}
  }
}
