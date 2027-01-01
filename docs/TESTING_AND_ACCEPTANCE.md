# 如何验收这座考场

普通使用只需安装 Python 依赖，双击「打开考场.cmd」或运行 `loom-arena serve --open`。FastAPI 使用仓库随附的 `src/loom_arena/web_dist/`，运行时无需 Node.js。以下步骤用于开发与发布验收。[交付报告](../reports/unified_exam_hall_summary.md)与[验收记录](../.agent/ACCEPTANCE.md)保留上一版流程和成绩。

## 前端构建与交互测试

用 Node.js 20.19+（20.x）或 22.12 及以上版本，从仓库根目录执行。每条命令都应返回 0。

```powershell
Push-Location frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
Pop-Location
```

- TypeScript 启用严格检查，ESLint 不允许警告。Vitest 核对 API 路径与请求体、请求取消、写操作不自动重试、归档排序与配对、实时槽位进度、报告筛选不改分、14 项公式实验的边界与交互。
- 手机测试覆盖五轮校时、WebSocket 断线与重连、指令切换、合并事件时间戳、原生桥与接触半径回退、多指及 `pointercancel` 复位、跨批上传、录制设置和自然样本计数。刷卡和聊天场景可脱离采集 SDK 单独测试。
- `npm run build` 先检查类型，再用 Vite 生成控制台和五个手机页面，另行打包独立脚本 `/sdk/arena-bridge.js`。`frontend/scripts/check-build.mjs` 从 HTML 标签出发，使用 `manifest.json` 的导入关系和 `bundle-modules.json` 的 Rollup 与 esbuild 模块归属核对依赖。桌面必须存在独立的 React 与 primitives 块。每个手机入口的 JS 和 CSS 合计须小于 40 KiB（gzip），包括引用的 SDK 和动态模块，不得引入桌面 React、Ant Design 或公共业务块。核对并随源码提交 `web_dist/`，勿手动维护其中的哈希文件。

开发时可先启动 `loom-arena serve`，在第二个终端进入 `frontend/` 执行 `npm run dev`。Vite 仅监听本机，代理 `/api` 与 `/ws` 到 `127.0.0.1:8790`。如后端在 8791，先执行 `$env:ARENA_PORT = "8791"`。正式回归使用 FastAPI 实际托管的构建产物。

## Python 与命令行

在仓库根目录激活安装了 `.[dev]` 的环境。pytest 使用临时库、本机模拟接口与测试数据，不依赖硬件、浏览器或运行中的网关。下列命令中的自检和离线演示会向当前配置的库追加记录。验收历史库时先留存原记录标识与内容摘要。

```powershell
ruff check src tests
mypy src
pytest -v --cov=loom_arena --cov-report=term-missing
loom-arena validate-config
loom-arena validate-config --preset virtual
loom-arena validate-config --preset cloth_web
loom-arena eval-list
loom-arena self-audit
loom-arena demo-offline
```

全部命令都应返回 0，全仓覆盖率应高于 92%，体能核心至少 95%。考卷清单应有六套体能卷和四套行为及审查卷。演示命令会追加三份明确标注来源的记录，在 `artifacts/<时间>_demo/` 写入两组 HTML、JSON 以及 `arena_diff.html`。

自检要求捕获 8/8、正常通过 2/2、误报 0、未决 0。记录 `holdout_source`，样本不足时的合成留出不能计为真人实测。若库中已有足够的真人滑动，判定取决于该批数据。未全通过时命令返回 1，保留逐例证据复查，不可清库、改名或换掉不利样本来得到通过。

## 体能链与存量数据

- `test_physical_geometry.py`、`test_physical_gateway.py`、`test_physical_runner.py` 核对四角投影往返、退化拒绝、时钟、静默归因、真实槽位尺寸下的时长夹紧、虚拟和实体驱动隔离、手机断线、连点及接力。模拟网关只验证协议与保护分支。
- `test_physical_metrics.py`、`test_self_audit.py` 检查规划偏移隔离、细采样 Fréchet、背隙、触控完整性、延迟回归、机手配对与已知异常。检查缺失样本、来源标签变化与混淆矩阵，不能按故障名称直接给判定。
- `test_registry.py`、`test_exam_api.py`、`test_exam_cli.py` 覆盖考卷校验与筛选、发考和结果归档。另用 `loom-arena eval-run --exam quick_check --mode demo --output artifacts/smoke` 生成体能报告，再用 `loom-arena eval-run --replay artifacts/smoke/physical_report.json` 重算。比较两份 JSON 时检查旧编号保留、新结果单独入库、重算标明内部参考。
- `test_exam_storage.py` 与旧库回归测试应反复打开旧版 schema 并验证原始会话、触控、事件与报告仍可读取。对实际使用的历史库单独核对迁移前后原有记录的键和内容，允许新增记录。用只读连接运行 `PRAGMA integrity_check` 应仅返回 `ok`，`PRAGMA foreign_key_check` 应返回零行。完整性检查不能代替历史内容比对。

## 评分不能放宽

- `test_scorer_and_adversarial_proof.py` 用未参与训练的另一批合成参考动作做独立自测，要求 `PASS` 且总分不超过 35。机械滑动、固定点击、八机轮换的对照组必须 `HIGH_RISK` 且总分至少 70，每层都要查出问题。各项贡献之和必须等于总分。
- `test_console.py` 只改名字、策略和来源标签，再次比较，分项和结论不能改变。合成参考卷不能设为默认真人卷，机器考卷不能占用参考位置。
- `test_layer1_micro.py`、`test_micro_hardening.py` 核对滑动顿挫、8 Hz 微颤、边界堆积、双指交叠、击键距离、原生接触面积、采样抖动、五折标定和方差坍缩。
- `test_layer2_session.py`、`test_session_hardening.py` 核对固定节拍、交替选择、阅读时间、状态转移、弹窗反应和只有页面事件时的处理。
- `test_layer3_matrix.py`、`test_matrix_hardening.py` 区分排他轮班、同步、稀疏独立操作和不同时间的多次录制。核对重叠、随机平移、距离耗时、近远组和换机顺序。
- `test_red_probe_and_e2e.py` 要求默认示例分段轮换的总风险比顺序轮换降低超过 15 分，节奏与多机项分别降低超过 10 分。报告中必须标明 `synthetic_reference`。

