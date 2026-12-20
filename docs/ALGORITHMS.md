# 蓝军风控检测算法与数学公式规范 (ALGORITHMS)

本文件定义 `loom-arena` 三层蓝军检测引擎、集成异常评分与红军调参归因的完整数学标准。
所有计算均使用 `numpy`、`scipy` 和 `scikit-learn`，并强制保证数值稳定性（遇到样本不足、零方差或奇异协方差时优雅降级，严禁返回 `NaN`/`Inf`）。

---

## 1. L1：单次动作微观生物特征（拷打 `loom-motion`）

### 1.1 无量纲加加速度 — Log Dimensionless Jerk (LDLJ)
针对每条点数 $N \ge 6$、持续时间 $D > 0$ 的滑动轨迹 $\mathbf{r}(t_i) = (x_i, y_i)$：
1. 将轨迹按等时间步长 $\Delta t = 1/f_s$（$f_s = 60	ext{ Hz}$）做三次样条插值重采样，求速度 $\mathbf{v}(t)$、加速度 $\mathbf{a}(t)$、加加速度 $\mathbf{j}(t) = \dddot{\mathbf{r}}(t)$（使用中心差分或样条导数）。
2. 计算峰值速率 $v_{	ext{peak}} = \max_t \|\mathbf{v}(t)\|$（若 $v_{	ext{peak}} < 10^{-3}$ 则跳过）。
3. 计算无量纲加加速度对数：
   $$	ext{LDLJ} = -\ln\left(rac{D^3}{v_{	ext{peak}}^2} \int_0^D \|\mathbf{j}(t)\|^2 \, dt + \epsilonight)$$
4. 统计候选集 LDLJ 的均值与 IQR：纯数学三阶贝塞尔轨迹通常比真人更光滑（LDLJ 偏大且方差极窄）。

### 1.2 生理微颤频谱能量比（High-Frequency Tremor PSD Ratio）
人手肌肉控制存在 6–15 Hz 的细微震颤与神经微调；纯数学贝塞尔曲线在该频段几乎为零能量：
1. 将轨迹先按弧长参数化，对 $x(t), y(t)$ 分别做低阶多项式/三次样条平滑拟合得到宏观趋势 $\hat{\mathbf{r}}(t)$。
2. 计算垂向/二维高频残差 $e(t) = \|\mathbf{r}(t) - \hat{\mathbf{r}}(t)\|$（或沿主轴法向带符号残差 $e_\perp(t)$），等距重采样至 $f_s = 60	ext{ Hz}$。
3. 使用 `scipy.signal.welch`（或加 Hann 窗 FFT）计算功率谱密度 $P(f)$：
   $$R_{	ext{tremor}} = rac{\int_{6	ext{ Hz}}^{15	ext{ Hz}} P(f)\,df}{\int_{1	ext{ Hz}}^{20	ext{ Hz}} P(f)\,df + \epsilon}$$
4. 同时记录残差均方根 $	ext{RMS}_\perp$（像素/屏幕宽归一化）。极低 $R_{	ext{tremor}}$ 或极小 $	ext{RMS}_\perp$ 直接暴露无噪声解析曲线。

### 1.3 曲率熵与转角符号翻转率
对相邻位移向量 $\mathbf{d}_i = \mathbf{r}_{i+1} - \mathbf{r}_i$ 计算带符号转向角：
$$\Delta 	heta_i = \operatorname{atan2}(\mathbf{d}_{i-1} 	imes \mathbf{d}_i, \; \mathbf{d}_{i-1} \cdot \mathbf{d}_i)$$
局部曲率 $\kappa_i = \Delta 	heta_i / (rac{1}{2}(\|\mathbf{d}_{i-1}\| + \|\mathbf{d}_i\|) + \epsilon)$。
- **曲率熵 $H_\kappa$**：将 $\kappa_i$ 按 12 个分位/固定区间分箱后计算归一化 Shannon 熵 $H_\kappa \in [0, 1]$。
- **曲率符号变化率 $r_{	ext{sign}}$**：$\Delta	heta_i$ 正负号翻转次数占比。单弧贝塞尔曲线符号几乎恒定（$r_{	ext{sign}} pprox 0$），真人滑动常伴随起止修正。

