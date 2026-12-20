# 功能规格与边界说明书 (SPEC)

## 1. 定位

`loom-arena` 是 Loom 项目的**业务级红蓝对抗风控靶场**。

在 `loom-eval` 验证“机械运动与触控通道是否精准保真”之后，`loom-arena` 负责回答更高维度的问题：**这套物理自动化系统操作出来的微观轨迹、单账号会话节奏以及单龙门多手机的群体时空图谱，在通用反作弊 / 防矩阵风控检测下会暴露到什么程度？**

## 2. 与其他仓库的严格职责边界

| 仓库 | 管什么 | 明确不管什么 |
| :--- | :--- | :--- |
| `loom-eval` | 硬件/驱动层四层对账（坐标 RMS、Fréchet、电磁铁延迟、断触率） | 不测业务风控、不录真人基线、不做跨账号矩阵图谱 |
| `loom-arena`（本仓） | 遥测采集与落盘、真人基线管理、L1/L2/L3 蓝军检测、集成异常评分、调参归因、离线对抗报告、内置无视觉红军探针 | 不修改 `loom-motion`/`loom-gateway`/`virtual-loom-3d`；不替代 `weaver` 做视觉识别与长期业务排班；不做重型业务后端 |
| `magic-cloth`（未来独立仓） | 中立可复用的垂直业务 UI 替身库 | 不包含任何风控算法、评分逻辑或硬件控制代码 |

## 3. Magic Cloth（魔法布）解耦原则

`loom-arena` 的前端交互界面严格继承独立项目 **Magic Cloth（魔法布）** 的设计信条——**表面足以乱真，内里轻如空气，立场完全中立**：

1. **协议先于页面**：`loom-arena` 核心引擎只认标准 `arena.event.v1` 事件流（见 `docs/PROTOCOL_CLOTH_SDK.md`），不强绑定某一套 HTML 页面。
2. **UI 零风控耦合**：内置的 `cloth_web/` 仅实现两套最核心的垂直业务界面（`swipe_deck` 探探式划选、`chat_dm` 私信聊天与虚拟键盘）及轻量客户端干扰弹窗，不含账号登录、不含真实数据库业务模型、不含任何蓝军判断代码。
3. **桥接插件可插拔**：通过独立脚本 `arena-bridge.js` 挂载到页面上，监听原生 `PointerEvent` 与中立语义事件 `cloth:event`，批量推送到 `loom-arena` `:8790`。未来一旦单独建仓开发 `magic-cloth`，只需在 `magic-cloth` 页面引入同一段 `arena-bridge.js` 或配置 `cloth.external_origin`，即可直接接入全套蓝军检测。

## 4. 四大核心功能域

1. **双垂直交互场景（Magic Cloth Starter Pack）**：
   - `swipe_deck`（探探式卡片划选）：左滑不喜欢 / 右滑喜欢、图片切换、详情展开、底部功能按钮、内容复杂度元数据、干扰弹窗注入。
   - `chat_dm`（聊天界面）：消息流、自动延迟对端脚本、屏幕内置 QWERTY 软键盘（带回删与发送）+ 系统键盘兼容、读后回复延迟与击键动力学采集。
2. **多源遥测接入与 SQLite 会话仓**：
   - **Web/PWA 客户端直报**（真机 Chrome / 安卓模拟器打开 `:8790/cloth` 或外部 `magic-cloth`）→ 最适合录 20 分钟真人基线（`recorded_human`）及真机物理测试。
   - **VirtualStageBridge 旁路接入**（零侵入订阅 `virtual-loom-3d` `:8770/ws/mock-phone/{slot_id}` 或 `/ws/stage`）→ 自动将 3D 压头触控流映射到确定性虚拟场景模型，产生同构的触控流 + 语义事件。
   - **LocalSim / Replay 导入** → 支持纯离线高速合成红蓝对抗、回归测试与历史会话复算。
3. **三层蓝军风控引擎（复杂统计 + 机器学习集成）**：
   - L1 微观生物特征（拷打 `loom-motion`）
   - L2 单号会话时序熵（拷打未来 `weaver`）
   - L3 跨账号单龙门矩阵图谱（拷打 8 机单龙门物理互斥与调度算法）
   - 基线对比（KS + 标准化 Wasserstein）+ 无监督多维异常模型（`IsolationForest` + `LocalOutlierFactor` + Shrinkage Mahalanobis）+ 可落地的红军调参建议。
4. **内置无视觉红军探针（`Red-Probe`）与离线报告 / Diff**：
   - 提供 `naive_round_robin` 和 `burst_randomized` 两种内置对比策略，可对接真实 `loom-gateway`（`:8760`）或离线仿真器。
   - 输出单文件离线白底 `arena_report.html`、`arena_report.json` 及 `loom-arena diff`。

## 5. 明确不做的事（Non-Goals）

- 不做真实社交后端（无真实注册、鉴权、好友关系、推送服务）。
- 不做视觉 OCR / VLM 决策（那属于 `weaver`）。
- 不做前端打包工具链（无 React/Vite/Node，纯原生 HTML/CSS/JS）。
- 不做常驻重型监控大盘（服务只负责托管 `/cloth`、接收事件、触发干扰与提供精简查询 API；分析结果以 CLI 生成离线单文件报告为主）。
- 不做真机 Root/Xposed/Hook 注入（保持物理空气隔离测试原则，仅预留 `window.__LOOM_NATIVE_TOUCH__` 供未来 Capacitor/Android 壳注入 `touchMajor`/`touchMinor`）。
