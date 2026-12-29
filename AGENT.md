# AGENT.md — loom-arena 开发铁律

开始编写任何代码前，必须按顺序完整阅读以下文档：

1. `AGENT.md`（本文件，最高优先级）
2. `docs/SPEC.md`（定位、边界与 Magic Cloth 解耦设计）
3. `docs/ARCHITECTURE.md`（整体架构、SQLite 数据模型与源码目录蓝图）
4. `docs/PROTOCOL_CLOTH_SDK.md`（遥测事件协议、中立 SDK 与 `VirtualStageBridge`）
5. `docs/SCENES_DESIGN.md`（探探式卡片划选 + 聊天打字场景与干扰注入器规范）
6. `docs/ALGORITHMS.md`（L1/L2/L3 完整数学特征、KS/Wasserstein、IF/LOF/Mahalanobis 与调参规则）
7. `docs/REPORT_DESIGN.md`（`arena_report.json`、白底离线 SVG `arena_report.html` 与 `diff`）
8. `docs/DEV_PLAN.md` 与 `docs/TESTING_AND_ACCEPTANCE.md`（Milestone 0 → 6 顺序与验收门禁）
9. 配置文件包括 `pyproject.toml`、`config/arena.yaml`、`config/presets/*.yaml`、`config/probes/*.yaml` 以及 `config/exams/{physical,behavioral}/*.yaml`

统一考场的实施记录见 `.agent/`，其中 `DECISIONS.md` 和 `ACCEPTANCE.md` 记录合并后的协议选择和验收边界。

---

## 10 条不可违背的工程红线

1. **绝对零侵入上游仓库**。所有修改留在 `loom-arena` 内。同级 `loom-motion`、`loom-gateway`、`virtual-loom-3d`、`loom-eval`、`weaver` 和 `loom-workspace` 等仓库禁止写入。跨服务联动只用标准 HTTP/WebSocket。不得依赖同级 Python 包，投影使用本仓库纯 NumPy 的 Hartley 归一化四点 DLT。
2. **动手前先核查本地真实协议**：实现 `GatewayClient` 和 `VirtualStageBridge` 前，若同级目录存在 `../loom-gateway` 和 `../virtual-loom-3d`，优先读取其实际代码核实 `POST /api/v1/racks/{rack_id}/actions`、`GET /api/v1/racks/{rack_id}/slots`、`/ws/mock-phone/{slot_id}`（含 `ts_ms`）及 `/ws/stage` 的真实字段名，禁止凭空猜字段。
3. **严格遵守 Magic Cloth（魔法布）解耦哲学**：
   - `src/loom_arena/cloth_web/` 下的双场景（`swipe_deck` 与 `chat_dm`）必须做到**表层像真的、内里是空的、立场是中立的**。
   - 场景 UI 代码自身不得直接依赖 `loom-arena` 后端的检测/评分逻辑，不得写重型业务后端（无真实用户注册/登录/鉴权/推荐算法）；所有卡片与对话回复均由轻量的客户端确定性脚本驱动。
   - 场景通过 `CustomEvent`（`cloth:event`）抛出语义交互事件，由独立脚本 `arena-bridge.js` 统一监听原始 `PointerEvent` 与 `cloth:event` 并按当前配置上报。`swipe.js` 和 `chat.js` 不接考场 WebSocket，便于场景和 SDK 独立迁移。
   - `/mobile` 统一接入。只有 `/puppet/` 可以逐题提示，`human_mirror` 单独保存。`/cloth/` 使用 `checklist.js` 统计已确认的自然样本，禁止倒计时、定点或催促操作，避免污染操作间隔和内容停留基线。
4. **前端零构建依赖**。`cloth_web/`、`mobile_web/` 与 `console_web/` 使用 FastAPI 静态托管的原生 HTML、CSS、Vanilla JS、SVG 与 MathML。禁止引入 Node、npm、Vite、React 构建链和外部资源。二维码在本机生成。
5. **蓝军算法必须硬核且数学严谨**：
   - 必须使用 `numpy` + `scipy` + `scikit-learn` 实现 `docs/ALGORITHMS.md` 中定义的 L1、L2、L3 全量特征、统计检验与集成异常检测（`IsolationForest` + `LocalOutlierFactor` + `LedoitWolf` Mahalanobis）。
   - 严禁“糊弄式 if/else 打分”；所有边界情况（如样本量过少、方差为 0、单设备运行无法算 L3 互斥、缺少真机 `touchMajor`）必须优雅降级并明确标注状态（`insufficient_data` / `not_applicable`），严禁抛出 `NaN`、`Inf` 或 `LinAlgError` 崩掉整份报告。
