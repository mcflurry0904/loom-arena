import { $, api, attempt, copy, count, date, demo, display, enc, esc, heading, human, icon, label,
  machine, paper, poll, prefix, query, slotsView, status, toast, view } from "./shared.js";

const note = name => `<label>中文备注名<input required maxlength="128" name="name" value="${esc(name)}" placeholder="例如，周一午休刷卡"></label>`;
const start = "开始考试";

const freshName = () => "手机录制 " + date(Date.now());
export function createHuman(name = freshName()) {
  return api("/api/v1/runs","POST",{name,role:"human_baseline",baseline_source:"recorded_human"});
}

export function mobileEntry(cfg, runId) {
  const params=runId?{run_id:runId}:{};
  const path="/mobile"+(runId?"?"+query(params):"");
  const hosts=cfg.hosts.length?cfg.hosts:["127.0.0.1"];
  $("#entry").innerHTML=`<img id="qr" alt="统一手机入口二维码" width="164" height="164">
    <div class="join-links">
    <label>连接地址<select id="host">${hosts.map(ip=>`<option>${esc(ip)}</option>`).join("")}</select></label>
    <div id="url" class="num"></div>
    ${cfg.hosts.length?"":`<p class="warning">${cfg.local_only?
      `当前仅供本机测试。局域网扫码请用 <code>loom-arena serve --host 0.0.0.0 --port ${cfg.port}</code> 重启服务。`:
      "未找到局域网地址，请连接同一 Wi-Fi 后刷新。"}</p>`}
    <div class="tools"><button id="copy" type="button">${icon("copy")}复制链接</button>
      <a class="button" target="_blank" rel="noopener" href="${esc(path)}">本机打开录制页 ${icon("open")}</a></div>
    </div>`;
  const update=()=>{
    const host=$("#host").value;
    $("#url").dataset.link=`http://${host}:${cfg.port}${path}`;
    $("#url").textContent=$("#url").dataset.link.split("?")[0]+(runId?"（含卷号）":"");
    $("#qr").src=prefix+"qr?"+query({host,...params});
  };
  $("#host").onchange=update;
  $("#copy").onclick=()=>copy($("#url").dataset.link);
  update();
}

function phoneRow(phone, runId) {
  const {slot_id:slot,mode,counts:c,step}=phone;
  const current=({mobile:"手机入口",puppet:"活体靶纸",cloth:"真人标准卷"})[mode];
  const target=runId||phone.run_id;
  const button=(dest,title)=>`<button type="button" data-remote="${dest}" data-slot="${esc(slot)}"
    data-run="${esc(target||"")}" ${mode===dest?"disabled":""}>${title}</button>`;
  const progress=mode==="cloth"?
    `<span class="phone-counts">${[["cards","刷卡",20],["swipes","有效滑动",20],["replies","回复",3],["interruptions","干扰",1]]
      .map(([key,name,min])=>`<span class="${c[key]>=min?"ok":""}">${name} ${c[key]||0}/${min}</span>`).join("")}</span>`:
    step?.step?`<p>${esc(step.exam)}　${step.step}/${step.total}　${esc(step.label)}</p>`:"";
  return `<div class="device"><div class="row"><strong class="num">${esc(slot)}</strong>${status(current,"ok")}</div>
    <small class="num">${phone.width} × ${phone.height}　RTT ${phone.rtt_ms.toFixed(1)} ms　同步 ${phone.rounds}/5</small>
    ${progress}
    <div class="tools">${button("puppet","活体靶纸") + button("swipe",target?"标准卷刷卡":"新建并刷卡") +
        button("chat",target?"标准卷聊天":"新建并聊天") + button("mobile","回入口")}</div></div>`;
}

