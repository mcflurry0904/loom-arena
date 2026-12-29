# Loom Arena · 统一考场

**体能考**核对网关规划与屏幕实际触控。**仿人考试**用自然录制的真人标准卷检查手部动作、会话节奏与跨机配合。**考官自检**向两套测量程序注入已知异常，核对漏报与误报。三种结果都能在「考卷库」打开，也能在「前后对比」汇总为一页总单。

物理测量已整合进本仓库。离线体验、考官自检和人手挑战均可独立运行，无需启动或安装 `loom-eval`。

[统一考场交付报告](reports/unified_exam_hall_summary.md) 汇总十套考卷、手机操作与本轮实测值。[验收记录](.agent/ACCEPTANCE.md) 列出质量门禁、历史库复核和实机待测范围。

## 打开考场

**Windows 已装好依赖后，双击根目录的「打开考场.cmd」即可启动服务并打开浏览器。** 使用期间保留终端窗口，结束时按 Ctrl+C。其他系统可运行 `loom-arena serve --open`。

双击或运行 `loom-arena serve --open` 时，若 8790 已由 Weaver 等服务使用，考场会自动改用 [8791](http://127.0.0.1:8791/)。再次双击会直接打开已启动的考场。指定配置、预设或端口时不会自动改端口。

在本仓库根目录使用 Python 3.11 或更新版本。首次安装或从旧版升级时，请更新依赖，本地二维码需要 `segno`。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
loom-arena serve
```

已有虚拟环境可跳过第一行。macOS 或 Linux 用 `source .venv/bin/activate` 激活。打开 **[电脑控制台](http://127.0.0.1:8790/)**。如果启动时改了端口，点终端打印的控制台地址。日常只需启动服务，剩下用鼠标就能做完。

## 先走一次离线流程

1. 「体能考场」选「装机 30 秒速检」和「离线快速体验」。点「开始体能考」，查看每题误差和最后的轨迹叠图。
2. 「仿人考试」点「一键考官自检」。逐行核对 8 个异常、2 个正常对照和留出样本来源。真人样本不足时使用明确标出的合成留出。
3. 在「考场总览」点「试跑离线示例」，生成合成参考卷和两份机器卷，再看行为前后对比。合成样本不能设为默认真人卷。
4. 在「考卷库」点「综合联考总成绩单」。下载的单文件 HTML 可离线查看。三项各自保留来源和缺项，示例通过仅代表内部联调结果。

## 一个二维码，两种手机任务

在「考场总览」或「真人标准卷」选择和手机同网段的地址，扫码进入 `/mobile`。页面上报屏幕尺寸并自动校时 5 轮，显示槽位和往返延迟 RTT。多台手机共用二维码，在「切换槽位」填写各自编号。每个槽位只允许一个在线终端。可以留在入口等待电脑切换，也可以手动选模式。

- **活体提线靶纸**（`/puppet/`）跟随逐题提示。先在电脑「体能考场」选「人手同卷镜像挑战」和「人手同卷挑战」，确认槽位与靶纸就绪后开考。按靶心、箭头、蓄力环和次数提示做题。人手挑战不驱动机架，引导数据单独保存。
- **真人标准卷录制**（`/cloth/`）按平时的习惯刷卡和聊天。手机顶部折叠清单只显示已上传的进度，随时可以保存。此处采集的自然操作用于行为评分。

**仅在可信测试网络开放。** 独立启动默认监听所有网卡。手机采集接口没有登录验证，按键与触控轨迹会存入本机，请只用虚构资料。创建卷、遥控、发考、删除、配置和报告均限本机管理。手机不带卷号时请从电脑新建标准卷并遥控切入场景。

## 体能考怎么选

题量按手机提示计，一组连点共用一个提示。用时为考卷预估，实际随行程、网络和操作而变。

| 考卷 | 题数 | 预计用时 | 主要检查 |
| --- | ---: | ---: | --- |
| `quick_check` | 9 | 30 秒 | 换机后用梅花靶、正交滑动、两档按压检查安装 |
| `standard_physical` | 24 | 75 秒 | 九宫格、六向滑动、按压梯度、五连点和触控完整性 |
| `backlash_corner_torture` | 24 | 85 秒 | 三处锚点四向趋近、八个安全边缘点、短滑与往返 |
| `solenoid_fatigue` | 17 | 55 秒 | 七档请求脉宽和三组不同间隔的连击 |
| `multi_slot_relay` | 16 | 65 秒 | 长空移后落点误差、槽间差异与串扰。单槽改测对角空移 |
| `puppet_human_mirror` | 20 | 45 秒 | 人手与机器同题比较落点、速度峰值、微颤、停留和接触椭圆 |

**先确认运行方式。** 「离线快速体验」使用合成回放。「3D 虚拟舞台」需要虚拟驱动网关和舞台。「手机扫码活体」会驱动实体机架，要求网关为 `hardware`、目标手机已切到靶纸，跨槽接力需全部挂载槽位在线。主动发考前停止 Weaver 等其他控制程序，核对槽位、标定、屏幕映射及行程净空。网关须空闲、可执行且已抬笔。考场不会自动回零、复位或重试动作。连接中断后先检查机架与任务状态。

读报告时，先看溯源横幅。执行误差按屏幕触控 L4 与生产规划 L2 比较，规划偏离原始意图 L1 单列展示。电磁铁补丁只供人工复核，考场不会改写 `machine.yaml`。人手卷使用估计物理尺寸与引导轨迹。先交人手卷再跑相同机器卷，可自动配对兼容的目标。也可在「前后对比」手动生成机手对照或体能前后对比。

## 第一次录标准卷

1. 点「录真人标准卷」，填好记的名字，如「午休刷卡」，点「创建录制链接」。
2. 从当前卷的二维码进入「真人标准卷录制」。手机若已连接，也可点电脑端「标准卷刷卡」或「标准卷聊天」。
3. 切换场景会续在同一份卷上。手机端清单参考值为 20 次自然刷卡、20 次有效拖拽、3 句聊天回复和 1 次成功处理干扰。有效拖拽需持续至少 80 毫秒、有至少 6 个不同时刻的采样点和足够位移。清单以当前标签页、卷号和槽位统计，综合模型可用性以服务器复核为准。
4. 像平时一样刷卡，试试切图、看详情、点赞、打字、回删。手机点「结束并保存」，电脑点「保存并设为默认标准卷」。以后也可以在「考卷库」点行末的「…」改名或设默认。

## 仿人考试怎么选

在「仿人考试」选专项。`feed_scroll_audit` 查看刷屏速度、微颤和内容停留，`chat_typing_audit` 查看跨键、交叠、回删与干扰响应，`matrix_anti_mutex` 查看八机重叠、换槽与长会话漂移。`adversarial_blind_audit` 单独运行考官自检。实战验收需真人标准卷。

| 你手里有什么 | 选什么 | 考场会做什么 |
| --- | --- | --- |
| Weaver 正在虚拟舞台上跑 | Weaver 旁路直采 | 选秒数，订阅发现的手机，只读触控，不发动作。可填本机 Weaver 端口逐笔核对 |
| 空闲的虚拟机柜 | 虚拟机柜探针 | 先停止 Weaver，确认机柜空闲，再选策略、每台动作数。网关必须是虚拟驱动，每步等待舞台触控回执 |
| 只有本机 | 离线模拟 | 用同样两种策略生成模拟动作，直接进入评分，不用等模拟时钟走完 |

「顺序轮换」每台做一次就换机。「分段轮换」在一台上连做几次再换。建议每台至少 24 次。进度页按手机显示已完成的动作，刷新页面可以继续看。服务同一时间只接一场网页考试。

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

没录够会标明原因，缺项不算零分。单机通常没有多机分。综合模型至少需要 20 次有效参考滑动和 6 次有效待测滑动。先看「下一步先查哪里」，需要数值再展开「专业明细」。点原理卡或「考官公式课」能看到公式、符号和例子。

- **复查旧卷**。在「考卷库」点「分析」或「查看报告」。旧库首次打开自动补建管理表，历史记录和编号原样保留。相同两份卷再次分析会更新控制台里的快照。「…」菜单也能改名或删除。删除会清除相关原始数据和控制台报告，已下载的文件保留。
- **前后对比**。选同一份参考卷和两份机器卷。考场按当前规则重算，后一次减前一次，负数表示风险降低。尽量保持设备数、录制时长和场景一致。
- **带走结果**。点「复制诊断摘要」或「下载离线报告」。单个 HTML 文件自带图表和数学公式，可直接用现代浏览器离线阅读。

## 和 loom-workspace 一起用

工作区通常在 [8791 打开控制台](http://127.0.0.1:8791/)，统一手机入口是 [/mobile](http://127.0.0.1:8791/mobile)。原有 `/cloth/` 地址仍可用。工作区默认仅监听本机，扫码前按工作区说明开启局域网访问。独立模式默认 8790，与 Weaver 默认控制台同端口，同时运行时用 `loom-arena serve --port 8791`。

```powershell
..\loom-workspace\loom.ps1 doctor -Mode arena
..\loom-workspace\loom.ps1 up -Mode arena -Web
..\loom-workspace\loom.ps1 probe -ActionsPerSlot 1
..\loom-workspace\loom.ps1 down
```

工作区通过 `base_config` 引用本仓库配置。相对引用从覆盖文件所在目录解析，预设、策略和存储路径仍按基础配置定位。优先级从低到高依次为基础配置、预设、工作区覆盖、显式命令行参数。工作区重新编排会重建运行配置，长期端口设置请使用工作区的 `.env`。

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
