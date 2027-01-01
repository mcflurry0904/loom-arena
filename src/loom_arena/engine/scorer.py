"""把每个扣分原因折算成总分贡献。模型只用参考卷学习。"""

from collections.abc import Callable
from typing import Any

import numpy as np
from sklearn.covariance import LedoitWolf
from sklearn.ensemble import IsolationForest
from sklearn.model_selection import KFold
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler

from ..models import Drift, LayerResult, TuningHint
from .baseline import compare
from .features import EPS, SWIPE_VECTOR, Array, Features

MIN_BASE_SWIPES = 20
MIN_TEST_SWIPES = 6
COLLAPSE_RATIO = 0.45


def risk(x: float) -> float:
    return 100 * float(np.clip(x, 0, 1))


def _novelty(train: Array, test: Array, seed: int) -> Array:
    """每折单独选特征、定尺度，防止提前看到留出样本。返回值越高越反常。"""
    keep = np.ptp(train, axis=0) > EPS
    scaler = RobustScaler().fit(train[:, keep])
    x, y = scaler.transform(train[:, keep]), scaler.transform(test[:, keep])
    forest = IsolationForest(n_estimators=150, contamination="auto", random_state=seed).fit(x)
    lof = LocalOutlierFactor(
        n_neighbors=min(20, len(x) - 1), novelty=True, algorithm="kd_tree"
    ).fit(x)
    cov = LedoitWolf().fit(x)
    return np.column_stack((-forest.score_samples(y), -lof.score_samples(y), cov.mahalanobis(y)))


def _spread_ratios(x: Array, y: Array) -> dict[str, float]:
    """优先比中间一半样本的跨度，参考跨度为零时两边都改用标准差。"""
    names = SWIPE_VECTOR if x.shape[1] == len(SWIPE_VECTOR) else tuple(map(str, range(x.shape[1])))

    def spread(a: Array) -> Array:
        q25, q75 = np.quantile(a, [0.25, 0.75], axis=0)
        return np.asarray(q75 - q25, dtype=float)

    iqr = spread(x)
    ref = np.where(iqr > EPS, iqr, np.std(x, axis=0))
    test = np.where(iqr > EPS, spread(y), np.std(y, axis=0))
    return {name: float(b / a) for name, a, b in zip(names, ref, test) if a > EPS}


def ensemble(
    base: list[list[float]],
    candidate: list[list[float]],
    seed: int,
    *,
    progress: Callable[[str], None] | None = None,
) -> LayerResult:
    if len(base) < MIN_BASE_SWIPES or len(candidate) < MIN_TEST_SWIPES:
        return LayerResult()
    try:
        x, y = np.asarray(base, dtype=float), np.asarray(candidate, dtype=float)
        if (
            x.ndim != 2
            or y.ndim != 2
            or x.shape[1] != y.shape[1]
            or not np.isfinite(x).all()
            or not np.isfinite(y).all()
        ):
            return LayerResult()
        ratios = _spread_ratios(x, y)
        if not ratios:
            return LayerResult()
        weights = {"isolation_forest": 0.35, "lof": 0.35, "mahalanobis": 0.30}
        folds = KFold(n_splits=5, shuffle=True, random_state=seed)
        oof = np.empty((len(x), len(weights)))
        for fold, (train, valid) in enumerate(folds.split(x), 1):
            if progress:
                progress(f"正在交叉验证滑动模型（第 {fold}/{folds.n_splits} 折）")
            oof[valid] = _novelty(x[train], x[valid], seed)
        if progress:
            progress("正在用完整参考卷检查机器滑动")
        scores = _novelty(x, y, seed)
        metrics: dict[str, Any] = {"oof_folds": folds.n_splits}
        risks = {}
        for i, name in enumerate(weights):
            p50, p95 = np.quantile(oof[:, i], [0.5, 0.95])
            rate = float(np.mean(scores[:, i] > p95))
            excess = float(np.maximum(0, scores[:, i] - p95).mean() / max(p95 - p50, EPS))
            metrics[name] = {
                "p50": float(p50),
                "p95": float(p95),
                "threshold": float(p95),
                "outlier_rate": rate,
                "mean_excess": excess,
            }
            risks[name] = risk(0.75 * rate + 0.25 * np.tanh(excess))
        contributions = {k: risks[k] * w for k, w in weights.items()}
        spread = np.array(list(ratios.values()))
        collapsed = float(np.mean(spread < COLLAPSE_RATIO))
        median = float(np.median(spread))
        metrics["mode_collapse"] = {
            "spread_ratios": ratios,
            "collapsed_fraction": collapsed,
            "median_ratio": median,
        }
        # 每次滑动都恰好落在参考中位数附近，也可能是在重复模板。
        # 只补模型分与下限的差额，避免同一份风险被算两次。
        risks["mode_collapse"] = risk(1 - median) if collapsed > 0.5 else 0.0
        contributions["mode_collapse"] = max(
            0.0, risks["mode_collapse"] - sum(contributions.values())
        )
        metrics["contributions"] = contributions
        score = sum(contributions.values())
        return LayerResult(status="ok", metrics=metrics, risks=risks, score=score)
    except (ValueError, np.linalg.LinAlgError, FloatingPointError):
        return LayerResult()


