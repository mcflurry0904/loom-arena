# 手机录制协议 · 怎么把一次操作交给考官

## 1. 手机负责展示，桥接脚本负责记录

用一次点赞来理解。原始触控记录手指点在哪里、按了多久，页面事件记录这是一次喜欢。两者用同一会话和时钟对齐。网页本身无需知道评分规则。

- **手机场景**由 `frontend/src/cloth/swipe.ts` 和 `chat.ts` 实现。它们负责渲染界面、响应触控，通过 `events.ts` 向 `window` 派发标准浏览器 `CustomEvent("cloth:event", { detail })`。两个场景模块均不依赖考场 WebSocket 或评分逻辑。
- **录制桥接脚本**从 `frontend/src/cloth/arena-bridge.ts` 独立打包为普通脚本。外部场景可以直接用 `<script src="http://<arena_host>:8790/sdk/arena-bridge.js"></script>` 引入，地址中的主机与端口按实际部署替换。脚本自动完成四件事。
  1. 解析 URL 参数或全局配置 `window.LOOM_ARENA_CONFIG`（`run_id`、`role`、`account_id`、`slot_id`、`scene`、`api_base`）。
  2. 注册全局 `pointerdown` / `pointermove`（优先调用 `event.getCoalescedEvents()`）/ `pointerup` / `pointercancel`，并预留 `window.__LOOM_NATIVE_TOUCH__` 回调以接收真机原生壳注入的 `touchMajor` / `touchMinor` / `pressure`。
  3. 监听 `window.addEventListener("cloth:event", ...)`，捕获语义事件，交互时附带按钮或输入框的 `target_id` 与 `target_bbox_px`（浏览器中使用 CSS 像素）。
  4. 执行 5 轮 `/api/v1/clock/ping`，用往返最快一轮的中点估算偏移。每 500 ms、积满 20 条事件或触发 `visibilitychange` / `pagehide` 时尝试写入 HTTP 批次，每批最多 40 条。内置页通过 `/ws/cloth/{session_id}` 接收干扰指令。外部 SDK 也可用该连接上报当前会话的批次。

### 构建与接入

修改手机界面或协议时，在 `frontend/` 运行 `npm ci`、`npm test` 和 `npm run build`。Vite 分别构建手机入口、靶纸与三个录制页面，输出至 `src/loom_arena/web_dist/`。高频采集使用原生 DOM 与 TypeScript，手机端无需加载桌面 React 和 Ant Design。FastAPI 直接托管产物，日常运行无需 Node。热更新开发用 `npm run dev`，`/api` 和 `/ws` 代理到本机考场。

录制 HTTP 与干扰连接的类型在 `frontend/src/cloth/client.ts`，场景事件在 `events.ts`，手机 WebSocket 报文和原生触控钩子在 `frontend/src/mobile/protocol.ts`。共享客户端 `channel.ts` 保留 `connect`、`send`、`navigate`，原模块地址 `/mobile-assets/channel.js` 继续可用。SDK 读取 `/api/v1/ingest/scene` 后设置 `window.__LOOM_CLOTH_SETTINGS__` 并派发 `cloth:settings`。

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

扫码地址使用服务实际端口，工作区可通过 `base_config` 覆盖。请只在可信测试网络使用。手机页面和采集接口可在 LAN 访问。管理接口要求连接和 Host 均为本机，浏览器请求还会检查来源。控制台使用 `127.0.0.1`，不能通过手机浏览器发考或删除考卷。

