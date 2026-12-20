"""Pure run comparison, independent of strategy names and source labels."""

import numpy as np

from ..config import Analysis
from ..models import ArenaReport, Drift
from ..storage import SessionStore
from .features import Sample
from .layer1_micro import micro
from .layer2_session import session_features
from .layer3_matrix import matrix
from .scorer import ensemble, hints, score_matrix, score_micro, score_session


def analyze(store: SessionStore, baseline_id: str, candidate_id: str, cfg: Analysis) -> ArenaReport:
    baseline = store.get_run(baseline_id)
    candidate = store.get_run(candidate_id)
    if baseline.role != "human_baseline" or baseline_id == candidate_id:
        raise ValueError("Choose a baseline and a distinct test run")

    def load(rid: str) -> Sample:
        return Sample(store.sessions(rid), store.strokes(rid), store.events(rid))

    ref, test = load(baseline_id), load(candidate_id)
    b1, c1 = micro(ref, cfg), micro(test, cfg)
    b2 = session_features(ref, cfg)
    c2 = session_features(
        test, cfg, np.asarray(b2.result.metrics["transition_matrix"]) if ref.events else None
    )
    c3 = matrix(test, cfg)
    drift: dict[str, Drift] = {}
    score_micro(b1, c1, drift)
    score_session(b2, c2, drift)
    score_matrix(c3)
    ml = ensemble(b1.vectors, c1.vectors, cfg.random_seed)
    layers = {
        "l1_micro": c1.result,
        "l2_session": c2.result,
        "l3_matrix": c3.result,
        "ensemble_ml": ml,
    }
    available = {
        key: w
        for key, w in cfg.layer_weights.model_dump().items()
        if layers[key].score is not None and w > 0
    }
    weights = {key: w / sum(available.values()) for key, w in available.items()}
    total = sum((layers[k].score or 0.0) * w for k, w in weights.items()) if weights else None
    thresholds = cfg.verdict_thresholds
    return ArenaReport(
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
