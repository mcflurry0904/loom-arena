import { $, api, attempt, copy, date, demo, dialog, display, enc, esc, heading, human,
  icon, label, machine, poll, prefix, query, status, toast, view } from "./shared.js";
import { examPage, progressPage, recordPage } from "./forms.js";

let cfg, library, controller, params;
const run = id => library.runs.find(r=>r.run_id===id);
const running = job => job.id&&!["failed","done"].includes(job.phase);
const record = `<a class="button" href="#record">${icon("phone")}录真人标准卷</a>`;
const exam = `<a class="button primary" href="#exam">${icon("play")}给机器考试</a>`;
const action = (key,title,id,cls="link") => `<button class="${cls}" data-action="${key}" data-id="${esc(id)}">${title}</button>`;
const verdicts={PASS:"偏差较小",WARN:"值得复核",HIGH_RISK:"偏差明显",insufficient_data:"暂不评分"};
const reportLink = r => "#report?"+query({candidate:r.run_id,baseline:r.report.baseline});
const selectLink = r => "#analyze?"+query({candidate:r.run_id});
const recordLink = r => "#record?"+query({id:r.run_id});
const more = r => `<button class="icon" data-action="more" data-id="${esc(r.run_id)}" aria-label="管理 ${esc(display(r))}">${icon("more")}</button>`;
const tabs=["全部","真人标准卷","机器考卷","合成参考卷"];
function table(runs) {
  if (!runs.length) return `<div class="empty">${icon("folder")}<h3>这里还没有考卷</h3>
    <p>录一份真人标准卷，或用合成数据先看看完整报告。</p><div class="tools">${record}${demo}</div></div>`;
  return `<table><thead><tr><th>考卷名称</th><th>类型</th><th>创建时间</th><th>动作数</th><th>暴露风险分</th><th>操作</th></tr></thead>
    <tbody>${runs.map(r=>{
      const rid=r.run_id, grade=r.report;
      const risk=grade?`<span class="num ${grade.verdict}">${grade.score?.toFixed(1)??"—"}</span> <small class="${grade.verdict}">${verdicts[grade.verdict]}</small>`:
        machine(r)?'<small>待分析</small>':'<small>—</small>';
      const link=machine(r)?`<a href="${grade?reportLink(r):selectLink(r)}">${grade?"查看报告":"分析"}</a>`:
        human(r)?`<a href="${recordLink(r)}">${r.online?"查看进度":"继续录制"}</a>`:
        `<a href="#exam?baseline=${enc(rid)}">模拟考试</a>`;
      return `<tr><td><div class="label">${icon("paper")}<span title="${esc(r.name)}">${esc(display(r))}</span>
        ${rid===library.default?'<small class="ok">默认</small>':""}</div></td>
        <td><span class="tag ${machine(r)?"machine":human(r)?"":"synthetic"}">${label(r)}</span></td>
        <td><time class="time">${date(r.created_at_ms)}</time></td><td class="num">${r.stroke_count}</td>
        <td>${risk}</td><td><div class="actions">${link}${more(r)}</div></td></tr>`;
    }).join("")}</tbody></table>`;
}

