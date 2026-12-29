export const $ = selector => document.querySelector(selector);
export const view = $("#view");
export const dialog = $("#dialog");
export const prefix = "/api/v1/console/";
export const query = data => new URLSearchParams(data).toString();
export const enc = encodeURIComponent;
export const esc = value => String(value).replace(/[&<>"']/g, c =>
  ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[c]);

const paths = {
  target:"M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 1v5m0 12v5M1 12h5m12 0h5M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
  audit:"M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 11l3 3 5-5",
  matrix:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  chat:"M3 4h18v13H9l-6 4zM7 9h10M7 12h6",
  feed:"M4 3h16v5H4zM4 12h16v9H4zM8 16h8",
  open:"M14 4h6v6m0-6L10 14M10 5H4v15h15v-6",
  play:"M6 4l13 8-13 8z", plus:"M12 4v16M4 12h16",
  phone:"M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2M11 18h2",
  stage:"M3 4h18v13H3zM8 21h8m-4 0v-4M7 11h2l2-4 2 7 2-4h2",
  gateway:"M9 3h6v5H9zM3 16h6v5H3zm12 0h6v5h-6zM12 8v4m-6 4v-4h12v4",
  paper:"M14 2H5v20h14V7zm0 0v6h5M8 12h8m-8 4h6",
  more:"M5 12h.1M12 12h.1M19 12h.1",
  folder:"M2 6V4h7l3 3h10v13H2zM2 10h20",
  next:"M9 5l7 7-7 7", refresh:"M21 11a9 9 0 1 0-2 7M21 4v7h-7",
  copy:"M9 9h12v12H9zM5 15H3V3h12v2", download:"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  check:"M5 13l4 4L20 6"
};
export const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${name==="more"?3.3:1.8}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
export const status = (text, color="") => `<span class="status ${color}">${esc(text)}</span>`;
export const heading = (title, hint="", links="") =>
  `<div class="title"><div><h1>${title}</h1>${hint?`<p>${hint}</p>`:""}</div><div class="tools">${links}</div></div>`;
export const demo = `<button data-action="demo">${icon("play")}试跑离线示例</button>`;
export const date = stamp => new Date(stamp).toLocaleString("sv-SE").slice(0,16);
export const human = r => r.baseline_source==="recorded_human";
export const machine = r => r.role==="loom_candidate";
const titles = new Map([["naive_round_robin","顺序轮换"],["burst_randomized","分段轮换"],["weaver_live","Weaver 旁路录制"]]);
export const display = r => r.baseline_source==="synthetic_reference" && /^reference_\d+$/.test(r.name) ?
  "合成示例 "+r.name.slice(10) : titles.get(r.name)||r.name;
export const label = r => machine(r) ? (r.baseline_source==="sim_probe"?"机器考卷 · 模拟":r.baseline_source==="synthetic_reference"?"合成自测":"机器考卷") : human(r)?"真人标准卷":"合成参考卷";
export const paper = r => `${esc(display(r))} · ${date(r.created_at_ms)} · ${r.stroke_count} 次`;
export const count = slots => Object.values(slots).reduce((a,b)=>a+b,0);
export const slotsView = (slots, previous={}) => `<div class="slots">${Object.entries(slots).map(([id,n])=>
  `<div class="${n>(previous[id]||0)?"active":""}"><small>${esc(id.replace(/^phone_(\d+)$/, "手机 $1"))}</small><strong class="num">${n}</strong>次动作</div>`).join("")}</div>`;

export async function api(route, method="GET", data) {
  const res = await fetch(route.startsWith("/")?route:prefix+route, {
    cache:"no-store", method, headers:data?{"Content-Type":"application/json"}:{},
    body:data?JSON.stringify(data):undefined
  });
  if (!res.ok) {
    const detail = (await res.json().catch(()=>({}))).detail;
    throw Error(res.status===404?"记录已不存在，请刷新考卷库。":
      typeof detail==="string" && /[\u4e00-\u9fff]/.test(detail)?detail:
      res.status===422?"请检查备注、数字范围和考卷选择。":"操作未完成，请检查服务后重试。");
  }
  return res.json();
}
let timer;
export function toast(text) {
  clearTimeout(timer);
  const el=$("#toast");
  el.textContent=text;
  el.hidden=false;
  timer=setTimeout(()=>el.hidden=true,4000);
}
export async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("已复制到剪贴板"); }
  catch {
    dialog.innerHTML='<h2>选中后复制</h2><textarea readonly rows="10" cols="38"></textarea><button data-action="close">关闭</button>';
    dialog.showModal();
    const field=dialog.querySelector("textarea");
    field.value=text;
    field.select();
  }
}
export async function attempt(action) {
  try { await action(); }
  catch (e) {
    const msg=e instanceof TypeError?"连接中断，请检查本机考场服务。":e.message;
    if (dialog.open) {
      const error=dialog.querySelector(".warning") || document.createElement("p");
      error.className="warning";
      error.textContent=msg;
      dialog.append(error);
    } else toast(msg);
  }
}
// 每次切页都停止上一页的轮询，慢请求返回时也不能覆盖新页面。
export function poll(signal, read, render, interval=1000) {
  async function again() {
    if (signal.aborted) return;
    await attempt(async()=>{
      const result=await read();
      if (!signal.aborted) render(result);
    });
    if (!signal.aborted) setTimeout(again,interval);
  }
  again();
}