def drift_scores(base: Features, test: Features, drift: dict[str, Drift]) -> dict[str, float]:
    scores = {}
    for key in sorted(base.values.keys() & test.values.keys()):
        result = compare(base.values[key], test.values[key])
        if result:
            drift[key] = result
            scores[key] = result.score
    return scores


def combine(layer: LayerResult, weights: dict[str, float] | None = None) -> None:
    if layer.status != "ok":
        return
    if not layer.risks:
        layer.status = "insufficient_data"
        return
    used = {k: (weights or {}).get(k, 1.0) for k in layer.risks}
    shares = {k: layer.risks[k] * w / sum(used.values()) for k, w in used.items()}
    layer.metrics["contributions"] = shares
    layer.score = min(100.0, sum(shares.values()))


def score_micro(base: Features, test: Features, drift: dict[str, Drift]) -> None:
    layer = test.result
    m, r = layer.metrics, layer.risks
    scores = drift_scores(base, test, drift)
    if len(base.vectors) >= MIN_BASE_SWIPES and len(test.vectors) >= MIN_TEST_SWIPES:
        ratios = _spread_ratios(np.asarray(base.vectors), np.asarray(test.vectors))
        low = {k: v for k, v in ratios.items() if v < COLLAPSE_RATIO}
        if len(low) > len(ratios) / 2:
            # 把异常缺少变化的特征计回对应的动作组。
            for k, ratio in low.items():
                scores[k] = max(scores.get(k, 0), risk(1 - ratio))
    for name, keys in {
        "smoothness": ["ldlj", "residual_rms", "tremor_psd_ratio"],
        "curvature": ["curvature_entropy", "sign_flip_rate"],
        "velocity": ["velocity_peak_ratio", "velocity_skew"],
        "tap": ["tap_radius", "tap_dwell_ms"],
    }.items():
        if m["tap_status" if name == "tap" else "swipe_status"] != "ok":
            continue
        vals = [scores[k] for k in keys if k in scores]
        if vals:
            r[name] = float(np.mean(vals))
    if "velocity" in r:
        r["velocity"] = max(r["velocity"], risk(1 - m["peak_std"] / 0.07))
    cliffs = [
        max(
            risk((0.45 - row["boundary_cliff_index"]) / 0.4),
            risk((row["p_edge"] - max(0.1, 2 / row["n"])) / 0.22),
        )
        for row in m["target_stats"].values()
        if row["status"] == "ok" and row["n"] >= 10
    ]
    if cliffs and m["tap_status"] == "ok":
        r["boundary"] = float(np.median(cliffs))
    ellipse = m["native_ellipse"]
    if ellipse["status"] == "ok":
        envelope = ellipse["envelope_change"]
        r["ellipse"] = max(
            risk(1 - ellipse["area_cv"] / 0.08),
            risk(1 - envelope / 0.12) if envelope is not None else 0.0,
        )
    keys = m["keyboard"]
    if keys.get("status") == "ok":
        backspace_risk = risk(1 - keys["backspace_rate"] / 0.03)
        pause_rate = float(keys.get("long_pause_rate", 0.0))
        if keys.get("fitts_corr") is not None:
            pause_risk = risk((pause_rate - 0.25) / 0.5)
            r["keyboard"] = min(
                100.0,
                0.7 * risk(1 - keys["fitts_corr"] / 0.45) + 0.3 * backspace_risk + 0.5 * pause_risk,
            )
        elif pause_rate >= 0.5:
            r["keyboard"] = 0.75 * risk((pause_rate - 0.2) / 0.55) + 0.25 * backspace_risk
    combine(
        layer, {"smoothness": 2, "curvature": 1.5, "velocity": 1.5, "tap": 0.6, "keyboard": 0.7}
    )


