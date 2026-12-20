# 分阶段开发计划 (DEV_PLAN)

按 Milestone 0 → Milestone 6 严格串行推进。每个 Milestone 完成后必须运行对应单元测试与静态检查，全部通过后再进入下一阶段。

## Milestone 0：配置、数据契约、SQLite 持久化与寻路
- 实现 `config.py`（完整 Pydantic v2 配置与 `resolve_arena_config_path()`，支持零参数默认配置与 `--preset` 寻路）。
- 实现 `models.py`（`Run`、`Session`、`TouchPoint`、`TouchStroke`、`UiEvent`、L1/L2/L3/ML 结果与 `ArenaReport`）。
- 实现 `storage.py`（SQLite WAL 建表、CRUD、批量写入、按 run/session/slot 读取）。
- 验收：`tests/test_config_and_storage.py` 全绿；`config/arena.yaml` 与全部 presets/probes 校验通过。

## Milestone 1：触控组装、VirtualSceneModel 与 VirtualStageBridge
- 动手前先核查本地 `../loom-gateway` 与 `../virtual-loom-3d` 实际协议字段。
- 实现 `ingest/stroke_assembler.py`（将 `down`/`move`/`up` 组装为 `TouchStroke`，处理断触与粘手兜底）。
- 实现 `ingest/virtual_scene_model.py`（与 `docs/SCENES_DESIGN.md` 对齐的 `swipe_deck` / `chat_dm` 归一化热区与虚拟卡片/消息状态机）。
- 实现 `ingest/virtual_bridge.py`（订阅 `:8770/ws/mock-phone/{slot_id}` 及 `/ws/stage` 回退，支持本地测试 mock WS 验证）。
- 验收：`tests/test_stroke_and_virtual_bridge.py` 全绿。

## Milestone 2：Magic Cloth 双场景前端与 FastAPI 遥测服务 (`:8790`)
- 实现 `src/loom_arena/cloth_web/` 全部零构建原生静态文件：
  - `index.html`、`cloth.css`
  - `swipe.html` + `swipe.js`（探探式划选、多图切换、详情展开、三大按钮、干扰弹窗，仅派发 `cloth:event`）
  - `chat.html` + `chat.js`（聊天消息流、延迟自动回复、可点击 QWERTY 软键盘、退格/发送、系统键盘切换，仅派发 `cloth:event`）
  - `arena-bridge.js`（5 轮时钟同步、PointerEvent + `getCoalescedEvents()`、`__LOOM_NATIVE_TOUCH__` 挂钩、`cloth:event` 订阅、批量上报与 WS 干扰接收）
- 实现 `server.py`（FastAPI 托管 `/cloth`、`/sdk/arena-bridge.js`、`/api/v1/clock/ping`、`/api/v1/runs`、`/api/v1/sessions`、`/api/v1/ingest/batch`、`/ws/cloth/{session_id}`、`/api/v1/sessions/{session_id}/inject`）。
- 验收：`tests/test_server_and_cloth_api.py` 全绿（用 FastAPI `TestClient` 验证完整建 Run/Session、时钟同步、批量写入、WS 干扰注入及静态页零外链检查）。

## Milestone 3：蓝军三层检测引擎（L1 + L2 + L3）
- 实现 `engine/features.py`、`engine/layer1_micro.py`（LDLJ、Welch PSD 6–15Hz、曲率熵、速度偏度/峰值比、落点离散度与边界截断悬崖、击键 Fitts 相关性与回删率、可选电容椭圆）。
- 实现 `engine/layer2_session.py`（IAI ACF + Ljung-Box、Burstiness、内容复杂度 Spearman 相关、Runs Test + 3-gram 熵、Markov JSD、弹窗响应时间）。
- 实现 `engine/layer3_matrix.py`（全局互斥重叠率 + 400 次 Monte Carlo 环形平移置换检验、跨槽切换最小间隔地板、物理距离-切换耗时相关性、槽位调度顺序熵与连击长度、群组同步度）。
- 验收：`tests/test_layer1_micro.py`、`tests/test_layer2_session.py`、`tests/test_layer3_matrix.py` 全绿，覆盖全部数学公式与边界降级场景。

## Milestone 4：基线对比、集成异常模型（IF/LOF/Mahalanobis）与蓝军自证
- 实现 `engine/baseline.py`（KS 检验、标准化 Wasserstein 距离、确定性合成参考人类生成器 `synthetic_reference`）。
- 实现 `engine/scorer.py`（`RobustScaler` + `IsolationForest` + `LocalOutlierFactor` + `LedoitWolf` Mahalanobis + 0~100 风险校准 + 特征归因与红军调参建议映射）。
- 实现 `engine/analyzer.py`（端到端加载 SQLite 双 Run 并产出 `ArenaReport`）。
- 验收：`tests/test_scorer_and_adversarial_proof.py` 全绿（严格证明：合成机械单龙门 → `HIGH_RISK >= 70`，合成人类 Hold-out → `PASS <= 35`，且准确输出对应调参建议）。

## Milestone 5：无视觉红军探针 (`Red-Probe`) 与端到端闭环
- 实现 `red_probe/gateway_client.py`（对接 `loom-gateway :8760`，严格遵守物理滑动极速上限）。
- 实现 `red_probe/strategies.py`（`naive_round_robin` 与 `burst_randomized`）。
- 实现 `red_probe/local_sim.py` 与 `red_probe/runner.py`（支持 `sim_local` 高速离线跑测与 `gateway` 实联调）。
- 验收：`tests/test_red_probe_and_e2e.py` 全绿（含 mock gateway 回环测试 + `naive_round_robin` vs `burst_randomized` 实测分差验证）。

## Milestone 6：白底离线 SVG 报告、Diff 引擎、CLI 与全量验收
- 实现 `report/json_writer.py`、`report/svg_charts.py`（5 张白底矢量 SVG）、`report/html_writer.py`（严格离线 CSP 单文件）、`report/diff.py`。
- 实现 `cli.py`：`serve`、`runs`、`probe`、`analyze`、`diff`、`demo-offline`、`validate-config`。
- 跑通完整门禁与一次真实 `loom-arena demo-offline` 产物核验。
- 验收：`tests/test_report_and_diff.py` 全绿 + 全套质量门禁退出码均为 0。
