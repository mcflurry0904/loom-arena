import {connect, send, navigate} from "./channel.js";

const $ = id => document.getElementById(id);
const paper = $("paper"), ink = paper.getContext("2d");
const text = (id, value) => { $(id).textContent = value; };
const show = (id, visible) => $(id).toggleAttribute("hidden", !visible);
const active = new Map(), radii = new Map(), points = new Map();
const now = () => performance.timeOrigin + performance.now();
const motion = matchMedia("(prefers-reduced-motion: no-preference)");
let synced = false, question = null, answered = false, slot = "";
let remaining = 0, charging = 0, frame = 0, tick = 0;
let nativeEpoch = null;
let native = Boolean(window.LOOM_USE_NATIVE || window.LOOM_ARENA_CONFIG?.native_only);
const queue = [];

$("home").onclick = () => navigate("mobile");
$("cloth").onclick = () => navigate("cloth");
paper.oncontextmenu = e => e.preventDefault();

function guide() {
  const {screen, intent, count, step, trace, direction, module} = question;
  const {width, height} = paper.getBoundingClientRect();
  const local = ([x,y]) => [x * width / screen[0], y * height / screen[1]];
  const start = local(intent.pixel_xy || intent.start_px);
  const end = intent.end_px && local(intent.end_px);
  const [x,y] = start;
  Object.assign(paper.dataset, {
    trace, step, count, start:JSON.stringify(start), end:JSON.stringify(end || null),
    duration:intent.duration_ms ?? intent.dwell_ms
  });
  // Move the instructions away from upper edge tests. The overlay never takes input.
  const top = Math.min(y, end?.[1] ?? y), bottom = height - Math.max(y, end?.[1] ?? y);
  document.body.classList.toggle("low", top < 150 && bottom > top);
  document.body.classList.toggle("dock", top < 80 && bottom >= 80);
  document.body.classList.toggle("inset", top < 80 && bottom < 80);
  $("target").setAttribute("transform", "translate(" + x + " " + y + ")");
  show("route", end);
  show("speed", end);
  show("burst", count > 1);
  show("hold", module === "timing_solenoid" && count === 1);
  show("approach", direction);
  if (direction) {
    const angles = {"x+":0, "x-":180, "y+":90, "y-":-90};
    $("approach").setAttribute("transform", "rotate(" + angles[direction] + ")");
  }
  if (end) {
    const [u,v] = end;
    const path = "M" + start + "L" + end;
    $("corridor").setAttribute("d", path);
    $("flow").setAttribute("d", path);
    const angle = Math.atan2(v-y, u-x) * 180 / Math.PI;
    $("finish").setAttribute("transform", "translate(" + u + " " + v + ") rotate(" + angle + ")");
  }
}

function resize() {
  const {width,height} = paper.getBoundingClientRect(), scale = devicePixelRatio || 1;
  paper.width = Math.round(width * scale);
  paper.height = Math.round(height * scale);
  ink.setTransform(scale,0,0,scale,0,0);
  ink.lineCap = "round";
  if (question) guide();
}
resize();
window.addEventListener("resize", resize);

function idle(status, detail) {
  reset();
  question = null;
  for (const key of Object.keys(paper.dataset)) delete paper.dataset[key];
  document.body.classList.remove("active", "low", "dock", "inset");
  show("speed", false);
  text("mode", "提线靶纸");
  text("exam", slot);
  text("progress", "");
  text("state", status);
  text("detail", detail);
}

function reset() {
  cancelAnimationFrame(frame);
  cancelAnimationFrame(tick);
  queue.length = 0;
  points.clear();
  active.clear();
  radii.clear();
  answered = false;
  document.body.classList.remove("answered");
  ink.clearRect(0,0,paper.width,paper.height);
  $("charge").setAttribute("stroke-dashoffset", "1");
  $("charge").removeAttribute("stroke");
  show("feedback", false);
}

