# loom-arena

Loom 体系的**业务级红蓝对抗风控靶场**。

它把真实平台的“黑盒限流/封号”拆解为可量化的白盒对抗实验室：通过独立中立的垂直交互界面（遵循 **Magic Cloth / 魔法布** 解耦原则）采集真人操作基线与 Loom 候选运行数据，再由三层蓝军风控引擎（微观运动学、会话时序熵、跨账号单龙门互斥图谱）结合统计检验与无监督异常模型打出 0~100 风险评分与精确到参数的调优建议。

## 在 Loom 体系中的边界

| 仓库 | 回答什么问题 | 默认端口 |
| :--- | :--- | :--- |
| `loom-gateway` | 轨迹规划、单应性标定、安全护栏、G-code 编译、多机柜并发锁、急停直通 | `:8760` |
| `virtual-loom-3d` | 1:1 3D 硬件仿真、虚拟 GRBL、双虚拟相机与触控穿透 | `:8770` / `:8761` |
| `loom-eval` | 硬件与驱动保真度示波器（标定准不准、延迟对不对、断不断触） | `:8780` |
| `loom-arena` (本仓库) | **像不像真人、会不会暴露背后只有一只机械臂** | **`:8790`** |
| `magic-cloth` (独立扩展) | 独立中立的垂直业务 UI 替身库（`loom-arena` 通过标准 SDK 协议对接） | 可外部挂载 |

## 核心能力

1. **双垂直交互场景（遵循 Magic Cloth 原则）**：
   - **卡片划选场景（`swipe_deck`，类探探）**：右滑喜欢 / 左滑不喜欢、弹簧回弹、多图切换、资料详情展开、底部功能键、匹配/广告/校验弹窗注入。
   - **私信聊天场景（`chat_dm`）**：多长度消息气泡、自动延迟回复脚本、屏幕内置可点击 QWERTY 虚拟键盘（支持退格回删与系统键盘回退）、按键停留与键间飞行时间采集。
   - UI 层保持**表层像真的、内里是空的、立场是中立的**，通过轻量 `arena-bridge.js` 插件接入本服务，未来可直接无缝切换至独立仓库 `magic-cloth`。
2. **三层蓝军风控检测引擎（`numpy` + `scipy` + `scikit-learn`）**：
   - **L1 微观生物特征**：无量纲加加速度（LDLJ）、6~15Hz 生理微颤频谱能量（Welch PSD）、曲率熵与转角变化、速度剖面偏度、落点 2D 离散度与边界截断悬崖指数、打字 Fitts 定律残差与退格率。
   - **L2 会话时序熵**：操作间隔自相关与 Ljung-Box 周期检验、突发性（Burstiness）、内容复杂度与停留时长 Spearman 相关性、划卡连击游程检验与 3-gram 熵、Markov 状态转移 JSD 散度、弹窗响应延迟。
   - **L3 跨账号单龙门矩阵图谱**：8 机全局互斥锁并发重叠率与 Monte Carlo 置换检验、跨槽切换最小物理间隔地板、**跨槽切换耗时与物理槽位距离相关性**、槽位访问顺序熵与群组同步波。
   - **集成基线对比与异常模型**：双样本 KS 检验 + 标准化 Wasserstein 距离 + `IsolationForest` + `LocalOutlierFactor` + Shrinkage Mahalanobis 距离。
3. **内置无视觉红军探针（`Red-Probe`）**：在 `weaver` 尚未就位前，直接驱动 `loom-gateway`（或内置本地离线仿真器）以 `naive_round_robin` / `burst_randomized` 策略施测，实现红蓝对抗闭环与 `diff` 验证。
4. **结论优先的离线白底报告**：生成单文件自包含 `arena_report.html`（零外部 CDN、严格离线 CSP、内嵌多维度矢量 SVG 图表）、`arena_report.json` 及跨版本 `loom-arena diff`。

## 快速启动

