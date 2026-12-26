# 自动化测试策略与验收标准 (TESTING_AND_ACCEPTANCE)

## 1. 自动化测试矩阵

所有测试必须能在完全离线、无浏览器、无外部硬件、无运行中 `loom-gateway` 的环境下独立跑通：

| 测试文件 | 核心验证目标 |
| :--- | :--- |
| `tests/test_config_and_storage.py` | 零参数配置自动寻路、presets/probes 加载、SQLite WAL 建表与大批量 `TouchStroke`/`UiEvent` 读写完整性 |
| `tests/test_stroke_and_virtual_bridge.py` | 触控点流组装为 tap/swipe/key_tap、粘手/断触兜底、`VirtualSceneModel` 划卡/按键命中映射、本地 mock WS 验证 `VirtualStageBridge` 消费 `ts_ms` |
| `tests/test_server_and_cloth_api.py` | `:8790` FastAPI 全接口（runs/sessions/clock ping/ingest batch/WS inject）；校验 `/cloth/swipe`、`/cloth/chat`、`/sdk/arena-bridge.js` 返回 200 且**不含外部 http/https CDN 引用**、事件解耦只用 `cloth:event` |
| `tests/test_layer1_micro.py` | 数学验证：无噪声解析贝塞尔 vs 加 8Hz 生理微颤轨迹在 LDLJ 与 Welch PSD 上的显著差异；硬截断点击集触发高 Boundary Cliff；满足 Fitts 定律 vs 均匀随机按键间隔的相关性差异；极小样本/零方差不产 `NaN` |
| `tests/test_layer2_session.py` | 数学验证：固定周期轮询触发 Ljung-Box $p < 0.05$ 与低 Burstiness；内容长度相关 vs 盲刷停留的 Spearman 差异；交替决策触发 Runs Test 异常；Markov JSD 与弹窗超快反应检测 |
| `tests/test_layer3_matrix.py` | 数学验证：4~8 机单龙门零重叠时间轴触发 $R_{	ext{overlap}}=0$ 且 Monte Carlo $p < 0.02$；独立多机时间轴不误报；按物理距离构造的切换耗时精准检出正相关 $ho_{	ext{travel}} > 0.5$；顺次轮询检出低调度熵；单槽位优雅返回 `not_applicable` |
| `tests/test_scorer_and_adversarial_proof.py` | **蓝军自证测试**：合成拟人基线 vs 合成拟人验证集 → `PASS`（总分 $\le 35$）；合成拟人基线 vs 合成机械单龙门 → `HIGH_RISK`（总分 $\ge 70$），且自动生成指向 `loom-gateway` 与 `weaver` 的调参建议 |
| `tests/test_red_probe_and_e2e.py` | 本地 mock gateway 验证 `GatewayClient` 发动作、遵循物理速度保护；`sim_local` 运行 `naive_round_robin` 与 `burst_randomized`，验证后者总风险分显著低于前者 |
| `tests/test_report_and_diff.py` | 生成 `arena_report.json`、`arena_report.html` 与 `arena_diff.html`：校验含 ≥ 5 张内嵌 `<svg`、含严格离线 CSP、零 `http://`/`https://` 外部资源依赖、包含基线来源提示与调参建议，且 `diff` 正确标记 `IMPROVED`/`REGRESSED` |

新增离线回归覆盖以下场景。

- `test_micro_hardening.py` 检查五折标定、原始轨迹与特征向量的模式坍缩、原生恒圆接触、截断离群点、抖动和双指击键。
- `test_session_hardening.py` 检查高速偏好刷卡、纯语义决策、动态滞后与状态转移。
- `test_matrix_hardening.py` 对比排他轮班、稀疏独立流与同步群控，验证行程下界和短样本熵。
- `test_ingest_hardening.py` 验证屏宽归一、WebSocket 断连和异构小屏网关时长。
- `test_capture.py` 通过本地 WebSocket 检查只读录制、自动报告、取消保存和断流处理。

## 2. 最终验收门禁（全部退出码必须为 0）

```bash
ruff check src tests
mypy src
pytest -v --cov=loom_arena --cov-report=term-missing
loom-arena validate-config
loom-arena validate-config --preset virtual
loom-arena validate-config --preset cloth_web
loom-arena demo-offline
```

核心算法目录（`src/loom_arena/engine/`、`src/loom_arena/storage.py`、`src/loom_arena/ingest/`）行覆盖率要求 **≥ 85%**。

## 3. `loom-arena demo-offline` 实测产物核验

执行 `loom-arena demo-offline` 后，确认在 `artifacts/` 下自动生成：
1. `naive_round_robin` 报告：`arena_report.json` + `arena_report.html`（Verdict 必须为 `HIGH_RISK`）。
2. `burst_randomized` 报告：`arena_report.json` + `arena_report.html`（风险分明显低于前者，尤其是 L2/L3）。
3. 对比报告：`arena_diff.html`（清晰列出各项风险分改善量）。
