# 手机录制协议 · 怎么把一次操作交给考官

## 1. 手机负责展示，桥接脚本负责记录

用一次点赞来理解。原始触控记录手指点在哪里、按了多久，页面事件记录这是一次喜欢。两者用同一会话和时钟对齐。网页本身无需知道评分规则。

- **手机场景（`swipe.js` / `chat.js` 或未来外部 `magic-cloth` 仓库）**：完全不知道 `loom-arena` 的存在。它只负责渲染界面、响应触控，并在关键业务交互发生时向 `window` 派发标准浏览器 `CustomEvent("cloth:event", { detail })`。
- **录制桥接脚本（`arena-bridge.js`）**：一个独立的轻量 JS 文件（可从 `http://<arena_host>:8790/sdk/arena-bridge.js` 引入）。它自动完成 4 件事：
  1. 解析 URL 参数或全局配置 `window.LOOM_ARENA_CONFIG`（`run_id`、`role`、`account_id`、`slot_id`、`scene`、`api_base`）。
  2. 注册全局 `pointerdown` / `pointermove`（优先调用 `event.getCoalescedEvents()`）/ `pointerup` / `pointercancel`，并预留 `window.__LOOM_NATIVE_TOUCH__` 回调以接收真机原生壳注入的 `touchMajor` / `touchMinor` / `pressure`。
  3. 监听 `window.addEventListener("cloth:event", ...)`，捕获所有语义事件并附带当前活跃按钮/输入框的 `target_id` 与 `target_bbox`（归一化或屏幕像素坐标）。
  4. 执行 5 轮 `/api/v1/clock/ping` 校准本地与服务端时间偏移，按批次（每 500ms 或每 20 条事件或 `visibilitychange`/`pagehide`）经 HTTP `POST /api/v1/ingest/batch`（或 WS `/ws/cloth/{session_id}`）上报，同时监听后端下发的干扰注入指令。

## 2. 页面上发生了什么 (`cloth:event` / `arena.event.v1`)

所有 `ui_events` 使用同样的外层字段。下面展示的是结构，实际使用时还要按表填入对应的 `payload`。

```json
{
  "schema": "arena.event.v1",
  "session_id": "ses_0194...",
  "event_type": "swipe.decision",
  "ts_ms": 1766182001234.5,
  "payload": {}
}
```

### 2.1 `swipe_deck`（卡片划选）事件

| `event_type` | 触发时机 | 必须包含的 `payload` 字段 |
| :--- | :--- | :--- |
| `card.shown` | 新卡片进入视野开始计时 | `card_id`, `bio_length` (int), `photo_count` (int), `tag_count` (int), `complexity_score` (float 0~1) |
| `card.photo_switch` | 点击卡片左/右半区切图 | `card_id`, `photo_index`, `direction` (`prev`/`next`) |
| `card.detail_toggle` | 展开或收起用户简介详情 | `card_id`, `expanded` (bool) |
| `swipe.decision` | 完成左滑/右滑或点击喜欢/不喜欢按钮 | `card_id`, `decision` (`like`/`nope`/`superlike`), `trigger` (`drag`/`button`), `dwell_before_decision_ms` (float), `card_complexity` (float) |
| `swipe.rebound` | 拖动距离未过阈值弹回 | `card_id`, `drag_distance_px` (float) |

### 2.2 `chat_dm`（私信聊天）事件

| `event_type` | 触发时机 | 必须包含的 `payload` 字段 |
| :--- | :--- | :--- |
| `chat.msg_received` | 对端发来新消息（开始阅读计时） | `msg_id`, `char_count` (int), `is_question` (bool) |
| `chat.input_focus` | 聚焦输入框/唤起软键盘 | `read_latency_ms` (float \| null) |
| `chat.key_press` | 按下虚拟键盘或系统键盘按键 | `key` (str), `is_backspace` (bool), `key_center_px` (`[x, y]` \| null), `hold_ms` (float \| null), `flight_ms` (float \| null), `prev_key_dist_px` (float \| null) |
| `chat.msg_sent` | 点击发送按钮发出消息 | `msg_id`, `char_count` (int), `compose_duration_ms` (float), `backspace_count` (int), `reply_to_char_count` (int \| null) |
| `chat.scroll` | 滑动查看历史消息 | `delta_y_px` (float) |

### 2.3 突然出现的弹窗和滑块

| `event_type` | 触发时机 | 必须包含的 `payload` 字段 |
| :--- | :--- | :--- |
| `interference.shown` | 弹出匹配弹窗/VIP弹窗/简易滑块校验 | `interference_id`, `kind` (`match_modal`/`promo_popup`/`slide_captcha`), `dismiss_bbox_px` |
| `interference.dismissed` | 用户或机器人关闭/通过弹窗 | `interference_id`, `kind`, `reaction_ms` (float), `success` (bool) |