```bash
python3.11 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 1. 启动靶场服务（默认 :8790）
loom-arena serve

# 2. 手机浏览器打开录真人基线：
#    http://<局域网IP>:8790/cloth/?session_type=human_baseline&account_id=human_01

# 3. 离线红蓝对抗演示（自动生成基线 + 两个红军策略 + 对比 diff）
loom-arena demo-offline

# 4. 对接本地 loom-gateway + virtual-loom-3d 跑真实红军探针
loom-arena probe --preset virtual --strategy naive_round_robin
loom-arena analyze --baseline <baseline_run_id> --candidate <candidate_run_id>
```

## 文档索引

- `AGENT.md`：给 CodingAgent 的最高优先级铁律与红线。
- `docs/SPEC.md`：定位、边界、端口、Magic Cloth 解耦原则与非目标清单。
- `docs/ARCHITECTURE.md`：系统拓扑、SQLite 存储设计、模块划分与数据流。
- `docs/PROTOCOL_CLOTH_SDK.md`：Magic Cloth 中立事件协议、`arena-bridge.js` 与 `VirtualStageBridge` 规范。
- `docs/SCENES_DESIGN.md`：探探式划选场景与聊天打字场景的精确交互与干扰注入规格。
- `docs/ALGORITHMS.md`：L1 / L2 / L3 全部数学公式、集成评分模型与调参建议映射规则。
- `docs/REPORT_DESIGN.md`：`arena_report.json` 契约、单文件白底 SVG 报告与 `diff` 规范。
- `docs/DEV_PLAN.md` 与 `docs/TESTING_AND_ACCEPTANCE.md`：Milestone 0~6 推进顺序与质量门禁。

## 在 loom-workspace 中联调

已配置同级 [loom-workspace](../loom-workspace/README.md) 时，在本仓库根目录运行以下 PowerShell 命令。若已运行 Weaver 编排，先执行 `..\loom-workspace\loom.ps1 down`，避免两个调度器共用机柜。

```powershell
..\loom-workspace\loom.ps1 doctor -Mode arena
..\loom-workspace\loom.ps1 up -Mode arena -Web
..\loom-workspace\loom.ps1 probe -ActionsPerSlot 1
.\.venv\Scripts\loom-arena.exe runs
..\loom-workspace\loom.ps1 down
```

