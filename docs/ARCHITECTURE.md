# 一次动作怎样变成体检单

```text
手机 /cloth/  →  arena-bridge.js  →  server.py  →  触控组装  ┐
舞台触控流    →  virtual_bridge.py  →  场景映射              ├→ SQLite
离线模拟      →  local_sim.py 或合成参考卷                    ┘
电脑 / 或 CLI  →  选两份记录  →  engine/analyzer.py  →  报告与对比

电脑 / 或 CLI  →  exams/registry.py  →  physical/runner.py  →  逐题进度
  网关 / 虚拟舞台 / 手机靶纸 / 回放  →  时间窗口归因与物理指标  →  exam_results
  exams/self_audit.py  →  物理与行为测量程序  →  混淆矩阵     →  exam_results
  最近一次机器体能、行为报告与考官自检  →  report/joint.py  →  综合联考总单
```

## 入口和数据流

- `cli.py` 保留既有命令，`evaluate` 与 `analyze` 同参。`exam_cli.py` 提供 `eval-list`、`eval-run`、`eval-diff` 和 `self-audit`。`validate-config` 一并校验探针策略及十套考卷。`exams/registry.py` 按注册名加载 `config/exams/` 中的 YAML 并验证类型、编号和内容。
- `serve` 把生效的监听地址、端口和配置路径交给 `server.create_app`。`config.py` 依次合并基础配置、预设、工作区覆盖和显式命令参数。`base_config` 相对覆盖文件解析，策略和存储仍按基础配置定位。默认监听 `0.0.0.0:8790`，`virtual` 预设仅监听本机。工作区常用 8791，显式配置不触发自动换端口。
- `server.py` 托管手机场景、时钟校准、触控上报和在线连接。`ingest/stroke_assembler.py` 按会话与手指编号拼接从按下到抬起的动作。写入整批成功后才更新手指状态，未抬手的触控不计入进度。
- `console.py` 提供 `/` 和本机管理接口，`web.py` 负责构建资源、兼容地址和缺失页面提示。控制台轮询手机连接和各槽已落库的动作。连接数来自 WebSocket，动作数来自 SQLite，两者可能暂时不同。
- `ingest/capture.py` 是 CLI 和网页共用的只读旁路录制入口。`red_probe/runner.py` 按相同策略选择本地模拟或虚拟机柜。`red_probe/gateway_client.py` 只允许空闲虚拟驱动，实体体能考使用独立的 `physical/gateway_client.py`。
- `engine/analyzer.py` 对两卷提取特征。`scorer.py` 只接收测量结果和配置，评分后才整理排查建议。`report/` 负责 HTML、JSON、公式和图表。

## 前端入口和发布

所有 Web 源码集中在 `frontend/`。Vite 通过多个 HTML 入口分包，桌面与手机共用同一个 FastAPI 进程和协议。

| 用户入口 | 源码 | 职责 |
| --- | --- | --- |
| `/` | `src/main.tsx`、`src/Hall.tsx`、`src/navigation.ts` | React 根组件、Ant Design v5 浅色主题、TanStack Query 缓存、四个一级页面和抽屉路由 |
| 仿人评测 `#home` | `src/workbench/Guided.tsx`、`Recording.tsx`、`Workbench.tsx` | 默认页。我的答卷提供标准答案，机器是唯一考生。扫码、补录、机器作答和阅卷都在同一页。默认旁路记录，专项、时长、端口、策略和主动探针在高级设置里 |
| 硬件校准 `#hardware` | `src/workbench/Hardware.tsx`、`readiness.ts` | 按驱动与槽位检查虚拟舞台或真机靶纸。默认标准校准，可切装机速检或专项。只核对规划与实测触控 |
| 考卷档案 `#library` | `src/archive/` | 默认列出我的答卷、机器答卷、硬件校准单。`records.ts` 按角色、来源、模式和题组分类并限制配对。切换「开发记录」查看模拟、自检与人手实验 |
| 公式实验室 `#lessons` | `src/insights/` | 14 节滑杆实验和本机 MathML 教材。在报告展开「看公式和例子」，再点「去公式实验室动手试」进入对应章节 |
| 右上角「开发与自检」 | `src/Hall.tsx`、`src/workbench/Hardware.tsx`、`Pair.tsx` | 离线模拟试跑、考官自检、人手同卷实验、自选模拟卷、综合联考总单和开发记录。人手实验只叠画后端核对过的同题轨迹 |
| 手机连接与任务进度 | `src/session/` | `PhoneDesk.tsx` 提供扫码和遥控，`Live.tsx` 让首页与任务抽屉共用进度组件 |
| `/mobile`、`/puppet/` | `mobile/index.html`、`puppet/index.html`、`src/mobile/` | 手机控制通道、校时、引导画布与逐指针触控 |
| `/cloth/`、`/cloth/swipe`、`/cloth/chat` | `cloth/`、`src/cloth/` | 场景、自然样本清单和独立桥接 SDK |

