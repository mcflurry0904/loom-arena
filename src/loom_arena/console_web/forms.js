import { $, api, copy, count, date, demo, display, enc, esc, heading, human, icon, label,
  machine, paper, poll, prefix, query, slotsView, status, view } from "./shared.js";

const note = name => `<label>中文备注名<input required maxlength="128" name="name" value="${esc(name)}" placeholder="例如，周一午休刷卡"></label>`;
const start = "开始考试";
export function recordPage(r, cfg, signal) {
  view.innerHTML=heading("录真人标准卷","让手机和电脑连接同一局域网。每次手指抬起，电脑就能多看到一次动作。")+
  `<div class="split"><div class="panel">
    <h2>手机录制入口</h2><div id="entry"></div>
    <ol><li>点「探索卡片」或「私信聊天」，保持「真人基线」选项。</li>
    <li>像平时一样操作约 20 分钟，试试切图、看详情、打字和回删。只用虚构内容，按键会被保存。</li>
    <li>换场景会自动保存。最后在手机底部点「结束并保存」。</li></ol>
    </div><div><div class="panel"><h2>录制进度</h2><div id="live">准备中…</div></div>
    <form id="save" class="panel">${note(r.name)}
    <button class="primary" disabled>保存并设为默认标准卷</button>
    <button type="button" class="link" data-action="rename" data-id="${esc(r.run_id)}">只改名</button>
    </form></div></div>`;
  const path="/cloth/?"+query({run_id:r.run_id});
  const open=`<a class="button" target="_blank" rel="noopener" href="${esc(path)}">本机打开录制页 ${icon("open")}</a>`;
  if (cfg.hosts.length) {
    $("#entry").innerHTML=`<label>电脑的局域网地址<select id="host">${cfg.hosts.map(ip=>`<option>${esc(ip)}</option>`).join("")}</select></label>
      <img id="qr" alt="手机扫码进入这份标准卷"><div class="url" id="url"></div>
      <div class="tools"><button id="copy" type="button">${icon("copy")}复制链接</button>${open}</div>`;
    const update=()=>{
      const host=$("#host").value;
      $("#url").dataset.link=`http://${host}:${cfg.port}${path}`;
      $("#url").textContent=$("#url").dataset.link.split("?")[0]+"（含本卷编号）";
      $("#qr").src=prefix+"qr?"+query({host,run_id:r.run_id});
    };
    $("#host").onchange=update;
    $("#copy").onclick=()=>copy($("#url").dataset.link);
    update();
  } else {
    $("#entry").innerHTML=`<div class="warning">${cfg.local_only?
      `当前只允许本机访问。要扫码，请在可信网络用 <code>loom-arena serve --host 0.0.0.0 --port ${cfg.port}</code> 重启服务。工作区请开启局域网监听。`:
      "未找到局域网地址。请连接同一 Wi-Fi，刷新后再扫码。"}</div>${open}`;
  }
  let last={};
  poll(signal,()=>api("activity?"+query({run_id:r.run_id})),data=>{
    const n=count(data.slots);
    $("#live").innerHTML=`<div class="row">${data.online?status(data.online+" 台设备已连接","ok"):
      data.ended?status("手机已保存","ok"):status(data.sessions?"连接中断，已保存的动作仍在":"等待进入手机场景","wait")}
      <div><span class="big num">${n}</span> 次动作</div></div>${slotsView(data.slots,last)}
      <small>${n===0?"进入场景后，请试着滑动一次。":data.ended?"可以给这份标准卷起个好记的名字了。":"手机结束录制后，就能设为默认。多台手机请填不同槽位。"}</small>`;
    $("#save .primary").disabled=!n || !data.ended;
    last=data.slots;
  });
}

