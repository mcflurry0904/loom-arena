// Only count acknowledged data. The scenes stay independent of the recorder.
import {connect, send, navigate} from "/mobile-assets/channel.js";

const params = new URLSearchParams(location.search);
const items = [
  ["cards", "自然刷卡", 20],
  ["swipes", "有效拖拽", 20],
  ["replies", "聊天回复", 3],
  ["interruptions", "处理干扰", 1]
];
const header = document.querySelector("header");
const panel = document.createElement("details");
panel.id = "checklist";
panel.dataset.recorder = "";
panel.innerHTML = `
  <summary aria-label="标准卷通关清单">
    <span>标准卷通关清单</span><span class="check-marks" aria-hidden="true"></span>
  </summary>
  <div class="check-body">
    <div class="check-title"><strong>标准卷通关清单</strong><button type="button">回考场</button></div>
    <ul>${items.map(([key,label]) =>
      `<li data-check="${key}">${label}<span></span></li>`).join("")}</ul>
    <p>有效拖拽至少 80 毫秒、6 个采样点。按平时的习惯操作，随时可以保存。</p>
  </div>`;
if (header) header.lastElementChild.before(panel);
else document.body.append(panel);
panel.querySelector("button").onclick = () => navigate("mobile");
window.addEventListener("pointerdown", e => {
  if (!panel.contains(e.target)) panel.open = false;
}, {passive:true, capture:true});
window.addEventListener("keydown", e => {
  if (e.key === "Escape") panel.open = false;
});
const notice = document.createElement("div");
notice.id = "samples-ready";
notice.setAttribute("role", "status");
document.body.append(notice);
const marks = panel.querySelector(".check-marks");
for (const _ of items) marks.append(document.createElement("i"));
let storageKey, counts;

function publish() {
  send({type:"checklist", counts});
}

function display() {
  let ready = true;
  items.forEach(([key,,goal], i) => {
    const row = panel.querySelector(`[data-check="${key}"]`);
    const done = counts[key] >= goal;
    if (!done) ready = false;
    marks.children[i].classList.toggle("done", done);
    row.classList.toggle("done", done);
    row.querySelector("span").textContent = `${counts[key]} / ${goal}`;
  });
  panel.classList.toggle("complete", ready);
  return ready;
}

function restore(runId) {
  const key = JSON.stringify(["cloth", runId, params.get("slot_id") || "phone_01"]);
  if (storageKey === key) return;
  storageKey = key;
  let saved;
  try { saved = JSON.parse(sessionStorage.getItem(key)); } catch {}
  counts = {};
  for (const [k] of items) {
    counts[k] = Number.isSafeInteger(saved?.[k]) && saved[k] >= 0 ? saved[k] : 0;
  }
  display();
  publish();
}

// Keep partial drags across batch boundaries and never count cancelled pointers.
const active = new Map();
function validDrag(p) {
  const id = p.pointer_id;
  if (p.action === "down") {
    active.set(id, {first:p, last:p.ts_ms, n:1});
    return false;
  }
  const stroke = active.get(id);
  if (!stroke) return false;
  if (p.action === "cancel" || p.ts_ms - stroke.last > 5000) {
    active.delete(id);
    return false;
  }
  if (p.ts_ms < stroke.last) return false;
  if (p.ts_ms > stroke.last) stroke.n++;
  stroke.last = p.ts_ms;
  if (p.action !== "up") return false;
  active.delete(id);
  const first = stroke.first;
  const duration = p.ts_ms - first.ts_ms;
  const distance = Math.hypot(p.x_px - first.x_px, p.y_px - first.y_px);
  return stroke.n >= 6 && duration >= 80 && duration <= 60000 &&
    distance >= Math.max(12, innerWidth * .022);
}

restore(params.get("run_id"));
window.addEventListener("loom:recording", e => restore(e.detail.run_id));
window.addEventListener("loom:recorded", ({detail}) => {
  const before = {...counts};
  for (const p of detail.touch_points) if (validDrag(p)) counts.swipes++;
  for (const {event_type, payload} of detail.ui_events) {
    if (event_type === "swipe.decision") counts.cards++;
    if (event_type === "chat.msg_sent") counts.replies++;
    if (event_type === "interference.dismissed" && payload.success) counts.interruptions++;
  }
  if (items.every(([k]) => counts[k] === before[k])) return;
  try { sessionStorage.setItem(storageKey, JSON.stringify(counts)); } catch {}
  const wasReady = panel.classList.contains("complete");
  if (display() && !wasReady) {
    notice.textContent = "样本已饱满，可随时交卷";
    setTimeout(() => { notice.textContent = ""; }, 4500);
  }
  publish();
});
connect("cloth", msg => {
  if (msg.type === "sync_ready") publish();
});