function home(signal) {
  const ref=run(library.default);
  view.innerHTML=`<div id="resume"></div><section class="hero">
    <div><h1>考场总览</h1><p>用同一把尺子，比较机器和真人的动作与节奏。</p>
    <div class="tools">${record}${exam}</div></div>
    <img src="/console/rack.svg" alt="八台手机上的点击与滑动示意图"></section>
    <section aria-label="考场环境" class="strip">
    <div class="check" id="stage"></div><div class="check" id="gateway"></div>
    <div class="check"><div class="row"><div class="label">${icon("paper")}默认真人标准卷</div>
      ${ref?(ref.stroke_count<20?status("建议补录","wait"):status("已设置","ok")):status("待设置","wait")}</div>
      <p>${ref?`${esc(display(ref))} · ${ref.stroke_count} 次动作`:
        `<a href="#library?tab=1">从考卷库选择</a>，或用手机录一份`}</p></div>
    </section>
    <div class="title"><h2>最近考卷</h2><div class="tools">
    <button class="icon" data-action="refresh" aria-label="刷新考场">${icon("refresh")}</button>
    <a class="label" href="#library">全部考卷 ${icon("next")}</a></div></div>
    <div class="sheet">${table(library.runs.slice(0,5))}</div>
    ${library.runs.length?`<div class="title"><small>示例使用合成参考卷，不影响默认真人卷。</small>${demo}</div>`:""}`;
  function connection(id,title,state,hint) {
    const el=$("#"+id);
    const expanded=el.querySelector("details")?.open;
    el.innerHTML=`<div class="row"><div class="label">${icon(id)}${title}</div>${state}</div>${hint}`;
    if(expanded && el.querySelector("details")) el.querySelector("details").open=true;
  }
  function update(env) {
    const n=env?.stage.length, gateway=env?.gateway;
    const cmd=(hint,repo,command)=>`<details><summary>${hint}</summary><small>在 ${repo} 目录运行 <code>${command}</code></small></details>`;
    connection("stage","虚拟舞台",!env?status("检查中"):n?status("在线","ok"):status("未连接","wait"),
      n?`<p>已发现 ${n} 台虚拟手机</p>`:cmd("旁路录制前，请先启动舞台","virtual-loom-3d","virtual-loom serve --preset matrix_8"));
    const ready=gateway==="ready";
    connection("gateway","动作网关",!env?status("检查中"):ready?status("空闲","ok"):
      status(({busy:"忙碌",nonvirtual:"非虚拟机柜"})[gateway]||"未连接","wait"),
      ready?"<p>虚拟机柜可接收探针动作</p>":gateway==="busy"?"<p>请等当前任务结束再运行探针</p>":
        cmd("要用虚拟探针，请启动虚拟网关","loom-gateway","loom-gateway serve --preset virtual"));
  }
  update();
  poll(signal,()=>api("environment"),update,12000);
  poll(signal,()=>api("jobs"),job=>{
    $("#resume").innerHTML=running(job)?`<div class="banner">后台有一场考试在进行<a class="button" href="#progress?id=${enc(job.id)}">查看进度</a></div>`:"";
  },4000);
}

function collection() {
  view.innerHTML=heading("考卷库","真人卷用作参考，机器卷用来评分。合成参考卷仅供演示。",record+exam)+
    `<div class="title"><div class="tabs">${tabs.map((t,i)=>`<button data-tab="${i}">${t}</button>`).join("")}</div>
    <input type="search" id="filter" aria-label="搜索考卷" placeholder="搜索考卷名称"></div><div class="sheet" id="rows"></div>`;
  let tab=Number(params.get("tab")||0);
  function filter(){
    const key=$("#filter").value.trim().toLowerCase();
    const rows=library.runs.filter(r=>(!tab||tab===(machine(r)?2:human(r)?1:3))&&
      (display(r)+" "+r.name).toLowerCase().includes(key));
    $("#rows").innerHTML=key&&!rows.length?'<div class="empty">没有找到这份考卷，请试试其他名称。</div>':table(rows);
    document.querySelectorAll("[data-tab]").forEach(el=>el.setAttribute("aria-pressed",el.dataset.tab===String(tab)));
  }
  document.querySelectorAll("[data-tab]").forEach(el=>el.onclick=()=>{
    tab=Number(el.dataset.tab);
    history.replaceState(null,"","#library?tab="+tab);
    filter();
  });
  $("#filter").oninput=filter;
  filter();
}