### 1.4 速度剖面不对称度与峰值时刻比
对每条滑动提取瞬时速率曲线 $v(t)$：
- **峰值时刻比**：$	au_{	ext{peak}} = t_{rg\max v} / D \in [0, 1]$。余弦 S 曲线严格对称，$	au_{	ext{peak}} pprox 0.50$ 且方差极小；真人探探甩卡常呈前快后慢或末尾加速释放。
- **速度剖面偏度**：`scipy.stats.skew(v)`。

### 1.5 点击落点离散度与边界截断悬崖指数（Boundary Cliff Index）
对同一 `target_id`（如 `btn_like`、`btn_nope`、`btn_send`）上重复次数 $\ge 6$ 的点击集合 $\{(x_i, y_i)\}$：
1. 计算相对目标中心的径向距离 $r_i = \|\mathbf{p}_i - \mathbf{c}\|$、2D 协方差矩阵特征值 $\lambda_1 \ge \lambda_2$ 及各向异性比 $\lambda_1 / (\lambda_2 + \epsilon)$。
2. **边界截断悬崖指数（专门捕捉截断高斯 / 硬安全边距裁剪）**：
   - 检验径向分布 $r_i$ 的高分位聚集度：$C_{	ext{cliff}} = rac{q_{0.95}(r) - q_{0.80}(r)}{q_{0.80}(r) - q_{0.50}(r) + \epsilon}$ 以及最大半径处是否存在样本堆积（距离 $\max(r)$ 或按钮边界 $\le 2	ext{ px}$ 内的样本占比 $p_{	ext{edge}}$），并结合径向尾部与 Rayleigh 理论尾部的偏差。
   - 若出现明显硬截断（$C_{	ext{cliff}}$ 异常小或 $p_{	ext{edge}}$ 异常高），直接指向 `tap.jitter_max_radius_mm` / `bbox` 硬截断逻辑。

### 1.6 按压停留与聊天击键动力学（Fitts 定律残差）
- **Tap Dwell Time**：统计 `duration_ms` 的中位数、CV（变异系数 $\sigma/\mu$）与偏度。
- **聊天击键动力学**（当 `chat_dm` 存在 $\ge 8$ 次连续 `chat.key_press` 时）：
  - **Flight Time** 分布（中位数、CV、对数正态拟合优度）。
  - **Fitts 定律相关性**：计算相邻两次按键的屏幕距离 $d_{k-1,k}$ 与目标键宽 $W$ 的难度指数 $	ext{ID}_k = \log_2(1 + d_{k-1,k} / W)$，计算 $	ext{Spearman}(	ext{ID}_k, 	ext{flight\_ms}_k)$。真人手指跨键移动严格受物理距离制约（正相关）；机械固定节拍或均匀随机等待相关性接近 0。
  - **回删修正率**：`backspace_count / total_keys`（真人通常在 3%~14%，纯脚本常为 0%）。
- **原生电容指纹（可选）**：仅当 `has_native_ellipse` 为真时计算 `touch_major * touch_minor` 的变异系数与单次按压面积包络变化率；虚拟端或普通浏览器统一标注 `not_applicable`。

---

## 2. L2：单号会话时序熵（拷打未来 `weaver`）

