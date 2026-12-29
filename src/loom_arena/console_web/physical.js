import { $, api, attempt, copy, date, enc, esc, heading, icon, poll, prefix,
  query, status, toast, view } from "./shared.js";

const modes = {
  offline_replay: ["离线快速体验", "用合成触点检查测量和报告流程，不发送机架动作。"],
  virtual_stage: ["3D 虚拟舞台", "通过空闲的虚拟网关发题，读取舞台触控。仅供虚拟闭环参考。"],
  puppet_phone: ["手机扫码活体", "将驱动实体机架。请核对槽位和标定，确保行程内无人，停止其他控制程序。"],
  human_mirror: ["人手同卷挑战", "用手指跟着靶纸完成动作。此模式不驱动机架，也不录入真人标准卷。"]
};
const origins = {production_live:"实战级验收",virtual_stage:"虚拟闭环参考",probe_or_synthetic_ref:"内部联调参考"};
const types = {physical:"体能卷", human_mirror:"人手同卷", audit:"考官自检"};
const flags = {missed:"漏点",split:"断触",stuck:"粘手"};
const resultPath = rid => "exam-results/" + enc(rid);
const reportLink = rid => "#physical?" + query({rid});
const value = (n, unit) => Number.isFinite(n) ? n.toFixed(1) + " " + unit : "—";
const variant = v => v === "PASS" ? "ok" : v === "FAIL" ? "phy-fail" : "wait";
const compareLink = (mode, rid) => "#diff?" + query({compare:mode,...(rid ? {physical:rid} : {})});

// 试卷缩略图对应不同的测量对象，题量和预计用时由注册表提供。
function drawing(id) {
  const diagrams = {
    quick_check:'<path d="M8 1H2v6m32-6h6v6M2 21v6h6m26 0h6v-6M12 14h18M21 5v18"/><circle cx="21" cy="14" r="6"/>',
    standard_physical:[5,21,37].map(x=>[4,14,24].map(y=>`<circle cx="${x}" cy="${y}" r="2.5"/>`).join("")).join(""),
    backlash_corner_torture:'<path d="M1 14h13m-4-4 4 4-4 4m31-4H28m4-4-4 4 4 4M21 1v7m-3-3 3 3 3-3m-3 22v-7m-3 3 3-3 3 3"/><circle cx="21" cy="14" r="2"/>',
    solenoid_fatigue:'<path d="M1 24h4V6h4v18h6V6h7v18h5V6h11v18h3"/>',
    multi_slot_relay:'<path d="M2 2h6v9H2zm11 0h6v9h-6zm10 0h6v9h-6zm11 0h6v9h-6zM2 17h6v9H2zm11 0h6v9h-6zm10 0h6v9h-6zm11 0h6v9h-6z"/><path d="M5 6 37 22" stroke-width="2.5"/>',
    puppet_human_mirror:'<path d="M1 24C12 24 9 4 19 4s8 20 22 20"/><path d="M1 24C10 24 8 8 19 10s8 14 22 14" stroke-dasharray="3 3"/>'
  };
  return `<svg class="phy-symbol" viewBox="0 0 42 28" fill="none" stroke="currentColor"
    stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">${diagrams[id] || ""}</svg>`;
}

