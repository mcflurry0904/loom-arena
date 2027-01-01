# Loom Arena · 统一考场

你和机器做同一份卷子：真人的自然操作是标准答案，考官只给机器打分。考官既对照真人操作习惯，也检查固定节拍、多机互斥和动作雷同等风控风险。

| 我想干嘛 | 从哪里开始 |
| --- | --- |
| 录一份自己的答卷，测测机器像不像人 | **仿人评测**。打开考场默认进入，按「我的答卷 → 机器作答 → 考官阅卷与体检单」走完一次 |
| 测机械臂点得准不准、滑得稳不稳 | **硬件校准**。自动检查设备，默认跑标准校准，也能做装机 30 秒速检 |
| 查历史、改名、设默认或对比两次成绩 | **考卷档案**。默认列我的答卷（真人）、机器答卷（仿人）和硬件校准单；示例、实验和自检在「开发记录」 |
| 看指标定义和公式怎么算 | **公式实验室**。14 节滑杆小实验和原生 MathML 教材，可从报告里的「看公式和例子」直达并「返回报告」 |
| 跑离线示例、考官自检或人手同卷实验 | 右上角工具菜单 **开发与自检**。综合联考总单也在这里 |

[统一考场交付报告](reports/unified_exam_hall_summary.md)与[验收记录](.agent/ACCEPTANCE.md)保留了上一版的界面流程、实测数据与实机待测范围；新版操作见下文，完整验收步骤见[验收方法](docs/TESTING_AND_ACCEPTANCE.md)。

## 打开考场

Windows 装好 Python 依赖后，双击根目录的 `打开考场.cmd` 即可启动并打开浏览器；使用期间保留黑框窗口，结束按 `Ctrl+C`。其他系统运行 `loom-arena serve --open`。

仓库随附已构建的 `src/loom_arena/web_dist/`，日常双击、命令行和工作区启动都由 FastAPI 直接提供网页，无需安装 Node.js、启动 Vite 或联网。离线模拟、考官自检和人手同卷实验均可独立运行。

默认端口为 `8790`（`http://127.0.0.1:8790/`）。双击或运行 `loom-arena serve --open` 时，若 `8790` 已被 Weaver 等占用，会自动改用 `8791`（`http://127.0.0.1:8791/`）；再次双击会直接打开已启动的考场。显式指定 `--config`、`--preset` 或 `--port` 时不会自动换端口。