`src/api/` 用强类型请求与查询 Hooks 读写考场数据。发考等写操作禁用自动重试。手机端使用原生 DOM 与严格 TypeScript，触控采集不经过 React 渲染。控制通道协议集中在 `src/mobile/protocol.ts`，录制事件在 `src/cloth/events.ts`。原始布局只维护 `frontend/public/cloth/layout.json`，发布后手机和 Python 虚拟场景读取同一份产物。

开发时在 `frontend/` 运行 `npm ci` 和 `npm run dev`，Vite 将 `/api`、`/ws` 转到本机后端。发布时运行 `npm run build`，将生成的 `src/loom_arena/web_dist/` 与源码一并提交。产物包含 HTML、带内容哈希的 JS 与 CSS、布局、SDK 普通脚本和入口清单。FastAPI 直接返回这些本地文件，管理接口仍限本机，日常启动不运行 Node。页面产物缺失时返回 503 与中文构建指引。

## 手机连接和校时

`mobile.py` 提供 `/mobile`、`/puppet/` 和 `/ws/mobile`。`web.py` 通过 Vite 清单兼容原模块地址 `/mobile-assets/channel.js`。手机与电脑连接同一个考场服务。每个槽位只能注册一个在线终端。切换页面后重新连接和校时。靶纸视口变化会重新加载页面，考试期间请保持屏幕方向与浏览器视口稳定。

1. `/ws/mobile` 首包 `hello` 携带 `mode`、`slot_id`、视口 `width`、`height`、`dpr` 和可选 `run_id`。服务端依次发 5 轮 `sync_ping`，客户端以相同 `seq` 回复 `sync_pong`。10 秒内完成握手后返回 `sync_ready`。重复槽号或格式错误会关闭连接。
2. 设主机发送和收到应答时间为 `a,d`，手机接收和回复时间为 `b,c`，单位毫秒。`RTT = (d-a) - (c-b)`，手机相对主机偏移 `offset = ((b-a)+(c-d))/2`。取 RTT 最低的三轮偏移中位数，界面显示全部五轮 RTT 中位数。手机触点用 `ts_ms - offset` 折回主机时钟，超出接收时刻 ±10 秒的样本拒收。
3. 电脑经本机接口下发 `switch_mode`。靶纸按 `step_prompt → touch_batch → step_feedback` 逐题运行，结束下发 `exam_end`。提示含题号、总数、目标屏幕、意图、趋近方向、次数和 `trace`。人手同卷每组等待抬手或取消，超时或断开会结束任务。
4. 每包 `touch_batch` 含 `trace` 和 1 至 256 个 `events`。按 `pointer_id` 记录 `down/move/up/cancel`、`x_px/y_px`、Unix 毫秒 `ts_ms`、可选压力和接触长短轴。浏览器以 CSS 像素上报，服务端按目标屏幕宽高换算。保留合并事件、TouchEvent 半径和 `window.__LOOM_NATIVE_TOUCH__` 原生接入。丢弃迟到的旧题数据。空闲靶纸用空 `trace`，支持跨槽串扰观察。
5. `/cloth/` 的 `checklist.ts` 监听已确认的 `loom:recorded`，按当前标签页的卷号和槽位累计样本，以 `checklist` 发给电脑。真实笔画与页面事件仍经独立 `arena-bridge.js` 采集。其时钟沿用 5 次 `GET /api/v1/clock/ping` 中最短往返样本，使用主机减客户端的偏移，已折算的时间不能再套用靶纸偏移。

