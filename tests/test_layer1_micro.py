import json

import numpy as np

from loom_arena.config import load_config
from loom_arena.engine.features import Sample, swipe_features
from loom_arena.engine.layer1_micro import boundary, keystrokes, micro
from loom_arena.models import TouchStroke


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