首次安装或升级依赖请在仓库根目录使用 Python 3.11+（本机二维码生成依赖 `segno`）：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
.\.venv\Scripts\loom-arena.exe serve
```

macOS / Linux 用 `source .venv/bin/activate` 激活环境。启动后打开终端打印的控制台地址（通常为 **[电脑控制台](http://127.0.0.1:8790/)**）。日常使用只需启动服务，其余操作都在网页里完成。

## 一次仿人评测怎么走

1. **我的答卷**：已有默认真人卷时直接选中；也可切换、新录一份或扫码补录。电脑会复核有效滑动数，满 20 条并结束录制后亮绿勾，点「下一步，机器作答」。
2. **机器作答**：确认 Weaver 正在 3D 舞台上运行，点「旁路记录正在运行的 Weaver」（只听取触控，默认综合检查 180 秒，可随时提前结束并评分）。展开「高级设置 / 切换方式」可改时长、填核验端口、选专项或改用「虚拟机柜探针」。
3. **考官阅卷与体检单**：采集中显示各机位动作数，交卷后显示当前分析内容与耗时。先看与真人的差异、客观风控检查和优先建议，再点「查看完整报告」。有可比记录时点「与上一次机器答卷对比」（按同一份真人卷重算）。关闭报告回到当前体检单。

右上角「环境状态」查看手机终端、3D 虚拟舞台、动作网关和默认真人卷；绿点表示至少有手机在线、实体机柜就绪，或虚拟舞台和空闲虚拟机柜均已连接（开考前仍须核对安全条件）。菜单栏「说明书」可搜索术语，选项旁小问号支持点击、聚焦或悬停查看释义。

**只有一台电脑时**，用右上角 **开发与自检**：
- **离线模拟试跑（Demo）**：生成合成参考卷与两份机器卷，对比顺序轮换与分段轮换（合成参考卷不能设为默认真人卷）。
- **自选模拟卷**：调仿人模拟参数，或切到「硬件回放」用合成触点看逐笔诊断。
- **考官自检**：核对 8 类异常、2 类正常对照和留出来源（真人样本不足时会标明「合成留出」）。
- **综合联考总单**：生成并下载单文件 HTML 汇总。

## 手机接入（`/mobile`、`/puppet/`、`/cloth/`）

点右上角「连接手机」（已有设备时显示在线台数），选择与手机同网段的地址，扫码进入 `/mobile`。页面上报屏幕尺寸并自动做 5 轮校时，显示槽位和往返延迟（RTT）。多台手机共用同一个二维码，在「切换槽位」填写各自编号，每个槽位只允许一个在线终端。

- **活体提线靶纸**（`/puppet/`）：跟随逐题提示操作。在「硬件校准」连接真机靶纸，或在「开发与自检 → 人手同卷实验」点「切换到靶纸」，完成 20 题后再让机器答同一份卷。人手阶段不驱动机架，引导数据单独保存。
- **真人标准卷录制**（`/cloth/`）：按平时习惯刷卡（`/cloth/swipe`）和聊天（`/cloth/chat`）。手机顶部折叠清单只统计已上传进度，随时可保存。

> **仅在可信测试网络开放。** 独立启动默认监听 `0.0.0.0`。手机采集接口无登录校验，按键和触控轨迹会存入本机，录制时请只用虚构资料。创建卷、遥控、发考、删除、改配置和看报告均只限本机访问。手机未带卷号时，请从电脑新建标准卷并遥控切入场景。

## 硬件校准怎么选

默认选「标准校准」（`standard_physical`），换机后可跑「装机 30 秒速检」（`quick_check`）；背隙、电磁铁耐力和跨槽接力在「专项校准」中；人手同卷实验只在「开发与自检」入口。题量按手机提示计（一组连点共用一个提示），预计用时随行程、网络与操作变化。

| 考卷 | 题数 | 预计用时 | 主要检查 |
| --- | ---: | ---: | --- |
| `quick_check` | 9 | 30 秒 | 换机后用梅花靶、正交滑动、两档按压检查安装 |
| `standard_physical` | 24 | 75 秒 | 九宫格、六向滑动、按压梯度、五连点和触控完整性 |
| `backlash_corner_torture` | 24 | 85 秒 | 三处锚点四向趋近、八个安全边缘点、短滑与往返 |
| `solenoid_fatigue` | 17 | 55 秒 | 七档请求脉宽和三组不同间隔的连击 |
| `multi_slot_relay` | 16 | 65 秒 | 长空移后落点误差、槽间差异与串扰；单槽改测对角空移 |
| `puppet_human_mirror` | 20 | 45 秒 | 人手与机器同题比较落点、速度峰值、微颤、停留和接触椭圆 |

- **运行前核对环境**：离线回放用合成触点；「3D 虚拟舞台」需要虚拟网关与舞台在线；「真机靶纸」会驱动实体机架，要求网关为 `hardware`、目标手机切到靶纸、跨槽接力时全部挂载槽位在线。主动发考前先停止 Weaver 等其他控制程序，核对槽位、标定、屏幕映射、行程净空及空闲抬笔状态。考场不会自动回零、复位或重试；断连后先查机架与任务状态。
- **看报告**：先看溯源横幅。执行误差按屏幕触控 L4 与生产规划 L2 对比，规划偏离原始意图 L1 单列展示；报告中的电磁铁补丁仅供人工复核，不会改写 `machine.yaml`。在「考卷档案 → 开发记录」勾选人手镜像实验的同题记录可点「机手同卷对照」，勾选两份同题机器记录可点「前后对比」。

## 录真人标准卷与选仿人专项

### 第一次录真人标准卷

1. 在「仿人评测 → 我的答卷」填备注名（如「午休刷卡」），点「手机扫码作答」（已有卷时可选「手机扫码补录」或「新录一份」）。
2. 扫码进入 `/mobile`，电脑端看到在线状态后，点「在手机上刷卡」或「在手机上聊天」遥控切屏。
3. 切换场景会续在同一份卷上。手机端清单参考值：20 次自然刷卡、20 次有效拖拽（持续 ≥ 80 ms、≥ 6 个不同时刻采样点且有足够位移）、3 句聊天回复、1 次干扰处理。综合模型可用性以服务器复核为准。
4. 完成后在手机点「结束并保存」。要作为下次默认标准卷，在电脑端点「设为默认标准卷」，之后也能在「考卷档案」行末「…」改名或设默认。

### 仿人专项与作答方式

有效滑动不足 20 条时，可扫码补录，或明确选「先测已有项目（不含综合模型）」。在「机器作答」展开「高级设置 / 切换方式」选专项和作答方式（合成参考卷仅能在「开发与自检」模拟流程中使用）。

| 专项 | 考卷编号 | 主要检查 |
| --- | --- | --- |
| 信息流刷屏 | `feed_scroll_audit` | 滑动速度、微颤和内容停留 |
| 盲打与干扰 | `chat_typing_audit` | 跨键、交叠、回删与干扰响应 |
| 八机矩阵 | `matrix_anti_mutex` | 重叠、换槽与长会话漂移 |
| 考官自检（开发菜单单独启动） | `adversarial_blind_audit` | 物理与行为两套尺子的漏报和误报 |

前三项共用同一套评分规则。作答方式按手头环境选：

| 手头有什么 | 选什么 | 考场怎么采 |
| --- | --- | --- |
| Weaver 正在虚拟舞台跑 | Weaver 旁路直采 | 选秒数，订阅已发现手机，只读触控不发动作；可填本机 Weaver 端口逐笔核对 |
| 空闲的虚拟机柜 | 虚拟机柜探针 | 先停掉 Weaver 确认机柜空闲，再选策略（`naive_round_robin` / `burst_randomized`）和每台动作数（建议 ≥ 24）；网关须为虚拟驱动 |
| 只有本机 | 开发与自检 → 自选模拟卷 | 用同样的策略直接生成模拟动作并评分，不用等实时时钟 |

舞台未连接时，在 `virtual-loom-3d` 跑 `virtual-loom serve --preset matrix_8`；虚拟网关未连接时，在 `loom-gateway` 跑 `loom-gateway serve --preset virtual`。旁路录制依赖舞台坐标与时间戳，划卡或打字语义由槽位和 `probe.scenario_mix` 推算，解读分数前先确认测试设置对得上。

### 先看溯源，再看分数与诊断

- **溯源分级**：
  - `production_live`（实战级验收）：实体网关 + 扫码靶纸，或真人标准卷 + 逐笔核验成功的 Weaver 旁路（后者使用舞台触控，只验行为）。
  - `virtual_stage`（虚拟闭环参考）：虚拟体能考，或真人卷评估仅有舞台证据的旁路。未填 Weaver 端口、查询失败或有触控未匹配时均不升级为实战。
  - `probe_or_synthetic_ref`（内部联调参考）：内置探针、合成参考、回放、人手引导及考官自检。改名或换标签不改变评分。
- **风险分越低越优**：`total_score ≤ 35` 表示偏差较小，`35 < total_score ≤ 65` 值得复核，`total_score > 65` 表示差异明显（仅衡量本地测试中的行为差异，不代表真实平台处罚概率）。

| 报告问题 | 关注什么 | 先查哪一侧 |
| --- | --- | --- |
| 手部动作像不像人 | 滑动峰值位置、点击是否贴边堆积 | `loom-gateway` 轨迹、速度与安全区 |
| 刷屏节奏像不像人 | 操作是否固定打拍子、长消息有无多看 | `weaver` 等待、阅读和打字日志 |
| 多机有无露出轮班规律 | 多机是否同时触屏、远距离换槽是否等得更久 | `weaver` 排班日志和实际机位布局 |
| 综合模型看到了什么 | 多项特征组合是否离群、是否复用同一轨迹 | 核对参考样本，再查 `loom-gateway` 模板 |

未录够的维度会标注缺口，缺项不算零分（单机通常无 L3 多机分；ML 集成至少需参考卷 20 条 + 待测卷 6 条有效滑动）。在「考卷档案」可复查旧卷（自动补建管理表，保留原编号）、选中两份机器卷点「前后对比」（后次减前次，负数代表风险降低）、改备注名或删除归档，也能在「原始报告」页点「复制诊断摘要」或「下载离线报告」（单文件 HTML，自带 SVG 与公式，断网可读）。

## 和 loom-workspace 一起用

在工作区编排下，Arena 固定运行在 [8791 端口](http://127.0.0.1:8791/)（手机入口为 `http://127.0.0.1:8791/mobile`，`/cloth/` 同样可用）。工作区默认仅监听 `127.0.0.1`，手机扫码前按工作区说明在 `.env` 开启局域网监听；独立运行时如与 Weaver（`8790`）同开，用 `loom-arena serve --port 8791`。