6. **严禁伪造“真人基线”标签**：内置离线演示/单测允许提供合成人类参考数据生成器，但在数据库与报告中必须明确标记 `baseline_source = "synthetic_reference"` 并给出醒目提示，绝不冒充真实录制的人类数据（`recorded_human`）。
   - 硬件来源、逐笔核验的 Weaver 旁路、舞台、探针与合成数据必须如实分级，JSON 和 HTML 均保留溯源。`run_name`、`strategy_name`、`source_label`、`suite_id` 等描述字段不参与物理指标、评分或阈值选择。改名与换标签的不变性须有回归测试。有效滑动不足时显示缺口及补录路径，ML 至少需要标准卷 20 条和待测卷 6 条。
7. **端口、权限与历史数据兼容**。`loom-arena` 默认监听 **`8790`**，禁止占用 `8760`（gateway）、`8761`（GRBL）、`8770`（virtual-loom-3d）或 `8780`（旧 loom-eval）。保留工作区 `base_config` 覆盖与常用端口 8791，尊重显式配置。
   - 管理、发考、遥控、注入、报告、删除和完整配置接口须走 `local_only`。手机入口与采集协议允许可信局域网接入，禁止将接收到的手机消息当作发考请求。
   - 保留原 CLI 与 `arena_report.json` 核心字段。SQLite 只增量迁移，以旧库回归核对历史记录，并检查 `PRAGMA integrity_check` 返回 `ok`、`PRAGMA foreign_key_check` 返回空集。
8. **报告必须遵守白底极简工程风且彻底离线**：
   - 行为、体能、自检、对比与综合成绩单延续白底工程风（背景 `#FFFFFF`、卡片 `#F7F8FA`、边框 `#E5E7EB`、主字 `#111827`、等宽数字 `tabular-nums`）。
   - 禁止深色模式、黑底、霓虹荧光色、发光特效、毛玻璃，且必须内置离线 CSP（`default-src 'none'; style-src 'unsafe-inline'; img-src data:`），**零外部 URL/CDN 引用**。
   - （注：`/cloth/swipe` 与 `/cloth/chat` 场景页本身为了“表层像真的”模拟真实移动端社交 App，应采用自然清爽的现代移动端浅色 App 视觉，不受工程报告表格样式限制，但同样禁止任何外部 CDN 字体/图标/图片外链，所有头像与图标均用本地 inline SVG 或 Canvas 渐变生成。）
9. **执行安全与测量一致性**。行为探针只能主动控制空闲虚拟驱动，`capture` 和可选 Weaver 核对只读。体能 `puppet_phone` 才允许驱动实体机架。发考前核对驱动、空闲、抬笔、无在途任务、可写及事件订阅状态。报警或失联停止后续派发，禁止自动重试、回零或复位。
   - 保留生产 `human_default` 和 `include_plan=true`。按标定后的毫米距离动态夹紧滑动时长，遵守 `15000 mm/min` 和 `1500 ms` 连续通电上限。无可行区间则发考前拒绝。
   - L4 相对 L2 的保真度进入执行门禁，L2 相对 L1 仅供观察。离散 Fréchet 前以 0.5 mm 细采样 L2。优先用采集源 `ts_ms` 并正确换算时钟，缺失时保护接收时间免受粘包干扰。报告中的时延补丁仅供复核。
10. **蓝军必须自证有效（尺子自证）**：测试集必须证明同一套检测引擎能够稳定区分“合成拟真人类行为”与“合成机械/单龙门轮询行为”：
    - 机械贝塞尔滑屏 + 固定截断点击 + 固定轮询 + 8 机顺次互斥切换 → 必须被判 `HIGH_RISK`（综合风险分 ≥ 70），且 L1/L2/L3 均能点名真实病因。
    - 独立分布的合成拟人基线切分验证（Hold-out Human vs Human）→ 必须稳定判 `PASS`（综合风险分 ≤ 35）。
    - `burst_randomized` 策略相比 `naive_round_robin` 策略 → `diff` 必须能定量观测到 L2/L3 风险下降。
    - 自检使用原始测量程序，在故障样本上要求 4 类物理 `FAIL` 和 4 类行为单层 `HIGH_RISK`，两个正常对照均须 `PASS`。优先选真人留出，合成回退须说明缺口。不得用样本名或真值改写结果。