| 方法与路径 | 说明 |
| :--- | :--- |
| `GET /health` | 返回 `{"status": "ok", "version": "0.1.0"}` |
| `GET /api/v1/clock/ping` | 返回 `{"server_ts_ms": <float>}`，供前端 5 轮时钟偏移校准 |
| `GET /mobile`、`/puppet/`、`WS /ws/mobile` | 统一扫码入口、体能靶纸和手机控制通道，见第 7 节 |
| `GET /api/v1/ingest/scene` | 手机场景所需的干扰开关、类型和概率 |
| `GET /api/v1/cloth/config` | 仅本机，查看完整录制配置 |
| `POST /api/v1/runs` | 仅本机，新建一份考卷（`name`, `role`, `baseline_source`, `strategy_name`） |
| `GET /api/v1/runs` | 仅本机，列出所有考卷、会话和动作数 |
| `POST /api/v1/sessions` | 登记一段连续录制（绑定 `run_id`, `account_id`, `slot_id`, `scene`, 屏幕分辨率与可选物理坐标 `slot_pos_mm`） |
| `POST /api/v1/sessions/{session_id}/end` | 结束录制并丢弃还没有抬手的触控 |
| `POST /api/v1/ingest/batch` | 批量写入 `touch_points`、`strokes` 和 `ui_events` |
| `WS /ws/cloth/{session_id}` | 上行批量事件，下行实时推送 `interference.inject` 干扰指令 |
| `POST /api/v1/sessions/{session_id}/inject` | 仅本机，主动向指定在线会话注入一次弹窗或滑块干扰 |
| `/api/v1/console/*` | 仅本机，包括生成二维码、控制手机、发考、查看报告及删除记录 |
| `GET /cloth/`、`/cloth/swipe`、`/cloth/chat` | 录制设置、刷卡和聊天。配置外部场景时跳转并保留查询参数 |
| `GET /cloth/layout.json` | 归一化布局与本地虚构资料 |
| `GET /sdk/arena-bridge.js` | 提供可被本机或外部 `magic-cloth` 跨域引用的遥测桥接脚本 |

## 5. 舞台上没有手机浏览器，怎样录动作

当测试运行在 `loom-gateway` (`:8760`) + `virtual-loom-3d` (`:8770`) 上且未打开真机浏览器时：

1. `VirtualStageBridge` 先调用 `GET http://127.0.0.1:8760/api/v1/racks/{rack_id}/slots`（或 `:8770/api/slots`）获取每个槽位的屏幕分辨率与 4 角点物理中心坐标 `(slot_pos_x_mm, slot_pos_y_mm)`（供 L3 物理距离相关性分析使用）。
2. 订阅 `:8770/ws/mock-phone/{slot_id}`（或回退到 `:8770/ws/stage`），消费带服务端 `ts_ms` 的 `down`/`move`/`up` 触控帧。
3. 将每条闭合的 `TouchStroke` 送入本地确定性 `VirtualSceneModel`。手机和舞台共用 `frontend/public/cloth/layout.json` 声明的按钮位置，构建时原样复制至 `src/loom_arena/web_dist/cloth/layout.json`。
   - 判定命中的按钮（`btn_like`、`btn_nope`、`key_*`、`btn_send`）或划卡方向（左滑/右滑），自动合成对应的 `ui_events`（如 `card.shown` → `swipe.decision`、`chat.key_press` → `chat.msg_sent`），与真实触控流一并落入 SQLite。
4. 实测的是触控时间和坐标。页面事件由布局推算，场景配错会影响阅读、划卡和打字指标。旁路录制只订阅消息，不向设备发指令。

## 6. 从电脑发起手机录制

在「仿人评测」第一步「我的答卷」点「手机扫码作答」。电脑通过 `POST /api/v1/runs` 新建真人卷，随即在原处显示指向 `/mobile?run_id=…` 的二维码。补录时选择已有答卷，沿用原卷号。手机完成五轮校时后，可在手机选择场景，也可从电脑切到刷卡或聊天。连接手机和开始录制分开计数。只有进入具体场景，SDK 才注册会话并保存动作。

局域网手机不能直接建卷。未携带卷号时，请从电脑选卷后切换场景，或在手机端输入已有编号。切换场景会先写完待上传事件、结束当前会话，随后以同一个卷号开新会话。未能保存时留在原页重试。突然关闭浏览器或断网时，只有已收到服务端确认的批次可以保证留在库中。

内置页的 `checklist.ts` 通过 `loom:recording` 确认卷号，收到 `loom:recorded` 才按已确认批次更新清单。点击带 `data-recorder` 的录制控件不会被上报成场景触控。控制台的 `GET /api/v1/console/activity?run_id=…` 另从数据库计算动作总数和模型可用滑动数。清单的范围和计数口径见[手机场景](SCENES_DESIGN.md)。

浏览器与原生壳若都提供完整触控流，请通过 `window.LOOM_ARENA_CONFIG.native_only = true` 关闭浏览器指针采样，避免一根手指被记两次。

## 7. 统一入口和活体靶纸的 WebSocket

`/ws/mobile` 负责手机上线、时钟同步、模式切换、靶纸题目与清单进度。真人标准卷原始记录仍使用第 4 节的采集接口。两种流程不共享评分样本。