def score_session(base: Features, test: Features, drift: dict[str, Drift]) -> None:
    layer = test.result
    m, r = layer.metrics, layer.risks
    scores = drift_scores(base, test, drift)
    # 原始触控间隔留在明细中，评分只用决策间隔，避免重复计分。
    scores.pop("iai_sec", None)
    if scores:
        r["timing_drift"] = float(np.mean(list(scores.values())))
    if m["iai_cv"] is not None:
        r["cadence"] = max(risk(1 - m["iai_cv"] / 0.55), risk((0.05 - m["ljung_box_p"]) / 0.05))
    iai = drift.get("decision_iai_sec") if "decision_iai_sec" in scores else None
    if iai and iai.baseline > EPS:
        ratio = iai.candidate / iai.baseline
        m["iai_median_ratio"] = ratio
        r["cadence"] = max(r.get("cadence", 0.0), risk((0.75 - ratio) / 0.30))
    adaptive = [m[k] for k in ("content_dwell_corr", "read_corr") if m[k] is not None]
    if adaptive:
        r["content"] = risk((0.38 - float(np.mean(adaptive))) / 0.36)
    if m["trigram_entropy"] is not None:
        r["decisions"] = max(
            risk((0.82 - m["trigram_entropy"]) / 0.38),
            risk((0.05 - m["runs_p"]) / 0.05) if m["runs_p"] is not None else 0.0,
        )
    if m["decision_count"] >= 8:
        likes = m["like_ratio"]
        reference = base.result.metrics
        if reference.get("decision_count", 0) >= 8:
            m["baseline_like_ratio"] = reference["like_ratio"]
            bias = risk((abs(likes - reference["like_ratio"]) - 0.10) / 0.30)
        else:
            extreme = max(likes - 0.85, 0.10 - likes)
            bias = risk(0.6 + 4 * extreme) if extreme > 0 else 0.0
        r["decisions"] = max(r.get("decisions", 0.0), bias)
    if m["markov_jsd"] is not None:
        r["markov"] = risk(m["markov_jsd"] / 0.25)
    if m.get("reaction_median_ms") is not None:
        r["popup"] = max(
            risk((400 - m["reaction_median_ms"]) / 120),
            risk((0.2 - m["reaction_cv"]) / 0.08) if len(test.values["reaction_ms"]) > 1 else 0.0,
        )
    combine(layer, {"cadence": 1.5, "content": 1.3, "markov": 0.5})


def score_matrix(test: Features) -> None:
    layer = test.result
    if layer.status != "ok":
        return
    m, r = layer.metrics, layer.risks
    r["mutex"] = risk(m["mutex_suppression"]) * min(1, 0.02 / m["mutex_p_value"])
    # 已经确认多机反复操作。触屏完全不重叠时，再查阅读前后的活跃窗口。
    if m.get("observed_overlap_ms") == 0 and "window_mutex_p_value" in m:
        window = risk(m["window_mutex_suppression"]) * min(1, 0.02 / m["window_mutex_p_value"])
        r["mutex"] = max(r["mutex"], window)

    slots = len(test.chart["lanes"])
    corr = m.get("cohort_corr") or 0.0
    sync = risk((max(m["cohort_cosine"], corr) - 0.55) / 0.35)
    # 八台手机平均分时独占，平均相关系数最低也只到 −1/7。
    # 因此还要查非空的五秒窗口，并确认本来有足够多的重叠机会。
    active_corr = m.get("cohort_active_corr") or 0.0
    active_exclusion = min(
        risk((-active_corr * (slots - 1) - 0.5) / 0.5),
        risk((m.get("cohort_exclusion_z", 0.0) - 2) / 1.5),
    )
    exclusive = min(
        max(risk((-corr - 0.10) / 0.05), active_exclusion),
        risk(1 - m.get("multi_slot_window_rate", 1.0) / 0.2),
    )
    r["synchrony"] = max(sync, exclusive)
    support = max(r["mutex"], exclusive) / 100
    raw_floor = risk(m["switch_floor_ms"] / 250) * risk(1 - m["sub100_rate"] / 0.2) / 100
    r["floor"] = raw_floor * max(0.25, support)
    if m["travel_distance_corr"] is not None:
        r["travel"] = risk(m["travel_distance_corr"] / 0.45) * risk(1 - m["travel_p"] / 0.1) / 100
    if m.get("travel_floor_gap_ms") is not None:
        gap = risk(m["travel_floor_gap_ms"] / 250) * risk(1 - m["travel_floor_p"] / 0.1) / 100
        r["travel"] = max(r.get("travel", 0.0), gap)
    if slots > 2 and m["slot_order_entropy"] is not None:
        r["order"] = risk(1 - m["slot_order_entropy"] / 0.9)
    r["relay"] = risk((4 - m["macro_batch_size"]) / 3) * support
    combine(layer, {"mutex": 1.5, "floor": 1.1, "travel": 1.3, "order": 1.4, "synchrony": 1.5})