工作区将 Arena 录制页设在 [127.0.0.1:8791/cloth/](http://127.0.0.1:8791/cloth/)，默认只监听本机。独立启动 Arena 仍使用 8790，与 Weaver 默认控制台同端口。同机单独启动两者时，为 Arena 传入 `serve --port 8791`。工作区模式已经管理虚拟后端与网关，无需另跑 `scripts/virtual.ps1`。

工作区自动加载八槽预设。省略 `-ActionsPerSlot` 时每槽执行 24 次。传入 `-Baseline run_实际编号` 可直接生成分析报告。手机访问工作区时，按工作区说明显式开启局域网监听。

`..\loom-workspace\.runtime\loom-arena.yaml` 通过 `base_config` 引用本仓库配置。相对引用以运行配置所在目录为起点，策略、预设、数据库和报告路径沿用基础配置的目录。合并顺序为基础配置、可选预设、工作区覆盖项，最后应用显式 CLI 参数。运行配置随编排重新生成，端口请在工作区 `.env` 修改。

## Windows 独立录制与虚拟联调

在仓库根目录运行，使用已安装开发依赖的 `.venv`。手机录制与虚拟探针共用 `data/loom_arena.sqlite3`，可分别运行。网页服务默认监听所有网卡，没有登录鉴权，仅在受信任的测试局域网内使用。请使用虚构资料，按键与触控坐标会落盘。

```powershell
.\.venv\Scripts\loom-arena.exe serve --preset cloth_web
```

手机连接同一局域网，访问 `http://<电脑局域网 IP>:8790/cloth/`，选择「真人基线」，首次录制时留空实验编号。建议录制约 20 分钟，覆盖滑动、按钮点击、切图、详情、输入与回删。页面底部绿点表示干扰通道已连接，数字为已落库的触控次数。每次切换场景会自动保存并沿用同一实验编号。多机录制时复制地址栏里的 `run_id`，为各机填写不同的账号和槽位。结束时点「结束并保存」，再运行以下命令核对编号及动作数。

```powershell
.\.venv\Scripts\loom-arena.exe runs
```

一键联调需要 PowerShell 7、同级的两个仓库及 PATH 中已有的 `virtual-loom`、`loom-gateway`。脚本加载 `matrix_8` 与网关的 `virtual` 配置，复用已启动的服务，完成后只停止自己启动的服务。默认使用其中 4 个槽位，每槽 24 个动作，超过 L2 默认的 15 动作门槛。只允许连接空闲的虚拟驱动，收到真实 WS 触控闭环后才继续下一次动作。默认 12 动作的原始 `virtual` 预设适合快速连通性检查。

```powershell
pwsh -File .\scripts\virtual.ps1
# 已有真人基线时可自动生成分析报告，替换为 runs 列出的完整编号
pwsh -File .\scripts\virtual.ps1 -Baseline run_替换为真实编号
```

如已手工启动上游，先确认 8770 和 8761 由 `virtual-loom serve --preset matrix_8` 提供，8760 由 `loom-gateway serve --preset virtual` 提供。在各自仓库运行这两条命令，避免误读同名预设。

## 旁路录制 Weaver 巡航

Weaver 正在虚拟舞台巡航时，可直接运行 `capture`。它通过 GET 发现槽位，再订阅 `virtual-loom-3d` 的触控流，无需启动 Arena 网页服务，也不会向网关或舞台发送控制指令。

```powershell
loom-arena capture --duration 60
loom-arena capture --preset virtual --duration 120 --name weaver_live --slots phone_01,phone_02 --baseline run_替换为真实编号
```

默认录制发现的全部槽位，支持 `--config` 指定工作区覆盖配置。到时或按一次 `Ctrl+C` 后，已闭合的触控会保存在候选实验中，来源为 `gateway_probe`。传入 `--baseline` 会自动生成 JSON 和 HTML 报告。

触控坐标和 `ts_ms` 来自舞台。划卡、按键等业务事件由 `VirtualSceneModel` 按所选槽位顺序及 `probe.scenario_mix` 推算，前一组为划卡，剩余为聊天。解读会话指标前请核对该映射与实际场景是否一致。

## 数据和报告

- `loom-arena demo-offline` 在 `artifacts/<时间>_demo/` 生成两个策略子目录和 `arena_diff.html`。其中 `synthetic_reference` 只用于确定性回归，风险分不代表真实平台的封禁概率。
- `loom-arena analyze --baseline <编号> --candidate <编号>` 从 SQLite 重新计算，默认生成 `artifacts/<时间>_<候选名>/arena_report.{json,html}`。可用 `--output` 指定目录。分层权重仅对有效项重归一化。全部样本不足时不出总分。
- `loom-arena diff old.json new.json --html arena_diff.html` 比较两次报告。分差按未舍入值计算，降低或升高至少 3 分分别标为 IMPROVED 或 REGRESSED。
- `loom-arena export <编号> run.jsonl` 导出会话，`loom-arena replay run.jsonl` 在新数据库中回放。保留原始编号、时间与来源，主键冲突时整批回滚。
- 网页坐标采用 CSS 像素，虚拟端使用设备像素。L1 统一换算到宽 1080 的坐标系。原生壳如独立提供整条触控流，可设置 `window.LOOM_ARENA_CONFIG.native_only = true` 关闭浏览器指针采集，避免双计。
- L1 比较运动、落点、击键与原生接触椭圆，另列重采样前的时间间隔抖动。L2 优先统计划卡、切图、详情和发消息之间的决策间隔，缺少业务事件时使用触控起始间隔。
- L3 对原始触屏区间和前扩 500 ms、后扩 1500 ms 的活跃窗口分别做跨槽互斥检验。5 秒桶用于判断同步或排他轮班。距离相关检验只看 3000 ms 内的切换，近远组第 10 百分位耗时差保留较长停顿。
- ML 仅用基线训练，以五折留出分数标定阈值，并检查多数滑动特征的离散度是否跌至基线的 45% 以下。少于 20 条有效基线滑动或 6 条候选滑动时跳过 ML。