### 握手与遥控

1. 客户端发送 `{"type":"hello","mode":"mobile","slot_id":"phone_01","width":390,"height":844,"dpr":3,"run_id":""}`。宽高为 CSS 视口像素。`mode` 可为 `mobile`、`puppet` 或 `cloth`。槽位名由 1 至 64 个英文字母、数字、下划线或连字符组成，同一槽位只能有一个在线终端。
2. 连续五轮，服务端发送 `{"type":"sync_ping","seq":0,"a":1000}`，客户端按同一序号回 `{"type":"sync_pong","seq":0,"b":1102,"c":1103}`。序号从 0 到 4，a、b、c、d 分别为服务端发送、客户端接收、客户端发送、服务端接收的纪元毫秒。偏移为 `((b-a)+(c-d))/2`，往返延迟为 `(d-a)-(c-b)`。取往返最快三轮的偏移中位数和全部轮次的 RTT 中位数。
3. 服务端回 `sync_ready`，带 `rounds`、`rtt_ms` 和终端状态。握手限时 10 秒。格式错误、槽位冲突等会以 1008 关闭。请核对槽号后重连。靶纸视口改变会重新连接，进行中的考试需重开。
4. 电脑从 `GET /api/v1/console/phones` 查看在线终端。向 `POST /api/v1/console/phones/{slot}/switch` 发送 `{"mode":"swipe","run_id":"run_…"}` 后，手机收到 `switch_mode`。目标模式支持 `mobile`、`puppet`、`cloth`、`swipe`、`chat`。服务端只接受真人卷编号。体能考试进行中禁止遥控切换。
5. 只有 `cloth` 终端上报 `{"type":"checklist","counts":{"cards":5,"swipes":3,"replies":1,"interruptions":0}}`。四个字段均为非负整数，仅供展示。

正常断网后客户端等待 1.4 秒重连，页面从浏览器缓存恢复后重新握手。收到 1008 时暂停自动重连，以便修改槽位或检查报文。手机确认当前槽位五轮同步完成后才处理遥控指令及发送触控或清单。切换前若存在录制会话，先等待 `window.loomFinish()` 成功。

### 逐题采集

- 服务端向 `puppet` 发送 `step_prompt`，包含 `exam`、`step`、`total`、`trace`、`mode`、`module`、`label`、`intent`、`screen`、`direction`、`count`。题目中的坐标使用 `screen` 指定的分辨率，页面分别按视口宽、高缩放到浏览器坐标。
- 客户端回 `touch_batch`，同一题沿用同一 `trace`。每批 1 至 256 个事件，以下展示其中一个按下事件。

```json
{
  "type": "touch_batch",
  "trace": "与本题一致的编号",
  "events": [
    {"pointer_id": 1, "action": "down", "x_px": 110, "y_px": 213, "ts_ms": 1766182001240.2}
  ]
}
```

- `x_px` 和 `y_px` 相对靶纸左上角，以 CSS 像素计。可附带 `touch_major`、`touch_minor`、`pressure` 和 `native`。指针合并事件保留每个采样的时间差。浏览器没有可靠接触半径时保留空值。靶纸的 `window.__LOOM_NATIVE_TOUCH__` 支持单个事件或事件数组，也可含 `events` 和原生分辨率 `screen_px`。接管后关闭浏览器指针采样。
- 两路原生桥共用 `frontend/src/mobile/native.ts`。屏幕坐标按视口宽高分别换算，靶纸再减去画布左上角，和 PointerEvent 一致。接触椭圆的朝向未知，长短轴都乘以横纵缩放比的几何平均，按长轴在前排序。这样保持轴比，面积按横纵缩放比的乘积变化。轴值缺失、非正或非有限时省略整对。
- 服务端将客户端 `ts_ms` 减去时钟偏移。偏离接收时间超过 10 秒会拒收。缺失时回退到宿主接收时间，并滤掉同一指针 4 ms 内重复到达的移动点。上一题迟到的包不会计入当前题。
- 服务端以 `step_feedback` 回传实际偏差、异常和本题状态，整卷结束时发送 `exam_end`。人手同卷每题等待相应次数的抬起或取消，最多 45 秒。断线会唤醒等待者并结束本次考试。真人标准卷页面不接收逐题命令。
