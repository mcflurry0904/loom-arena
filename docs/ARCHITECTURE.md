# 系统架构设计 (ARCHITECTURE)

## 1. 系统拓扑

```text
  ┌─────────────────────────────────────────────────────────────────────┐
  │                        事件采集侧（多源同构）                         │
  │  A) 真机/模拟器浏览器打开 :8790/cloth (或外部 magic-cloth + bridge)  │
  │  B) VirtualStageBridge 旁路订阅 virtual-loom-3d (:8770 WS 触控流)    │
  │  C) Offline Sim / Replay (快速本地红蓝对抗与 CI 回归)                │
  └───────────────────────────────┬─────────────────────────────────────┘
                                  │ arena.event.v1 (原始触控 + 语义交互)
                                  ▼
  ┌─────────────────────────────────────────────────────────────────────┐
  │                     loom-arena (:8790, Python 3.11)                 │
  │  • Server (FastAPI)     托管 /cloth、/sdk/arena-bridge.js、         │
  │                         POST/WS 遥测写入、干扰注入控制              │
  │  • SessionStore (SQLite) Run -> Session -> TouchStroke / UiEvent    │
  │  • Blue-Team Engine     L1 Micro + L2 Session + L3 Matrix + ML      │
  │  • Red-Probe            naive_round_robin / burst_randomized        │
  │  • Report & Diff        arena_report.json / 离线白底 HTML+SVG / diff│
  └───────────────────────────────┬─────────────────────────────────────┘
                                  │ (仅 Red-Probe gateway 模式)
                                  ▼
                  loom-gateway (:8760) ──► virtual-loom-3d (:8770/:8761)
```

## 2. 目录结构蓝图

```text
loom-arena/
├── AGENT.md
├── README.md
├── CODEX_PROMPT.md
├── pyproject.toml
├── config/
│   ├── arena.yaml
│   ├── presets/
│   │   ├── virtual.yaml
│   │   └── cloth_web.yaml
│   └── probes/
│       ├── naive_round_robin.yaml
│       └── burst_randomized.yaml
├── docs/
│   ├── SPEC.md
│   ├── ARCHITECTURE.md
│   ├── PROTOCOL_CLOTH_SDK.md
│   ├── SCENES_DESIGN.md
│   ├── ALGORITHMS.md
│   ├── REPORT_DESIGN.md
│   ├── DEV_PLAN.md
│   └── TESTING_AND_ACCEPTANCE.md
├── src/loom_arena/
│   ├── __init__.py
│   ├── config.py                # Pydantic v2 配置模型与 resolve_arena_config_path()
│   ├── models.py                # Run / Session / TouchPoint / TouchStroke / UiEvent / Report 模型
│   ├── storage.py               # SQLite WAL 持久化、按 run/session/slot 查询、导出/导入 JSONL
│   ├── server.py                # FastAPI 应用 (:8790): /cloth、/sdk、/api/v1/ingest、/ws/cloth
│   ├── ingest/
│   │   ├── __init__.py
│   │   ├── stroke_assembler.py  # 将零散 down/move/up 组装为完整 TouchStroke，含断触/粘手清洗
│   │   ├── virtual_scene_model.py # 无头确定性 Swipe/Chat 布局映射器（供 VirtualStageBridge 使用）
│   │   └── virtual_bridge.py    # 订阅 virtual-loom-3d :8770 WS，转为标准 arena.event.v1
│   ├── engine/
│   │   ├── __init__.py
│   │   ├── features.py          # 单条轨迹/点击/按键的特征向量提取器（供 L1 与 ML 模型共用）
│   │   ├── layer1_micro.py      # L1 微观生物特征（LDLJ、Welch PSD、曲率熵、边界悬崖、Fitts）
│   │   ├── layer2_session.py    # L2 会话时序熵（ACF/Ljung-Box、Burstiness、内容相关性、Markov JSD）
│   │   ├── layer3_matrix.py     # L3 跨账号单龙门互斥、置换检验、距离-切换耗时相关、空间接力
│   │   ├── baseline.py          # 基线分布统计、KS/Wasserstein、合成参考人类生成器
│   │   ├── scorer.py            # IsolationForest + LOF + Mahalanobis + 综合风险校准 + 调参建议
│   │   └── analyzer.py          # 顶层编排：从 SQLite 加载 baseline & candidate -> ArenaReport
│   ├── red_probe/
│   │   ├── __init__.py
│   │   ├── gateway_client.py    # 对接 loom-gateway :8760（槽位发现、安全速度校验、动作执行）
│   │   ├── strategies.py        # naive_round_robin 与 burst_randomized 调度与行为策略
│   │   ├── local_sim.py         # 离线高速物理/拟人仿真器（用于无外部服务闭环测试与演示）
│   │   └── runner.py            # Red-Probe 执行入口（支持 gateway / sim_local 双模）
│   ├── report/
│   │   ├── __init__.py
│   │   ├── json_writer.py       # arena_report.json 序列化
│   │   ├── svg_charts.py        # 纯 Python 生成高质量白底工程风内嵌 SVG 图表
│   │   ├── html_writer.py       # 单文件离线 arena_report.html（含严格 CSP）
│   │   └── diff.py              # 两份 arena_report.json 的回归/改善对比引擎与 diff.html
│   ├── cli.py                   # Typer CLI: serve / runs / probe / analyze / diff / demo-offline / validate-config
│   └── cloth_web/               # Magic Cloth Starter Pack（纯原生零构建，可独立抽出）
│       ├── index.html           # 场景入口与 Session 配置页（真人录制/账号/场景选择）
│       ├── swipe.html           # 探探式划选卡片场景
│       ├── chat.html            # 私信聊天 + 屏幕虚拟键盘场景
│       ├── cloth.css            # 现代浅色移动端 App 样式（零外部 CDN）
│       ├── swipe.js             # 中立划选逻辑（只发 CustomEvent `cloth:event`）
│       ├── chat.js              # 中立聊天+软键盘+自动回复逻辑（只发 CustomEvent `cloth:event`）
│       └── arena-bridge.js      # 可插拔遥测桥接 SDK（监听 PointerEvent + cloth:event -> :8790）
└── tests/
    ├── test_config_and_storage.py
    ├── test_stroke_and_virtual_bridge.py
    ├── test_layer1_micro.py
    ├── test_layer2_session.py
    ├── test_layer3_matrix.py
    ├── test_scorer_and_adversarial_proof.py
    ├── test_server_and_cloth_api.py
    ├── test_red_probe_and_e2e.py
    └── test_report_and_diff.py
```

