# 维护指南 · 改哪里、先测什么

先从 [README](../README.md) 跑一场离线示例，打开体检单。下面按数据从录制到阅卷的顺序列出入口，方便定位问题。每次改动先跑对应的测试，交付前再跑[完整验收](TESTING_AND_ACCEPTANCE.md)。

| 遇到的问题 | 去哪里看 | 先跑哪些测试 |
| --- | --- | --- |
| 端口、策略、数据库位置和工作区不一致 | `config.py` 的合并顺序、`cli.serve` 的最终监听地址 | `test_config_and_storage.py` |
| 旧考卷打不开、导入后次数不对 | `models.py`、`storage.py`。原始数据与控制台管理表分开 | `test_config_and_storage.py`、`test_console.py` |
| 按下和抬起拼不起来、舞台时间不对 | `ingest/stroke_assembler.py`、`virtual_bridge.py`、`virtual_scene_model.py` | `test_stroke_and_virtual_bridge.py`、`test_ingest_hardening.py` |
| 手机切场景、网页上报或弹窗出错 | `frontend/src/cloth/` 和 `server.py`。页面只发事件，采集由桥接脚本做 | `npm test -- src/cloth`、`test_server_and_cloth_api.py` |
| 旁路录制为空、提前停止未保存 | `ingest/capture.py`。验证订阅就绪后才开始计时 | `test_capture.py` |
| 内置探针没有收到动作回执 | `red_probe/runner.py`、`gateway_client.py`，先核对虚拟驱动、槽位和物理保护 | `test_red_probe_and_e2e.py` |
| 报告分项反常 | `engine/features.py` 以及三份 `layer*.py`，先核对单位、设备、时钟和样本数 | `test_layer*.py` 和对应的 `test_*_hardening.py` |
| 总分或解释变了 | `engine/analyzer.py`、`baseline.py`、`scorer.py`。查有效权重和贡献之和 | `test_scorer_and_adversarial_proof.py`、`test_console.py` |
| 控制台、图表或公式错位 | `frontend/src/insights/` 负责网页交互，`report/` 独立生成离线文件 | `npm test`、`test_console.py`、`test_report_and_diff.py`、`scripts/check_console.py` |
| 手机入口打不开、资源缺失或分包超预算 | `web.py`、`frontend/vite.config.ts`、`frontend/scripts/check-build.mjs` | `npm run build`、手机与控制台的路由测试 |
| 考卷缺失、配置或筛选不一致 | `config/exams/{physical,behavioral}/`、`exams/registry.py`、`exam_cli.catalog` | `test_registry.py`、`test_exam_cli.py` |
| 坐标、时钟、归因异常 | `physical/projection.py`、`physical/clock_sync.py`、`physical/attribution.py` | `test_physical_geometry.py` |
| 网关拒绝、回执丢失或跨槽串扰 | `physical/gateway_client.py`、`physical/runner.py`、`physical/sources/` | `test_physical_gateway.py`、`test_physical_runner.py` |
| 门禁或机手配对异常 | `physical/metrics.py`、`physical/mirror_compare.py`、`physical/schemas.py` | `test_physical_metrics.py`、`test_exam_storage.py` |
| 考官误报、真人留出或专项健康度异常 | `exams/self_audit.py`、`exams/holdout.py`、`engine/health.py`、`ingest/weaver.py` | `test_self_audit.py`、`test_behavioral_health.py` |
| 手机同步、遥控与真人清单 | `mobile.py`、`frontend/src/mobile/`、`frontend/src/cloth/` | `npm test -- src/mobile src/cloth`、`test_mobile.py`、`test_server_and_cloth_api.py` |
| 体能图表、差值、联考与公式 | `physical/report/`、`report/joint.py`、`exams/audit_report.py` | `test_physical_charts.py`、`test_physical_report.py`、`test_joint.py`、`test_lesson_health.py` |
| 任务状态、考卷档案或命令行入口 | `exam_api.py`、`exam_cli.py`、`frontend/src/api/`、`frontend/src/archive/` | `npm test`、`test_exam_api.py`、`test_exam_cli.py`、`scripts/check_unified.py` |

## 从考卷到归档