function chooser(signal, cfg, params, exams, phones, job) {
  const initial = params.get("exam");
  let exam = exams.find(x=>x.id===initial) || exams[0];
  const first = params.get("slot_id") || phones[0]?.slot_id || cfg.slots[0] || "phone_01";
  $("#phy-content").innerHTML = `
    <div id="phy-resume"></div>
    <div class="phy-layout">
      <section class="phy-grid" aria-label="选择体能考卷">
        ${exams.map(p=>`<button class="phy-choice" data-exam="${esc(p.id)}" aria-pressed="false">
          <span class="phy-meta">${drawing(p.id)}<small>${esc(p.difficulty)}　${p.steps.length} 题　约 ${p.seconds} 秒</small></span>
          <strong>${esc(p.title)}</strong><span>${esc(p.purpose)}</span></button>`).join("")}
      </section>
      <form id="phy-settings" class="panel">
        <h2 id="phy-selected"></h2>
        <label>运行方式<select id="physical-mode" name="mode">${Object.entries(modes).map(([key,[title]])=>
          `<option value="${key}">${title}</option>`).join("")}</select></label>
        <p id="phy-note"></p>
        <label>起始槽位<input id="physical-slot" list="phy-slots" name="slot_id" required
          maxlength="64" pattern="[A-Za-z0-9_\\-]+" value="${esc(first)}" title="仅限字母、数字、下划线和短横线"></label>
        <datalist id="phy-slots"></datalist>
        <div id="phy-device" hidden>
          <p id="phy-ready" role="status"></p>
          <button type="button" id="physical-switch">${icon("phone")}切换到靶纸</button>
          <p><a href="#home">扫码连接手机</a>　<a id="phy-local" target="_blank" rel="noopener">本机打开手机端</a></p>
        </div>
        <button id="physical-start" class="primary" type="submit">${icon("play")}开始体能考</button>
      </form>
    </div>`;
  const mode=$("#physical-mode"), slot=$("#physical-slot"), start=$("#physical-start");
  const remote=$("#physical-switch"), note=$("#phy-note"), list=$("#phy-slots");
  const preset=params.get("mode");
  if(Object.hasOwn(modes,preset)) mode.value=preset;
  let sending=false, switching=false;
  function renderDevice() {
    const phone = phones.find(p=>p.slot_id===slot.value);
    const needed = mode.value==="puppet_phone" || mode.value==="human_mirror";
    $("#phy-device").hidden=!needed;
    start.disabled=sending || (needed && phone?.mode!=="puppet");
    if(!needed) return;
    remote.hidden=!phone || phone.mode==="puppet";
    remote.disabled=switching;
    $("#phy-local").href="/mobile?"+query({slot_id:slot.value});
    $("#phy-ready").innerHTML=!phone ? status("等待该槽位的手机连接","wait") :
      phone.mode==="puppet" ? status("靶纸就绪 · RTT "+value(phone.rtt_ms,"ms"),"ok") :
      status("手机已连接，请切换到靶纸","wait");
  }
  function updatePhones(data) {
    phones=data;
    const ids=new Set([...phones.map(p=>p.slot_id),...cfg.slots]);
    const html=[...ids].map(id=>`<option value="${esc(id)}"></option>`).join("");
    if(list.innerHTML!==html) list.innerHTML=html;
    renderDevice();
  }
  function select(paper) {
    exam=paper;
    $("#phy-selected").textContent=exam.title;
    document.querySelectorAll(".phy-choice").forEach(card=>
      card.setAttribute("aria-pressed",String(card.dataset.exam===exam.id)));
  }
  document.querySelectorAll(".phy-choice").forEach((card,i)=>card.onclick=()=>select(exams[i]));
  select(exam);
  mode.onchange=()=>{
    note.textContent=modes[mode.value][1];
    note.classList.toggle("warning",mode.value==="puppet_phone");
    renderDevice();
  };
  slot.oninput=renderDevice;
  mode.onchange();
  updatePhones(phones);
  remote.onclick=()=>attempt(async()=>{
    switching=true;
    remote.disabled=true;
    try {
      await api("phones/"+enc(slot.value)+"/switch","POST",{mode:"puppet"});
      if(!signal.aborted) toast("已发送切换指令，等待靶纸就绪。");
    } finally { switching=false; }
  });
  $("#phy-settings").onsubmit=e=>{
    e.preventDefault();
    e.stopPropagation();
    if(start.disabled) return;
    const request={exam:exam.id,mode:mode.value,slot_id:slot.value};
    attempt(async()=>{
      start.disabled=sending=true;
      try {
        const result=await api("physical","POST",request);
        if(!signal.aborted) location.hash="physical?id="+enc(result.id);
      } finally {
        sending=false;
        if(!signal.aborted) renderDevice();
      }
    });
  };
  if(job.mode==="physical" && job.phase==="running") {
    $("#phy-resume").innerHTML=`<div class="banner">已有体能考进行中
      <a class="button" href="#physical?id=${enc(job.id)}">继续查看进度</a></div>`;
  }
  poll(signal,()=>api("phones"),updatePhones,1100);
}

