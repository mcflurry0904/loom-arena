import { connect, navigate } from "./channel.js";

const byId = id => document.getElementById(id);
const url = new URL(location.href);
const current = url.searchParams.get("slot_id") || "phone_01";
const editor = byId("editor");
const input = byId("slot-input");
const change = byId("change-slot");
const modes = ["puppet", "cloth"];
byId("slot").textContent = current;

for (let n = 1; n <= 8; n++) {
  byId("slots").append(new Option("", "phone_0" + n));
}
function edit(open) {
  editor.hidden = !open;
  change.setAttribute("aria-expanded", String(open));
  change.textContent = open ? "取消" : "切换槽位";
  if (open) {
    input.value = current;
    input.focus();
    input.select();
  } else {
    change.focus();
  }
}

change.addEventListener("click", () => edit(editor.hidden));
editor.addEventListener("submit", event => {
  event.preventDefault();
  if (input.value === current) {
    edit(false);
    return;
  }
  url.searchParams.set("slot_id", input.value);
  location.replace(url.href);
});
byId("retry").addEventListener("click", () => location.reload());

for (const mode of modes) {
  byId(mode).addEventListener("click", () => navigate(mode));
}

connect("mobile", message => {
  if (!["sync_ready", "offline"].includes(message.type)) return;
  const ready = message.type === "sync_ready";
  document.body.dataset.state = ready ? "ready" : "offline";
  byId("status").textContent = ready ? "已连接" : "已断开";
  byId("slot").textContent = message.slot_id || current;
  byId("rounds").textContent = ready ? `${message.rounds}/5 轮` : "0/5 轮";
  byId("rtt").textContent = ready ? `${Number(message.rtt_ms).toFixed(1)} ms` : "— ms";
  byId("warning").hidden = ready;
  byId("detail").textContent = ready ? "" : message.detail || "请确认电脑和手机在同一局域网。";
  for (const mode of modes) byId(mode).disabled = !ready;
});
