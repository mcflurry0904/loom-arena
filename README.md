# Loom Arena · 统一考场

**你和机器做同一份卷子。你的自然操作是标准答案，考官只给机器评分。** 考官既会对照你的习惯，也会检查固定节拍、多机互斥和动作过于雷同等风险。

| 想做什么 | 从哪里开始 |
| --- | --- |
| 录一份自己的答卷，看看机器像不像人 | **仿人评测**。打开考场就到这里，按「我的答卷 → 机器作答 → 考官阅卷与体检单」走完一次 |
| 检查机械臂点得准不准、滑得稳不稳 | **硬件校准**。自动检查设备，默认标准校准，也能做装机 30 秒速检 |
| 查历史、改名、设默认或比较两次结果 | **考卷档案**。默认显示我的答卷（真人）、机器答卷（仿人）和硬件校准单。示例、实验和自检在「开发记录」里 |
| 了解指标 | **公式实验室**。14 节滑杆小实验和原生 MathML 教材。也能从报告的「看公式和例子」跳到对应章节，再点「返回报告」 |
| 试跑示例、检查考官或做人手同卷实验 | 右上角工具菜单 **开发与自检**。综合联考总单也在这里 |

[统一考场交付报告](reports/unified_exam_hall_summary.md)和[验收记录](.agent/ACCEPTANCE.md)保留了上一版的界面流程、实测数据与实机待测范围。新版操作见下文，复核步骤见[验收方法](docs/TESTING_AND_ACCEPTANCE.md)。

## 打开考场

**Windows 装好 Python 依赖后，双击根目录的「打开考场.cmd」即可启动服务并打开浏览器。** 使用期间保留终端窗口，结束时按 Ctrl+C。其他系统可运行 `loom-arena serve --open`。

仓库随附已构建的 `src/loom_arena/web_dist/`。双击启动、命令行和工作区启动都由 FastAPI 直接提供网页，无需安装 Node.js、启动 Vite 或访问外网。离线体验、考官自检和人手挑战均可独立运行，无需安装 `loom-eval`。