## 3. SQLite 数据模型（`storage.py`）

采用 Python 标准库 `sqlite3`（开启 `WAL` 模式与外键约束），4 张核心表：

1. `runs`：一次实验或一批基线录制
   - `run_id` (PK), `name`, `role` (`human_baseline` | `loom_candidate`), `baseline_source` (`recorded_human` | `synthetic_reference` | `gateway_probe` | `sim_probe`), `strategy_name`, `created_at_ms`, `metadata_json`
2. `sessions`：单台设备/单个账号在一个场景里的一次连续会话
   - `session_id` (PK), `run_id` (FK), `account_id`, `slot_id`, `scene` (`swipe_deck` | `chat_dm` | `mixed`), `device_kind` (`real_phone` | `emulator` | `virtual_stage` | `sim_local`), `screen_w`, `screen_h`, `slot_pos_x_mm`, `slot_pos_y_mm`, `started_at_ms`, `ended_at_ms`, `metadata_json`
3. `touch_strokes`：组装后的完整一次触控（一次点击或一次滑动，由 `down` 到 `up` 闭合）
   - `stroke_id` (PK), `session_id` (FK), `run_id`, `slot_id`, `account_id`, `kind` (`tap` | `swipe` | `key_tap`), `start_ts_ms`, `end_ts_ms`, `duration_ms`, `start_x`, `start_y`, `end_x`, `end_y`, `target_id`, `target_bbox_json`, `has_native_ellipse`, `points_json`（压缩存储 `[[x, y, t_ms, major, minor, pressure], ...]`）
4. `ui_events`：与触控并行的业务语义事件流
   - `event_id` (PK), `session_id` (FK), `run_id`, `slot_id`, `account_id`, `scene`, `event_type`, `ts_ms`, `payload_json`

说明：所有时间戳统一为毫秒级浮点 epoch（`ts_ms`）。来自真机浏览器的客户端时间通过 3~5 轮 NTP 风格 `sync_ping`/`sync_pong` 校正时钟偏移后落库，确保多台真机同时录制基线时 L3 时间轴对齐。