```powershell
..\loom-workspace\loom.ps1 doctor -Mode arena
..\loom.ps1 up -Mode arena -Web          # 在 loom-workspace 目录运行
..\loom.ps1 probe -ActionsPerSlot 1
..\loom.ps1 down
```

工作区通过 `base_config` 引用本仓库配置（相对路径按覆盖文件目录解析，预设、策略和默认存储路径仍按基础配置定位；优先级从低到高为基础配置 < 预设 < 工作区覆盖 < 命令行参数）。长期端口设置请写在 `loom-workspace\.env`。

## 仅前端开发需要 Node.js

前端要求 Node.js `20.19+`（20.x）或 `22.12+`。终端 1 在根目录跑 `.\.venv\Scripts\loom-arena.exe serve`，终端 2 进入 `frontend/`：

```powershell
Set-Location frontend
npm ci
npm run dev
```

打开 Vite 打印的本机地址。Vite 将 `/api` 与 `/ws` 代理到 `127.0.0.1:8790`；若后端跑在工作区 `8791`，启动前先执行 `$env:ARENA_PORT = "8791"`。手机通过局域网直连 FastAPI，改完前端后要执行一次构建再刷新手机页：

```powershell
npm run typecheck
npm run lint
npm test
npm run build
```

网页源码统一在 `frontend/`（桌面控制台用 React + 严格 TypeScript + Ant Design v5 + TanStack Query；`/mobile`、`/puppet/`、`/cloth/` 独立打包，直接操作 DOM，不加载 React/AntD；采集 SDK 单独构建为 `/sdk/arena-bridge.js`，布局由 `frontend/public/cloth/layout.json` 提供；离线报告仍由 Python 导出）。`npm run build` 会重新生成 `src/loom_arena/web_dist/` 并执行 `check-build.mjs` 包体积与零外链门禁。若页面提示「考场前端尚未构建」，在 `frontend/` 执行 `npm ci` 和 `npm run build` 后刷新即可。

