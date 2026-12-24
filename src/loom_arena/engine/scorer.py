"""Explainable group scores and novelty models fit only on reference data."""

from typing import Any

import numpy as np
from sklearn.covariance import LedoitWolf
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler

from ..models import Drift, LayerResult, TuningHint
from .baseline import compare
from .features import EPS, Array, Features


def risk(x: float) -> float:
    return 100 * float(np.clip(x, 0, 1))


def ensemble(base: list[list[float]], candidate: list[list[float]], seed: int) -> LayerResult:
    if len(base) < 20 or len(candidate) < 6:
        return LayerResult()
    x, y = np.asarray(base), np.asarray(candidate)
    keep = np.ptp(x, axis=0) > EPS
    if not keep.any():
        return LayerResult()
    scaler = RobustScaler().fit(x[:, keep])
    x = scaler.transform(x[:, keep])
    y = scaler.transform(y[:, keep])
    try:
        forest = IsolationForest(n_estimators=150, contamination=0.05, random_state=seed).fit(x)
        lof = LocalOutlierFactor(n_neighbors=min(20, len(x) - 1), novelty=True).fit(x)
        cov = LedoitWolf().fit(x)
        metrics: dict[str, Any] = {}

        def profile(name: str, train: Array, test: Array) -> float:
            p50, p95 = np.quantile(train, [0.5, 0.95])
            rate = float(np.mean(test > p95))
            excess = float(np.maximum(0, test - p95).mean() / max(p95 - p50, EPS))
            metrics[name] = {"threshold": float(p95), "outlier_rate": rate, "mean_excess": excess}
            return risk(0.75 * rate + 0.25 * np.tanh(excess))

        risks = {
            "isolation_forest": profile(
                "isolation_forest", -forest.score_samples(x), -forest.score_samples(y)
            ),
            "lof": profile("lof", -lof.score_samples(x), -lof.score_samples(y)),
            "mahalanobis": profile("mahalanobis", cov.mahalanobis(x), cov.mahalanobis(y)),
        }
        metrics["contributions"] = {
            k: v * w for (k, v), w in zip(risks.items(), (0.35, 0.35, 0.30))
        }
        score = sum(metrics["contributions"].values())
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
    keys = m["keyboard"]
    if keys.get("status") == "ok":
        backspace_risk = risk(1 - keys["backspace_rate"] / 0.03)
        pause_rate = float(keys.get("long_pause_rate", 0.0))
        if keys.get("fitts_corr") is not None:
            pause_risk = risk((pause_rate - 0.25) / 0.5)
            r["keyboard"] = min(
                100.0,
                0.7 * risk(1 - keys["fitts_corr"] / 0.45)
                + 0.3 * backspace_risk
                + 0.5 * pause_risk,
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
    if scores:
        r["timing_drift"] = float(np.mean(list(scores.values())))
    if m["iai_cv"] is not None:
        r["cadence"] = max(risk(1 - m["iai_cv"] / 0.55), risk((0.05 - m["ljung_box_p"]) / 0.05))
    adaptive = [m[k] for k in ("content_dwell_corr", "read_corr") if m[k] is not None]
    if adaptive:
        r["content"] = risk((0.38 - float(np.mean(adaptive))) / 0.36)
    if m["trigram_entropy"] is not None:
        r["decisions"] = max(
            risk((0.82 - m["trigram_entropy"]) / 0.38),
            risk((0.05 - m["runs_p"]) / 0.05) if m["runs_p"] is not None else 0.0,
        )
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
    raw_floor = risk(m["switch_floor_ms"] / 250) * risk(1 - m["sub100_rate"] / 0.2) / 100
    r["floor"] = raw_floor * max(0.25, r["mutex"] / 100)
    if m["travel_distance_corr"] is not None:
        r["travel"] = risk(m["travel_distance_corr"] / 0.45) * risk(1 - m["travel_p"] / 0.1) / 100
    if len(test.chart["lanes"]) > 2:
        r["order"] = risk(1 - m["slot_order_entropy"] / 0.9)
    r["relay"] = risk((4 - m["macro_batch_size"]) / 3) * r["mutex"] / 100
    r["synchrony"] = risk((m["cohort_cosine"] - 0.55) / 0.35)
    combine(layer, {"mutex": 1.5, "floor": 1.1, "travel": 1.3, "order": 1.4, "synchrony": 0.65})


# Evidence is included in each recommendation, not inferred from a strategy name.
RULES = {
    "smoothness": (
        "loom-motion",
        "kinematics.py / human_default.yaml",
        "LDLJ 与微颤频谱偏离基线",
        "在离线轨迹对照中加入 6–12 Hz 微颤，复测能量比和起止速度。",
    ),
    "curvature": (
        "loom-motion",
        "swipe.curvature_std",
        "曲率及转角符号变化异常",
        "检查起止段的转向修正，复测曲率熵。",
    ),
    "velocity": (
        "loom-motion",
        "swipe.velocity_profile",
        "速度峰值时刻或偏度异常",
        "对比非对称 Beta 剖面与余弦曲线。",
    ),
    "boundary": (
        "loom-motion",
        "tap.jitter_max_radius_mm / bbox",
        "点击径向尾部出现截断",
        "保留安全区，使用拒绝重采样复测边缘堆积。",
    ),
    "tap": (
        "loom-motion",
        "tap.dwell_std_ms",
        "点击时长或落点分布偏离",
        "对照相同按钮的停留与落点离散度。",
    ),
    "keyboard": (
        "weaver",
        "key_flight_ms",
        "跨键耗时与键距不匹配",
        "按键距分层检查飞行时间和回删率。",
    ),
    "cadence": (
        "weaver",
        "inter_action_sec_std",
        "间隔过于规律或存在自相关",
        "在仿真器中对比固定间隔和对数正态间隔。",
    ),
    "content": (
        "weaver",
        "content_adaptive",
        "停留与内容复杂度关联弱",
        "按文字长度和照片数量分组复核阅读耗时。",
    ),
    "decisions": (
        "weaver",
        "streak_alternating_bias",
        "决策游程异常",
        "检查交替模板与三元组分布。",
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
        "全局互斥显著",
        "在靶场比较单槽连续 5–12 次操作与逐次换槽。保留单龙门物理互斥。",
    ),
    "travel": (
        "weaver",
        "inter_slot_extra_pause_sec",
        "跨槽耗时与物理距离相关",
        "在仿真中分离空移与静默时间，复测距离相关性。",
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
    "keyboard": ("fitts_corr", "backspace_rate", "long_pause_rate"),
    "cadence": ("iai_cv", "ljung_box_p", "burstiness"),
    "content": ("content_dwell_corr", "read_corr"),
    "decisions": ("runs_z", "trigram_entropy"),
    "popup": ("reaction_median_ms", "reaction_cv"),
    "mutex": ("observed_overlap_ms", "expected_overlap_ms", "mutex_p_value"),
    "travel": ("travel_distance_corr", "travel_p"),
    "order": ("slot_order_entropy", "macro_batch_size"),
}


def evidence(feature: str, metrics: dict[str, Any], drift: dict[str, Drift]) -> str:
    if feature == "boundary":
        return " · ".join(
            f"{k} 边缘占比 {v['p_edge']:.1%}"
            for k, v in metrics["target_stats"].items()
            if v.get("n", 0) >= 10 and k.startswith("btn_")
        )
    fields = metrics.get("keyboard", {}) if feature == "keyboard" else metrics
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