### 2.1 操作间隔自相关（ACF）与 Ljung-Box 周期检验
提取单会话相邻动作起始时间差序列 $	ext{IAI}_k = t_{k+1} - t_k$：
- 计算滞后 $l = 1..5$ 的自相关系数 $ho_l$ 及最大绝对自相关 $\max_{1 \le l \le 5} |ho_l|$。
- 计算 **Ljung-Box 检验** $Q$-统计量与 $p$-value（检测周期性轮询节奏）。
- 计算 IAI 变异系数 $	ext{CV}_{	ext{IAI}} = \sigma / \mu$（固定步长轮询 $	ext{CV} < 0.2$；真人重尾分布通常 $	ext{CV} > 0.5$）。

### 2.2 突发性（Burstiness）与 Fano 因子
$$B = rac{\sigma_{	ext{IAI}} - \mu_{	ext{IAI}}}{\sigma_{	ext{IAI}} + \mu_{	ext{IAI}}} \in [-1, 1]$$
规则定时机器接近 $B 	o -1$，泊松过程 $B pprox 0$，真人刷手机常有“连刷几张 → 停顿看一眼 → 再连刷”的阵发特性（$B > 0$）。

### 2.3 内容复杂度自适应相关性
- `swipe_deck`：计算 $ho_{	ext{content}} = 	ext{Spearman}(	ext{card\_complexity}, 	ext{dwell\_before\_decision\_ms})$。
- `chat_dm`：计算 $ho_{	ext{read}} = 	ext{Spearman}(	ext{incoming\_char\_count}, 	ext{read\_latency\_ms})$。
- 汇总为内容自适应相关性分数：盲刷或纯随机 sleep 机器人的 $ho pprox 0$；真人呈显著正相关。

### 2.4 划卡决策游程检验与 3-gram 熵（`swipe_deck`）
对 `like` / `nope` 序列：
- **Wald-Wolfowitz 游程检验（Runs Test）**：计算标准化 $Z_{	ext{runs}}$ 与 $p$-value，抓出机械交替（`LNLNLN`）或死板分块（`LLLLLNNNNN`）。
- **3-gram 条件熵**：统计长度为 3 的决策子串分布 Shannon 熵（归一化至 $[0, 1]$）。

### 2.5 Markov 状态转移矩阵与 JSD 散度
将 `ui_events` 映射为离散状态序列（`card_view`, `photo_switch`, `detail_toggle`, `swipe_like`, `swipe_nope`, `chat_read`, `chat_type`, `chat_send`, `popup_dismiss`），估计一阶转移概率矩阵 $P$（加 Laplace 平滑 $lpha = 0.05$）：
- 计算候选会话的 **转移熵率**。
- 与基线转移矩阵 $Q$ 计算逐行加权 **Jensen-Shannon Divergence (JSD)**（使用 `scipy.spatial.distance.jensenshannon`）。

### 2.6 干扰弹窗反应延迟
对所有 `interference.dismissed` 事件，统计 `reaction_ms` 的中位数与 CV：若中位数 $< 280	ext{ ms}$（超越人类视觉反射极限）或 $	ext{CV} < 0.12$，标记为高危非人类响应。

---

## 3. L3：跨账号矩阵图谱（拷打单龙门 8 机物理约束）

当单次 `Run` 中包含 $M \ge 2$ 个同时段活跃槽位/账号时启用（单机运行标为 `not_applicable`）。

### 3.1 全局互斥锁效应（Global Mutex）与 Monte Carlo 置换检验
1. 收集所有槽位 $s \in \{1..M\}$ 的触控活跃区间集合 $\mathcal{I}_s = \{[t_{	ext{start}}, t_{	ext{end}}]\}$。
2. 计算任意两台不同设备同时处于触屏态的**总重叠时长 $O_{	ext{obs}}$** 及 **并发重叠率**：
   $$R_{	ext{overlap}} = rac{O_{	ext{obs}}}{\sum_{s} \sum_{[a,b] \in \mathcal{I}_s} (b - a) + \epsilon}$$
