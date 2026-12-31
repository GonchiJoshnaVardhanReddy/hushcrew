"use strict";

// The horizon is decorative. All status text comes from the current workspace.
function horizon(){
  return `<svg class="horizon" viewBox="0 0 680 190" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
    <defs>
      <linearGradient id="water" x2="0" y2="1"><stop stop-color="#6abdb8"/><stop offset="1" stop-color="#176074"/></linearGradient>
      <linearGradient id="sky" x2="0" y2="1"><stop stop-color="#afdcd9"/><stop offset=".8" stop-color="#ffe4ba"/></linearGradient>
    </defs>
    <path fill="url(#sky)" d="M0 0h680v190H0z"/>
    <circle cx="405" cy="83" r="56" fill="#fff4cc" opacity=".36"/>
    <circle cx="405" cy="83" r="43" fill="#fff6d5"/>
    <g fill="#fff8df" opacity=".63"><path d="M223 70q10-10 27-9 11-21 37-9 13-2 23 7l44 5zM454 42q33-3 42-12 17-7 29 1l54 8zM599 78l81-17v18z"/></g>
    <path fill="#83bcb8" d="M0 124V84l146 5 61-22 55 16 30 1 60 20 59 7 51-14 20 1 70-24 62 10 66-22v70z"/>
    <path fill="#4f999d" d="M0 126V84l128-4 43 27 40-4 32-12 53 12 33 1 43 9 63 3 62-10 42-17 85 3 56-8v50z"/>
    <path fill="url(#water)" d="M0 118h680v72H0z"/>
    <g fill="none" stroke="#fff2c0" stroke-linecap="round">
      <path d="M365 119h80m-67 4h37m7 0h10m-65 4h31m7 0h41m-56 5h34m-52 4h32m10 0h12m-40 5h34m-22 6h10" opacity=".84" stroke-width="2"/>
      <path d="M230 138h90m-12-10h33m3 21h30m-97 6h55m-116 13h65m111-9h41m-73 9h26m51-28h32m-31 39h52m-176-3h41m93-52h35" opacity=".6"/>
    </g>
    <path fill="#225768" d="M0 111l152-8 21 7 45-2 23 7 52 4 22 9H0z"/>
    <path fill="#163e49" d="M430 165l22-8 13 1 25-16 12-2 10-15 14-5 22-10 30 2 36-14 66-10v102H366l16-8 25-1z"/>
    <path fill="#318078" d="M452 157l38-15 10-10 22-13 31-11 29 2 18-10 47-10 33-8v22l-26-3-34 16-25-2-43 8-39 18-15-1z"/>
    <path fill="#0d303c" d="M442 190l30-12 24-1 17-19 48-13 34-24 17 5 51-20 17 5v79z"/>
    <g fill="#103e45">${[610,626,639,647,657,672,680].map((x,i)=>`<path transform="translate(${x} ${102-i*2}) scale(${.48+i*.11})" d="M0-53l-6 22h3l-7 16h4L-12 0h24L6-15h4L3-31h3z"/>`).join("")}</g>
    <path fill="#fff1cb" d="M537 113l7-61h18l8 61zM569 111V94l13-11 14 11v14z"/>
    <path fill="#799b96" d="M554 113l1-61h7l8 61zM582 110V84l14 10v14z"/>
    <path fill="#d95939" d="M541 73h24l2 14h-28zM564 95l15-14h10l13 13zM540 40l13-10 14 10z"/>
    <g stroke="#123847" stroke-width="2" fill="#123847">
      <path d="M553 25v6M539 53h28v3h-28zM543 40h20v13h-20zM549 101h5v11h-5zM550 62v5m36 32v6"/>
      <path fill="#ffdc85" d="M546 41h14v11h-14z"/>
      <path d="M553 41v11M538 53v-5h5m21 0h5v5"/>
    </g>
    <path class="beam" fill="#fff7bf" opacity=".48" d="M546 44L343 13l7 52 196-16z"/>
    <g stroke="#153f4a" stroke-width="1.7" fill="none" stroke-linecap="round"><path d="M297 36q6-2 10 4 3-7 10-7m14 16q5-1 8 3 3-5 8-5m108 24q4-1 7 3 3-5 7-5"/></g>
  </svg>`;
}

function jumpResults(term){
  const words=term.trim().toLowerCase().split(/\s+/);
  const matches=text=>words.every(w=>text.toLowerCase().includes(w));
  const pages=availablePages().filter(([,label])=>matches(label)).map(([id,label])=>["nav",id,label,"Page"]);
  const records=state.cases.filter(c=>matches([caseNumber(c),c.title,c.owner,c.group,c.source,c.priority,agent(c.agent)?.name].join(" ")))
    .slice(0,8).map(c=>["case",c.id,c.title,caseNumber(c)]);
  const people=state.agents.filter(a=>a.active&&matches(a.name+" "+nameOf(a.role)))
    .map(a=>["agent",a.id,a.name,nameOf(a.role)]);
  return [...pages,...records,...people].map(([action,id,title,detail])=>
    `<button data-act="${action}" data-id="${safe(id)}"><strong>${safe(title)}</strong><small>${safe(detail)}</small></button>`
  ).join("")||"<p>No results. Try a shorter name or case ID.</p>";
}
function openJump(){
  dialog("Quick search",`<input id="jump-search" type="search" autocomplete="off" aria-label="Find a page, case or agent" placeholder="Find a page, case or agent">
    <div id="jump-results">${jumpResults("")}</div>`);
  const input=$("#jump-search");
  input.focus();
  input.addEventListener("input",()=>$("#jump-results").innerHTML=jumpResults(input.value));
  panel.querySelector(".dialog-body").addEventListener("keydown",e=>{
    const list=[input,...panel.querySelectorAll("#jump-results button")];
    if(e.key==="Enter"&&e.target===input&&!e.isComposing){e.preventDefault();list[1]?.click();}
    if(["ArrowDown","ArrowUp"].includes(e.key)){
      e.preventDefault();
      list[(list.indexOf(e.target)+(e.key==="ArrowDown"?1:-1)+list.length)%list.length].focus();
    }
  });
}