function prompt(msg) {
  reset();
  question = msg;
  const {intent, count, module} = msg;
  const human = msg.mode === "human_mirror";
  remaining = count;
  document.body.classList.add("active");
  guide();
  text("exam", msg.exam);
  text("mode", human ? "人手同卷" : "机器体能");
  text("progress", msg.step + "/" + msg.total);
  text("remaining", count);
  text("instruction", msg.label);
  const hint = intent.end_px ? "从十字滑到箭头 · " + intent.duration_ms + " ms"
    : count > 1 ? "在同一靶心连续点击 " + count + " 次"
    : module === "timing_solenoid" ? "按住靶心，圆环填满时松开"
    : "轻触十字中心";
  text("hint", human ? hint : "机器执行中，请勿触屏");
  show("instruction", true);
  show("hint", true);
  if (motion.matches) {
    for (const id of ["guide","cue"]) $(id).animate?.([{opacity:.35},{opacity:1}], 145);
  }
}

function feedback(msg) {
  if (question?.trace !== msg.trace) return;
  answered = true;
  document.body.classList.add("answered");
  cancelAnimationFrame(tick);
  const measured = msg.frechet_px ?? msg.error_px;
  const issues = {missed:"漏点", split:"断触", stuck:"粘手"};
  const details = [...new Set(msg.anomalies || [])].map(k => issues[k] || k);
  if (msg.dwell_error_ms != null && question.module === "timing_solenoid") {
    details.push("时差 " + Math.round(msg.dwell_error_ms) + " ms");
  }
  const sign = {PASS:"✓", WARN:"△", FAIL:"×"}[msg.status];
  const label = msg.frechet_px == null ? "偏差 " : "轨迹偏差 ";
  const result = measured == null ? "未测到落点" : label + measured.toFixed(1) + " px";
  $("feedback").dataset.status = msg.status;
  text("feedback", [sign + " " + result, ...details].join(" · "));
  show("hint", false);
  show("instruction", false);
  show("feedback", true);
}

connect("puppet", msg => {
  switch (msg.type) {
    case "sync_ready":
      synced = true;
      slot = msg.slot_id;
      text("rtt", "RTT " + msg.rtt_ms.toFixed(1) + " ms");
      idle("靶纸已就绪", "请在电脑「体能考场」选择考卷并开始");
      break;
    case "offline":
      synced = false;
      text("rtt", "RTT —");
      idle("连接已断开", msg.detail || "请检查网络连接");
      break;
    case "step_prompt": prompt(msg); break;
    case "step_feedback": feedback(msg); break;
    case "exam_end": idle("本次考试已结束", msg.detail); break;
  }
});

function charge() {
  const elapsed = now() - charging;
  const ratio = Math.max(0, Math.min(1, elapsed / question.intent.dwell_ms));
  $("charge").setAttribute("stroke-dashoffset", String(1 - ratio));
  if (ratio < 1) tick = requestAnimationFrame(charge);
  else $("charge").setAttribute("stroke", "#08876E");
}

function draw(p) {
  const {x_px:x,y_px:y,action,pointer_id:id} = p;
  const prev = points.get(id);
  if (action === "down") {
    ink.beginPath();
    ink.arc(x,y,6,0,2*Math.PI);
    ink.fillStyle = "#08876E";
    ink.fill();
    ink.lineWidth = 1.5;
    ink.strokeStyle = "white";
    ink.stroke();
    if (question?.module === "timing_solenoid" && question.count === 1 && !answered) {
      charging = p.ts_ms;
      cancelAnimationFrame(tick);
      charge();
    }
  } else if (prev) {
    const ds = Math.hypot(x - prev.x_px, y - prev.y_px);
    const speed = 1000 * ds / Math.max(1, p.ts_ms - prev.ts_ms) / paper.clientWidth;
    ink.strokeStyle = speed < .6 ? "#08876E" : speed < 2 ? "#2563EB" : "#D97706";
    ink.lineWidth = 4;
    ink.beginPath();
    ink.moveTo(prev.x_px, prev.y_px);
    ink.lineTo(x,y);
    ink.stroke();
  }
  if (action === "up" || action === "cancel") {
    cancelAnimationFrame(tick);
    points.delete(id);
    if (action === "up" && remaining > 0) text("remaining", --remaining);
  } else points.set(id,p);
}