function progress(signal,id) {
  view.innerHTML=heading("体能考进度","逐题状态只反映当前触控。背隙与时序等跨题指标在交卷时计算。")+`
    <div class="panel" id="phy-watch">
      <div class="row"><h2 id="phy-prompt">正在准备…</h2><b id="phy-step" class="num"></b></div>
      <progress hidden aria-label="体能考完成题数"></progress>
      <p id="phy-summary"></p><div id="phy-feed" role="log"></div>
    </div>`;
  const meter=$("#phy-watch progress"), feed=$("#phy-feed");
  const watcher=new AbortController();
  signal.addEventListener("abort",()=>watcher.abort(),{once:true});
  let seen=0;
  poll(watcher.signal,()=>api("jobs"),job=>{
    if(job.id!==id || job.mode!=="physical" || job.phase==="failed"){
      watcher.abort();
      const why=job.id===id && job.error ? job.error : "此场考试的实时进度已结束，请到考卷库查找报告。";
      $("#phy-watch").innerHTML=`<p class="warning">${esc(why)}</p>
        <div class="tools"><a href="#physical">返回体能考场</a><a href="#library">查看考卷库</a></div>`;
      return;
    }
    if(job.phase==="done"){
      watcher.abort();
      location.replace(reportLink(job.run_id));
      return;
    }
    const prompt=job.current;
    if(!prompt) return;
    const actions=job.events.filter(e=>e.type==="step_prompt");
    const results=job.events.filter(e=>e.type==="step_feedback");
    meter.hidden=false;
    meter.max=prompt.total;
    meter.value=results.length;
    $("#phy-prompt").textContent=prompt.label;
    $("#phy-step").textContent=`${prompt.step} / ${prompt.total}`;
    $("#phy-summary").textContent=`${prompt.exam} · ${prompt.intent.phone_id} · 已完成 ${results.length} 题`;
    for(const item of results.slice(seen)){
      const action=actions.find(e=>e.trace===item.trace);
      const note=item.anomalies.map(v=>flags[v]||v).join("、");
      const metric=Number.isFinite(item.frechet_px) ? "Fréchet "+value(item.frechet_px,"px")
        : "按压偏差 "+value(item.dwell_error_ms,"ms");
      feed.insertAdjacentHTML("afterbegin",`<div class="phy-event">
        <span>第 ${item.step} 题　${esc(action?.label || "")}</span>
        <span>落点偏差 ${value(item.error_px,"px")}</span><span>${metric}</span>
        ${status(note || item.status,variant(item.status))}</div>`);
    }
    seen=results.length;
  },350);
}

function offlineLinks(path) {
  const download=path+(path.includes("?")?"&":"?")+"download=true";
  return `<a class="button" target="_blank" rel="noopener" href="${esc(path)}">${icon("open")}单独打开</a>
    <a class="button" download href="${esc(download)}">${icon("download")}下载离线报告</a>`;
}

function openFrame(frame, url, signal) {
  frame.onload=()=>{
    if(signal.aborted || !frame.isConnected) return;
    const doc=frame.contentDocument;
    if(!doc?.querySelector("main")){
      let message="未能生成报告，请核对记录和题目是否匹配。";
      try {
        const detail=JSON.parse(doc.body.textContent).detail;
        if(typeof detail==="string") message=detail;
      } catch { /* 非 JSON 错误页使用通用说明。 */ }
      frame.parentNode.innerHTML=`<p class="warning" role="alert">${esc(message)}</p>`;
    }
  };
  frame.src=url;
}

