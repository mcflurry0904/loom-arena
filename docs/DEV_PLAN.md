# 维护指南 · 改哪里、先测什么

先从 [README](../README.md) 跑一场离线示例，打开体检单。下面按数据从录制到阅卷的顺序列出入口，方便定位问题。每次改动先跑对应的测试，交付前再跑[完整验收](TESTING_AND_ACCEPTANCE.md)。

| 遇到的问题 | 去哪里看 | 先跑哪些测试 |
| --- | --- | --- |
| 端口、策略、数据库位置和工作区不一致 | `config.py` 的合并顺序、`cli.serve` 的最终监听地址 | `test_config_and_storage.py` |
| 旧考卷打不开、导入后次数不对 | `models.py`、`storage.py`。原始数据与控制台管理表分开 | `test_config_and_storage.py`、`test_console.py` |
| 按下和抬起拼不起来、舞台时间不对 | `ingest/stroke_assembler.py`、`virtual_bridge.py`、`virtual_scene_model.py` | `test_stroke_and_virtual_bridge.py`、`test_ingest_hardening.py` |
| 手机切场景、网页上报或弹窗出错 | `cloth_web/` 和 `server.py`。页面只发事件，采集由桥接脚本做 | `test_server_and_cloth_api.py` |
| 旁路录制为空、提前停止未保存 | `ingest/capture.py`。验证订阅就绪后才开始计时 | `test_capture.py` |
| 内置探针没有收到动作回执 | `red_probe/runner.py`、`gateway_client.py`，先核对虚拟驱动、槽位和物理保护 | `test_red_probe_and_e2e.py` |
| 报告分项反常 | `engine/features.py` 以及三份 `layer*.py`，先核对单位、设备、时钟和样本数 | `test_layer*.py` 和对应的 `test_*_hardening.py` |
| 总分或解释变了 | `engine/analyzer.py`、`baseline.py`、`scorer.py`。查有效权重和贡献之和 | `test_scorer_and_adversarial_proof.py`、`test_console.py` |
| 控制台、图表或公式错位 | `console.py`、`console_web/`、`report/`。网页和离线报告共用排版 | `test_console.py`、`test_report_and_diff.py`、`scripts/check_console.py` |

## 增加一个指标

先写出它想回答的现实问题，再给出单位、最少样本、不可用时的状态以及一对有差异的对照数据。把原始值留在专业明细里，主报告写清影响和具体排查位置。变更模型输入或分数时要单独说明理由并重跑独立留出测试。不可根据来源、卷名、策略名调分。

## 增加一个页面

控制台资源放在 `console_web/`。只用本地静态文件，保持键盘可操作，检查 390 像素和桌面宽度。涉及手机场景识别时同步检查 `cloth_web/layout.json`、页面与虚拟映射的热区。新增管理动作沿用本机接口保护，不能放进手机录制接口。