1. 先用 `loom-arena eval-list` 检查 ID、适用场景与题量。六套体能卷将相对目标展开成每槽动作，同组连点仍是一道题。刷屏、聊天、矩阵三个专项约束场景或突出观察重点，考官自检独立运行。新增卷先覆盖小屏、大屏、单槽和多槽，再核对题组顺序、缺测说明与四种执行方式。
2. `demo` 生成离线样本，`--replay` 可从旧体能 JSON 的触点重新归因，结果另存并标记内部参考。`human_mirror` 只收人手输入。`virtual` 和 `puppet` 分别连接虚拟驱动和实体驱动，使用生产 `human_default` 与 `include_plan=true`。手机模式由持有 WebSocket 的本机服务发考。网关状态、驱动或抬笔检查失败时中止。受理状态不明时不能自动重发动作或重置设备。
3. 通过协议说明和契约测试复核跨服务字段。投影与指标留在本包，避免引入同级 Python 依赖。保留工作区 `base_config` 与原有端口。变更滑动边界时同时核对生产规划的速度、冷却和连续通电保护。
4. `storage.py` 在旧库上增量建立 `exam_results` 与 `capture_traces`。保留既有原始会话、参考卷和行为快照。新增字段给旧数据留默认值，用旧库副本做重开、迁移幂等、完整性与外键校验。实战来源需要独立证据，不从卷名或 URL 参数推断。

## 增加一个指标

先写出它想回答的现实问题，再给出单位、最少样本、不可用时的状态以及一对有差异的对照数据。把原始值留在专业明细里，主报告写清影响和具体排查位置。变更模型输入或分数时要单独说明理由并重跑独立留出测试。不可根据来源、卷名、策略名调分。

## 前端开发与发布

普通使用在仓库根目录双击「打开考场.cmd」或执行 `loom-arena serve --open`。FastAPI 直接托管已提交的构建产物，日常无需 Node 或 npm。

开发时先用一个终端在根目录运行 `loom-arena serve`，再用第二个终端进入 `frontend/`。按 `package.json` 中的 engines 选择 Node 版本。首次开发或锁文件变化时运行 `npm ci`，随后 `npm run dev` 启动热更新。Vite 将 `/api`、`/ws` 转发到本机 8790。后端端口变动时，在开发终端设置 `$env:ARENA_PORT = '8791'` 等实际值再启动。

交付前在 `frontend/` 依次执行以下命令。

```powershell
npm run typecheck
npm run lint
npm test
npm run build
```

构建会检查手机入口大小、桌面组件隔离、SDK 和布局文件。将 `frontend/` 源码、依赖锁文件与 `src/loom_arena/web_dist/` 产物一并提交。不要手改构建产物。最后回根目录跑 Python 质量门禁与真实浏览器验收，验证 FastAPI 提供的版本可以离线使用。

## 增加一项交互

先确定入口。「仿人评测」只给机器评分，按「我的答卷 → 机器作答 → 考官阅卷与体检单」推进。扫码与补录留在第一步，任务状态和当前内容共用一套步骤。硬件精度去「硬件校准」，管理历史记录去「考卷档案」，互动教学去「公式实验室」。离线模拟、自检、人手同卷实验与综合联考总单放在右上角「开发与自检」。

报告与对比抽屉要保留返回路径和原有选择。耗时操作从按钮开始反馈，用 `session/Live.tsx` 显示当前阶段与已用时间，阅卷时收起采集计数。桌面组件统一使用根 `ConfigProvider` 令牌与本地图标，接口类型和异步状态放在 `frontend/src/api/`。避免自动重试发考等写操作。保持键盘可操作，检查 390 像素和桌面宽度。

统一二维码只发往 `/mobile`。手机通过 `/ws/mobile` 完成五轮同步，按槽位收题和上报。遥控、发考、结果读取、删除及配置等管理操作只允许从本机访问。局域网仅开放手机页面、静态资源和采集所需通路。引导题放在 `/puppet/`，真人标准卷 `/cloth/` 只显示可收起的自然动作统计，保持 `swipe.ts` 与 `chat.ts` 不直接依赖考场 WebSocket。调整热区时核对 `frontend/public/cloth/layout.json`、浏览器页面与舞台映射。变更协议同步维护[手机采集说明](PROTOCOL_CLOTH_SDK.md)。
