let prefs=window.__LOOM_CLOTH_SETTINGS__;
window.addEventListener("cloth:settings",e=>prefs=e.detail);
export const emit=(event_type,payload)=>window.dispatchEvent(new CustomEvent("cloth:event",{detail:{event_type,payload}}));
export const $=id=>document.getElementById(id);
export const layout=await (await fetch(new URL("./layout.json",import.meta.url))).json();
export function place(el,id,box=layout[document.body.dataset.scene][id]){
  const [x,y,r,b]=box;
  el.dataset.targetId=id;
  Object.assign(el.style,{left:x*100+"%",top:y*100+"%",width:(r-x)*100+"%",height:(b-y)*100+"%"});
}
export function coords(el){
  const b=el.getBoundingClientRect();
  return [b.left,b.top,b.right,b.bottom];
}

// A small set of travel prints. The sun, ridgeline and palette change between photos.
export function landscape(i){
  const [sky,low,hill,land,sea,ink]=[
    ["#77c9df","#ffe5ba","#d88a69","#9a554e","#4aa9ae","#193e4b"],
    ["#afabeb","#ffccb7","#c58196","#6e668c","#737fb3","#313459"],
    ["#69baba","#f7ebb8","#8ab69c","#417e74","#4b9e92","#154452"],
    ["#f59575","#ffe1ab","#ce745f","#9e5043","#bd6c50","#542f45"],
    ["#84b4ed","#fbebdf","#859cc2","#486598","#387cad","#183952"]
  ][i%5];
  const x=246-(i*97)%160,peak=80+i*47%225;
  return `<svg viewBox="0 0 360 560" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
  <defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="${sky}"/><stop offset="1" stop-color="${low}"/></linearGradient></defs>
  <path fill="url(#sky)" d="M0 0H360V345H0Z"/><circle cx="${x}" cy="151" r="58" fill="#fff3ce"/>
  <path fill="white" opacity=".56" d="M-20 117q42-16 63-10q41-26 74 0l66 8zM240 73q42-24 86-6l55 6Z"/>
  <path d="M73 168q10-2 16 6q4-10 17-10M101 144q6 0 10 4q4-7 10-7" fill="none" stroke="${ink}" stroke-width="2"/>
  <path fill="${hill}" d="M0 280L${peak} 179l62 56 34-14 138 91H0Z"/>
  <path fill="${land}" d="M0 181Q100 204 131 271L210 306H0ZM360 207Q255 248 255 278L185 306H360Z"/>
  <path fill="${sea}" d="M0 299H360V560H0Z"/>
  <path stroke="#fff5cc" opacity=".8" d="M16 318h86m-55 7h132m45-13h54m-100 27h114m-219 16h55m36 0h22"/>
  <path fill="#fff6de" d="M217 295l-18 28h18ZM220 299l12 24h-12Z"/><path fill="${ink}" d="M195 326h40l-6 6h-26Z"/>
  <path fill="${ink}" d="M0 393Q99 333 213 412L360 355V560H0Z"/>
  <g transform="translate(${i%2?260:105} 317)"><path stroke="#1a2f40" stroke-width="9" d="M-7 47l-5 36m19-36l7 36"/>
  <path fill="#fc664f" d="M-21 57L-14 18Q0 4 14 18L21 57Z"/><rect fill="#8f3832" x="-11" y="21" width="22" height="28" rx="7"/>
  <circle r="14" fill="#332b32"/><path fill="#ffd17d" d="M-24-3l11-5q12-31 26 0L24-3Z"/></g></svg>`;
}

const overlay=document.createElement("aside");
overlay.hidden=true;
document.body.append(overlay);
prefs??=window.__LOOM_CLOTH_SETTINGS__??{enabled:true,default_probability:.12,types:Object.keys(layout.overlay)};

function popup(kind,interference_id){
  if(!overlay.hidden || !Object.hasOwn(layout.overlay,kind)) return;
  const slide=kind==="slide_captcha",promo=kind==="promo_popup";
  overlay.innerHTML='<section><h2></h2><p></p></section><button></button>';
  overlay.querySelector("h2").textContent=slide?"滑动验证":promo?"漫游会员":"互相喜欢";
  overlay.querySelector("p").textContent=slide?"向右拖到滑轨末端":promo?"解锁更多附近的人":"你们有共同的兴趣";
  const btn=overlay.querySelector("button");
  btn.textContent=slide?"›":promo?"×":"继续探索";
  btn.className=slide?"slider":"";
  place(btn,kind,layout.overlay[kind]);
  overlay.hidden=false;
  const started=performance.now();
  emit("interference.shown",{interference_id,kind,dismiss_bbox_px:coords(btn)});
  function done(success){
    emit("interference.dismissed",{interference_id,kind,reaction_ms:performance.now()-started,success});
    overlay.hidden=success;
  }
  if(!slide) btn.onclick=()=>done(true);
  else {
    let startX=null;
    const reset=()=>{startX=null;btn.style.setProperty("--x","0px")};
    btn.onpointerdown=e=>{
      const r=btn.getBoundingClientRect(),thumb=Math.min(r.height,r.width*.4);
      if(e.clientX<=r.left+Math.max(thumb*1.5,r.width*.35)){
        startX=e.clientX;
        btn.setPointerCapture(e.pointerId);
      }
    };
    btn.onpointermove=e=>{
      if(startX==null||!btn.hasPointerCapture(e.pointerId))return;
      const r=btn.getBoundingClientRect(),thumb=Math.min(r.height,r.width*.4);
      const travel=Math.max(1,r.width-thumb);
      btn.style.setProperty("--x",Math.min(travel,Math.max(0,e.clientX-startX))+"px");
    };
    btn.onpointerup=e=>{
      if(startX==null||!btn.hasPointerCapture(e.pointerId))return;
      const r=btn.getBoundingClientRect(),thumb=Math.min(r.height,r.width*.4);
      const travel=Math.max(1,r.width-thumb);
      const passed=(e.clientX-startX)/travel>=.88||e.clientX>=r.right-thumb*.65;
      reset();
      done(passed);
    };
    btn.onpointercancel=reset;
  }
}
window.addEventListener("cloth:inject",e=>popup(e.detail.kind,e.detail.interference_id));
let actions=0;
window.addEventListener("cloth:event",({detail})=>{
  if(!prefs.enabled || !["swipe.decision","chat.msg_sent","chat.key_press"].includes(detail.event_type))return;
  if(++actions>=6 && Math.random()<prefs.default_probability){
    actions=0;
    setTimeout(()=>popup(prefs.types[Math.floor(Math.random()*prefs.types.length)],"local_"+Date.now()),280);
  }
});
