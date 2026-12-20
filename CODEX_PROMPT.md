请作为资深安全风控算法工程师与全栈 Python/前端工程师，在**完全自主模式（通宵连续完成全部 Milestone）**下从零实现当前仓库 `loom-arena`。

### 第一步：先通读全部规范并核查本地相邻仓库
写任何代码前，请先按顺序完整阅读本仓库内全部规范文档：
1. `AGENT.md`（最高优先级红线）
2. `docs/SPEC.md`
3. `docs/ARCHITECTURE.md`
4. `docs/PROTOCOL_CLOTH_SDK.md`
5. `docs/SCENES_DESIGN.md`
6. `docs/ALGORITHMS.md`
7. `docs/REPORT_DESIGN.md`
8. `docs/DEV_PLAN.md` 与 `docs/TESTING_AND_ACCEPTANCE.md`
9. 配置文件：`pyproject.toml`、`config/arena.yaml`、`config/presets/*.yaml`、`config/probes/*.yaml`

同时，如果本地同级目录存在 `../loom-gateway` 和 `../virtual-loom-3d`，请**只读查阅**其实际接口实现（如动作提交路由、槽位返回字段、`/ws/mock-phone/{slot_id}` 与 `/ws/stage` 带 `ts_ms` 的触控消息格式），确保协议字段 100% 精确对齐，但**绝对不要修改任何上游仓库的文件**。

### 第二步：自主按 Milestone 0 → Milestone 6 完整落地
请不要中途停下来向我提问确认，遇到非阻塞细节请按文档与最佳实践自主决策并记录在最终汇报中。严格按 `docs/DEV_PLAN.md` 逐阶段实现并跑测：

特别强调 6 条核心要求：
1. **Magic Cloth（魔法布）彻底解耦**：
   - `src/loom_arena/cloth_web/` 下的双场景——**探探式卡片划选（`swipe.html` + `swipe.js`）**与**私信聊天 + 内置可点击 QWERTY 虚拟键盘（`chat.html` + `chat.js`）**——必须采用纯原生 HTML/CSS/JS 零构建，视觉清爽自然、无任何外链图片/CDN、无重型后端；场景代码只派发中立的 `CustomEvent("cloth:event")`；所有遥测抓取（`PointerEvent + getCoalescedEvents()`、5 轮时钟同步、`__LOOM_NATIVE_TOUCH__` 挂钩、批量上报、WS 干扰接收）全部收敛在独立插件 `arena-bridge.js` 中，确保未来可零改动迁入独立项目 `magic-cloth`。
2. **蓝军三层算法硬核实现（`numpy` + `scipy` + `scikit-learn`）**：
   - 完整实现 `docs/ALGORITHMS.md` 的全部数学公式：L1（LDLJ、Welch PSD 6–15Hz 生理微颤、曲率熵、速度峰值比与偏度、落点离散度与边界截断悬崖指数、击键 Fitts 定律相关性与退格率）、L2（IAI 自相关与 Ljung-Box、Burstiness、内容复杂度 Spearman 相关、划卡 Runs Test 与 3-gram 熵、Markov JSD、弹窗反应耗时）、L3（8 机全局互斥并发重叠率 + 400 次 Monte Carlo 环形平移置换检验、跨槽最小物理间隔地板、跨槽切换耗时 vs 物理槽位距离相关性、槽位调度熵与单槽连击长度、群组同步度），以及 KS + 标准化 Wasserstein + `IsolationForest` + `LocalOutlierFactor` + `LedoitWolf` Mahalanobis 集成评分与红军调参建议映射。
   - 所有统计函数做好样本不足、零方差、单槽位与缺失原生椭圆字段的优雅降级，严禁出现 `NaN` / `Inf`。
3. **内置无视觉红军探针（`Red-Probe`）**：
   - 支持 `gateway` 模式（实连 `loom-gateway :8760` + `VirtualStageBridge` 订阅 `:8770`）和 `sim_local` 离线高速仿真模式，内置 `naive_round_robin` 与 `burst_randomized` 两套策略。
   - `gateway` 模式下发滑动时长必须遵守 `swipe_max = 250 mm/s` 物理极限，避免触发网关拒单。
4. **基线来源严格区分**：
   - 离线演示与单测使用内置确定性参考人类生成器时，必须明确标注 `baseline_source = "synthetic_reference"` 并在报告顶部显示提示，严禁伪装成真人实录。
5. **白底工程风离线单文件报告 + Diff**：
   - `arena_report.html` 和 `arena_diff.html` 必须白底黑字、等宽数字、零外部资源引用、内置严格离线 CSP、内嵌 5 张清晰矢量 SVG 图表（风险仪表条、微颤 PSD 与速度剖面、落点热力图与边界悬崖、IAI 与内容自适应散点、8 机时间轴泳道图与距离-切换耗时散点）。
6. **端口与 CLI 体验**：
   - 默认端口 `8790`；实现零参数配置自动寻路（`loom-arena serve`、`loom-arena validate-config`、`loom-arena demo-offline` 均可在仓库内直接运行）。

### 第三步：全量验收与终局汇报
全部 Milestone 完成后，请在终端依次运行并确认全部退出码为 0：
1. `ruff check src tests`
2. `mypy src`
3. `pytest -v --cov=loom_arena --cov-report=term-missing`（确认核心目录覆盖率 >= 85%）
4. `loom-arena validate-config`、`loom-arena validate-config --preset virtual`、`loom-arena validate-config --preset cloth_web`
5. `loom-arena demo-offline`（核验生成的 `naive_round_robin` 报告判 `HIGH_RISK`、`burst_randomized` 风险显著下降、`arena_diff.html` 正常生成且无外部链接）

最后请给我一份简洁清晰的验收汇报：
- Milestone 0~6 完成摘要与关键架构决策
- `ruff` / `mypy` / `pytest` 覆盖率与测试数
- `loom-arena demo-offline` 实测的关键指标对照表（`naive_round_robin` vs `burst_randomized` 的 L1/L2/L3/ML/总分）与产物路径
- 明天一早我打开手机录真人基线及连 `virtual-loom-3d` 实测的一键启动命令

现在请先读取规范文档，然后从 Milestone 0 开始连续执行直到全部验收通过。