3. **Monte Carlo 环形时间平移置换检验（$N_{	ext{perm}} = 400$）**：
   - 在全局观测窗 $[T_{\min}, T_{\max}]$ 内，保持每个槽位自身的动作序列结构完全不变，但对每个槽位 $s$ 独立施加均匀随机环形平移 $\delta_s \sim U(0, T_{\max} - T_{\min})$。
   - 计算每次置换后的期望并发重叠时长 $O^{(k)}_{	ext{perm}}$，得到期望重叠 $O_{	ext{exp}} = 	ext{mean}(O^{(k)}_{	ext{perm}})$、互斥抑制度 $1 - O_{	ext{obs}} / (O_{	ext{exp}} + \epsilon)$ 及精确单侧 $p$-value：
     $$p_{	ext{mutex}} = rac{1 + \sum_{k=1}^{N_{	ext{perm}}} \mathbb{I}(O^{(k)}_{	ext{perm}} \le O_{	ext{obs}})}{1 + N_{	ext{perm}}}$$
   - 单龙门在物理上天然满足 $O_{	ext{obs}} \equiv 0$；当多机高并发轮询时 $O_{	ext{exp}}$ 显著大于 0，$p_{	ext{mutex}}$ 会直接跌破 0.01，铁证暴露“背后只有一只手”。

### 3.2 跨槽切换物理间隔地板与空间-时间相关性（杀手级指标）
将所有槽位的触控按全局时间排序，提取所有相邻且属于**不同槽位** $(s_i 	o s_j)$ 的切换间隔 $\Delta t_{ij} = t_{	ext{start}}^{(j)} - t_{	ext{end}}^{(i)}$：
1. **最小切换地板**：统计 $q_{0.05}(\Delta t_{ij})$ 与零交叉率 $\Pr(\Delta t_{ij} < 100	ext{ ms})$。真人群体独立操作时存在大量 $< 100	ext{ ms}$ 甚至负值（重叠）的跨账号事件；单龙门存在由空移耗时决定的硬地板。
2. **跨槽耗时 vs 物理距离相关性**：
   - 当会话元数据提供槽位物理中心坐标 $(X_s, Y_s)$（mm）时，计算每对切换的欧氏距离 $d_{ij} = \sqrt{(X_{s_j}-X_{s_i})^2 + (Y_{s_j}-Y_{s_i})^2}$。
   - 对短切换窗口（例如 $\Delta t_{ij} \le 3000	ext{ ms}$）计算 $ho_{	ext{travel}} = 	ext{Spearman}(d_{ij}, \Delta t_{ij})$ 及其 $p$-value。
   - 强正相关（如 $ho_{	ext{travel}} > 0.35, p < 0.05$）直接证明账号操作受同一套物理空间运动机构制约！

### 3.3 槽位调度顺序熵与空间接力指数
分析跨槽切换的槽位序列 $s_1, s_2, \dots, s_K$：
- **调度转移熵**：估计槽位间一阶转移矩阵的归一化 Shannon 熵 $H_{	ext{slot}} \in [0, 1]$。顺次轮询 `1→2→3→4→1` 时 $H_{	ext{slot}} pprox 0$。
- **单槽平均连击长度（Macro-Batch Size）**：连续在同一槽位执行动作的平均次数。该值过低（接近 1）会急剧放大全局互斥锁与龙门空移特征。

### 3.4 群组时间同步度（Cohort Synchronization）
将每台设备按 5 秒时间桶统计活跃事件计数向量 $\mathbf{c}_s$，计算所有设备对的平均余弦相似度与零滞后相关系数，检出“同起同停”的矩阵波。

---

## 4. 基线对比、集成异常模型与 0~100 风险校准 (`baseline.py` & `scorer.py`)