function flush() {
  cancelAnimationFrame(frame);
  const trace = answered ? "" : question?.trace || "";
  while (queue.length) send({type:"touch_batch", trace, events:queue.splice(0,256)});
}

function record(point) {
  draw(point);
  queue.push(point);
  // Keep down events until touchstart has had a chance to report the contact ellipse.
  if (point.action === "up" || point.action === "cancel" || queue.length >= 256) flush();
  else if (queue.length === 1) frame = requestAnimationFrame(flush);
}

function ellipse(p, w, h) {
  const floor = p.native ? 0 : 1;
  if (w > floor && h > floor) {
    p.touch_major = Math.max(w,h);
    p.touch_minor = Math.min(w,h);
  }
}

// Pointer and Touch identifiers need not agree. Do not assign one finger's shape to another.
for (const type of ["touchstart","touchmove","touchend","touchcancel"]) {
  paper.addEventListener(type, e => {
    if (!synced || native) return;
    for (const t of e.changedTouches) {
      if (type === "touchstart" || type === "touchmove") radii.set(t.identifier,t);
      else radii.delete(t.identifier);
    }
    if (active.size === 1 && radii.size === 1) {
      const touch = radii.values().next().value;
      for (const p of queue) {
        if (p.touch_major == null) ellipse(p, 2*touch.radiusX, 2*touch.radiusY);
      }
    }
  }, {passive:true});
}

for (const action of ["down","move","up","cancel"]) {
  paper.addEventListener("pointer"+action, e => {
    if (!synced || native) return;
    const id = e.pointerId;
    if (action === "down") {
      active.set(id, {anchor:now(), stamp:e.timeStamp});
      if (e.isTrusted) paper.setPointerCapture(id);
    }
    const stroke = active.get(id);
    if (!stroke) return;
    const samples = action === "move" && e.getCoalescedEvents?.();
    const rect = paper.getBoundingClientRect();
    for (const p of samples?.length ? samples : [e]) {
      const event = {
        action, pointer_id:id, x_px:p.clientX - rect.left, y_px:p.clientY - rect.top,
        ts_ms:stroke.anchor + (p.timeStamp - stroke.stamp), pressure:p.pressure
      };
      ellipse(event, p.width, p.height);
      if (event.touch_major == null && active.size === 1 && radii.size === 1) {
        const t = radii.values().next().value;
        ellipse(event, 2*t.radiusX, 2*t.radiusY);
      }
      record(event);
    }
    if (action === "up" || action === "cancel") active.delete(id);
  });
}

// Native shells may supply CSS coordinates directly or declare their source resolution.
window.__LOOM_NATIVE_TOUCH__ = input => {
  if (!synced || !input) return;
  native = true;
  for (const p of [].concat(input.events || input)) {
    if (!p || typeof p !== "object") continue;
    const [w,h] = p.screen_px || input.screen_px || [innerWidth, innerHeight];
    const sx = innerWidth / w, sy = innerHeight / h;
    const x = (p.x_px ?? p.x) * sx, y = (p.y_px ?? p.y) * sy;
    if (!Number.isFinite(x+y) || !["down","move","up","cancel"].includes(p.action)) continue;
    const stamp = Number(p.ts_ms ?? p.t_client_ms ?? now());
    if (!Number.isFinite(stamp)) continue;
    // A native monotonic clock may start at boot, well before the browser session.
    if (stamp <= 1e12) nativeEpoch ??= now() - stamp;
    const event = {
      native:true, pointer_id:p.pointer_id ?? p.pointerId ?? 0, action:p.action,
      x_px:x, y_px:y, ts_ms:stamp > 1e12 ? stamp : nativeEpoch + stamp,
      pressure:p.pressure
    };
    ellipse(event, (p.touchMajor ?? p.touch_major) * sx, (p.touchMinor ?? p.touch_minor) * sy);
    record(event);
  }
};