export function connectPhones(signal, runId) {
  const list=$("#phones");
  let last;
  poll(signal,()=>api("phones"),phones=>{
    const hash=JSON.stringify(phones);
    if(hash===last)return;
    last=hash;
    $("#phone-total").textContent=phones.length+" 台在线";
    list.innerHTML=phones.length?phones.map(p=>phoneRow(p,runId)).join(""):
      `<p class="muted">等待手机连接。扫码后可从这里切换到活体靶纸、刷卡或聊天。</p>`;
  },800);
  list.onclick=e=>{
    const btn=e.target.closest("[data-remote]");
    if(!btn)return;
    const {slot,remote:mode,run}=btn.dataset;
    attempt(async()=>{
      btn.disabled=true;
      try {
        const recording=mode==="swipe"||mode==="chat";
        const id=recording?(run||(await createHuman()).run_id):undefined;
        await api("phones/"+enc(slot)+"/switch","POST",{mode,run_id:id});
        if(recording && id!==runId)location.hash="record?"+query({id});
        else toast("已发送切换指令");
      } finally {btn.disabled=false;}
    });
  };
}

export const phonePanel=`<section class="panel phone-panel">
    <div class="row"><h2>在线手机</h2><span class="num muted" id="phone-total">正在连接</span></div>
    <div id="phones"></div></section>`;

export function mlStatus(n) {
  return n>=20?status("滑动样本已满 "+n+"/20","ok"):status("有效滑动 "+n+"/20，还差 "+(20-n)+" 条","wait");
}

export function recordPage(r, cfg, signal, library) {
  const available=library.runs.filter(human);
  view.innerHTML=heading("真人标准卷","手机和电脑接入同一局域网。用同一个二维码连接靶纸和真人录制页。",
    `<button data-action="create" class="primary">${icon("plus")}新建真人标准卷</button>`)+
    `<div class="split"><div><section class="panel">
    <h2>手机录制入口</h2>
    ${available.length?`<label>当前标准卷<select id="choose-run"><option value="">仅连接手机</option>${options(available,r?.run_id)}</select></label>`:""}
    <div id="entry"></div>
    <ol><li>${r?"扫码后选择「真人标准卷录制」，或直接使用右侧遥控。":"新建或选择标准卷后扫码。也可以先连接手机，再用电脑新建并切换。"}</li>
    <li>按平时的习惯探索卡片、聊天。只用虚构内容，按键会被保存。</li>
    <li>切换场景时自动保存。交卷时点手机底部「结束并保存」。</li></ol>
    </section></div><div>${phonePanel}
    ${r?`<div class="panel"><h2>录制进度</h2><div id="live">准备中…</div></div>
    <form id="save" class="panel">${note(r.name)}
    <button class="primary" disabled>保存并设为默认标准卷</button>
    <button type="button" class="link" data-action="rename" data-id="${esc(r.run_id)}">只改名</button>
    </form>`:`<section class="panel mild"><h2>自然操作即可</h2>
    <p>至少 20 条有效滑动才能训练综合模型。有效拖拽持续至少 80 毫秒，且有 6 个不同时间点。手机清单只显示记录进展，可以随时保存。</p></section>`}
    </div></div>`;
  if($("#choose-run"))$("#choose-run").onchange=e=>{
    location.hash=e.target.value?"record?"+query({id:e.target.value}):"record";
  };
  mobileEntry(cfg,r?.run_id);
  connectPhones(signal,r?.run_id);
  if(!r)return;
  let last={};
  poll(signal,()=>api("activity?"+query({run_id:r.run_id})),data=>{
    const n=count(data.slots);
    $("#live").innerHTML=`<div class="row">${data.online?status(data.online+" 台设备已连接","ok"):
      data.ended?status("手机已保存","ok"):status(data.sessions?"连接中断，已保存的动作仍在":"等待进入手机场景","wait")}
      <div><span class="big num">${n}</span> 次动作</div></div>${slotsView(data.slots,last)}${mlStatus(data.valid_swipes)}
      <small>${n===0?"进入场景后，请试着滑动一次。":data.ended?"可以给这份标准卷起个好记的名字了。":"手机结束录制后，就能设为默认。多台手机请填不同槽位。"}</small>`;
    $("#save .primary").disabled=!n || !data.ended;
    last=data.slots;
  });
}

const modes = {
  capture:["Weaver 旁路直采","实战验收优先选真人标准卷，填写本机 Weaver 服务端口供核对。只读取已有动作，不向网关发指令。"],
  gateway:["虚拟机柜探针","内置探针会向空闲虚拟网关发送动作。请先停止 Weaver，避免同时控制机柜。"],
  sim_local:["离线模拟","在本机生成机器动作，不需要舞台或网关。模拟时间快于现实时间。"]
};
function options(list, selected) {
  return list.map(r=>`<option value="${esc(r.run_id)}" ${r.run_id===selected?"selected":""}>${paper(r)}</option>`).join("");
}

