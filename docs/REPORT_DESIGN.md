# 报告契约与白底工程风可视化规范 (REPORT_DESIGN)

## 1. 产物目录结构

每次 `loom-arena analyze` 在 `artifacts/<timestamp>_<candidate_name>/` 下生成：
- `arena_report.json`：完整结构化报告（含版本元数据、基线来源声明、L1/L2/L3/ML 全量指标、KS/Wasserstein 明细、特征归因排行、调参建议与绘图所需精简抽样数据）。
- `arena_report.html`：单文件自包含离线报告。

每次 `loom-arena diff <old_json> <new_json>` 在终端输出高亮对比表，支持 `--html <path>` 输出单文件离线对比报告 `arena_diff.html`。

## 2. 离线白底工程风视觉红线（与 `loom-eval` / `virtual-loom-3d` 同源）

- **色板**：
  - 页面背景 `#FFFFFF`
  - 卡片背景 `#F7F8FA`
  - 细边框 `#E5E7EB`
  - 主文字 `#111827`，次文字 `#4B5563`，辅助字 `#6B7280`
  - 语义状态色：`PASS` `#15803D`（浅底 `#DCFCE7`）、`WARN` `#B45309`（浅底 `#FEF3C7`）、`HIGH_RISK` `#B91C1C`（浅底 `#FEE2E2`）
  - 数据对比色：Human Baseline `#2563EB`（蓝），Loom Candidate `#DC2626`（红）或 `#EA580C`（橙）
- **排版**：系统无衬线字体 + 所有数值列强制 `font-variant-numeric: tabular-nums` 等宽对齐。
- **严禁事项**：严禁深色模式、黑底、霓虹荧光色、发光特效、毛玻璃，严禁任何 `http://` / `https://` 外部资源引用。
- **严格离线 CSP**：`<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:;">`。

## 3. `arena_report.html` 页面模块与 5 张必选内嵌矢量 SVG

1. **顶部结论栏**：大号 Verdict 徽章（`PASS` / `WARN` / `HIGH_RISK`）、综合风险分（`XX.X / 100`）、基线来源标识（若为 `synthetic_reference` 显示醒目黄色提示条提醒用户录制真实手机基线）、测试元信息（时间、策略名、会话数、槽位数、总动作数）。
2. **四维风险总览（SVG 1）**：L1 微观、L2 会话、L3 矩阵、Ensemble ML 四项分数水平仪表条 + 权重说明。
3. **Top 红军调参建议卡片**：按风险贡献降序展示 Top 5 可执行建议（目标仓库、涉及参数、实测证据、调优动作）。
4. **L1 微观生物特征面板**：
   - **SVG 2（频谱与运动学对比图）**：6~15 Hz 微颤 PSD 曲线对比（Baseline 蓝线 vs Candidate 红线）+ 归一化速度剖面均值包络对比。
   - **SVG 3（落点分布与边界悬崖图）**：目标按钮 2D 落点散点对比 + 径向距离直方图（直观展示硬截断断崖）。
   - L1 指标明细表（Baseline 中位数、Candidate 中位数、KS $D$ / $p$、标准化 Wasserstein、单项风险分）。
5. **L2 会话时序面板**：
   - **SVG 4（时序与内容自适应图）**：IAI 分布对比 / Lag 1~5 自相关柱状图 + 内容复杂度 vs 停留时长散点图。
   - L2 指标明细表（Burstiness、Ljung-Box $p$、内容 Spearman $ho$、Runs Test、Markov JSD、弹窗响应时间）。
6. **L3 跨账号单龙门矩阵面板**（多槽位时展示；单槽位显示 `N/A` 说明卡片）：
   - **SVG 5（8 机时间轴泳道图 + 距离-切换耗时散点）**：直观展示各槽位触控时间块（单龙门互斥“接力棒波形”一目了然），旁配跨槽切换耗时 $\Delta t$ vs 槽位物理距离 $d$ 散点图。
   - L3 指标明细表（并发重叠率、置换检验期望重叠与 $p$-value、最小切换地板、距离相关系数、槽位调度熵、平均单槽连击长度）。
7. **多维异常模型面板（Ensemble ML）**：IsolationForest、LOF、Shrinkage Mahalanobis 离群率与风险贡献明细。

## 4. `loom-arena diff` 对比规范

对比两份 `arena_report.json`（例如 `naive_round_robin` vs `burst_randomized`，或调参前后）：
- 输出综合风险分变化 $\Delta S_{	ext{total}}$、四层分项变化 $\Delta S_{	ext{L1}}, \Delta S_{	ext{L2}}, \Delta S_{	ext{L3}}, \Delta S_{	ext{ML}}$ 及关键原始指标变化。
- 自动标注 `IMPROVED`（风险下降 $\ge 3$ 分）、`REGRESSED`（风险上升 $\ge 3$ 分）、`UNCHANGED`。
- 可选 `--html` 生成同风格白底单文件 `arena_diff.html`。