双击或运行 `loom-arena serve --open` 时，若 8790 已由 Weaver 等服务使用，考场会自动改用 [8791](http://127.0.0.1:8791/)。再次双击会直接打开已启动的考场。指定配置、预设或端口时不会自动改端口。

在本仓库根目录使用 Python 3.11 或更新版本。首次安装或从旧版升级时，请更新依赖，本地二维码需要 `segno`。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
loom-arena serve
```

已有虚拟环境可跳过第一行。macOS 或 Linux 用 `source .venv/bin/activate` 激活。打开 **[电脑控制台](http://127.0.0.1:8790/)**。如果启动时改了端口，点终端打印的控制台地址。日常只需启动服务，剩下用鼠标就能做完。

## 打开首页，完成一次仿人评测

1. **我的答卷**。已有默认真人卷时先选中它。可以换卷、新录一份或扫码补录。电脑按已保存的动作复核有效滑动，达到 20 条并结束录制后显示绿勾。点「下一步，机器作答」。
2. **机器作答**。确认 Weaver 正在 3D 舞台上运行，点「旁路记录正在运行的 Weaver」。电脑只听取触控，默认综合检查 180 秒，随时可提前结束并评分。展开「高级设置 / 切换方式」可改时长、填核验端口、选专项或改用虚拟机柜主动探针。
3. **考官阅卷与体检单**。采集时显示每台设备的动作数，交卷后显示当前分析内容和已用时间。先看机器与你的差异、客观风控检查和优先建议，再点「查看完整报告」。有可比记录时点「与上一次机器答卷对比」，用同一份真人卷重算。关闭报告会回到本次体检单。

右上角「环境状态」可查看机柜、舞台和默认卷。绿点表示至少有手机在线、实体机柜就绪，或虚拟舞台和空闲虚拟机柜均已连接。开考前仍需核对安全条件。说明书可搜索术语，窄屏点书本图标。选项旁的小问号支持点击、键盘聚焦或悬停。

## 只有电脑时，打开右上角「开发与自检」

- 选「离线模拟试跑（Demo）」可生成合成参考卷和两份机器卷，对比顺序轮换与分段轮换。合成参考卷不能设为默认真人卷。
- 选「自选模拟卷」可调整仿人模拟参数，也可切到「硬件回放」用合成触点查看逐笔诊断。
- 选「考官自检」核对 8 个异常、2 个正常对照和留出来源。真人样本不足时会标明「合成留出」。
- 选「综合联考总单」可下载单文件 HTML。三项各自保留来源和缺项，示例通过仅代表内部联调结果。

## 一个二维码，两种手机任务

点右上角「连接手机」（已有设备时显示在线台数），选择和手机同网段的地址，扫码进入 `/mobile`。页面上报屏幕尺寸并自动校时 5 轮，显示槽位和往返延迟 RTT。多台手机共用二维码，在「切换槽位」填写各自编号。每个槽位只允许一个在线终端。可以留在入口等待电脑切换，也可以手动选模式。

- **活体提线靶纸**（`/puppet/`）跟随逐题提示。在「硬件校准」连接真机靶纸，或在「开发与自检 → 人手同卷实验」点击「切换到靶纸」，跟随目标完成 20 题后让机器答同一份卷。人手阶段不会驱动机架，引导数据单独保存。
- **真人标准卷录制**（`/cloth/`）按平时的习惯刷卡和聊天。手机顶部折叠清单只显示已上传的进度，随时可以保存。此处采集的自然操作用于行为评分。

**仅在可信测试网络开放。** 独立启动默认监听所有网卡。手机采集接口没有登录验证，按键与触控轨迹会存入本机，请只用虚构资料。创建卷、遥控、发考、删除、配置和报告均限本机管理。手机不带卷号时请从电脑新建标准卷并遥控切入场景。

## 硬件校准怎么选

默认选「标准校准」，换机后可点「装机 30 秒速检」。背隙、电磁铁耐力和跨槽接力在「专项校准」中。人手同卷只在开发菜单。题量按手机提示计，一组连点共用一个提示。用时为考卷预估，实际随行程、网络和操作而变。

| 考卷 | 题数 | 预计用时 | 主要检查 |
| --- | ---: | ---: | --- |
| `quick_check` | 9 | 30 秒 | 换机后用梅花靶、正交滑动、两档按压检查安装 |
| `standard_physical` | 24 | 75 秒 | 九宫格、六向滑动、按压梯度、五连点和触控完整性 |
| `backlash_corner_torture` | 24 | 85 秒 | 三处锚点四向趋近、八个安全边缘点、短滑与往返 |
| `solenoid_fatigue` | 17 | 55 秒 | 七档请求脉宽和三组不同间隔的连击 |
| `multi_slot_relay` | 16 | 65 秒 | 长空移后落点误差、槽间差异与串扰。单槽改测对角空移 |
| `puppet_human_mirror` | 20 | 45 秒 | 人手与机器同题比较落点、速度峰值、微颤、停留和接触椭圆 |

**先确认运行方式。** 「开发与自检」里的离线回放使用合成触点。「3D 虚拟舞台」需要虚拟驱动网关和舞台。「真机靶纸」会驱动实体机架，要求网关为 `hardware`、目标手机已切到靶纸，跨槽接力需全部挂载槽位在线。主动发考前停止 Weaver 等其他控制程序，核对槽位、标定、屏幕映射及行程净空。网关须空闲、可执行且已抬笔。考场不会自动回零、复位或重试动作。连接中断后先检查机架与任务状态。

读报告时，先看溯源横幅。执行误差按屏幕触控 L4 与生产规划 L2 比较，规划偏离原始意图 L1 单列展示。电磁铁补丁只供人工复核，考场不会改写 `machine.yaml`。人手卷使用估计物理尺寸与引导轨迹。先交人手卷再跑相同机器卷，可自动配对兼容的目标。在「考卷档案 → 开发记录」勾选镜像实验的同题人手与机器记录可点「机手同卷对照」，勾选两份同题机器记录可点「前后对比」。

## 第一次录标准卷

1. 在「仿人评测」的「我的答卷」填个好记的备注，如「午休刷卡」，点「手机扫码作答」。已有标准卷时可选「手机扫码补录」或「新录一份」。
2. 扫码进入手机入口，电脑会显示连接状态。点「在手机上刷卡」或「在手机上聊天」，手机会自动打开对应页面。
3. 切换场景会续在同一份卷上。手机端清单参考值为 20 次自然刷卡、20 次有效拖拽、3 句聊天回复和 1 次成功处理干扰。有效拖拽需持续至少 80 毫秒、有至少 6 个不同时刻的采样点和足够位移。清单以当前标签页、卷号和槽位统计，综合模型可用性以服务器复核为准。
4. 像平时一样刷卡，试试切图、看详情、点赞、打字、回删。手机点「结束并保存」，要供下次优先使用时，在电脑点「设为默认标准卷」。以后也可以在「考卷档案」点真人卷行末的「…」改名或设默认。

## 仿人考试怎么选

有效滑动不足 20 条时，可扫码补录，也可明确选择「先测已有项目（不含综合模型）」。在第二步展开「高级设置 / 切换方式」，选择审查范围。合成参考卷仅可在「开发与自检」的模拟流程中选用。

| 专项 | 考卷编号 | 主要检查 |
| --- | --- | --- |
| 信息流刷屏 | `feed_scroll_audit` | 滑动速度、微颤和内容停留 |
| 盲打与干扰 | `chat_typing_audit` | 跨键、交叠、回删与干扰响应 |
| 八机矩阵 | `matrix_anti_mutex` | 重叠、换槽与长会话漂移 |
| 考官自检（开发菜单单独启动） | `adversarial_blind_audit` | 两套测量程序的漏报和误报 |

前三项共用同一套评分规则。

| 你手里有什么 | 选什么 | 考场会做什么 |
| --- | --- | --- |
| Weaver 正在虚拟舞台上跑 | Weaver 旁路直采 | 选秒数，订阅发现的手机，只读触控，不发动作。可填本机 Weaver 端口逐笔核对 |
| 空闲的虚拟机柜 | 虚拟机柜探针 | 先停止 Weaver，确认机柜空闲，再选策略、每台动作数。网关必须是虚拟驱动，每步等待舞台触控回执 |
| 只有本机 | 开发与自检 → 自选模拟卷 | 用同样两种策略生成模拟动作，直接进入评分，不用等模拟时钟走完 |

「顺序轮换」每台做一次就换机。「分段轮换」在一台上连做几次再换。建议每台至少 24 次。考试进度按槽位显示已完成的动作，点槽位查看占比。离开主线或收起任务面板后，可点页顶「查看进度」返回。服务同一时间只接一场网页考试。

舞台未连接时，在 `virtual-loom-3d` 目录运行 `virtual-loom serve --preset matrix_8`。虚拟网关未连接时，在 `loom-gateway` 目录运行 `loom-gateway serve --preset virtual`。旁路录制来自舞台的坐标与时间戳，页面上的划卡或打字含义由槽位和 `probe.scenario_mix` 推算。若场景没对上，先纠正测试设置再解读分数。

### 先看溯源，再看分数

- **实战级验收**（`production_live`）对应实体网关加扫码靶纸，或真人标准卷加逐笔核验成功的 Weaver 旁路。后者使用舞台触控，只验行为。
- **虚拟闭环参考**（`virtual_stage`）对应虚拟体能考，或用真人卷评估仅有舞台证据的旁路。未提供 Weaver 端口、查询失败或有触控未匹配时均不能升级为实战。
- **内部联调参考**（`probe_or_synthetic_ref`）包括内置探针、合成参考、回放、人手引导及考官自检。改名不会影响评分，也不能证明采集来源。

### 行为体检单

**风险越低，测到的偏差越小。** 默认总分不超过 35 表示偏差较小，超过 35 至 65 值得复核，超过 65 表示差异明显。这个分数衡量本地测试中的行为差异，不能当作真实平台的处罚概率。

| 报告里的问题 | 怎么看 | 先查哪里 |
| --- | --- | --- |
| 手部动作像不像人 | 滑动是否总在相同位置最快，点击是否挤在一条边上 | `loom-gateway` 的轨迹、速度和按钮安全区 |
| 刷屏节奏像不像人 | 连续操作像不像打拍子，长消息有没有多看一会儿 | `weaver` 的等待、阅读和打字记录 |
| 多机有没有露出轮班规律 | 多台手机会同时触屏吗，换得越远会不会等得越久 | `weaver` 排班记录和机柜实际位置 |
| 综合模型看到了什么 | 多项特征放在一起是否离群，有没有重复使用同一条轨迹 | 核对参考样本，再查 `loom-gateway` 的动作模板 |

没录够会标明原因，缺项不算零分。单机通常没有多机分。综合模型至少需要 20 次有效参考滑动和 6 次有效待测滑动。「互动诊断」先列出优先排查项与样本缺口。在「四项诊断」选一层，展开指标查看读数与公式。时间轴可点槽号聚焦、拖动两端放大，展示归档中每槽前 100 段，筛选不改变全卷分数。

- **复查旧卷**。在「考卷档案」点「分析」或「查看报告」。旧库首次打开自动补建管理表，历史记录和编号原样保留。在机器行为卷行末「…」中可重新选择参考卷、改名或删除。相同两份卷再次分析会更新控制台里的快照。删除会清除相关原始数据和控制台报告，已下载的文件保留。
- **前后对比**。勾选两份机器行为卷，点「前后对比」，核对改动前后顺序并选「统一参考卷」，点「开始对比」。考场按当前规则重算，后一次减前一次，负数表示风险降低。尽量保持设备数、录制时长和场景一致。
- **管理校准单、人手实验和自检记录**。点「修改备注名」只改档案显示名，原始快照保留。需删除时点行末「…」再点「删除考卷」，确认编号后删除当前归档。此操作不可恢复。进行中的考试和自检会阻止删除。其他报告里已保存的对照数据和已导出的文件会保留。
- **带走结果**。切换到「原始报告」看完整明细，点「复制诊断摘要」或「下载离线报告」。单个 HTML 文件自带图表和数学公式，可直接用现代浏览器离线阅读。

## 和 loom-workspace 一起用

工作区通常在 [8791 打开控制台](http://127.0.0.1:8791/)，统一手机入口是 [/mobile](http://127.0.0.1:8791/mobile)。原有 `/cloth/` 地址仍可用。工作区默认仅监听本机，扫码前按工作区说明开启局域网访问。独立模式默认 8790，与 Weaver 默认控制台同端口，同时运行时用 `loom-arena serve --port 8791`。

```powershell
..\loom-workspace\loom.ps1 doctor -Mode arena
..\loom-workspace\loom.ps1 up -Mode arena -Web
..\loom-workspace\loom.ps1 probe -ActionsPerSlot 1
..\loom-workspace\loom.ps1 down
```

工作区通过 `base_config` 引用本仓库配置。相对引用从覆盖文件所在目录解析，预设、策略和存储路径仍按基础配置定位。优先级从低到高依次为基础配置、预设、工作区覆盖、显式命令行参数。工作区重新编排会重建运行配置，长期端口设置请使用工作区的 `.env`。

## 仅前端开发需要 Node.js

使用 Node.js 20.19+（20.x）或 22.12 及以上版本。一个终端在仓库根目录启动 `loom-arena serve`，另一个终端执行以下命令。

```powershell
Set-Location frontend
npm ci
npm run dev
```

在电脑上打开 Vite 打印的本机地址。Vite 将 `/api` 和 `/ws` 代理到 `127.0.0.1:8790`。若使用工作区的 8791 端口，在运行 `npm run dev` 前设置 `$env:ARENA_PORT = "8791"`。该变量只指定代理目标。局域网手机扫码访问 FastAPI，要让手机看到更新，先在 `frontend/` 构建再刷新。

```powershell
npm run typecheck
npm run lint
npm test
npm run build
```

网页源码统一放在 `frontend/`。桌面控制台使用 React、严格模式 TypeScript、Ant Design v5 和 TanStack Query，按需加载档案、报告、公式与操作面板。手机入口、靶纸、标准卷首页、刷卡和聊天独立打包，直接用 TypeScript 处理 DOM 和触控，不加载 React 或 Ant Design。采集 SDK 单独生成 `/sdk/arena-bridge.js`，布局由 `frontend/public/cloth/layout.json` 提供。导出的单文件报告仍由 Python 生成。

构建会重写 `src/loom_arena/web_dist/`。请将产物与源码一起提交，勿手改产物。若出现「考场前端尚未构建」，在 `frontend/` 依次执行 `npm ci`、`npm run build`，再刷新页面。浏览器回归脚本与分包检查见[验收方法](docs/TESTING_AND_ACCEPTANCE.md)。

## 进阶参考 · 命令行

以下离线命令可以依次执行。第二次使用同一份触点复算，可检查结果一致性。对比实际变更时替换为两次独立测量的报告。

```powershell
loom-arena eval-list
loom-arena eval-list --kind physical --max-seconds 60
loom-arena eval-run --exam quick_check --mode demo --output artifacts/first
loom-arena eval-run --replay artifacts/first/physical_report.json --output artifacts/second
loom-arena eval-diff artifacts/first/physical_report.json artifacts/second/physical_report.json --output artifacts/delta
loom-arena self-audit --output artifacts/audit
```

对应文件为 `physical_report.{html,json}`、`physical_diff.{html,json}` 和 `self_audit.{html,json}`。自检须 8 类异常全部检出且 2 类正常对照全部通过，未达标时返回非零退出码。检查报告里的 `holdout_source`，合成留出不能代表真人误报率。

手机模式复用已启动的 `serve`。若服务端口是 8791，命令也要传 `--port 8791`。示例仅由手指完成。

```powershell
loom-arena eval-run --exam puppet_human_mirror --mode human_mirror --slot phone_01 --port 8790
```

使用虚拟设备时，确认虚拟网关空闲且舞台在线后可执行 `loom-arena eval-run --exam standard_physical --mode virtual`。`--mode puppet` 会向硬件网关派发动作，务必先核对上面的实体机架前提。

以下是独立的行为考试和维护示例。将尖括号整体替换为 `runs` 中的编号。`evaluate` 与 `analyze` 参数相同。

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

`capture` 按一次 Ctrl+C 会保留已抬手的动作。`replay` 保留编号、来源和时间，主键冲突时整批回滚。导入 JSONL 不会继承本机 Weaver 逐笔核验记录。`analyze` 默认生成 `artifacts/<时间>_<卷名>/arena_report.{html,json}`，`demo-offline` 写入 `artifacts/<时间>_demo/`。Windows 也可以用 `pwsh -File .\scripts\virtual.ps1` 做独立虚拟联调，要求 PowerShell 7 和已安装的舞台、网关命令。工作区已管理服务时无需再跑脚本。

更多说明见[考场边界](docs/SPEC.md)、[数据与接口](docs/ARCHITECTURE.md)、[手机协议](docs/PROTOCOL_CLOTH_SDK.md)、[场景](docs/SCENES_DESIGN.md)、[评分原理](docs/ALGORITHMS.md)、[报告](docs/REPORT_DESIGN.md)、[开发路线](docs/DEV_PLAN.md)和[验收方法](docs/TESTING_AND_ACCEPTANCE.md)。