## 机器体能链

- `eval-run` 的 `virtual`、`puppet`、`human_mirror`、`demo` 分别映射为 `virtual_stage`、`puppet_phone`、`human_mirror`、`offline_replay`。两种手机模式委托持有在线连接的本机服务并轮询任务，不会重发派发请求。`--replay` 从已保存的 `physical_report.json` 重新切笔和计算，使用新编号，记录 `environment.original_id`。
- 网关客户端先订阅 `/ws/v1/racks/{rack_id}/events`，在 `/api/v1/racks/{rack_id}/` 下读取 `status` 和 `slots`。核对驱动、空闲、抬笔、无在途任务、可执行和槽号唯一性。`POST actions` 传 `X-Loom-Trace-Id` 与 `intent`，选项为 `profile=human_default`、`include_plan=true`、`dry_run=false`。硬件报警、事件断开、回执异常等会阻止继续派发。禁止自动重试或复位。
- `physical/projection.py` 用纯 NumPy 实现 Hartley 归一化四点 DLT 和正逆映射，拦截退化标定。`runner.prepare` 根据真实槽位分辨率、标定与安全余量生成整份题目。滑动按毫米长度和生产配置估计端点扰动、曲线、微颤及停留余量，按 1200 至 15000 mm/min 夹紧时间，在 1500 ms 通电预算内预留 50 ms。无安全区间时拒绝发考。
- 单槽虚拟体能优先订阅 `/ws/mock-phone/{slot_id}` 的 `touch`，多槽或单槽连接失败时订阅 `/ws/stage` 的 `mock_phone_touch`。读 `slot_id`、`u/v`、`action` 和 `ts_ms`，兼容 `timestamp_ms`，舞台与网关应使用可比较的主机时钟。舞台或靶纸缺少源时间时退回接收时间，过滤同一手指间隔不足 4 ms 的回退移动点，保留按下和抬起边界。
- 每组串行执行，统一等待尾包。触控归因从预空移或动作接收前 120 ms 到完成后 180 ms，组内相邻窗口按两次动作之间的中点截断。`attribution.py` 按槽位与指针切笔，统计漏点、断触、粘手和其他槽位的按下事件。`metrics.py` 以 L2 接触路径为尺，先按 0.5 mm 细采样再算离散 Fréchet。规划偏移、执行偏差及机手同卷对比的基准各自独立，见 [SPEC](SPEC.md)。

## Weaver 旁路核验

`capture` 只读舞台，全部订阅成功后开始计时。`--weaver-port` 可选，指向本机 Weaver HTTP 端口。录制完成后 `ingest/weaver.py` 只向 `127.0.0.1` 读取 `GET /api/v1/traces?limit=500` 及相关 `/api/v1/traces/{trace_id}`。单请求超时 2 秒，总预算 12 秒。

对同一槽位、同一 trace 的 `intent` 和 `executed` 配对，只认 `tap/swipe`、目标槽号相符、执行后压头抬起且耗时在 0 至 30 秒开区间内的记录。完整笔画必须落在该时窗内（两端各容许 10 ms），终点距 `final_px` 不超过 30 px。每次匹配须唯一，每一笔都要覆盖。全部核验后才写入 `capture_traces`。