async function showResult(signal,rid) {
  const base=resultPath(rid), url=prefix+base+".html";
  const r=await api(base+".json");
  if(signal.aborted) return;
  const audit=!!r.matrix;
  const compare=audit ? "#diff?compare=joint" :
    compareLink(r.mode==="human_mirror"?"mirror":"diff",rid);
  const actions=`<a class="button" href="#physical">返回体能考场</a>
    <a class="button" href="${esc(compare)}">${audit?"综合联考总单":"同卷对比"}</a>`;
  const subtitle=audit ? `故障捕获 ${r.matrix.tp}/8，正常通过 ${r.matrix.tn}/2，误报 ${r.matrix.fp} 次。 ` :
    `${modes[r.mode][0]} · ${r.actions.length} 次动作 `;
  view.innerHTML=heading(audit?"考官自检报告":"体能报告",subtitle+status(
    r.verdict||r.overall_status,variant(r.verdict||r.overall_status)),actions)+
    `<div class="phy-toolbar">
      ${r.patch_yaml?`<button id="phy-patch">${icon("copy")}复制 machine.yaml ${r.provenance==="production_live"?"补丁":"演示值"}</button>`:""}
      ${offlineLinks(url)}
      <a class="button" href="${esc(prefix+base)}.json" download>${icon("download")}下载 JSON</a>
    </div><div><iframe title="考卷报告" class="phy-frame" id="physical-report"></iframe></div>`;
  if(r.patch_yaml) $("#phy-patch").onclick=()=>copy(r.patch_yaml);
  openFrame($("#physical-report"),url,signal);
}

export function physicalPage(signal,params,cfg) {
  const rid=params.get("rid"), id=params.get("id");
  if(!rid && id) { progress(signal,id); return; }
  view.innerHTML=heading(rid?"考卷报告":"体能考场",rid?"":"选一套考卷，核对意图、规划、网关回执与屏幕触控。",
    '<a class="button" href="#library?tab=4">体能考卷库</a>')+
    '<div id="phy-content">正在读取考卷…</div>';
  const load=rid ? showResult(signal,rid) :
    Promise.all([api("exams?kind=physical"),api("phones"),api("jobs")]).then(data=>{
      if(!signal.aborted) chooser(signal,cfg,params,...data);
    });
  load.catch(e=>{
    if(!signal.aborted) view.innerHTML=heading("暂时无法打开考卷",esc(e.message),
      '<a class="button" href="#library">回考卷库</a>');
  });
}

function label(r) { return r.kind==="audit" ? "本机自检" : modes[r.mode][0]; }

export function examLibrary(signal) {
  const holder=$("#exam-archive");
  holder.innerHTML=`<div class="title"><h2>体能、人手同卷与自检记录</h2>
    <div class="tools">
    <a class="button" href="#physical">${icon("play")}体能考场</a></div></div>
    <div class="sheet" id="phy-archive">正在读取…</div>`;
  const el=$("#phy-archive");
  let records, tab=0, key="";
  function filter(index,term) {
    tab=Number(index);
    key=term || "";
    if(!records) return;
    const kind=({4:"physical",5:"human_mirror",6:"audit"})[tab];
    const rows=records.filter(r=>(!kind || r.kind===kind) &&
      [r.title,r.run_id,r.exam_id,r.verdict,types[r.kind],label(r),origins[r.provenance]]
        .join(" ").toLowerCase().includes(key));
    el.innerHTML=rows.length ? rows.map(r=>`<div class="phy-record">
      <strong>${esc(r.title)}</strong>
      <div>${esc(label(r))}<small>${esc(origins[r.provenance])}</small></div>
      <time>${date(r.created)}<small>${esc(r.run_id.slice(-8))}</small></time>
      ${status(r.verdict,variant(r.verdict))}
      <div class="tools">
        <a href="${esc(reportLink(r.run_id))}">查看报告</a>
        ${r.kind==="audit"?"":`<a href="${esc(compareLink(r.kind==="human_mirror"?"mirror":"diff",r.run_id))}">同卷对比</a>`}
      </div></div>`).join("") :
      `<div class="empty">${key?"没有匹配的考卷":"还没有这类考试记录"}</div>`;
  }
  api("exam-results").then(rows=>{
    if(signal.aborted) return;
    records=rows;
    filter(tab,key);
  }).catch(e=>{if(!signal.aborted) el.textContent=e.message;});
  return filter;
}

function options(rows, selected) {
  return rows.map(r=>`<option value="${esc(r.run_id)}" ${r.run_id===selected?"selected":""}>
    ${esc(r.title)} · ${esc(label(r))} · ${date(r.created)} · ${esc(r.run_id.slice(-6))}</option>`).join("");
}

