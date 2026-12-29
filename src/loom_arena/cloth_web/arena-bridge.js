// Optional recorder. Geometry and pointer positions use CSS pixels on the web.
((script)=>{
  function install(){
    const params=new URLSearchParams(location.search);
    const cfg={...Object.fromEntries(params),...window.LOOM_ARENA_CONFIG};
    const base=(cfg.api_base||new URL(script.src).origin).replace(/\/$/,"");
    const role=cfg.role||cfg.session_type||"human_baseline";
    const scene=cfg.scene||document.body.dataset.scene;
    const builtIn=document.body.dataset.scene && location.pathname.startsWith("/cloth/");
    const path="/api/v1/", queue=[], pointers=new Map();
    let sid,offset=0,count=0,ws,writing,stopped=false,ending=false;
    const epoch=t=>t>1e12?t:performance.timeOrigin+t;
    const bar=document.createElement("div");
    bar.dataset.recorder="";
    bar.style.cssText="position:fixed;bottom:0;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:8px;border-radius:15px 15px 0 0;background:#fff;box-shadow:0 0 8px #1720331a;padding:2px 10px;z-index:10;white-space:nowrap;font:11px/1.4 system-ui;color:#465068";
    bar.innerHTML='<span>同步中…</span><button style="padding:2px 8px;background:#f2f4f6;color:#222" disabled>结束并保存</button>';
    document.body.append(bar);
    const status=bar.firstChild,end=bar.lastChild;
    function update(){
      const live=ws?.readyState===1;
      status.style.color=live?"#087657":"#9c5410";
      status.textContent=(live?"● ":"○ ")+(role==="human_baseline"?"HUMAN":"CANDIDATE")+" · "+sid.slice(-8)+" · "+count;
      status.title=sid;
    }
    async function request(route,data){
      const resp=await fetch(base+path+route,data?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data),keepalive:true}:{cache:"no-store"});
      if(!resp.ok)throw Error(route+" ("+resp.status+")");
      return resp.json();
    }
    function add(type,data){
      if(stopped||ending)return;
      queue.push([type,data]);
      if(queue.length>=20)flush();
    }
    async function drain(){
      while(queue.length){
        const next=queue.slice(0,40),body={touch_points:[],ui_events:[]};
        for(const [kind,row] of next)body[kind].push({...row,session_id:sid,ts_ms:row.ts_ms+offset});
        const ack=await request("ingest/batch",body);
        queue.splice(0,next.length);
        count+=ack.strokes;
        if(builtIn)window.dispatchEvent(new CustomEvent("loom:recorded",{detail:body}));
        update();
      }
    }
    function flush(){
      if(!sid||stopped)return;
      if(!writing&&queue.length)writing=drain().catch(()=>{status.textContent="暂未保存，重试中…"}).finally(()=>writing=null);
      return writing;
    }
    function target(el){
      const node=el?.closest?.("[data-target-id]");
      if(!node)return {};
      const r=node.getBoundingClientRect();
      return {target_id:node.dataset.targetId,target_bbox_px:[r.left,r.top,r.right,r.bottom]};
    }
    // cloth:event can fire inside pointerup (after capture), or a later click.
    // Only use the dispatching event while its DOM dispatch is still in progress.
    let interaction;
    function interactionTarget(detail){
      const id=detail.pointer_id??detail.pointerId??detail.payload?.pointer_id??detail.payload?.pointerId;
      if(pointers.has(id))return pointers.get(id).hit;
      if(interaction?.event.eventPhase&&(id==null||id===interaction.event.pointerId))return interaction.hit;
      if(id==null&&pointers.size===1)return pointers.values().next().value.hit;
      return {};
    }
    window.addEventListener("click",e=>{interaction={event:e,hit:target(e.target)}},true);
    for(const action of ["down","move","up","cancel"]){
      window.addEventListener("pointer"+action,e=>{
        if(action==="down"){
          if(e.target.closest?.("[data-recorder]"))return;
          // Anchor each pointer to the same clock as UI events. Retain the
          // sample deltas, including coalesced events, regardless of timestamp origin.
          pointers.set(e.pointerId,{hit:target(e.target),at:epoch(performance.now()),stamp:e.timeStamp});
        }
        const pointer=pointers.get(e.pointerId);
        if(!pointer)return;
        interaction={event:e,hit:pointer.hit};
        if(!cfg.native_only){
          const all=action==="move"?e.getCoalescedEvents?.():null;
          for(const p of all?.length?all:[e])add("touch_points",{action,pointer_id:e.pointerId,x_px:p.clientX,y_px:p.clientY,
            ts_ms:pointer.at+(p.timeStamp-pointer.stamp),pressure:p.pressure,...pointer.hit});
        }
        if(action==="up"||action==="cancel")pointers.delete(e.pointerId);
      },{capture:true,passive:true});
    }
    const excluded=new Set();
    window.__LOOM_NATIVE_TOUCH__=p=>{
      const id=p.pointer_id??p.pointerId??-1;
      const hit=document.elementFromPoint(p.x_px??p.x,p.y_px??p.y);
      if(p.action==="down"){
        excluded.delete(id);
        if(hit?.closest("[data-recorder]"))excluded.add(id);
      }
      if(excluded.has(id)){
        if(p.action==="up"||p.action==="cancel")excluded.delete(id);
        return;
      }
      add("touch_points",{
        pointer_id:id,action:p.action,x_px:p.x_px??p.x,y_px:p.y_px??p.y,
        ts_ms:epoch(p.ts_ms??performance.now()),touch_major:p.touchMajor??p.touch_major,
        touch_minor:p.touchMinor??p.touch_minor,pressure:p.pressure,...target(hit)
      });
    };
    window.addEventListener("cloth:event",({detail})=>{
      const interactive=/^(chat\.key_press|chat\.input_focus|chat\.msg_sent|swipe\.|card\.photo|card\.detail|interference\.dismissed)/.test(detail.event_type);
      add("ui_events",{schema:"arena.event.v1",event_type:detail.event_type,ts_ms:epoch(performance.now()),
        payload:{...(interactive?interactionTarget(detail):{}),...detail.payload}});
    });
    function connect(){
      ws=new WebSocket(base.replace(/^http/,"ws")+"/ws/cloth/"+encodeURIComponent(sid));
      ws.onopen=update;
      ws.onclose=()=>{if(!stopped){update();setTimeout(()=>{if(!stopped)connect()},2000)}};
      ws.onmessage=e=>{
        const data=JSON.parse(e.data);
        if(data.type==="interference.inject")window.dispatchEvent(new CustomEvent("cloth:inject",{detail:data}));
      };
    }
    async function start(){
      let best=Infinity;
      for(let i=0;i<5;i++){
        const a=epoch(performance.now()),pong=await request("clock/ping"),b=epoch(performance.now());
        if(b-a<best){offset=pong.server_ts_ms-(a+b)/2;best=b-a}
      }
      const settings=await request("ingest/scene");
      const configure=()=>{
        window.__LOOM_CLOTH_SETTINGS__=settings.interference;
        window.dispatchEvent(new CustomEvent("cloth:settings",{detail:settings.interference}));
      };
      configure();
      window.addEventListener("load",configure,{once:true});
      const run=cfg.run_id?{run_id:cfg.run_id}:await request("runs",{name:cfg.account_id||scene,role,
        baseline_source:role==="human_baseline"?"recorded_human":"gateway_probe"});
      const session=await request("sessions",{run_id:run.run_id,account_id:cfg.account_id||"phone",slot_id:cfg.slot_id||"phone_01",
        scene,device_kind:cfg.device_kind||"real_phone",screen_w:innerWidth,screen_h:innerHeight,
        started_at_ms:epoch(performance.now()) + offset,metadata:{role,offset_ms:offset,rtt_ms:best,dpr:devicePixelRatio}});
      sid=session.session_id;
      bar.dataset.sessionId=sid;
      bar.dataset.runId=run.run_id;
      params.set("run_id",run.run_id);
      // Keep the run ID in the address bar for a second device or a refresh.
      if(builtIn){
        history.replaceState(null,"",location.pathname+"?"+params+location.hash);
        window.dispatchEvent(new CustomEvent("loom:recording",{detail:{run_id:run.run_id}}));
      }
      end.disabled=false;
      connect();
      update();
      flush();
      const flushTimer=setInterval(flush,500);
      async function finish(href){
        if(stopped)return true;
        if(ending)return false;
        ending=true;
        end.disabled=true;
        try{
          await flush();
          if(queue.length)throw Error("尚有未保存的操作");
          await request("sessions/"+sid+"/end",{});
          stopped=true;
          clearInterval(flushTimer);
          ws.close();
          if(href)location.replace(href);
          else {
            status.textContent="已保存 "+count+" 次操作";
            end.textContent="返回";
            end.disabled=false;
            end.onclick=()=>location.href="/cloth/?"+params;
          }
          return true;
        }catch(err){status.textContent="保存失败，请重试";ending=false;end.disabled=false;return false}
      }
      end.onclick=()=>finish();
      for(const link of document.querySelectorAll('header a[href^="/cloth/"]')){
        params.delete("scene");
        link.onclick=e=>{e.preventDefault();finish(link.pathname+"?"+params)};
      }
      return finish;
    }
    document.addEventListener("visibilitychange",flush);
    window.addEventListener("pagehide",flush);
    const ready=start().catch(e=>{
      const needRun=e.message==="runs (403)"||e.message==="sessions (404)";
      status.textContent=needRun?"未录制，请在电脑建卷后扫码":"未录制 · "+e.message;
      end.textContent="返回";end.disabled=false;end.onclick=()=>location.href="/cloth/?"+params;
    });
    if(builtIn)window.loomFinish=async()=>{
      const finish=await ready;
      return finish?finish():true;
    };
  }
  if(document.body)install();
  else document.addEventListener("DOMContentLoaded",install,{once:true});
})(document.currentScript);