const modes = {
  capture:["旁路录制","只读虚拟舞台上已有的动作。适合 Weaver 正在运行时使用，不会向网关发指令。"],
  gateway:["虚拟机柜探针","内置探针会向空闲虚拟网关发送动作。请先停止 Weaver，避免同时控制机柜。"],
  sim_local:["离线模拟","在本机生成机器动作，不需要舞台或网关。模拟时间快于现实时间。"]
};
function options(list, selected) {
  return list.map(r=>`<option value="${esc(r.run_id)}" ${r.run_id===selected?"selected":""}>${paper(r)}</option>`).join("");
}
export function examPage(page, library, cfg, params) {
  const {runs}=library;
  const compare=page==="diff", analyze=page==="analyze", testing=!compare&&!analyze;
  const candidates=runs.filter(machine);
  const refs=runs.filter(r=>!machine(r)&&r.stroke_count);
  const first=compare?"前后对比":analyze?"重新阅卷":"给机器考试";
  const hint=compare?"用同一份参考卷、当前评分规则重新分析两次记录。":analyze?"选择参考卷，旧记录也能生成新体检单。":"选好参考卷和考试方式，结束后自动出体检单。";
  view.innerHTML=heading(first,hint,demo)+`<div class="split"><form class="panel" id="exam">
    ${testing?`<div class="tabs">${Object.entries(modes).map(([key,[title]])=>
      `<button type="button" data-mode="${key}">${title}</button>`).join("")}</div>`:""}
    <div id="fields"></div>
    <button class="primary" type="submit">${icon("play")}${compare?"开始对比":analyze?"生成报告":start}</button>
    </form><div class="panel mild" id="guide"></div></div>`;
  const select=params.get("candidate") || candidates[0]?.run_id;
  const setMode=mode=>{
    const live=mode==="capture"||mode==="gateway";
    const base=refs.filter(human), synthetic=live?[]:refs.filter(r=>!human(r));
    const valid=(base.length+synthetic.length)>0 && (testing||candidates.length>=(compare?2:1));
    const prior=$("#baseline")?.value||params.get("baseline")||library.default;
    const previous=candidates.find(r=>r.run_id!==select)?.run_id;
    document.querySelectorAll("[data-mode]").forEach(btn=>{
      btn.setAttribute("aria-pressed",btn.dataset.mode===mode);
      btn.onclick=()=>setMode(btn.dataset.mode);
    });
    $("#fields").innerHTML=`<input type="hidden" name="mode" value="${mode}">
      <label>参考卷<select name="baseline" id="baseline" required>
      ${base.length?`<optgroup label="真人标准卷">${options(base,prior)}</optgroup>`:""}
      ${synthetic.length?`<optgroup label="仅演示 · 合成参考卷">${options(synthetic,prior)}</optgroup>`:""}</select></label>
      ${base.length?"":`<p>还没有录好真人标准卷。<a href="#record">现在录一份</a></p>`}
      <div id="source"></div>
      ${testing?note(modes[mode][0]+" "+date(Date.now())):
        `${compare?`<label>改动前<select name="previous" required>${options(candidates,previous)}</select></label>`:""}
        <label>${compare?"改动后":"机器考卷"}<select name="candidate" required>${options(candidates,select)}</select></label>
        ${candidates.length<(compare?2:1)?'<p class="warning">机器考卷数量不够，请先考试或试跑离线示例。</p>':""}`}
      ${mode==="capture"?`<label>录制时长（秒）<input type="number" required name="duration" min="1" max="3600" value="60"></label>`:
      testing?`<label>动作策略<select name="strategy"><option value="naive_round_robin">顺序轮换 · 每台做一次</option>
        <option value="burst_randomized">分段轮换 · 连做几次再换机</option></select></label>
        <label>每台手机的动作数<input type="number" required name="actions" min="1" max="500" value="${Math.min(cfg.actions,500)}"></label>
        <p>本次使用 ${cfg.slots.length} 个槽位，共 <strong class="num" id="total"></strong> 次动作。</p><br>`:""}
        ${mode==="gateway"?'<label><input type="checkbox" required>我已确认虚拟机柜空闲，允许发送测试动作</label>':""}`;
    $("#exam .primary").disabled=!valid;
    const update=()=>{
      const r=refs.find(r=>r.run_id===$("#baseline").value);
      $("#source").innerHTML=r&&!human(r)?'<p class="warning">这份参考卷由程序生成，仅供演示。</p>':
        r&&r.stroke_count<20?'<p class="warning">参考动作较少。综合模型至少需要 20 次有效参考滑动。</p>':"";
    };
    $("#baseline").onchange=update;
    update();
    const actions=$("[name=actions]");
    if (actions) {
      actions.oninput=()=>$("#total").textContent=Number(actions.value)*cfg.slots.length;
      actions.oninput();
    }
    $("#guide").innerHTML=testing?`<h2>${modes[mode][0]}</h2><p>${modes[mode][1]}</p>
      <p>${mode==="capture"?"自动发现所有槽位。请确认舞台正在收到触控。页面事件由槽位与场景比例推算。":
        "建议每台至少 24 次。样本太少，部分检查会跳过。虚拟探针会等待每个动作的触控回执。"}</p>
      <div id="readiness"></div>`:`<h2>怎么读分数</h2><p>暴露风险分越低，整体偏差越小。缺失项目不算零分。比较时尽量用相同场景、设备数和录制时长。</p>
      <p>相差至少 3 分会标记为上升或下降。重新阅卷会更新该组合的报告。</p>`;
    if(live) {
      const el=$("#readiness");
      el.innerHTML="<p>正在检查舞台和网关…</p>";
      api("environment").then(e=>{
        el.innerHTML=`<p>${e.stage.length?status("舞台在线 · "+e.stage.length+" 台","ok"):status("请先启动虚拟舞台","wait")}</p>
          ${mode==="gateway"?`<p>${e.gateway==="ready"?status("虚拟网关空闲","ok"):status("请确认虚拟网关已启动且空闲","wait")}</p>`:""}<a href="#home">回总览查看启动方法</a>`;
      }).catch(()=>el.textContent="暂时无法检查，请回总览重试。");
    }
  };
  setMode(testing?(params.has("baseline")?"sim_local":cfg.mode):page);
}

