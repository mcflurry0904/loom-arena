import {$,emit,layout,place,landscape} from "./shared.js";
const deck=$("deck"),profile=$("profile");
let i=0,photo=0,start,prev,latest,shown,card,busy=false;
place(deck,"card");
function paint(){
  $("art").innerHTML=landscape(i+photo);
  $("progress").innerHTML=Array.from({length:card.photos},(_,p)=>p===photo?"<i class=on></i>":"<i></i>").join("");
}
function show(){
  card=layout.cards[i%layout.cards.length];
  photo=0;
  profile.classList.remove("open");
  profile.querySelector("h1").innerHTML=card.name+" "+card.age+"<small>"+card.km+" km  ·  附近</small>";
  profile.querySelector("p").textContent=card.bio;
  $("tags").innerHTML=card.tags.map(tag=>"<span>"+tag+"</span>").join("");
  paint();
  deck.style.transition="none";
  deck.style.transform="";
  $("stamp").textContent="";
  busy=false;
  shown=performance.now();
  emit("card.shown",{card_id:String(i),bio_length:card.bio.length,photo_count:card.photos,tag_count:card.tags.length,complexity_score:card.complexity});
}
function decide(decision,trigger){
  if(busy)return;
  busy=true;
  emit("swipe.decision",{card_id:String(i),decision,trigger,dwell_before_decision_ms:performance.now()-shown,card_complexity:card.complexity});
  deck.style.transition="transform .24s ease-in";
  deck.style.transform=decision==="superlike"?"translateY(-110vh)":decision==="nope"?"translateX(-130vw) rotate(-20deg)":"translateX(130vw) rotate(20deg)";
  i++;
  setTimeout(show,250);
}
for(const action of ["nope","superlike","like"]){
  const btn=$("btn_"+action);
  place(btn,btn.id);
  btn.onclick=()=>decide(action,"button");
}
deck.onpointerdown=e=>{
  if(busy||!e.isPrimary)return;
  deck.setPointerCapture(e.pointerId);
  deck.style.transition="none";
  start=prev=latest=e;
};
deck.onpointermove=e=>{
  if(!start||e.pointerId!==start.pointerId)return;
  const dx=e.clientX-start.clientX;
  deck.style.transform="translateX("+dx+"px) rotate("+Math.max(-18,Math.min(18,dx/22))+"deg)";
  $("stamp").textContent=Math.abs(dx)<18?"":dx>0?"LIKE":"NOPE";
  $("stamp").style.color=dx>0?"#006837":"#b42138";
  if(e.timeStamp-prev.timeStamp>48)prev=latest;
  latest=e;
};
deck.onpointercancel=()=>{start=null;deck.style.transform="";$("stamp").textContent=""};
deck.onpointerup=e=>{
  if(!start||e.pointerId!==start.pointerId)return;
  const dx=e.clientX-start.clientX,dt=e.timeStamp-start.timeStamp;
  const v=(e.clientX-prev.clientX)/Math.max(1,e.timeStamp-prev.timeStamp);
  start=null;
  const card_id=String(i);
  if(Math.abs(dx)>=innerWidth*.24 || (Math.abs(dx)>8 && Math.abs(v)>.65))return decide(dx>0?"like":"nope","drag");
  deck.style.transition="transform .35s cubic-bezier(.2,1.6,.4,1)";
  deck.onpointercancel();
  if(Math.abs(dx)>=12 || dt>500)emit("swipe.rebound",{card_id,drag_distance_px:Math.abs(dx)});
  else if(e.clientY>=innerHeight*.62||profile.classList.contains("open")){
    emit("card.detail_toggle",{card_id,expanded:profile.classList.toggle("open")});
  }else if(Math.abs(e.clientX/innerWidth-.5)>.05){
    const next=e.clientX>innerWidth/2;
    photo=(photo+(next?1:-1)+card.photos)%card.photos;
    paint();
    emit("card.photo_switch",{card_id,photo_index:photo,direction:next?"next":"prev"});
  }
};
show();
