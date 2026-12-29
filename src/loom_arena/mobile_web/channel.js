// Keep transport independent of both the puppet canvas and the cloth scenes.
const query = new URLSearchParams(location.search);
const slot = query.get("slot_id") || "phone_01";
const paths = {mobile:"/mobile",puppet:"/puppet/",cloth:"/cloth/",swipe:"/cloth/swipe",chat:"/cloth/chat"};
let socket, leaving=false, synced=false, reconnect;
const now=()=>performance.timeOrigin+performance.now();

export async function navigate(mode, runId) {
  if (!Object.hasOwn(paths,mode) || leaving) return;
  if (window.loomFinish && await window.loomFinish()===false) return;
  leaving=true;
  const recorded=new URLSearchParams(location.search).get("run_id");
  if(recorded)query.set("run_id",recorded);
  query.set("slot_id",slot);
  query.delete("scene");
  if(runId){query.set("run_id",runId);query.set("role","human_baseline");}
  socket?.close();
  location.assign(paths[mode]+"?"+query);
}

export function send(msg){
  if(synced && socket?.readyState===1) socket.send(JSON.stringify(msg));
}

export function connect(mode, receive){
  function open(){
    if(leaving || socket?.readyState===1 || socket?.readyState===0)return;
    const ws=socket=new WebSocket((location.protocol==="https:"?"wss:":"ws:")+"//"+location.host+"/ws/mobile");
    ws.onopen=()=>ws.send(JSON.stringify({type:"hello",mode,slot_id:slot,
      width:innerWidth,height:innerHeight,dpr:devicePixelRatio,run_id:query.get("run_id")||""}));
    ws.onmessage=e=>{
      const b=now(), msg=JSON.parse(e.data);
      if(msg.type==="sync_ping"){
        ws.send(JSON.stringify({type:"sync_pong",seq:msg.seq,b,c:now()}));return;
      }
      if(msg.type==="sync_ready")synced=true;
      if(msg.type==="switch_mode"){navigate(msg.mode,msg.run_id);return;}
      receive(msg);
    };
    ws.onclose=e=>{
      synced=false;
      if(leaving)return;
      receive({type:"offline",detail:e.reason||"连接中断，正在重连"});
      if(e.code!==1008)reconnect=setTimeout(open,1400);
    };
  }
  addEventListener("pagehide",()=>{leaving=true;clearTimeout(reconnect);socket?.close()});
  addEventListener("pageshow",e=>{if(e.persisted){leaving=false;open()}});
  if(mode==="puppet"){
    const initial=[innerWidth,innerHeight];
    addEventListener("resize",()=>{
      if(initial[0]!==innerWidth||initial[1]!==innerHeight){
        leaving=true;
        socket?.close();
        location.reload();
      }
    });
  }
  open();
}