const auditId="adversarial_blind_audit";
const paperIcons={matrix_anti_mutex:"matrix",feed_scroll_audit:"feed",chat_typing_audit:"chat"};
const examOrder=["matrix_anti_mutex","feed_scroll_audit","chat_typing_audit",auditId];

function examChoices(exams){
  return `<section aria-label="选择审查项目" class="behavior-papers">${exams.map(p=>
    `<button type="button" class="behavior-paper" ${p.id===auditId?'id="self-audit"':`data-policy="${esc(p.id)}"`}>
      <span class="row">${icon(paperIcons[p.id]||"audit")}<small>${p.id===auditId?"本机离线":`建议 ${Math.ceil(p.seconds/60)} 分钟`}</small></span>
      <strong>${esc(p.title)}</strong><span>${esc(p.purpose)}</span>
      ${p.id===auditId?'<span class="audit-link">一键考官自检</span>':""}</button>`).join("")}
    </section><div id="audit-result" aria-live="polite" hidden></div>`;
}

function bindAudit(){
  const button=$("#self-audit"), box=$("#audit-result");
  button.onclick=async()=>{
    button.disabled=true;
    box.hidden=false;
    box.innerHTML=status("正在复核物理门禁和行为评分，请稍候…");
    try {
      const r=await api("self-audit","POST");
      const m=r.matrix;
      const source=r.holdout_source==="recorded_human"?"真人留出":"合成留出";
      box.innerHTML=`<div class="row"><h2>考官混淆矩阵</h2>
        <a class="label" href="#physical?rid=${enc(r.run_id)}">逐项成绩与依据 ${icon("next")}</a></div>
        <div class="audit-counts"><span class="${r.verdict==="PASS"?"ok":"danger"}"><b>${esc(r.verdict)}</b></span>
        <span>故障捕获 <b>${m.tp}/${m.tp+m.fn}</b></span><span>漏报 <b>${m.fn}</b></span>
        <span>正常通过 <b>${m.tn}/${m.tn+m.fp+m.inconclusive}</b></span><span>误报 <b>${m.fp}</b></span>
        <span>未定 <b>${m.inconclusive}</b></span></div>
        <small>${esc(r.banner)}。${source}。${esc(r.notes.at(-1)||"")}</small>
        <details><summary>查看全部 ${r.cases.length} 项</summary>
        <ul>${r.cases.map(c=>`<li>${esc(c.name)}　<code>${esc(c.verdict)}</code></li>`).join("")}</ul></details>`;
    } catch(e) {
      box.textContent=e.message;
    } finally {
      button.disabled=false;
    }
  };
}

function referenceHealth(r){
  const root=$("#source");
  if(!r)return;
  if(!human(r)){
    root.innerHTML='<p class="warning">这份参考卷由程序生成，仅供内部联调。</p>';
    return;
  }
  root.textContent="正在核对有效滑动…";
  api("activity?"+query({run_id:r.run_id})).then(data=>{
    if($("#baseline")?.value!==r.run_id)return;
    root.innerHTML=mlStatus(data.valid_swipes)+(data.valid_swipes<20?
      `<a href="#record?${query({id:r.run_id})}">补录标准卷</a>`:"");
  }).catch(()=>root.textContent="暂时无法核对样本，请刷新后重试。");
}

