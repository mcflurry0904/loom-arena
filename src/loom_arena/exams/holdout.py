"""Deterministic, disjoint hold-out. Never train and measure on the same stroke."""

from ..config import ArenaConfig
from ..engine.baseline import synthetic_reference
from ..engine.features import Sample, swipe_features
from ..engine.layer1_micro import micro
from ..engine.scorer import score_micro
from ..models import Session, TouchStroke
from ..storage import SessionStore
from .models import AuditCase, risk_verdict


def holdout(cfg: ArenaConfig, store: SessionStore | None) -> tuple[AuditCase, str, list[str]]:
    sessions: list[Session] = []
    swipes: list[TouchStroke] = []
    origin = "recorded_human"
    notes = ["按采集时间奇偶分成两折，互换训练与留出组，按两次 L1 原始分均值和统一阈值判定。"]
    minimum = max(8, cfg.analysis.min_swipes_for_l1)
    if store:
        for r in store.list_runs():
            if r["baseline_source"] != "recorded_human":
                continue
            rid = r["run_id"]
            ss = store.sessions(rid)
            sessions.extend(ss)
            widths = {s.session_id: s.screen_w for s in ss}
            swipes.extend(
                t
                for t in store.strokes(rid)
                if t.kind == "swipe" and swipe_features(t, widths[t.session_id]) is not None
            )
    if len(swipes) < 2 * minimum:
        origin = "synthetic_reference"
        notes.append(
            f"真人滑动还缺 {2 * minimum - len(swipes)} 条，改用合成留出。请从 /mobile 补录真人标准卷。"
        )
        with SessionStore(":memory:") as tmp:
            rid = synthetic_reference(tmp, slots=2, actions=max(64, minimum * 3)).run_id
            sessions = tmp.sessions(rid)
            swipes = [t for t in tmp.strokes(rid) if t.kind == "swipe"]
    swipes.sort(key=lambda t: t.start_ts_ms)
    ref, test = (micro(Sample(sessions, swipes[i::2], []), cfg.analysis) for i in (0, 1))
    score_micro(ref, test, {})
    # Distance normalization uses the training fold's IQR. Symmetrize instead of
    # choosing a more favourable device or time direction.
    score_micro(test, ref, {})
    a, b = test.result.score, ref.result.score
    score = (a + b) / 2 if a is not None and b is not None else None
    verdict = risk_verdict(score, cfg)
    smallest = min(len(ref.vectors), len(test.vectors))
    if smallest < 20:
        notes.append(
            f"较小一折距 ML 门槛还缺 {20 - smallest} 条。本项只检验 L1，请从 /mobile 补录。"
        )
    evidence = {
        "score": score,
        "fold_scores": [a, b],
        "fold_risks": [test.result.risks, ref.result.risks],
        "train": len(ref.vectors),
        "test": len(test.vectors),
        "source": origin,
    }
    return (
        AuditCase(
            name="真人滑动留出" if origin == "recorded_human" else "合成滑动留出",
            family="behavioral",
            fault=False,
            verdict=verdict,
            evidence=evidence,
        ),
        origin,
        notes,
    )