# 先看实测证据，再告诉读者该去哪一层排查。策略名称不参与判断。
RULES = {
    "timing_drift": (
        "weaver",
        "inter_action_sec_mean",
        "做决定和看内容花的时间与参考卷不同",
        "按划卡和聊天分开，查看等待时间是整体偏短，还是偶尔停很久。",
    ),
    "markov": (
        "weaver",
        "scenario_mix",
        "做完一个动作后，下一步的选择和参考卷差得多",
        "先核对场景比例，再看切图、详情、划卡和聊天之间的跳转。",
    ),
    "floor": (
        "weaver",
        "inter_slot_extra_pause_sec",
        "即使最快的几次换机也有明显空档",
        "对照舞台时间戳，分开看排班等待和机械臂移动各花了多久。",
    ),
    "relay": (
        "weaver",
        "burst_actions_min / burst_actions_max",
        "每台手机只做很少几个动作就交给下一台",
        "沿时间轴核对每台的连续操作次数和排班日志。",
    ),
    "smoothness": (
        "loom-gateway",
        "motion/kinematics.py / human_default.yaml",
        "滑动的顺滑程度或细微摆动和参考卷差得多",
        "对照同一屏宽的滑动，检查轨迹平滑处理是否抹掉了手指的小幅修正。",
    ),
    "curvature": (
        "loom-gateway",
        "motion/kinematics.py / swipe.curvature_std",
        "滑动时转弯的幅度或方向与参考卷不同",
        "叠放多次轨迹，检查起步和收尾处是否反复走同一条弧线。",
    ),
    "velocity": (
        "loom-gateway",
        "motion/kinematics.py / swipe.velocity_profile",
        "滑到最快的时机或加减速过程异常",
        "对齐滑动起点和终点，检查速度规划是否让每次都在同一位置达到最快。",
    ),
    "boundary": (
        "loom-gateway",
        "motion/kinematics.py / tap.jitter_max_radius_mm / bbox",
        "点击落点像被一条边界挡住了",
        "保留按钮安全区，检查越界落点是否全被挤到边缘。",
    ),
    "tap": (
        "loom-gateway",
        "motion/kinematics.py / tap.dwell_std_ms",
        "按住按钮的时间或落点和参考卷不同",
        "选同一个按钮，比较按下到抬起的时间和落点散开的范围。",
    ),
    "ellipse": (
        "loom-gateway",
        "touchMajor / touchMinor",
        "按下到抬起，接触面积变化太小",
        "复核原生采样是否被量化或填入常数，再对照指腹与压头的接触面积曲线。",
    ),
    "mode_collapse": (
        "loom-gateway",
        "motion/kinematics.py / swipe",
        "多次滑动过于相似（模式坍缩）",
        "检查是否重复使用轨迹模板或随机种子，比较每项特征在两卷中的变化范围。",
    ),
    "keyboard": (
        "weaver",
        "key_flight_ms",
        "打字节拍、停顿或回删习惯异常",
        "把近键和远键分开，检查移指时间、长停顿与回删次数。",
    ),
    "cadence": (
        "weaver",
        "inter_action_sec_mean / inter_action_sec_std",
        "刷得太快、间隔太整齐，或总在重复同一种节拍",
        "在同一场景对照两次决定之间的等待时间，检查是否用了固定计时器。",
    ),
    "content": (
        "weaver",
        "content_adaptive",
        "内容长短对停留时间影响很小",
        "按文字长度和照片数量分组复核阅读耗时。",
    ),
    "decisions": (
        "weaver",
        "like_ratio / streak_alternating_bias",
        "喜欢的比例或划卡顺序异常",
        "核对喜欢的比例，检查连续三张卡的选择是否总按同一顺序重复。",
    ),
    "popup": (
        "weaver",
        "popup_reaction_ms_mean",
        "弹窗响应过快或过于集中",
        "核验显示时间戳并对照录制的反应耗时。",
    ),
    "mutex": (
        "weaver",
        "burst_actions_min / burst_actions_max",
        "多台手机很少同时操作，像在排队",
        "沿时间轴查看每台手机何时按下和抬起，核对排班器里机械臂的占用记录。",
    ),
    "synchrony": (
        "weaver",
        "scheduling.policy",
        "几台手机总是同时动，或轮流独占一段时间",
        "每五秒看一次有几台手机在动，核对排班器的启动和等待记录。",
    ),
    "travel": (
        "weaver",
        "inter_slot_extra_pause_sec",
        "两台手机离得越远，切换往往越慢",
        "把机械臂移动和排班等待分开计时，比较近处与远处最快的一成记录。",
    ),
    "order": (
        "weaver",
        "scheduling.policy",
        "换手机的顺序太固定",
        "从同一台手机出发，统计下一次去了哪里，核对排班顺序。",
    ),
}