`engine/analyzer.py` 在评分结束后核对真人参考卷、舞台旁路及完整笔画集合。缺少端口、超时、记录超出可查询范围或证据不全时，旁路维持虚拟来源。策略名、卷名和导入元数据无法单独取得实战等级。该核对仅确认行为来源，触点仍来自虚拟舞台。

## SQLite 如何兼容旧库

默认库为 `data/loom_arena.sqlite3`，部署库以 `arena.db_path` 为准。数据库启用 WAL 和外键。打开旧库时用 `CREATE TABLE IF NOT EXISTS` 与 `CREATE INDEX IF NOT EXISTS` 增量建表和索引，不重建或清空旧表。关系表中的采集时间按 Unix 纪元毫秒保存，体能报告另含 ISO 创建时间及相对时长。

| 表 | 内容 |
| --- | --- |
| `runs` | 一份卷子的编号、备注、角色、来源、策略、创建时间及元数据 |
| `sessions` | 同一台设备一次连续录制。包含账号、槽位、场景、屏幕大小、可选物理坐标和起止时间 |
| `touch_strokes` | 按下到抬起的完整轨迹。点列依次为 x、y、时间、接触长轴、短轴、压力 |
| `ui_events` | 页面当时发生的事，例如展示、切图、选择、发消息 |
| `arena_default` | 最多一条默认标准卷引用。只接受有动作的真人卷 |
| `arena_results` | 按机器卷与参考卷编号保存最近一次报告、分数和判定。列表取最新结果，打开时显示当前备注 |
| `exam_results` | 以 `run_id` 保存机器体能、人手同卷和考官自检的独立报告快照，`kind` 分别为 `physical`、`human_mirror`、`audit`。`exam_recent` 按类型、考卷和创建时间索引 |
| `capture_traces` | 以 `stroke_id` 为主键保存本机核对得到的 `trace_id` 与 `run_id`，外键关联完整笔画和行为卷 |

改备注不改编号或来源。硬件、人手实验和自检改名只更新 `exam_results.title`，保留原始报告快照。重新录制后请重新分析，已出报告保留评分时的样本数。删除行为卷会级联清除关联会话、动作、事件、默认指针、核验记录和行为报告快照。独立导出的文件仍在。JSONL 的导出与回放只处理行为原始记录，保留 ID 和来源，冲突时整批回滚。体能和自检快照独立保存。

迁移回归需核对原始卷号和记录内容，并在同一部署库执行 `PRAGMA integrity_check` 和 `PRAGMA foreign_key_check`。前者应仅返回 `ok`，后者应为空集。

## 控制台接口

下表路径均在 `/api/v1/console` 下。本机管理校验连接来源、Host、Origin 与跨站请求标记。`/`、`/api/v1/runs`、`/api/v1/cloth/config` 和干扰注入同样限本机。手机可经局域网访问入口、校时、场景采集参数 `/api/v1/ingest/scene`、注册及结束会话、`/ws/mobile`、`/ws/cloth/{session_id}` 和 `POST /api/v1/ingest/batch`。手机录制需使用本机已创建的卷号，详见 [PROTOCOL_CLOTH_SDK](PROTOCOL_CLOTH_SDK.md)。

