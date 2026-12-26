import {$,emit,layout,place,coords,landscape} from "./shared.js";
const input=$("input"),list=$("messages"),keys=$("keys");
$("avatar").innerHTML=landscape(0);
let incoming,received,focused,previous,backspaces=0,index=0,upper=false;
function append(text,mine=false){
  const bubble=document.createElement("p");
  bubble.textContent=text;
  if(mine)bubble.className="mine";
  list.append(bubble);
  list.scrollTop=list.scrollHeight;
}
function receive(){
  incoming=layout.replies[index%layout.replies.length];
  append(incoming);
  received=performance.now();
  $("online").textContent="在线";
  emit("chat.msg_received",{msg_id:"in"+index++,char_count:incoming.length,is_question:incoming.endsWith("？")});
}
function focus(){
  if(focused!=null)return;
  focused=performance.now();
  emit("chat.input_focus",{read_latency_ms:received==null?null:focused-received});
}
function send(){
  if(!input.value.trim())return;
  append(input.value,true);
  emit("chat.msg_sent",{msg_id:"out"+Date.now(),char_count:[...input.value].length,compose_duration_ms:performance.now()-(focused??performance.now()),backspace_count:backspaces,reply_to_char_count:incoming?.length??null});
  input.value="";
  focused=previous=null;
  backspaces=0;
  $("online").textContent="正在输入…";
  setTimeout(receive,1200+(index-1)*733%2601);
}
function record(key,down,btn){
  focus();
  const up=performance.now(),box=btn?coords(btn):null;
  const xy=box?[(box[0]+box[2])/2,(box[1]+box[3])/2]:null;
  if(key==="backspace")backspaces++;
  emit("chat.key_press",{key,is_backspace:key==="backspace",key_center_px:xy,hold_ms:down==null?null:up-down,
    flight_ms:previous&&down!=null?down-previous.up:null,
    prev_key_dist_px:previous?.xy&&xy?Math.hypot(xy[0]-previous.xy[0],xy[1]-previous.xy[1]):null,target_bbox_px:box});
  previous={up,xy};
}
function mode(){
  input.readOnly=!input.readOnly;
  keys.hidden=!input.readOnly;
  $("mode").textContent=input.readOnly?"系统键盘":"内置键盘";
  if(!input.readOnly)input.focus();
  else input.blur();
}
$("mode").onclick=mode;
input.onfocus=focus;
input.onclick=focus;
let downTime;
input.onkeydown=e=>{downTime=performance.now();if(e.key==="Enter"&&!e.isComposing)send()};
input.oninput=e=>{record(e.inputType.startsWith("delete")?"backspace":e.data||"input",downTime);downTime=null};
$("btn_send").onclick=send;
for(const id in layout.chat_dm){
  if($(id)){place($(id),id);continue}
  const btn=document.createElement("button");
  btn.id=id;
  const key=id.replace("key_","");
  const quick=id.startsWith("quick_");
  const label=quick?layout.quick[Number(id.at(-1))-1]:({backspace:"⌫",space:"空格",shift:"⇧",mode:"系统",enter:"发送"})[key]||key;
  btn.textContent=label;
  btn.className=quick?"quick":key.length===1?"letter":"special";
  const downs=new Map();
  btn.onpointerdown=e=>{
    if(e.button!==0)return;
    downs.set(e.pointerId,performance.now());
    focus();
  };
  btn.onpointercancel=btn.onlostpointercapture=e=>downs.delete(e.pointerId);
  // A second finger need not generate a compatibility click.
  btn.onpointerup=e=>{
    const down=downs.get(e.pointerId);
    if(down==null)return;
    downs.delete(e.pointerId);
    press(down);
  };
  btn.onclick=e=>{if(e.detail===0)press(null)}; // keyboard / assistive activation
  function press(down){
    if(key==="shift"){upper=!upper;keys.classList.toggle("upper",upper);return}
    if(key==="mode")return mode();
    if(key==="enter")return send();
    record(key,down,btn);
    if(key==="backspace")input.value=[...input.value].slice(0,-1).join("");
    else input.value+=key==="space"?" ":upper?label.toUpperCase():label;
    input.scrollLeft=input.scrollWidth;
  }
  keys.append(btn);
  place(btn,id);
}
let y;
list.onpointerdown=e=>{y=e.clientY;list.setPointerCapture(e.pointerId)};
list.onpointermove=e=>{if(y!=null){list.scrollTop+=y-e.clientY;y=e.clientY}};
list.onpointerup=list.onpointercancel=()=>y=null;
let last=0;
list.onscroll=()=>{if(y!=null)emit("chat.scroll",{delta_y_px:list.scrollTop-last});last=list.scrollTop};
append("今天路过河边，发现一条开满花的小路。");
append("听起来很适合散步！",true);
append("还有一家新开的咖啡店 ☕");
append("下次一起去吧",true);
receive();
