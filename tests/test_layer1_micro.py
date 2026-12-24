import json

import numpy as np
import pytest

from loom_arena.config import load_config
from loom_arena.engine.baseline import simulated_swipe
from loom_arena.engine.features import Sample, swipe_features
from loom_arena.engine.layer1_micro import boundary, keystrokes, micro
from loom_arena.engine.scorer import score_micro
from loom_arena.models import Session, TouchStroke, UiEvent


def swipe(noise=0):
    return TouchStroke(
        session_id="s",
        kind="swipe",
        points=[
            (
                200 + 600 * t,
                400 + 70 * t * (1 - t) + noise * np.sin(16 * np.pi * t),
                t * 1000,
                None,
                None,
                None,
            )
            for t in np.linspace(0, 1, 61)
        ],
    )


def test_swipe():
    clean = swipe_features(swipe())[0]
    rough = swipe_features(swipe(2))[0]
    assert clean["ldlj"] > rough["ldlj"] + 5
    assert rough["tremor_psd_ratio"] > 0.8 and clean["tremor_psd_ratio"] < 0.05
    assert clean["sign_flip_rate"] < rough["sign_flip_rate"]
    assert rough["curvature_entropy"] > clean["curvature_entropy"]
    assert 0 <= rough["velocity_peak_ratio"] <= 1


def test_small_native():
    t = TouchStroke(
        session_id="s", kind="tap", points=[(1, 1, 0, 2, 3, None), (1, 1, 1, 3, 4, None)]
    )
    assert swipe_features(t) is None
    assert (
        swipe_features(
            t.model_copy(update={"points": [(1, 1, i * 20, None, None, None) for i in range(8)]})
        )
        is None
    )
    result = micro(Sample([], [t], []), load_config().analysis).result
    assert result.status == "insufficient_data" and result.metrics["native_ellipse"]["area_cv"] > 0
    assert boundary([])["status"] == "insufficient_data"
    assert keystrokes([])["status"] == "insufficient_data"
    json.dumps(result.model_dump(), allow_nan=False)


def test_cliff_and_fitts():
    rng = np.random.default_rng(20)
    xy = rng.normal(size=(300, 2)) * 18
    clipped = xy / np.maximum(1, np.linalg.norm(xy, axis=1)[:, None] / 20)
    a, b = [boundary([(x, y, 60) for x, y in data]) for data in (xy, clipped)]
    assert b["p_edge"] > a["p_edge"] + 0.35
    assert b["boundary_cliff_index"] < a["boundary_cliff_index"]
    rows = [
        {
            "flight_ms": 100 + 50 * np.log2(1 + d / 60),
            "prev_key_dist_px": d,
            "key_width_px": 60,
            "is_backspace": i % 10 == 0,
        }
        for i, d in enumerate(rng.uniform(10, 900, 100))
    ]
    assert keystrokes(rows)["fitts_corr"] > 0.99
    assert keystrokes(rows)["backspace_rate"] == 0.1
    for row in rows:
        row["flight_ms"] = rng.normal(200, 15)
    assert abs(keystrokes(rows)["fitts_corr"]) < 0.3


def test_quantized_swipe_stability():
    rng = np.random.default_rng(7)
    smooth_float = simulated_swipe("s", 0, 520, True, rng, 0.0, smooth=True)
    smooth_int = TouchStroke(
        session_id="s",
        kind="swipe",
        points=[
            (float(round(p[0])), float(round(p[1])), p[2], None, None, None)
            for p in smooth_float.points
        ],
    )
    f_metrics = swipe_features(smooth_float)[0]
    q_metrics = swipe_features(smooth_int)[0]
    assert abs(q_metrics["ldlj"] - f_metrics["ldlj"]) < 1.5
    assert q_metrics["ldlj"] > -8.0

    rough_int = TouchStroke(
        session_id="s",
        kind="swipe",
        points=[
            (float(round(p[0])), float(round(p[1])), p[2], None, None, None)
            for p in swipe(2).points
        ],
    )
    assert swipe_features(rough_int)[0]["tremor_psd_ratio"] > 0.8


def test_keystrokes_long_pause_isolation_and_scoring():
    rng = np.random.default_rng(31)
    dists = rng.uniform(10, 900, 100)
    rows = [
        {
            "flight_ms": 15000.0 if i % 10 == 0 else float(100 + 50 * np.log2(1 + d / 60)),
            "prev_key_dist_px": float(d),
            "key_width_px": 60.0,
            "is_backspace": i % 15 == 0,
        }
        for i, d in enumerate(dists)
    ]
    mixed = keystrokes(rows)
    assert mixed["status"] == "ok"
    assert mixed["fitts_corr"] > 0.85
    assert mixed["long_pause_rate"] == pytest.approx(0.1)
    assert mixed["active_flight_count"] == 90
    assert mixed["flight_cv"] < 0.6

    cfg = load_config().analysis
    s_ref = Session(run_id="r0", account_id="a", slot_id="p1", scene="chat_dm")
    s_cand = Session(run_id="r1", account_id="a", slot_id="p1", scene="chat_dm")
    ref_events = [
        UiEvent(session_id=s_ref.session_id, event_type="chat.key_press", ts_ms=i * 300, payload=r)
        for i, r in enumerate(rows)
    ]
    all_long_events = [
        UiEvent(
            session_id=s_cand.session_id,
            event_type="chat.key_press",
            ts_ms=i * 12000,
            payload={
                "flight_ms": 12000.0,
                "prev_key_dist_px": float(d),
                "key_width_px": 60.0,
                "is_backspace": False,
            },
        )
        for i, d in enumerate(dists[:20])
    ]
    base_f = micro(Sample([s_ref], [], ref_events), cfg)
    cand_f = micro(Sample([s_cand], [], all_long_events), cfg)
    assert cand_f.result.metrics["keyboard"]["fitts_corr"] is None
    assert cand_f.result.metrics["keyboard"]["long_pause_rate"] == 1.0
    assert cand_f.result.metrics["keyboard"]["active_flight_count"] == 0
    assert cand_f.values["flight_ms"] == []
    assert len(base_f.values["flight_ms"]) == 90
    score_micro(base_f, cand_f, {})
    assert cand_f.result.risks["keyboard"] >= 75.0