| 方法 | 用途 |
| --- | --- |
| `GET /settings`、`GET /environment` | 实际端口、可用局域网地址、默认考试选项，以及舞台槽位和网关驱动状态 |
| `GET /library` | 列表、默认卷、在线状态和最新报告摘要 |
| `GET /qr?host=…&run_id=…` | 仅为本机可选地址生成指向 `/mobile` 的 PNG 二维码，`run_id` 可省略或指定真人卷 |
| `GET /phones`、`POST /phones/{slot}/switch` | 查询在线手机、校时与进度。切换目标为 `mobile/puppet/cloth/swipe/chat`，可附真人卷号 |
| `GET /exams` | 列出注册考卷，支持 `kind`、`difficulty`、`scenario`、`max_seconds` |
| `POST /physical` | 传 `exam`、`mode` 和 `slot_id`，返回 202 与任务编号。`GET /jobs` 查看 `running/grading/done/failed` |
| `POST /self-audit` | 兼容原同步调用，等待同一个后台自检任务完成，再返回混淆矩阵、逐项证据和留出来源 |
| `GET /exam-results`、`GET /exam-results/{rid}.json` | 体能、人手同卷及考官自检摘要与完整快照 |
| `PATCH /exam-results/{rid}` | 传 `name` 修改档案备注，不能改评分、来源或设为默认标准卷 |
| `DELETE /exam-results/{rid}` | 本机删除指定快照。考试或自检进行中返回 409，记录不存在返回 404。不会删除独立导出文件或改写其他卷 |
| `GET /exam-results/{rid}.html` | 打开报告，体能卷可传 `previous` 做前后对比或 `human` 生成同卷对照，支持 `download=true` |
| `GET /joint_scorecard.html` | 最近机器体能、行为和自检的综合总单，支持 `download=true` |
| `GET /activity?run_id=…` | 在线数、是否结束及每台设备的已保存动作数 |
| `PATCH /runs/{rid}`、`DELETE /runs/{rid}` | 改 `name`、设置 `make_default` 或删除。在线录制和考试期间有删除保护 |
| `POST /jobs`、`GET /jobs` | 提交任务返回 202 与任务编号，查询最近一次进度。模式为 `capture`、`gateway`、`sim_local`、`analyze`、`diff`、`demo` 或 `self-audit` |
| `POST /jobs/{job_id}/stop` | 让旁路录制提前结束，随后自动评分 |
| `GET /report`、`GET /report.json` | 指定 `candidate` 和 `baseline`。HTML 另支持 `previous` 对比及 `download=true` 下载 |
| `GET /lessons` | 带原生 MathML 与 SVG 的 14 节公式课 |

服务按单进程运行。任务状态和在线连接在进程内，刷新网页能继续查看，重启服务不会恢复进行中的任务。一次接收一个网页任务，重复请求返回 409。耗时的模拟和评分在工作线程执行，结束后可从库中再次打开结果。

## 评测状态和错误恢复

`Guided.tsx` 同时决定步骤条和正文。第一步按 `/activity` 的已保存动作与有效滑动数显示录制状态，`#record` 在原位展开二维码。手机结束录制后可进入第二步，未满 20 条时须明确选择只测已有项目。机器交卷进入 `grading` 即切到第三步，完成后地址保留 `baseline` 和 `candidate`。体检单列出习惯差异和客观风险，可用同一标准卷重算前后两份机器答卷。

`Hall.tsx` 统一轮询任务，`Live.tsx` 按 `phase`、`detail` 和 `total_elapsed` 展示动画、当前工作和连续计时。总秒数从受理任务起按单调时钟计算，完成或失败后冻结。`elapsed` 仍供采集倒计时使用。进入阅卷后收起各槽计数。工作线程在实际计算时上报两轮分析、置换检验、模型交叉验证各折或自检的物理、行为、留出阶段。自检完成按 `run_id` 打开快照。

抽屉用 `back` 保留底层页面，关闭进度抽屉不取消任务。报告跳到公式课时用 `returnTo` 保留报告地址。加载报告时先显示骨架屏，`ReportFrame.tsx` 只在嵌入视图中收拢重复的来源说明，原始 JSON 和 Python 导出的单文件 HTML 保留完整溯源。顶层和抽屉的错误边界提供重试和返回入口。发考、设默认和删除只由用户明确触发。

空闲时任务和手机每 30 秒轮询，档案、标准卷与环境每 60 秒更新。连接页和录制页约 1.2 秒核对进度，设备检查每 5 秒刷新，发考后约半秒追踪任务。环境保留原 `gateway` 字段，实体驱动额外返回 `hardware_ready`，核对机架、空闲、抬笔、无在途动作及非只读。实际发考仍执行完整网关预检。旁路按发现的设备订阅，主动探针才要求配置的槽位齐全。
