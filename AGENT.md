# AGENT.md — loom-arena 开发铁律

开始编写任何代码前，必须按顺序完整阅读以下文档：

1. `AGENT.md`（本文件，最高优先级）
2. `docs/SPEC.md`（定位、边界与 Magic Cloth 解耦设计）
3. `docs/ARCHITECTURE.md`（整体架构、SQLite 数据模型与源码目录蓝图）
4. `docs/PROTOCOL_CLOTH_SDK.md`（遥测事件协议、中立 SDK 与 `VirtualStageBridge`）
5. `docs/SCENES_DESIGN.md`（探探式卡片划选 + 聊天打字场景与干扰注入器规范）
6. `docs/ALGORITHMS.md`（L1/L2/L3 完整数学特征、KS/Wasserstein、IF/LOF/Mahalanobis 与调参规则）
7. `docs/REPORT_DESIGN.md`（`arena_report.json`、白底离线 SVG `arena_report.html` 与 `diff`）
8. `docs/DEV_PLAN.md` 与 `docs/TESTING_AND_ACCEPTANCE.md`（开发入口与验收门禁）
9. 配置文件包括 `pyproject.toml`、`config/arena.yaml`、`config/presets/*.yaml`、`config/probes/*.yaml`、`config/exams/{physical,behavioral}/*.yaml`、`frontend/package.json`、`frontend/tsconfig.json` 和 `frontend/vite.config.ts`

统一考场的实施记录见 `.agent/`，其中 `DECISIONS.md` 和 `ACCEPTANCE.md` 记录合并后的协议选择和验收边界。

---

## 10 条不可违背的工程红线

1. **绝对零侵入上游与同级仓库**。日常开发所有修改留在 `loom-arena` 内，同级活跃仓库（`loom-gateway`、`virtual-loom-3d`、`magic-cloth`、`loom-cog`、`weaver`、`loom-workspace`）默认禁止写入（除非用户明确要求跨仓修改）。跨服务联动只用标准 HTTP/WebSocket。不得依赖同级 Python 包，投影使用本仓库纯 NumPy 的 Hartley 归一化四点 DLT。
2. **先核查真实协议**。修改 `GatewayClient` 和 `VirtualStageBridge` 前，核对本仓库的接口说明、适配代码与契约测试。重点检查 `POST /api/v1/racks/{rack_id}/actions`、`GET /api/v1/racks/{rack_id}/slots`、`/ws/mock-phone/{slot_id}`（含 `ts_ms`）及 `/ws/stage` 字段，不猜测上游实现。
3. **保持 Magic Cloth 场景与采集解耦**。
   - `frontend/src/cloth/swipe.ts` 与 `chat.ts` 只处理本地模拟场景，不依赖评分、账号服务或考场 WebSocket。两者通过 `cloth:event` 派发交互事件。独立 SDK 入口 `arena-bridge.ts` 生成普通脚本，保留 `/sdk/arena-bridge.js` 和 `/cloth/layout.json`。
   - 保留 `getCoalescedEvents()` 的逐样本时间差、`pointercancel` 复位、原生桥 `window.__LOOM_NATIVE_TOUCH__` 和 `window.__LOOM_CLOTH_SETTINGS__` 配置。区分 `/ws/mobile` 五轮握手与录制 HTTP 五轮校时，两种偏移方向相反。
   - `/mobile` 统一接入。只有 `/puppet/` 可以逐题提示，`human_mirror` 单独保存。`/cloth/` 使用 `checklist.ts` 统计已确认的自然样本，禁止倒计时、定点或催促操作，避免污染操作间隔和内容停留基线。
