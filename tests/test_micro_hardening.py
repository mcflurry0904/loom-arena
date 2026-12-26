"""Paired counterexamples for the micro and novelty detectors."""

import json

import numpy as np
import pytest
from sklearn.neighbors import LocalOutlierFactor

from loom_arena.config import load_config
from loom_arena.engine.baseline import simulated_swipe
from loom_arena.engine.features import Features, Sample, swipe_features
from loom_arena.engine.layer1_micro import keystrokes, micro
from loom_arena.engine.scorer import ensemble, hints, score_micro
from loom_arena.models import TouchStroke


def test_median_clone_and_independent_holdout(monkeypatch):
    cfg = load_config().analysis

    def swipes(seed):
        rng = np.random.default_rng(seed)
        strokes = [
            simulated_swipe("s", i * 1000, rng.uniform(370, 850), True, rng, rng.uniform(0.65, 1.8))
            for i in range(120)
        ]
        return micro(Sample([], strokes, []), cfg)

    base, holdout = swipes(17), swipes(71)
    x = np.array(base.vectors)
    median = np.median(x, axis=0)
    clone = median + (x - median) * 0.10
    np.testing.assert_allclose(clone.std(axis=0), x.std(axis=0) * 0.10)
    calls = []
    original = LocalOutlierFactor.score_samples

    def unseen_only(self, data):
        assert self.novelty
        assert not set(map(tuple, self._fit_X)).intersection(map(tuple, data))
        calls.append((len(self._fit_X), len(data)))
        return original(self, data)

    monkeypatch.setattr(LocalOutlierFactor, "score_samples", unseen_only)
    bot = ensemble(base.vectors, clone.tolist(), 42)
    assert calls == [(96, 24)] * 5 + [(120, 120)]
    human = ensemble(base.vectors, holdout.vectors, 42)
    for key in ("isolation_forest", "lof", "mahalanobis"):
        profile = bot.metrics[key]
        assert profile["p50"] < profile["p95"] == profile["threshold"]
        assert profile["p95"] == human.metrics[key]["p95"]
    assert bot.score >= 85 and human.score <= 35
    assert human.risks["mode_collapse"] == 0
    assert bot.risks["mode_collapse"] == pytest.approx(90)
    assert bot.metrics["mode_collapse"]["collapsed_fraction"] == 1
    assert sum(bot.metrics["contributions"].values()) == pytest.approx(bot.score)
    advice = hints({"ensemble_ml": bot}, {"ensemble_ml": 1.0}, {})
    assert any("模式坍缩" in h.finding and h.target_repo == "loom-gateway" for h in advice)


def test_spread_ignores_constant_axes_and_handles_tied_quartiles():
    x = [[0, 0, i % 8 == 0, i] for i in range(100)]
    layer = ensemble(x, [[0, 0, 0, 50]] * 30, 1)
    assert layer.metrics["mode_collapse"]["spread_ratios"] == {"2": 0, "3": 0}
    assert layer.score == 100
    json.dumps(layer.model_dump(), allow_nan=False)
    assert ensemble(x, [[1]] * 30, 1).status == "insufficient_data"


def test_raw_swipes_compressed_toward_median_path():
    cfg = load_config().analysis
    rng = np.random.default_rng(307)
    paths = [simulated_swipe("s", 0, 600, True, rng, rng.uniform(0.65, 1.8)) for _ in range(80)]
    data = np.array([[p[:3] for p in stroke.points] for stroke in paths])
    center = np.median(data, axis=0)
    compressed = center + (data - center) * 0.10
    strokes = [
        TouchStroke(session_id="s", kind="swipe", points=[(*p, None, None, None) for p in path])
        for path in compressed
    ]
    base = micro(Sample([], paths, []), cfg)
    bot = micro(Sample([], strokes, []), cfg)
    score_micro(base, bot, {})
    ml = ensemble(base.vectors, bot.vectors, cfg.random_seed)
    assert bot.result.score >= 65
    assert ml.risks["mode_collapse"] >= 65 and ml.score >= 65


def test_native_constant_contact_and_partial_samples():
    cfg = load_config().analysis

    def contacts(axes):
        strokes = [
            TouchStroke(
                session_id="s",
                kind="tap",
                points=[(50, 50, i * 400 + j * 35, d, d, None) for j, d in enumerate(axes)],
            )
            for i in range(30)
        ]
        result = micro(Sample([], strokes, []), cfg)
        score_micro(Features(), result, {})
        return result.result

    bot = contacts([8, 8, 8, 8])
    assert bot.risks["ellipse"] >= 70 and bot.score >= 70
    advice = hints({"l1_micro": bot}, {"l1_micro": 1}, {})
    assert any("area_cv" in h.finding and "touchMajor" in h.parameter for h in advice)
    assert contacts([6, 10, 9, 7]).risks["ellipse"] == 0
    assert contacts([8, None]).metrics["native_ellipse"]["envelope_change"] is None
    assert "ellipse" not in contacts([None, None]).risks


def test_clipped_radius_survives_single_outlier():
    rng = np.random.default_rng(22)
    radii = np.minimum(22, rng.rayleigh(18, 100))
    radii[-1] = 28
    strokes = []
    for i, r in enumerate(radii):
        angle = rng.uniform(0, 2 * np.pi)
        x, y = 100 + r * np.cos(angle), 100 + r * np.sin(angle)
        strokes.append(
            TouchStroke(
                session_id="s",
                kind="tap",
                target_id="btn_like",
                target_bbox_px=(0, 0, 200, 200),
                points=[(x, y, i * 200 + t, None, None, None) for t in (0, 90)],
            )
        )
    test = micro(Sample([], strokes, []), load_config().analysis)
    score_micro(Features(), test, {})
    stats = test.result.metrics["target_stats"]["btn_like"]
    assert stats["p_edge"] > 0.35
    assert test.result.risks["boundary"] >= 80


def test_raw_jitter_survives_resampling_without_changing_model_inputs():
    times = np.cumsum([0, 10, 20, 15, 0, 15, 25, 20, 12, 17, 18, 15])
    stroke = TouchStroke(
        session_id="s", kind="swipe", points=[(2 * t, t, t, None, None, None) for t in times]
    )
    expected = np.std(np.diff(times)) / np.mean(np.diff(times))
    result = micro(Sample([], [stroke], []), load_config().analysis)
    assert swipe_features(stroke)[0]["raw_dt_cv"] == pytest.approx(expected)
    assert result.result.metrics["raw_dt_cv"] == pytest.approx(expected)
    assert len(result.vectors[0]) == 8 and result.vectors[0][-1] == pytest.approx(times[-1])


def test_rollover_rate_includes_both_endpoints_without_poisoning_fitts():
    flights = [None, -301, -300, -45, 0, 100, 120, 160, 220, 300, 9000]
    rows = [{"flight_ms": f, "prev_key_dist_px": i * 35} for i, f in enumerate(flights)]
    result = keystrokes(rows)
    assert result["rollover_rate"] == pytest.approx(3 / 9)
    assert result["long_pause_rate"] == pytest.approx(1 / 9)
    assert result["active_flight_count"] == 5
    assert result["flight_median_ms"] == 160
    assert result["fitts_corr"] > 0.99