### 4.1 逐特征分布漂移检验
对每个可比较的一维核心特征（如 `ldlj`、`tremor_psd_ratio`、`curvature_entropy`、`velocity_peak_ratio`、`tap_dwell_ms`、`iai_sec`、`content_dwell_ms` 等）：
1. **双样本 KS 检验**：`scipy.stats.ks_2samp(baseline_vals, cand_vals)` → $D_{	ext{KS}} \in [0, 1]$ 与 $p$-value。
2. **标准化 Wasserstein 距离**：
   $$W_{	ext{norm}} = rac{	ext{wasserstein\_distance}(x_{	ext{base}}, x_{	ext{cand}})}{	ext{IQR}(x_{	ext{base}}) + \epsilon}$$
3. **特征单项风险子分**（映射至 $[0, 100]$）：
   $$S_f = 100 \cdot 	ext{clip}\left(0.55 \cdot D_{	ext{KS}} + 0.45 \cdot 	anh(0.65 \cdot W_{	ext{norm}}), \; 0, \; 1ight)$$

### 4.2 多维无监督异常检测集成（`scikit-learn`）
为了捕捉“单项特征都还行，但多特征组合不合理”的机器特征，对每个动作窗口/滑动特征向量 $\mathbf{x} \in \mathbb{R}^d$（经 `RobustScaler` 拟合于基线数据）：
1. **`IsolationForest`**（`n_estimators=150, contamination=0.05, random_state=seed`）：计算候选集平均异常偏移相对基线分位点的比例。
2. **`LocalOutlierFactor(novelty=True)`**：在局部密度流形上检测离群点占比。
3. **Shrinkage Mahalanobis 距离**：用 `sklearn.covariance.LedoitWolf` 估计基线鲁棒协方差矩阵 $\hat{\Sigma}$，计算候选样本平方马氏距离 $D_M^2(\mathbf{x})$ 超过基线 $q_{0.95}$ 阈值的比例与平均溢出度。
4. 三者加权融合为 `ensemble_ml_score` $\in [0, 100]$。

### 4.3 总风险分与判定门禁
按有效层级权重归一化加权（若某层 `not_applicable` 则重归一化其余权重）：
$$S_{	ext{total}} = \sum_{L \in \{	ext{L1, L2, L3, ML}\}} 	ilde{w}_L S_L \in [0, 100]$$
- `PASS`：$S_{	ext{total}} \le 35.0$
- `WARN`：$35.0 < S_{	ext{total}} \le 65.0$
- `HIGH_RISK`：$S_{	ext{total}} > 65.0$

### 4.4 特征归因与红军调参建议映射（Tuning Hints）
每当关键检测项超标，自动生成按风险贡献排序的结构化 `TuningHint`（包含 `target_repo`、`parameter`、`finding`、`recommendation`），例如：
- `tremor_psd_ratio` 过低 / `ldlj` 过高 → 指向 `loom-motion` (`kinematics.py` / `human_default.yaml`)：建议在贝塞尔轨迹点列叠加 6–12 Hz 生理微颤与轻微起止非对称速度扰动。
- `velocity_peak_ratio` 过于集中在 0.50 → 指向 `loom-motion`：建议将对称余弦 S 曲线替换为可调偏度 Beta / 非对称 S 速度剖面。
- `boundary_cliff_index` 异常 → 指向 `loom-motion` (`tap.jitter_max_radius_mm` / `bbox` 截断)：建议改用软拒绝重采样替代硬边界夹紧（clamp）。
- `iai_ljung_box` 显著周期性 / `burstiness` 过低 → 指向 `weaver` 调度器：建议采用重尾分布（LogNormal / Pareto 混合）替代固定间隔。
- `content_dwell_corr` 接近 0 → 指向 `weaver` 视觉决策层：建议按页面文本/图片丰富度动态缩放停留时长。
- `mutex_p_value < 0.02` / `travel_distance_corr > 0.35` / `slot_order_entropy` 过低 → 指向 `weaver` 单龙门排班器：建议启用 Macro-Batching（单槽连续会话 5~12 个动作再换槽）、打乱槽位切换顺序，并在换槽间隙加入远大于空移耗时的随机静默掩盖物理移动地板。