4. **唯一前端源码与离线运行**。
   - 所有 Web 前端源码放在 `frontend/`，使用 Vite 多页构建与严格 TypeScript。桌面用 React、Ant Design v5 与本地图标，根 `ConfigProvider` 统一浅色令牌，主色 `#2563EB`。一级导航依次为「仿人评测」「硬件校准」「考卷档案」「公式实验室」。
   - 默认进入仿人评测。真人提供标准答案，只给机器评分。扫码和补录在「我的答卷」内展开，接着是「机器作答」「考官阅卷与体检单」。步骤条和正文共用所选答卷、实际任务阶段和结果，抽屉不另设步骤条。硬件校准只核对机械臂规划与实测触控。
   - 档案默认只列真人答卷、机器仿人答卷和硬件校准单，按角色与来源判断。离线模拟、考官自检、人手同卷实验和综合联考总单放在右上角「开发与自检」，相关记录从「开发记录」查看。报告能跳转到 14 节公式实验及原生 MathML 教材，并可返回原报告。
   - 发起任务时立即显示加载状态。准备、执行和阅卷共用 `/api/v1/console/jobs` 进度、动态指示和连续计时，阅卷时收起采集计数。报告加载用骨架屏，来源提示不重复堆叠，JSON 和离线 HTML 完整保留溯源。
   - 手机入口、靶纸及录制场景用独立入口和原生 DOM，禁止引入桌面组件。禁止外链及 CDN。二维码在本机生成，离线报告继续由 Python 自包含导出。
   - 在 `frontend/` 用 `npm ci` 安装锁定依赖，`npm run dev` 仅用于开发。变更后运行 `npm run typecheck`、`npm run lint`、`npm test`、`npm run build`，将源码、依赖锁文件和对应 `src/loom_arena/web_dist/` 产物一并提交。禁止手改产物或保留平行旧版页面。FastAPI 日常启动无须 Node。
5. **蓝军算法必须硬核且数学严谨**：
   - 必须使用 `numpy` + `scipy` + `scikit-learn` 实现 `docs/ALGORITHMS.md` 中定义的 L1、L2、L3 全量特征、统计检验与集成异常检测（`IsolationForest` + `LocalOutlierFactor` + `LedoitWolf` Mahalanobis）。
   - 严禁“糊弄式 if/else 打分”；所有边界情况（如样本量过少、方差为 0、单设备运行无法算 L3 互斥、缺少真机 `touchMajor`）必须优雅降级并明确标注状态（`insufficient_data` / `not_applicable`），严禁抛出 `NaN`、`Inf` 或 `LinAlgError` 崩掉整份报告。
6. **严禁伪造“真人基线”标签**：内置离线演示/单测允许提供合成人类参考数据生成器，但在数据库与报告中必须明确标记 `baseline_source = "synthetic_reference"` 并给出醒目提示，绝不冒充真实录制的人类数据（`recorded_human`）。
   - 硬件来源、逐笔核验的 Weaver 旁路、舞台、探针与合成数据必须如实分级，JSON 和 HTML 均保留溯源。`run_name`、`strategy_name`、`source_label`、`suite_id` 等描述字段不参与物理指标、评分或阈值选择。改名与换标签的不变性须有回归测试。有效滑动不足时显示缺口及补录路径，ML 至少需要标准卷 20 条和待测卷 6 条。
7. **端口、权限与历史数据兼容**。`loom-arena` 默认监听 **`8790`**，禁止占用 `8760`（`loom-gateway`）、`8761`（虚拟 GRBL TCP）、`8770`（`virtual-loom-3d`）、`8795`（`magic-cloth`）或历史保留端口 `8780`（原独立物理评测服务已合入本仓库 `src/loom_arena/physical/`）。保留工作区 `base_config` 覆盖与常用端口 8791，尊重显式配置。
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
    - 自检使用原始测量程序，在故障样本上要求 4 类物理 `FAIL` 和 4 类行为单层 `HIGH_RISK`，两个正常对照均须 `PASS`。优先选真人留出，合成回退须说明缺口。不得用样本名或真值改写结果。注意 `total_score` 为风险分（越低越优）。

---

## Windows 验收命令（原生 `pwsh`）

在 `C:\repo\loom-arena` 根目录运行：

```powershell
C:\repo\loom-arena\.venv\Scripts\ruff.exe check src tests
C:\repo\loom-arena\.venv\Scripts\mypy.exe src
C:\repo\loom-arena\.venv\Scripts\loom-arena.exe validate-config
C:\repo\loom-arena\.venv\Scripts\loom-arena.exe validate-config --preset virtual
C:\repo\loom-arena\.venv\Scripts\loom-arena.exe validate-config --preset cloth_web
C:\repo\loom-arena\.venv\Scripts\pytest.exe -q
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```