## 3. 手指点在哪里、何时抬起

```json
{
  "session_id": "ses_0194...",
  "pointer_id": 1,
  "action": "down | move | up | cancel",
  "x_px": 542.3,
  "y_px": 1410.8,
  "ts_ms": 1766182001240.2,
  "touch_major": null,
  "touch_minor": null,
  "pressure": null,
  "target_id": "btn_like",
  "target_bbox_px": [690, 2040, 870, 2220]
}
```

服务端 `StrokeAssembler` 将同一 `session_id` + `pointer_id` 下从 `down` 到 `up` 的序列组装为一条 `TouchStroke`：
- 首尾位移 < `max(12, 0.022 × screen_w)` 且持续时间 < `500 ms` 记为 `tap`（若 `target_id` 以 `key_` 开头则记为 `key_tap`）。其余记为 `swipe`。屏宽与触点坐标使用相同单位，浏览器用 CSS 像素，虚拟舞台用设备像素。
- 支持按完整 `TouchStroke` 批量上报或按原子 `TouchPoint` 流式上报。

## 4. 手机录制接口（默认 8790）

| 方法与路径 | 说明 |
| :--- | :--- |
| `GET /health` | 返回 `{"status": "ok", "version": "0.1.0"}` |
| `GET /api/v1/clock/ping` | 返回 `{"server_ts_ms": <float>}`，供前端 5 轮时钟偏移校准 |
| `POST /api/v1/runs` | 新建一份考卷（`name`, `role`, `baseline_source`, `strategy_name`） |
| `GET /api/v1/runs` | 列出所有考卷、会话和动作数 |
| `POST /api/v1/sessions` | 登记一段连续录制（绑定 `run_id`, `account_id`, `slot_id`, `scene`, 屏幕分辨率与可选物理坐标 `slot_pos_mm`） |
| `POST /api/v1/sessions/{session_id}/end` | 结束录制并丢弃还没有抬手的触控 |
| `POST /api/v1/ingest/batch` | 批量写入 `touch_points`、`strokes` 和 `ui_events` |
| `WS /ws/cloth/{session_id}` | 双向实时通道：上行批量事件，下行实时推送 `interference.inject` 干扰指令 |
| `POST /api/v1/sessions/{session_id}/inject` | 主动向指定在线会话注入一次弹窗/滑块干扰 |
| `GET /cloth/`、`/cloth/swipe`、`/cloth/chat` | 托管 Magic Cloth Starter Pack 静态场景页 |
| `GET /sdk/arena-bridge.js` | 提供可被本机或外部 `magic-cloth` 跨域引用的遥测桥接脚本 |

## 5. 舞台上没有手机浏览器，怎样录动作

当测试运行在 `loom-gateway` (`:8760`) + `virtual-loom-3d` (`:8770`) 上且未打开真机浏览器时：

1. `VirtualStageBridge` 先调用 `GET http://127.0.0.1:8760/api/v1/racks/{rack_id}/slots`（或 `:8770/api/slots`）获取每个槽位的屏幕分辨率与 4 角点物理中心坐标 `(slot_pos_x_mm, slot_pos_y_mm)`（供 L3 物理距离相关性分析使用）。
2. 订阅 `:8770/ws/mock-phone/{slot_id}`（或回退到 `:8770/ws/stage`），消费带服务端 `ts_ms` 的 `down`/`move`/`up` 触控帧。
3. 将每条闭合的 `TouchStroke` 送入本地确定性 `VirtualSceneModel`（与手机场景共用 `cloth_web/layout.json` 里的按钮位置）：
   - 判定命中的按钮（`btn_like`、`btn_nope`、`key_*`、`btn_send`）或划卡方向（左滑/右滑），自动合成对应的 `ui_events`（如 `card.shown` → `swipe.decision`、`chat.key_press` → `chat.msg_sent`），与真实触控流一并落入 SQLite。
4. 实测的是触控时间和坐标。页面事件由布局推算，场景配错会影响阅读、划卡和打字指标。旁路录制只订阅消息，不向设备发指令。

## 6. 从电脑发起手机录制

控制台先通过原来的 `POST /api/v1/runs` 创建真人卷，再生成带有 `run_id` 的 `/cloth/` 地址。进入场景后脚本注册会话、建立 WebSocket。每次切换场景都结束当前会话并复用同一份卷。电脑通过[管理接口](ARCHITECTURE.md)查询已落库的动作计数。扫码链接中的端口来自最终生效的服务配置。

浏览器与原生壳若都提供完整触控流，请通过 `window.LOOM_ARENA_CONFIG.native_only = true` 关闭浏览器指针采样，避免一根手指被记两次。