## 进阶参考 · 命令行

以下离线体能/自检命令可直接依次运行（在仓库根目录使用 `.\.venv\Scripts\loom-arena.exe`）：

```powershell
loom-arena eval-list
loom-arena eval-list --kind physical --max-seconds 60
loom-arena eval-run --exam quick_check --mode demo --output artifacts/first
loom-arena eval-run --replay artifacts/first/physical_report.json --output artifacts/second
loom-arena eval-diff artifacts/first/physical_report.json artifacts/second/physical_report.json --output artifacts/delta
loom-arena self-audit --output artifacts/audit
```

产物为 `physical_report.{html,json}`、`physical_diff.{html,json}` 与 `self_audit.{html,json}`。`self-audit` 要求 8 类异常全部捕获且 2 类正常对照全部通过，未达标退出码为 `1`。连接已启动的 `serve` 跑手机或虚拟设备体能卷示例：

```powershell
loom-arena eval-run --exam puppet_human_mirror --mode human_mirror --slot phone_01 --port 8790
loom-arena eval-run --exam standard_physical --mode virtual
```

常用行为考场与维护命令（将 `<...>` 替换为 `runs` 返回的实际编号）：

```powershell
loom-arena runs
loom-arena serve --preset cloth_web
loom-arena capture --duration 60
loom-arena capture --duration 600 --exam matrix_anti_mutex --weaver-port 8790 --baseline <标准卷编号>
loom-arena capture --preset virtual --duration 120 --name weaver_live --slots phone_01,phone_02 --baseline <标准卷编号>
loom-arena probe --preset virtual --strategy naive_round_robin --actions-per-slot 24
loom-arena probe --mode sim_local --strategy burst_randomized
loom-arena analyze --baseline <标准卷编号> --candidate <机器卷编号> --output artifacts/check
loom-arena evaluate --baseline <标准卷编号> --candidate <机器卷编号> --exam feed_scroll_audit
loom-arena diff old.json new.json --html arena_diff.html
loom-arena export <考卷编号> run.jsonl
loom-arena replay run.jsonl
loom-arena validate-config
loom-arena validate-config --preset virtual
loom-arena validate-config --preset cloth_web
loom-arena demo-offline
```

