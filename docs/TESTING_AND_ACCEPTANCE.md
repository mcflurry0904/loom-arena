# 如何验收这座考场

在仓库根目录激活安装了 `.[dev]` 的环境。自动化套件只使用临时库、本机模拟接口与合成数据，不需要外部硬件、浏览器或正在运行的网关。

```powershell
ruff check src tests
mypy src
pytest -v --cov=loom_arena --cov-report=term-missing
loom-arena validate-config
loom-arena validate-config --preset virtual
loom-arena validate-config --preset cloth_web
loom-arena demo-offline
```

全部命令都应返回 0。`engine/`、`storage.py` 和 `ingest/` 核心代码行覆盖率至少 85%。演示命令会在当前库追加三份明确标注来源的记录，在 `artifacts/<时间>_demo/` 写入两组 HTML、JSON 以及 `arena_diff.html`。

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
- `test_console.py` 还核对局域网二维码、离线提示、网关拒绝实体驱动、任务互斥、分槽动作、九节公式课、网页报告和前后对比。`test_report_and_diff.py` 核对离线安全策略、五张 SVG、无外链、分差方向和极端值处理。

## 真实浏览器另跑一次

已有本地 Chrome 时，安装可选的测试依赖，然后运行脚本。服务本身不需要这些依赖。

```powershell
python -m pip install -e ".[browser]"
python scripts/check_console.py
```

脚本用随机本机端口和内存库，阻止外网请求。它在第二个窄屏窗口进入手机场景，核对电脑显示在线和动作数，结束后改名并设默认。接着跑模拟、复制、下载、对比、展开公式、改名、删除和窄屏检查。截图在 `output/playwright/`。要检查实机扫码，另在可信局域网启动 `serve`，用手机确认同一份卷、网卡地址和实际端口。