export function progressPage(signal, id, slotCount) {
  view.innerHTML=heading("考试进度","可以离开这个页面，回到考场总览能继续查看。")+
    `<div class="panel" id="progress">
      <div class="row"><h2 id="phase" aria-live="polite">正在准备…</h2><strong class="num" id="timing"></strong></div>
      <progress aria-label="完成进度" value="0" hidden></progress>
      <p id="detail"></p><div id="activity"></div>
      <button id="stop" hidden>提前结束并评分</button>
    </div>`;
  const meter=$("#progress progress"), stop=$("#stop"), activity=$("#activity");
  stop.onclick=async()=>{
    stop.disabled=true;
    try { await api("jobs/"+enc(id)+"/stop","POST"); }
    catch {stop.disabled=false;}
  };
  const update=(el,text)=>{if(el.textContent!==text) el.textContent=text;};
  let last={}, lastView="";
  poll(signal,()=>api("jobs"),job=>{
    if(!job.id||job.id!==id){location.hash="home";return;}
    if(job.phase==="done"){
      const {candidate,baseline,previous}=job;
      location.replace("#report?"+query({candidate,baseline,...(previous?{previous}:{})}));
      return;
    }
    if(job.error){
      if(meter.isConnected) $("#progress").innerHTML=`<p class="warning">${esc(job.error)}</p><a href="#library">回考卷库</a>`;
      return;
    }
    const running=job.phase==="running", grading=job.phase==="grading", demo=job.mode==="demo";
    const slots=job.slots||{}, n=count(slots), elapsed=job.elapsed||0;
    // 槽位逐个连上时，整场考试的动作目标不变。离线示例按完成的策略数计进度。
    const total=demo?2:job.duration||slotCount*job.target;
    const done=demo?Number(!!job.previous):job.duration?elapsed:n;
    // 保留同一个节点。准备和评分没有可测的进度，去掉 value 会让浏览器反复播放扫动动画。
    const show=running&&total>0;
    if(show){
      if(meter.max!==total) meter.max=total;
      const value=Math.min(total,done);
      if(meter.value!==value) meter.value=value;
    }
    meter.toggleAttribute("hidden",!show);
    stop.toggleAttribute("hidden",job.mode!=="capture"||!running);
    const left=job.duration?Math.max(0,Math.ceil(job.duration-elapsed)):0;
    const remaining=total>n&&n&&job.mode==="gateway"?Math.ceil(elapsed*(total-n)/n):0;
    update($("#timing"),!running?"":job.duration?`剩余 ${left} 秒`:remaining?`预计还需 ${remaining} 秒`:"");
    update($("#phase"),grading?"正在评分":!running?"准备数据和连接":
      demo?`正在模拟第 ${done+1} 种策略（共 2 种）`:"正在记录动作");
    const countText=job.target&&!demo?`${n} / ${total} 次触控`:`${n} 次触控`;
    update($("#detail"),grading?`${n?countText+"　":""}正在核对四项结果，评分结束后会自动打开报告。`:!running?"":
      `${countText}　${n?"蓝色表示新增动作的槽位。":"等待首个动作，未抬手的触控不计数。"}`);
    const nextView=slotsView(slots,last);
    if(nextView!==lastView) activity.innerHTML=nextView;
    lastView=nextView;
    last=slots;
  },650);
}