## 兼容性与网页

- `test_web_dist.py` 与 `test_server_and_cloth_api.py` 从实际 HTML 读取依赖地址，再通过 FastAPI 请求脚本、样式、布局与 SDK。核对本地资源和缓存策略，模拟缺少构建产物时页面应返回 503 和中文构建提示，健康检查与 API 仍可用。
- `test_config_and_storage.py`、`test_console.py` 验证工作区覆盖、旧四表库升级、改名和默认项重启持久化、删除保护、JSONL 回放、来源限制。
- `test_server_and_cloth_api.py`、`test_ingest_hardening.py`、`test_stroke_and_virtual_bridge.py` 和 `test_capture.py` 验证手机页面、中立事件、时钟、断线、跨批触控、干扰注入、舞台消息、旁路只读和提前停止。
- `test_mobile.py`、`test_exam_api.py` 核对五轮同步、槽位占用、逐题指令、触控批次、反馈和断线处理。局域网可以上传手机采集数据，不能发考、遥控、修改配置、删除或读取管理结果。
- `test_console.py`、`test_lesson_health.py`、`test_behavioral_health.py` 核对局域网二维码、离线提示、行为探针拒绝实体驱动、任务互斥、十四节公式课、真人样本缺口与溯源等级。
- `test_report_and_diff.py`、`test_physical_report.py`、`test_physical_charts.py`、`test_joint.py` 核对离线安全策略、SVG/XML、无外链、极端值、两套差值方向、来源警示和联考缺项。

## 真实浏览器另跑一次

准备好本地 Chrome，激活 Python 环境，安装可选的测试依赖，然后从仓库根目录依次运行脚本。`check_unified.py` 实际启动 `loom-arena serve`，用配置覆盖指定独立端口、临时 SQLite 库和验收产物目录。`check_console.py` 使用内存库和本机 FastAPI。两者通过 Playwright 调用本机 Chrome，退出时回收服务和浏览器。无需另开 Vite 或连接机架。

```powershell
python -m pip install -e ".[browser]"
python scripts/check_unified.py
python scripts/check_console.py
```

两个脚本都应返回 0。核对浏览器控制台和页面错误为零，无外部资源请求。`check_unified.py` 还核对 WebSocket 目标，截图与下载在 `output/playwright/unified/`。重点检查以下路径。

1. 核对「仿人评测」「硬件校准」「考卷档案」「公式实验室」四个一级入口。首页只显示一套三步流程。录制前从右上角「开发与自检」运行「考官自检」，空库应显示「合成留出」、捕获 8/8、正常通过 2/2、误报 0。
2. 在「我的答卷」原处展开二维码。390 × 844 手机视口打开 `/mobile`，看到 5/5 轮和 RTT。切到自然录制，完成 20 次长拖刷卡、3 句聊天和 1 次干扰处理，检查手机折叠清单与电脑进度。保存后带上同一份标准卷进入「机器作答」。
3. 舞台离线时拦住旁路录制。用 `scripts/browser_stage.py` 在本机提供两路测试触控，跑完两次旁路和阅卷，比较前后两份机器答卷。关闭完整报告后回到第三步的体检单。测试数据只进入临时库，不能据此宣称已验证真实 Weaver 或机械臂。
4. 在「硬件校准」检查标准校准、装机速检和设备离线保护。人手实验只从「开发与自检」进入。切到 `/puppet/` 后按目标派发浏览器指针动作，20 题应有 22 笔、20 次反馈动画。模拟机器做同一套题后核对逐题轨迹与完整对照。确认下载的报告断网可读，清理测试记录后核对数据库完整性和外键。
5. 在「考卷档案」确认默认列表只含真人、机器和校准记录。切到「开发记录」才看到模拟、自检与实验卷，检查同类配对、搜索、改名与删除。报告中点「看公式和例子」，选「去公式实验室动手试」进入对应课程，再点「返回报告」。逐节验证 14 个滑杆和 MathML 正文。

`check_console.py` 使用内存库，另测说明书搜索、悬停释义、缺样本确认、`/cloth/` 首页与补录、环境状态灯、自选模拟、档案管理、公式往返、复制摘要、下载和窄屏布局。离线模拟试跑要看到顺序轮换、分段轮换的阅卷提示，加载动画与计时持续更新，阅卷时收起各槽动作数。内嵌对比报告的来源提示应合并显示，下载的 HTML 仍须保留两次溯源。截图在 `output/playwright/`。

另用 `loom-arena serve` 启动日常配置，打开终端打印的本机地址，在浏览器开发者工具检查控制台、网络和窄屏布局。断开外网时保留本机服务和测试局域网，刷新各页，确认二维码、图标、公式与图表均可用。手工开考会在当前库写入记录，结束后按 Ctrl+C 关闭服务。

浏览器模拟指针不能证明原生接触椭圆、真实人手分布、实际局域网时延或机械精度。实机验收需另在可信局域网核对当前网卡、槽位、屏幕方向和端口，检查实际驱动与抬笔状态。未接真实 Weaver、舞台或设备时分别注明未测。
