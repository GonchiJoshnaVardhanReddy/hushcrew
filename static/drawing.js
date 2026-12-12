function robot(c, x, y, size, id) {
  c.save();
  c.translate(x,y);
  c.scale(size / 33, size / 35);
  puppet(c,id);
  c.restore();
}

function drawNetwork(canvas) {
  const c=canvas.getContext("2d"), mini=canvas.classList.contains("mini");
  c.scale(2,2);
  const center=mini?144:260;
  c.translate(center,center);
  if (mini) c.scale(.69,.69);
  const circle=(x,y,r,stroke,fill="")=>{
    c.beginPath(); c.arc(x,y,r,0,Math.PI*2);
    if (fill) {c.fillStyle=fill; c.fill();}
    c.strokeStyle=stroke; c.lineWidth=1; c.stroke();
  };
  const glow=c.createRadialGradient(0,0,10,0,0,243);
  glow.addColorStop(0,"#95ed8c32"); glow.addColorStop(1,"#95ed8c00");
  c.fillStyle=glow; c.fillRect(-250,-250,500,500);
  for (let r of [69,102,159,217]) {
    c.setLineDash(r===102?[2,5]:[]);
    circle(0,0,r,"#93d3bd4a");
  }
  c.setLineDash([]);
  for (let j=0;j<120;j++) {
    c.rotate(Math.PI/60);
    c.fillStyle=j%5?"#66958d71":"#b3dfca91";
    c.fillRect(0,225,1,j%5?3:8);
  }
  for(let [x,y,i] of [[-137,-81,1],[135,-83,5],[118,106,2],[-108,116,4]]) {
    c.strokeStyle="#91cdad91"; c.setLineDash([3,5]);
    c.beginPath(); c.moveTo(0,0); c.lineTo(x,y); c.stroke(); c.setLineDash([]);
    circle(x,y,34,"#9bdbba64","#1b3539");
    robot(c,x-20,y-20,40,i);
  }
  for(const [x,y] of [[-211,51],[23,158],[214,-36],[14,-216],[-66,-145]]) {
    circle(x,y,7,"#b0f86559"); circle(x,y,2,"#bdfe79","#bdfe79");
  }
  circle(0,0,60,"#c6fc6999","#183434");
  robot(c,-40,-40,80,0);
}

function paint() {
  drawCrew();
  document.querySelectorAll("canvas[data-bot]:not([data-ready])").forEach(c=>{
    robot(c.getContext("2d"),0,0,80,+c.dataset.bot);
    c.dataset.ready="1";
  });
  document.querySelectorAll("canvas.orbit:not([data-ready])").forEach(c=>{
    drawNetwork(c); c.dataset.ready="1";
  });
}
