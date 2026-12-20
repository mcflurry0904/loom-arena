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
9. 配置文件：`pyproject.toml`、`config/arena.yaml`、`config/presets/*.yaml`、`config/probes/*.yaml`

---

## 10 条不可违背的工程红线

1. **绝对零侵入上游仓库**：严禁修改 `../loom-motion`、`../loom-gateway`、`../virtual-loom-3d` 或 `../loom-eval` 的任何文件。所有联动只通过标准 HTTP/WebSocket 协议完成。
2. **动手前先核查本地真实协议**：实现 `GatewayClient` 和 `VirtualStageBridge` 前，若同级目录存在 `../loom-gateway` 和 `../virtual-loom-3d`，优先读取其实际代码核实 `POST /api/v1/racks/{rack_id}/actions`、`GET /api/v1/racks/{rack_id}/slots`、`/ws/mock-phone/{slot_id}`（含 `ts_ms`）及 `/ws/stage` 的真实字段名，禁止凭空猜字段。
3. **严格遵守 Magic Cloth（魔法布）解耦哲学**：
   - `src/loom_arena/cloth_web/` 下的双场景（`swipe_deck` 与 `chat_dm`）必须做到**表层像真的、内里是空的、立场是中立的**。
   - 场景 UI 代码自身不得直接依赖 `loom-arena` 后端的检测/评分逻辑，不得写重型业务后端（无真实用户注册/登录/鉴权/推荐算法）；所有卡片与对话回复均由轻量的客户端确定性脚本驱动。
   - 场景通过浏览器标准 `CustomEvent`（`cloth:event`）向外抛出语义交互事件，由独立插件脚本 `arena-bridge.js` 统一监听原始 `PointerEvent` + `cloth:event` 并上报至 `:8790`——确保将来可零改动迁入独立仓库 `magic-cloth`，或将任意外部 `magic-cloth` 页面接入本靶场。
4. **前端零构建依赖**：`src/loom_arena/cloth_web/` 与 `arena-bridge.js` 必须全部使用纯原生 HTML + CSS + Vanilla JS，严禁引入 Node / npm / Vite / React 构建链，由 FastAPI 直接静态托管。
5. **蓝军算法必须硬核且数学严谨**：
   - 必须使用 `numpy` + `scipy` + `scikit-learn` 实现 `docs/ALGORITHMS.md` 中定义的 L1、L2、L3 全量特征、统计检验与集成异常检测（`IsolationForest` + `LocalOutlierFactor` + `LedoitWolf` Mahalanobis）。
   - 严禁“糊弄式 if/else 打分”；所有边界情况（如样本量过少、方差为 0、单设备运行无法算 L3 互斥、缺少真机 `touchMajor`）必须优雅降级并明确标注状态（`insufficient_data` / `not_applicable`），严禁抛出 `NaN`、`Inf` 或 `LinAlgError` 崩掉整份报告。
6. **严禁伪造“真人基线”标签**：内置离线演示/单测允许提供合成人类参考数据生成器，但在数据库与报告中必须明确标记 `baseline_source = "synthetic_reference"` 并给出醒目提示，绝不冒充真实录制的人类数据（`recorded_human`）。
7. **端口严格错开**：`loom-arena` 默认监听 **`8790`**，禁止占用 `8760`（gateway）、`8761`（GRBL）、`8770`（virtual-loom-3d）或 `8780`（loom-eval）。
8. **报告必须遵守白底极简工程风且彻底离线**：
   - `arena_report.html` 与 `diff.html` 延续 `loom-eval` 白底工程风（背景 `#FFFFFF`、卡片 `#F7F8FA`、边框 `#E5E7EB`、主字 `#111827`、等宽数字 `tabular-nums`）。
   - 禁止深色模式、黑底、霓虹荧光色、发光特效、毛玻璃，且必须内置离线 CSP（`default-src 'none'; style-src 'unsafe-inline'; img-src data:`），**零外部 URL/CDN 引用**。
   - （注：`/cloth/swipe` 与 `/cloth/chat` 场景页本身为了“表层像真的”模拟真实移动端社交 App，应采用自然清爽的现代移动端浅色 App 视觉，不受工程报告表格样式限制，但同样禁止任何外部 CDN 字体/图标/图片外链，所有头像与图标均用本地 inline SVG 或 Canvas 渐变生成。）
9. **物理速度合法性**：`Red-Probe` 对接 `loom-gateway` 下发滑动指令时，滑动时长必须遵守 `machine.yaml` 的 `swipe_max = 250 mm/s` 上限（例如在 72×160mm 屏上横向滑 45mm 耗时 ≥ 420ms，竖向滑 80mm 耗时 ≥ 750ms），避免触发网关 400/422 拒单。
10. **蓝军必须自证有效（尺子自证）**：测试集必须证明同一套检测引擎能够稳定区分“合成拟真人类行为”与“合成机械/单龙门轮询行为”：
    - 机械贝塞尔滑屏 + 固定截断点击 + 固定轮询 + 8 机顺次互斥切换 → 必须被判 `HIGH_RISK`（综合风险分 ≥ 70），且 L1/L2/L3 均能点名真实病因。
    - 独立分布的合成拟人基线切分验证（Hold-out Human vs Human）→ 必须稳定判 `PASS`（综合风险分 ≤ 35）。
    - `burst_randomized` 策略相比 `naive_round_robin` 策略 → `diff` 必须能定量观测到 L2/L3 风险下降。
