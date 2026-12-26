"""Explainable group scores and novelty models fit only on reference data."""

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
    """Fit preprocessing inside each fold. Higher values always indicate novelty."""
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
    """Use IQR for robustness, falling back to standard deviation for tied quartiles."""
    names = SWIPE_VECTOR if x.shape[1] == len(SWIPE_VECTOR) else tuple(map(str, range(x.shape[1])))

    def spread(a: Array) -> Array:
        q25, q75 = np.quantile(a, [0.25, 0.75], axis=0)
        return np.asarray(q75 - q25, dtype=float)

    iqr = spread(x)
    ref = np.where(iqr > EPS, iqr, np.std(x, axis=0))
    test = np.where(iqr > EPS, spread(y), np.std(y, axis=0))
    return {name: float(b / a) for name, a, b in zip(names, ref, test) if a > EPS}


def ensemble(base: list[list[float]], candidate: list[list[float]], seed: int) -> LayerResult:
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
        for train, valid in folds.split(x):
            oof[valid] = _novelty(x[train], x[valid], seed)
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
        # A cluster at the reference median may have no pointwise outliers.
        # Count only the incremental risk so attribution still sums to the score.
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
            # Attribute lost variation to the affected kinematic groups.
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
    # Keep the raw touch distribution in reports without counting it twice.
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
    # matrix() already requires multiple active slots and repeated activity.
    if m.get("observed_overlap_ms") == 0 and "window_mutex_p_value" in m:
        window = risk(m["window_mutex_suppression"]) * min(1, 0.02 / m["window_mutex_p_value"])
        r["mutex"] = max(r["mutex"], window)

    slots = len(test.chart["lanes"])
    corr = m.get("cohort_corr") or 0.0
    sync = risk((max(m["cohort_cosine"], corr) - 0.55) / 0.35)
    # Mean pairwise Pearson cannot fall below -1/(slots-1). In particular,
    # eight balanced, perfectly exclusive slots reach only -1/7, not -0.15.
    # Check occupied buckets as well, but require enough opportunities to overlap.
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


# Evidence is included in each recommendation, not inferred from a strategy name.
RULES = {
    "smoothness": (
        "loom-gateway",
        "motion/kinematics.py / human_default.yaml",
        "LDLJ 与微颤频谱偏离基线",
        "在离线轨迹对照中加入 6–12 Hz 微颤，复测能量比和起止速度。",
    ),
    "curvature": (
        "loom-gateway",
        "motion/kinematics.py / swipe.curvature_std",
        "曲率及转角符号变化异常",
        "检查起止段的转向修正，复测曲率熵。",
    ),
    "velocity": (
        "loom-gateway",
        "motion/kinematics.py / swipe.velocity_profile",
        "速度峰值时刻或偏度异常",
        "对比非对称 Beta 剖面与余弦曲线。",
    ),
    "boundary": (
        "loom-gateway",
        "motion/kinematics.py / tap.jitter_max_radius_mm / bbox",
        "点击径向尾部出现截断",
        "保留安全区，使用拒绝重采样复测边缘堆积。",
    ),
    "tap": (
        "loom-gateway",
        "motion/kinematics.py / tap.dwell_std_ms",
        "点击时长或落点分布偏离",
        "对照相同按钮的停留与落点离散度。",
    ),
    "ellipse": (
        "loom-gateway",
        "touchMajor / touchMinor",
        "原生电容椭圆面积或按压包络变化过小",
        "复核原生采样是否被量化或填入常数，再对照指腹与压头的接触面积曲线。",
    ),
    "mode_collapse": (
        "loom-gateway",
        "motion/kinematics.py / swipe",
        "滑动特征出现模式坍缩",
        "核查是否重复使用轨迹模板或随机种子，按特征比较候选与基线的离散度。",
    ),
    "keyboard": (
        "weaver",
        "key_flight_ms",
        "跨键耗时与键距不匹配",
        "按键距分层检查飞行时间和回删率。",
    ),
    "cadence": (
        "weaver",
        "inter_action_sec_mean / inter_action_sec_std",
        "决策间隔过短、过于规律或存在自相关",
        "对照同场景基线的决策间隔中位数、变异系数和周期检验。",
    ),
    "content": (
        "weaver",
        "content_adaptive",
        "停留与内容复杂度关联弱",
        "按文字长度和照片数量分组复核阅读耗时。",
    ),
    "decisions": (
        "weaver",
        "like_ratio / streak_alternating_bias",
        "划卡偏好或决策序列异常",
        "核对喜欢比例、交替模板与三元组分布。",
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
        "跨槽触控或活跃窗口互斥显著",
        "对照触屏与扩张窗口的重叠时长和置换检验，复核单龙门独占期。",
    ),
    "synchrony": (
        "weaver",
        "scheduling.policy",
        "槽位活动高度同步或排他轮班",
        "按 5 秒桶核对多槽并发率、相关方向和有效活动窗口。",
    ),
    "travel": (
        "weaver",
        "inter_slot_extra_pause_sec",
        "跨槽耗时或其下界随距离增加",
        "分开统计空移与静默时间，复核近、远组耗时的第 10 百分位差。",
    ),
    "order": (
        "weaver",
        "scheduling.policy",
        "槽位顺序熵过低",
        "对比随机槽序与顺次轮询的转移矩阵。",
    ),
}


EVIDENCE = {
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
            values.append(f"{k} {drift[k].candidate:.3g}（基线 {drift[k].baseline:.3g}）")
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
