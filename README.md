# Loom Arena · 统一标准的公平考场

真人在手机上正常刷卡、聊天，交一份**真人标准卷**。
机器在同样的场景里操作，交一份**机器考卷**。
考官用同一套规则检查手部动作、刷屏节奏和多机配合，给出 0 到 100 的**暴露风险分**，并告诉你差别在哪里、该找谁排查。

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

想先看效果，点「试跑离线示例」。考场会生成一份合成参考卷和两份机器卷，再打开前后对比。示例不需要网关、舞台或手机，不能设成默认真人卷。

## 第一次录标准卷

1. 点「录真人标准卷」，填好记的名字，如「午休刷卡」，点「创建录制链接」。
2. 让手机与电脑连同一个可信 Wi-Fi，扫二维码。电脑有多张网卡时，选和手机同网段的地址。也能复制链接，或点「本机打开录制页」检查页面。
3. 手机保留「真人基线」选项，点「探索卡片」或「私信聊天」。进入场景后，电脑端会显示连接数和已保存的动作数。切换场景会自动续在同一份卷上。多台手机扫同一张码，分别填不同的账号和设备槽位。
4. 像平时一样刷约 20 分钟，试试切图、看详情、点赞、打字、回删。手机点「结束并保存」，电脑点「保存并设为默认标准卷」。以后也可以在「考卷库」点行末的「…」改名或设默认。

**只在可信的测试网络中开放录制。** 独立启动默认监听所有网卡，录制接口没有登录验证，按键和触控轨迹会写入本机。请只用虚构资料。管理接口限本机访问。原来的 [手机录制页](http://127.0.0.1:8790/cloth/) 仍可独立使用，首次录制留空实验编号即可。

## 给机器考试

点「给机器考试」，用备注名选标准卷，再选一种方式。真实采集只能选真人卷。离线模拟和历史复算也可选明确标出的合成参考卷。

| 你手里有什么 | 选什么 | 考场会做什么 |
| --- | --- | --- |
| Weaver 正在虚拟舞台上跑 | 旁路录制 | 选秒数，订阅全部发现的手机，只读触控，不发动作。倒计时从连接成功开始，可以提前结束 |
| 空闲的虚拟机柜 | 虚拟机柜探针 | 先停止 Weaver，确认机柜空闲，再选策略、每台动作数。网关必须是虚拟驱动，每步等待舞台触控回执 |
| 只有本机 | 离线模拟 | 用同样两种策略生成模拟动作，直接进入评分，不用等模拟时钟走完 |

「顺序轮换」每台做一次就换机。「分段轮换」在一台上连做几次再换。建议每台至少 24 次。进度页按手机显示已完成的动作，刷新页面可以继续看。服务同一时间只接一场网页考试。

舞台未连接时，在 `virtual-loom-3d` 目录运行 `virtual-loom serve --preset matrix_8`。虚拟网关未连接时，在 `loom-gateway` 目录运行 `loom-gateway serve --preset virtual`。旁路录制来自舞台的坐标与时间戳，页面上的划卡或打字含义由槽位和 `probe.scenario_mix` 推算。若场景没对上，先纠正测试设置再解读分数。

## 看懂体检单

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

工作区通常在 [8791 打开控制台](http://127.0.0.1:8791/)，手机入口仍是 [/cloth/](http://127.0.0.1:8791/cloth/)。工作区默认仅监听本机，扫码前按工作区说明开启局域网访问。独立模式默认 8790，与 Weaver 默认控制台同端口，同时运行时用 `loom-arena serve --port 8791`。

```powershell
..\loom-workspace\loom.ps1 doctor -Mode arena
..\loom-workspace\loom.ps1 up -Mode arena -Web
..\loom-workspace\loom.ps1 probe -ActionsPerSlot 1
..\loom-workspace\loom.ps1 down
```

工作区通过 `base_config` 引用本仓库配置。相对引用从覆盖文件所在目录解析，预设、策略和存储路径仍按基础配置定位。优先级从低到高依次为基础配置、预设、工作区覆盖、显式命令行参数。工作区重新编排会重建运行配置，长期端口设置请使用工作区的 `.env`。

## 进阶参考 · 命令行

```powershell
loom-arena runs
loom-arena serve --preset cloth_web
loom-arena capture --duration 60
loom-arena capture --preset virtual --duration 120 --name weaver_live --slots phone_01,phone_02 --baseline <标准卷编号>
loom-arena probe --preset virtual --strategy naive_round_robin --actions-per-slot 24
loom-arena probe --mode sim_local --strategy burst_randomized
loom-arena analyze --baseline <标准卷编号> --candidate <机器卷编号> --output artifacts/check
loom-arena diff old.json new.json --html arena_diff.html
loom-arena export <考卷编号> run.jsonl
loom-arena replay run.jsonl
loom-arena validate-config
loom-arena demo-offline
```

上面是独立示例。将尖括号整体替换为 `runs` 中的编号。`capture` 按一次 Ctrl+C 会保留已抬手的动作。`replay` 保留编号、来源和时间，主键冲突时整批回滚。`analyze` 默认生成 `artifacts/<时间>_<卷名>/arena_report.{html,json}`，`demo-offline` 写入 `artifacts/<时间>_demo/`。Windows 也可以用 `pwsh -File .\scripts\virtual.ps1` 做独立虚拟联调，要求 PowerShell 7 和已安装的舞台、网关命令。工作区已管理服务时无需再跑脚本。

更多说明见[考场边界](docs/SPEC.md)、[数据与接口](docs/ARCHITECTURE.md)、[手机协议](docs/PROTOCOL_CLOTH_SDK.md)、[场景](docs/SCENES_DESIGN.md)、[评分原理](docs/ALGORITHMS.md)、[报告](docs/REPORT_DESIGN.md)、[开发路线](docs/DEV_PLAN.md)和[验收方法](docs/TESTING_AND_ACCEPTANCE.md)。