export function examPage(page, library, cfg, params, papers) {
  const {runs}=library;
  const compare=page==="diff", analyze=page==="analyze", testing=!compare&&!analyze;
  const candidates=runs.filter(machine);
  const refs=runs.filter(r=>!machine(r)&&r.stroke_count);
  const exams=examOrder.map(k=>papers.find(p=>p.id===k));
  let selected=exams.find(p=>p.id===params.get("exam")&&p.id!==auditId)||exams[0];
  const first=compare?"前后对比":analyze?"重新阅卷":"仿人考试";
  const hint=compare?"对比两次考试，或将体能、行为与自检汇总到一页。":analyze?"选择参考卷，旧记录也能生成新体检单。":"优先旁路直采真实 Weaver 巡航。先选审查项目，再用同一套规则比较机器卷与真人标准卷。";
  view.innerHTML=heading(first,hint,demo)+(testing?examChoices(exams):"")+
    (compare?'<div id="exam-compare"></div><h2 class="behavior-title">机器行为卷前后对比</h2>':"")+
    `<div class="split"><form class="panel" id="exam">
    ${testing?`<div class="tabs">${Object.entries(modes).map(([key,[title]])=>
      `<button type="button" data-mode="${key}">${title}</button>`).join("")}</div>`:""}
    ${testing?'<input type="hidden" name="exam_id">':
      `<label>行为审查项目<select name="exam_id"><option value="">综合行为评测</option>${exams.slice(0,-1).map(p=>
      `<option value="${esc(p.id)}">${esc(p.title)}</option>`).join("")}</select></label>`}
    <div id="fields"></div>
    <button class="primary" type="submit">${icon("play")}${compare?"开始对比":analyze?"生成报告":start}</button>
    </form><div class="panel mild"><div id="guide"></div><div id="policy-guide"></div></div></div>`;
  function setPolicy(p){
    selected=p;
    $("#exam [name=exam_id]").value=p.id;
    document.querySelectorAll("[data-policy]").forEach(btn=>{
      btn.setAttribute("aria-pressed",btn.dataset.policy===p.id);
      btn.onclick=()=>setPolicy(exams.find(item=>item.id===btn.dataset.policy));
    });
    $("#policy-guide").innerHTML=`<h3>${esc(p.title)}</h3><ul>${p.focus.map(f=>`<li>${esc(f)}</li>`).join("")}</ul>`;
    if($("#exam [name=duration]"))$("#exam [name=duration]").value=p.seconds;
  }
  if(testing){setPolicy(selected);bindAudit();}
  const select=params.get("candidate") || candidates[0]?.run_id;
  const setMode=mode=>{
    const live=mode==="capture"||mode==="gateway";
    const base=refs.filter(human), synthetic=live?[]:refs.filter(r=>!human(r));
    const valid=(base.length+synthetic.length)>0 && (testing||candidates.length>=(compare?2:1));
    const prior=$("#baseline")?.value||params.get("baseline")||library.default;
    const previous=candidates.find(r=>r.run_id!==select)?.run_id;
    document.querySelectorAll("#exam [data-mode]").forEach(btn=>{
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
      ${mode==="capture"?`<label>本机 Weaver 端口（可选）<input type="number" name="weaver_port" min="1" max="65535" placeholder="留空仅核对虚拟舞台"></label>
        <label>录制时长（秒）<input type="number" required name="duration" min="1" max="3600" value="${selected.seconds}"></label>`:
      testing?`<label>动作策略<select name="strategy"><option value="naive_round_robin">顺序轮换 · 每台做一次</option>
        <option value="burst_randomized">分段轮换 · 连做几次再换机</option></select></label>
        <label>每台手机的动作数<input type="number" required name="actions" min="1" max="500" value="${Math.min(cfg.actions,500)}"></label>
        <p>本次使用 ${cfg.slots.length} 个槽位，共 <strong class="num" id="total"></strong> 次动作。</p><br>`:""}
        ${mode==="gateway"?'<label><input type="checkbox" required>我已确认虚拟机柜空闲，允许发送测试动作</label>':""}`;
    $("#exam .primary").disabled=!valid;
    const update=()=>referenceHealth(refs.find(r=>r.run_id===$("#baseline").value));
    $("#baseline").onchange=update;
    update();
    const actions=$("[name=actions]");
    if (actions) {
      actions.oninput=()=>$("#total").textContent=Number(actions.value)*cfg.slots.length;
      actions.oninput();
    }
    $("#guide").innerHTML=testing?`<h2>${modes[mode][0]}</h2><p>${modes[mode][1]}</p>
      <p>${mode==="capture"?"自动发现所有槽位。页面事件由槽位与场景比例推算。只有舞台触控证据时归为虚拟闭环参考。":
        "探针成绩只用于内部联调，不能作为实战验收。建议每台至少 24 次动作。"}</p>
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
  setMode(testing?(params.has("baseline")?"sim_local":"capture"):page);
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