function modal(key,r) {
  const id=r?.run_id;
  const title=key==="create"?"新建真人标准卷":key==="rename"?"修改备注名":key==="delete"?"删除这份考卷？":esc(display(r));
  const cancel='<button type="button" data-action="close">取消</button>';
  let body="";
  if(key==="more"){
    body=`<p>${label(r)} · ${date(r.created_at_ms)} · ${r.stroke_count} 次动作</p>
      <div class="menu">${action("rename","修改备注名",id,"")}
      ${human(r)&&id!==library.default&&r.stroke_count?action("default","设为默认标准卷",id,""):""}
      ${machine(r)?`<a class="button" href="${selectLink(r)}">选参考卷重新分析</a>
        <a class="button" href="#diff?candidate=${enc(id)}">作为改动后考卷对比</a>`:""}
      ${action("delete","删除考卷",id,"danger")}${cancel}</div>`;
  } else if(key==="delete"){
    body=`<p>将永久删除「${esc(r.name)}」的动作、页面事件和关联的控制台报告。已导出的文件保留。</p>
      <div class="tools">${cancel}${action("confirm-delete","确认删除",id,"danger")}</div>`;
  } else {
    body=`<form id="${key}" data-id="${esc(id||"")}"><label>中文备注名<input name="name" required maxlength="128" value="${esc(r?.name||"手机录制 "+date(Date.now()))}"></label>
      <div class="tools">${cancel}<button class="primary">${key==="create"?"创建录制链接":"保存"}</button></div></form>`;
  }
  dialog.innerHTML=`<h2>${title}</h2>${body}`;
  if(!dialog.open) dialog.showModal();
  dialog.querySelector("input")?.select();
}

function reportPage(lessons,signal) {
  const previous=params.get("previous"), candidate=params.get("candidate"), baseline=params.get("baseline");
  const url=prefix+(lessons?"lessons":"report?"+query({candidate,baseline,...(previous?{previous}:{})}));
  const actions=`<button data-action="copy">${icon("copy")}复制诊断摘要</button>
    <a class="button" href="${esc(url)}&amp;download=true" download>${icon("download")}下载离线报告</a>
    <a class="button" href="#diff?${query({candidate,baseline})}">前后对比</a>`;
  view.innerHTML=(lessons?heading("考官公式课","从一根手指到八台手机，逐项拆开考官的计算过程。"):
    heading(previous?"前后对比":"体检报告","",actions))+
    '<iframe title="评分内容" id="paper"></iframe>';
  const frame=$("#paper");
  frame.onload=()=>{
    if (signal.aborted) return;
    const doc=frame.contentDocument;
    const main=doc.querySelector("main");
    if (!main) {
      view.innerHTML=heading("找不到这份报告","原卷可能已删除，请回考卷库重新选择。",'<a class="button" href="#library">考卷库</a>');
      return;
    }
    const observer=new ResizeObserver(()=>{frame.height=Math.ceil(main.getBoundingClientRect().height)+5;});
    observer.observe(main);
    signal.addEventListener("abort",()=>observer.disconnect());
    doc.querySelectorAll("nav a").forEach(a=>a.onclick=e=>{
      e.preventDefault();
      const section=doc.querySelector(a.hash);
      window.scrollBy(0,frame.getBoundingClientRect().top+section.getBoundingClientRect().top);
    });
  };
  frame.src=url;
}
async function summary(){
  const candidate=params.get("candidate"), baseline=params.get("baseline"), previous=params.get("previous");
  const load=id=>api("report.json?"+query({candidate:id,baseline}));
  const r=await load(candidate), old=previous?await load(previous):null;
  const points=n=>n==null?"未评分":n.toFixed(2);
  const line=(a,b)=>old?points(a)+" → "+points(b):points(b);
  const labels={l1_micro:"手部动作",l2_session:"刷屏节奏",l3_matrix:"多机配合",ensemble_ml:"综合模型"};
  await copy([`${old?display(old.candidate)+" → ":""}${display(r.candidate)} · ${verdicts[r.verdict]}`,
    `${label(r.baseline)}：${display(r.baseline)}，本次 ${r.counts.strokes} 次动作`,
    "暴露风险分 "+line(old?.total_score,r.total_score),
    ...Object.entries(labels).map(([k,v])=>v+" "+line(old?.layers[k].score,r.layers[k].score)),
    ...r.hints.slice(0,5).map(h=>`${h.target_repo} / ${h.parameter}　${h.finding}　${h.recommendation}`)
  ].join("\n"));
}