export function examCompare(signal) {
  const root=$("#exam-compare");
  const params=new URLSearchParams(location.hash.split("?")[1]);
  let mode=params.get("compare"), records=[];
  const preferred=params.get("physical");
  const types={diff:"体能前后对比",mirror:"机手同卷对照",joint:"综合联考总单"};
  if(!Object.hasOwn(types,mode)) mode="diff";
  root.innerHTML=`<div class="panel phy-compare">
    <div class="tabs">${Object.entries(types).map(([key,name])=>
      `<button data-compare="${key}">${name}</button>`).join("")}</div>
    <div id="phy-pair">正在读取考卷…</div></div>
    <div id="phy-preview"></div>`;
  const fields=$("#phy-pair"), preview=$("#phy-preview");
  function show(path) {
    const url=prefix+path;
    preview.innerHTML=`<div class="phy-toolbar">${offlineLinks(url)}
      <button id="phy-close">收起预览</button></div>
      <iframe class="phy-frame" id="physical-preview" title="${types[mode]}"></iframe>`;
    $("#phy-close").onclick=()=>preview.replaceChildren();
    openFrame($("#physical-preview"),url,signal);
    preview.scrollIntoView({block:"nearest"});
  }
  function select(next) {
    mode=next;
    preview.replaceChildren();
    root.querySelectorAll("[data-compare]").forEach(b=>{
      b.setAttribute("aria-pressed",String(b.dataset.compare===mode));
      b.onclick=()=>select(b.dataset.compare);
    });
    const mirror=mode==="mirror", joint=mode==="joint";
    const hint=joint?"汇总最近一次机器体能考、行为考和考官自检，缺考项会单独标出。" :
      mirror?"选择同一套考卷的机器和人手记录。系统会核对题序、方向和归一化起终点。" :
      "选择前后两次机器体能考，查看同一套考卷中各项指标的改善与回归。";
    fields.innerHTML=`<p>${hint}</p>
      ${joint?"":`<div class="phy-pair">
        <label>${mirror?"人手同卷":"改动前的体能考"}<select id="physical-before"></select></label>
        <label>${mirror?"机器体能卷":"改动后的体能考"}<select id="physical-after"></select></label>
      </div><p id="phy-missing" hidden></p>`}
      <button id="physical-compare" class="primary">${icon("paper")}${joint?"生成综合联考总单":mirror?"生成机手对照":"生成体能对比"}</button>`;
    const generate=$("#physical-compare");
    if(joint) {
      generate.onclick=()=>show("joint_scorecard.html");
      return;
    }
    const before=$("#physical-before"), after=$("#physical-after");
    const candidates=records.filter(x=>x.kind==="physical");
    const refs=records.filter(x=>x.kind===(mirror?"human_mirror":"physical"));
    const matches=r=>refs.filter(x=>x.exam_id===r.exam_id && x.run_id!==r.run_id);
    const pick=candidates.find(r=>r.run_id===preferred) ||
      candidates.find(r=>matches(r).some(x=>x.run_id===preferred)) ||
      candidates.find(r=>matches(r).length);
    after.innerHTML=options(candidates,pick?.run_id);
    after.onchange=()=>{
      preview.replaceChildren();
      const selected=candidates.find(r=>r.run_id===after.value);
      const choices=selected ? matches(selected) : [];
      before.innerHTML=options(choices,preferred);
      before.disabled=generate.disabled=!choices.length;
      after.disabled=!candidates.length;
      const missing=$("#phy-missing");
      missing.hidden=!!choices.length;
      if(!choices.length) {
        const setup={exam:selected?.exam_id || refs[0]?.exam_id || "quick_check",
          mode:mirror && selected?"human_mirror":"offline_replay"};
        missing.innerHTML=`${!selected?"请先完成一次机器体能考。":mirror?"缺少同一考卷的人手记录。":"请再完成一次同一套体能卷。"}
          <a href="#physical?${esc(query(setup))}">前往体能考场</a>`;
      }
    };
    after.onchange();
    before.onchange=()=>preview.replaceChildren();
    generate.onclick=()=>show(resultPath(after.value)+".html?"+
      query({[mirror?"human":"previous"]:before.value}));
  }
  api("exam-results").then(rows=>{
    if(signal.aborted) return;
    records=rows;
    select(mode);
    if(mode==="joint") show("joint_scorecard.html");
  }).catch(e=>{if(!signal.aborted) fields.textContent=e.message;});
}
