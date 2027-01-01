"""公平阅卷。角色只用来检查参考卷，策略名、备注和来源不会传给评分函数。"""

from collections.abc import Callable

import numpy as np

from ..config import Analysis
from ..models import ArenaReport, Drift
from ..storage import SessionStore
from .features import Sample
from .health import provenance, sample_health
from .layer1_micro import micro
from .layer2_session import session_features
from .layer3_matrix import matrix
from .scorer import ensemble, hints, score_matrix, score_micro, score_session


def analyze(
    store: SessionStore,
    baseline_id: str,
    candidate_id: str,
    cfg: Analysis,
    exam_id: str = "",
    *,
    progress: Callable[[str], None] | None = None,
) -> ArenaReport:
    baseline = store.get_run(baseline_id)
    candidate = store.get_run(candidate_id)
    if baseline.role != "human_baseline" or baseline_id == candidate_id:
        raise ValueError("Choose a baseline and a distinct test run")

    def load(rid: str) -> Sample:
        return Sample(store.sessions(rid), store.strokes(rid), store.events(rid))

    if progress:
        progress("正在读取触控与页面事件")
    ref, test = load(baseline_id), load(candidate_id)
    if progress:
        progress("正在提取参考卷的滑动与点击特征")
    b1 = micro(ref, cfg)
    if progress:
        progress("正在提取待测卷的滑动与点击特征")
    c1 = micro(test, cfg)
    if progress:
        progress("正在比对操作节奏与内容停留")
    b2 = session_features(ref, cfg)
    c2 = session_features(
        test, cfg, np.asarray(b2.result.metrics["transition_matrix"]) if ref.events else None
    )
    c3 = matrix(test, cfg, progress=progress)
    if progress:
        progress("正在计算各项行为差异")
    drift: dict[str, Drift] = {}
    score_micro(b1, c1, drift)
    score_session(b2, c2, drift)
    score_matrix(c3)
    ml = ensemble(b1.vectors, c1.vectors, cfg.random_seed, progress=progress)
    if progress:
        progress("正在汇总风险与样本缺口")
    layers = {
        "l1_micro": c1.result,
        "l2_session": c2.result,
        "l3_matrix": c3.result,
        "ensemble_ml": ml,
    }
    # 缺考不等于零风险。只给有分且权重大于零的项目分配权重。
    available = {
        key: w
        for key, w in cfg.layer_weights.model_dump().items()
        if layers[key].score is not None and w > 0
    }
    weights = {key: w / sum(available.values()) for key, w in available.items()}
    total = sum((layers[k].score or 0.0) * w for k, w in weights.items()) if weights else None
    thresholds = cfg.verdict_thresholds
    # 只有在分数和权重已确定后，报告才按考卷整理证据、核对采集渠道。
    level, banner = provenance(baseline, candidate, test)
    health = sample_health(exam_id, baseline, b1, test, c1, c2, c3, ml, cfg)
    if level == "virtual_stage" and test.strokes:
        traces = store.verified_traces(candidate_id)
        if traces and set(traces) == {s.stroke_id for s in test.strokes}:
            level = "production_live"
            banner = "实战级验收 · Weaver 旁路逐笔核验与真人标准卷。触控来自虚拟舞台，不含硬件验收"
            health["weaver_traces"] = traces
    return ArenaReport(
        provenance=level,
        banner=banner,
        health=health,
        exam_id=exam_id,
        baseline=baseline,
        candidate=candidate,
        baseline_source=baseline.baseline_source,
        counts={
            "sessions": len(test.sessions),
            "slots": len({s.slot_id for s in test.sessions}),
            "strokes": len(test.strokes),
            "events": len(test.events),
            "baseline_strokes": len(ref.strokes),
        },
        weights=weights,
        layers=layers,
        drift=drift,
        hints=hints(layers, weights, drift),
        attribution=dict(
            sorted(
                (
                    (f"{key}.{feature}", points * weight)
                    for key, weight in weights.items()
                    for feature, points in layers[key].metrics["contributions"].items()
                ),
                key=lambda item: -item[1],
            )
        ),
        total_score=total,
        verdict="insufficient_data"
        if total is None
        else "PASS"
        if total <= thresholds.pass_max_score
        else "WARN"
        if total <= thresholds.warn_max_score
        else "HIGH_RISK",
        charts={
            "baseline": {**b1.chart, **b2.chart},
            "candidate": {**c1.chart, **c2.chart, **c3.chart},
        },
    )