EVIDENCE = {
    "timing_drift": ("decision_iai_sec", "content_dwell_ms", "read_latency_ms"),
    "markov": ("markov_jsd", "transition_entropy"),
    "floor": ("switch_floor_ms", "sub100_rate"),
    "relay": ("macro_batch_size",),
    "smoothness": ("ldlj_mean", "ldlj_iqr", "tremor_psd_ratio"),
    "curvature": ("curvature_entropy", "sign_flip_rate"),
    "velocity": ("velocity_peak_ratio", "peak_std"),
    "tap": ("tap_median_ms", "tap_cv"),
    "ellipse": ("area_cv", "envelope_change"),
    "mode_collapse": ("collapsed_fraction", "median_ratio"),
    "keyboard": ("fitts_corr", "backspace_rate", "long_pause_rate", "rollover_rate"),
    "cadence": ("decision_iai_sec", "iai_median_ratio", "iai_cv", "ljung_box_p", "burstiness"),
    "content": ("content_dwell_corr", "read_corr"),
    "decisions": ("like_ratio", "baseline_like_ratio", "runs_z", "trigram_entropy"),
    "popup": ("reaction_median_ms", "reaction_cv"),
    "mutex": (
        "observed_overlap_ms",
        "expected_overlap_ms",
        "mutex_p_value",
        "window_mutex_suppression",
        "window_mutex_p_value",
    ),
    "synchrony": (
        "cohort_corr",
        "cohort_active_corr",
        "cohort_exclusion_z",
        "cohort_cosine",
        "concurrent_active_slots_5s_max",
        "multi_slot_window_rate",
    ),
    "travel": ("travel_distance_corr", "travel_p", "travel_floor_gap_ms", "travel_floor_p"),
    "order": ("slot_order_entropy", "macro_batch_size"),
}


def evidence(feature: str, metrics: dict[str, Any], drift: dict[str, Drift]) -> str:
    if feature == "boundary":
        return " · ".join(
            f"{k} 边缘占比 {v['p_edge']:.1%}"
            for k, v in metrics["target_stats"].items()
            if v.get("n", 0) >= 10 and k.startswith("btn_")
        )
    fields = metrics.get("native_ellipse" if feature == "ellipse" else feature, metrics)
    values = []
    for k in EVIDENCE.get(feature, ()):
        if k in drift:
            values.append(f"{k} {drift[k].candidate:.3g}（参考卷 {drift[k].baseline:.3g}）")
        elif fields.get(k) is not None:
            values.append(f"{k} {fields[k]:.3g}")
    return " · ".join(values)


def hints(
    layers: dict[str, LayerResult], weights: dict[str, float], drift: dict[str, Drift]
) -> list[TuningHint]:
    result = []
    for key, layer in layers.items():
        for feature, score in layer.risks.items():
            if feature in RULES and score >= 55 and weights.get(key):
                repo, param, finding, action = RULES[feature]
                result.append(
                    TuningHint(
                        target_repo=repo,
                        parameter=param,
                        finding=f"{finding}（单项风险 {score:.1f}）　{evidence(feature, layer.metrics, drift)}",
                        recommendation=action,
                        contribution=layer.metrics["contributions"][feature] * weights[key],
                    )
                )
    return sorted(result, key=lambda h: -h.contribution)
