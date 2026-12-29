# 如何验收这座考场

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

- `test_config_and_storage.py`、`test_console.py` 验证工作区覆盖、旧四表库升级、改名和默认项重启持久化、删除保护、JSONL 回放、来源限制。
- `test_server_and_cloth_api.py`、`test_ingest_hardening.py`、`test_stroke_and_virtual_bridge.py` 和 `test_capture.py` 验证手机页面、中立事件、时钟、断线、跨批触控、干扰注入、舞台消息、旁路只读和提前停止。
- `test_mobile.py`、`test_exam_api.py` 核对五轮同步、槽位占用、逐题指令、触控批次、反馈和断线处理。局域网可以上传手机采集数据，不能发考、遥控、修改配置、删除或读取管理结果。
- `test_console.py`、`test_lesson_health.py`、`test_behavioral_health.py` 核对局域网二维码、离线提示、行为探针拒绝实体驱动、任务互斥、十四节公式课、真人样本缺口与溯源等级。
- `test_report_and_diff.py`、`test_physical_report.py`、`test_physical_charts.py`、`test_joint.py` 核对离线安全策略、SVG/XML、无外链、极端值、两套差值方向、来源警示和联考缺项。

## 真实浏览器另跑一次

已有本地 Chrome 时，安装可选的测试依赖，然后运行脚本。服务本身不需要这些依赖。

```powershell
python -m pip install -e ".[browser]"
python scripts/check_unified.py
python scripts/check_console.py
```

`check_unified.py` 使用临时本机端口、真实 FastAPI 服务和内存库。检查浏览器错误、外部请求与 WebSocket 目标，退出时回收浏览器和服务。截图与下载在 `output/playwright/unified/`。验收顺序如下。

1. 遍历七个控制台页面，确认 14 节公式。解码页面实际显示的二维码，手机视口访问 `/mobile`，看到 5/5 轮和 RTT。
2. 电脑遥控切入靶纸，按目标派发浏览器指针动作。20 题应有 22 笔和 20 次反馈动画，查看入库结果与六图报告。
3. 切到自然录制，刷卡、长拖、聊天和一次干扰处理后检查四项清单、提示及电脑进度。清单只统计动作，不出现强制节拍。使用保存的标准卷生成行为报告。
4. 触发考官自检，核对捕获和误报。完成两次离线卷，下载并本地打开体能报告、前后对比、机手对照与联考总单，核对横幅和内容。

`check_console.py` 补测原有录制、改名、默认卷、模拟、下载、对比和窄屏流程。浏览器模拟指针不能证明原生接触椭圆、真实人手分布、实际局域网时延或机械精度。实机验收需另在可信局域网启动 `serve`，核对当前网卡、槽位、屏幕方向和端口，检查实际驱动与抬笔状态。未接真实 Weaver、舞台或设备时分别注明未测。