async function route(){
  controller?.abort();
  controller=new AbortController();
  const signal=controller.signal;
  dialog.close();
  const [page,search]=location.hash.slice(1).split("?");
  params=new URLSearchParams(search);
  const section=page||"home";
  document.querySelectorAll("nav a").forEach(a=>{
    if(a.hash==="#"+section) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
  try {
    const [settings,data]=await Promise.all([cfg||api("settings"),api("library")]);
    if(signal.aborted)return;
    cfg=settings;
    library=data;
    if (section==="library") collection();
    else if (section==="exam"||section==="analyze"||section==="diff") examPage(section,library,cfg,params);
    else if (section==="progress") progressPage(signal,params.get("id"),cfg.slots.length);
    else if (section==="report"||section==="lessons") reportPage(section==="lessons",signal);
    else if (section==="record"){
      const r=run(params.get("id"));
      if(r&&human(r)) recordPage(r,cfg,signal);
      else {home(signal);modal("create");}
    } else home(signal);
    document.title=$("h1").textContent+" · Loom Arena";
    window.scrollTo(0,0);
  } catch(e) {
    if (!signal.aborted) view.innerHTML=heading("暂时无法打开考场",esc(e instanceof TypeError?"请检查本机服务是否还在运行。":e.message),action("refresh","重试","","primary"));
  }
}
async function start(data) {
  const job=await api("jobs","POST",data);
  location.hash="progress?id="+enc(job.id);
}
async function edit(id,body) {
  await api("runs/"+enc(id),"PATCH",body);
  dialog.close();
  if(body.make_default) location.hash="home";
  else await route();
  toast(body.make_default?"已设为默认真人标准卷":"备注已保存");
}
document.addEventListener("click",e=>{
  const el=e.target.closest("[data-action]");
  if (!el) return;
  const {action:key,id}=el.dataset;
  attempt(async()=>{
    el.disabled=true;
    try {
      if(key==="close") dialog.close();
      else if(key==="refresh") await route();
      else if(key==="demo") await start({mode:"demo"});
      else if(key==="default") await edit(id,{make_default:true});
      else if(key==="copy") await summary();
      else if(key==="confirm-delete") {
        await api("runs/"+enc(id),"DELETE");
        await route();
        toast("已删除考卷");
      } else modal(key,run(id));
    } finally {el.disabled=false;}
  });
});
document.addEventListener("submit",e=>{
  e.preventDefault();
  const form=e.target, button=e.submitter;
  const data=Object.fromEntries(new FormData(form));
  attempt(async()=>{
    if (data.name!==undefined && !data.name.trim()) throw Error("请填写备注名。");
    button.disabled=true;
    try {
      if (form.id==="create"){
        const r=await api("/api/v1/runs","POST",{name:data.name.trim(),role:"human_baseline",baseline_source:"recorded_human"});
        location.hash=recordLink(r);
      } else if (form.id==="exam"){
        for (const key of ["actions","duration"]) if(key in data) data[key]=Number(data[key]);
        await start(data);
      } else if(form.id==="save") await edit(params.get("id"),{...data,make_default:true});
      else if(form.id==="rename") await edit(form.dataset.id,data);
    } finally {button.disabled=false;}
  });
});
dialog.addEventListener("close",()=>{
  if(!dialog.open) dialog.replaceChildren();
  if(location.hash==="#record"&&!dialog.open) history.replaceState(null,"","#home");
});
$("[data-icon]").outerHTML=icon("open");
window.addEventListener("hashchange",route);
route();