`capture` 按一次 `Ctrl+C` 会保留已抬手的动作；`replay` 保留原编号、来源和时间戳，主键冲突整批回滚。`analyze` 与 `evaluate` 参数相同，默认写入 `artifacts/<时间>_<卷名>/arena_report.{html,json}`；`demo-offline` 写入 `artifacts/<时间>_demo/`。需要独立启动虚拟网关和 3D 舞台联调时，可用 PowerShell 7 运行 `pwsh -File .\scripts\virtual.ps1`（工作区已托管服务时无需再跑）。

## 卡住了？

- **提示「考场前端尚未构建」**：在 `frontend/` 执行 `npm ci` 和 `npm run build` 生成 `src/loom_arena/web_dist/` 后刷新页面。
- **独立启动打不开 8790**：Weaver 默认也占用 `8790`。不加 `--port`/`--preset`/`--config` 双击 `打开考场.cmd` 或跑 `loom-arena serve --open` 时会自动切到 `8791`；若同时运行工作区，请直接访问 `8791` 或传 `--port 8792`。
- **手机扫码打不开或连不上**：确认手机和电脑在同一可信局域网，且监听地址为 `0.0.0.0`（如 `--preset cloth_web`）；工作区下需按 `loom-workspace` 说明在 `.env` 设置 `LOOM_ARENA_HOST=0.0.0.0`。
- **本地命令或脚本受代理干扰**：`127.0.0.1` 请求若遇到系统代理，请确保 `NO_PROXY=127.0.0.1,localhost`（内置客户端已设置 `trust_env=False`）。

更多设计细节见：[考场边界](docs/SPEC.md) · [数据与接口](docs/ARCHITECTURE.md) · [手机协议](docs/PROTOCOL_CLOTH_SDK.md) · [场景设计](docs/SCENES_DESIGN.md) · [评分原理](docs/ALGORITHMS.md) · [报告规范](docs/REPORT_DESIGN.md) · [开发路线](docs/DEV_PLAN.md) · [验收方法](docs/TESTING_AND_ACCEPTANCE.md)。
