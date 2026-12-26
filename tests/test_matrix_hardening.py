import numpy as np
import pytest

from loom_arena.config import load_config
from loom_arena.engine.features import Sample
from loom_arena.engine.layer3_matrix import matrix
from loom_arena.engine.scorer import score_matrix
from loom_arena.models import Session, TouchStroke


def scored(schedule, *, recording_end=None):
    sessions = [
        Session(
            run_id="r",
            slot_id=str(i),
            account_id=str(i),
            scene="mixed",
            slot_pos_mm=(i * 100, 0),
            started_at_ms=0,
            ended_at_ms=recording_end,
        )
        for i in range(8)
    ]
    strokes = [
        TouchStroke(
            session_id=sessions[slot].session_id,
            kind="tap",
            points=[(0, 0, t, None, None, None), (0, 0, t + 50, None, None, None)],
        )
        for slot, t in schedule
    ]
    features = matrix(Sample(sessions, strokes, []), load_config().analysis)
    score_matrix(features)
    return features.result


@pytest.mark.parametrize("width", [5000, 15000])
def test_low_duty_exclusive_relay(width):
    # 1% touch duty. Each slot owns one or three consecutive five-second buckets.
    layer = scored((j % 8, j * width + dt) for j in range(160) for dt in range(0, width, 5000))
    m = layer.metrics
    assert m["observed_overlap_ms"] == 0 and m["mutex_p_value"] > 0.1
    assert m["window_mutex_suppression"] == 1 and m["window_mutex_p_value"] < 0.02
    assert m["concurrent_active_slots_5s_max"] == 1 and m["multi_slot_window_rate"] == 0
    assert m["cohort_corr"] == pytest.approx(-1 / 7)
    assert layer.risks["mutex"] == layer.risks["floor"] == 100
    assert layer.risks["synchrony"] >= 95 and layer.score >= 70
    if width == 5000:
        assert layer.risks["relay"] == 100


def test_idle_buckets_cannot_hide_rotation_or_condemn_independent_slots():
    relay = scored((j % 8, j * 15000) for j in range(160))
    assert relay.metrics["cohort_active_corr"] == pytest.approx(-1 / 7)
    assert relay.risks["synchrony"] > 90 and relay.score >= 70
    rng = np.random.default_rng(45)
    idle = scored((slot, t) for slot in range(8) for t in rng.uniform(0, 2e8, 20))
    assert idle.metrics["multi_slot_window_rate"] < 0.05
    assert idle.risks["synchrony"] == 0 and idle.score < 35


def test_four_slots_direct_negative_correlation():
    layer = scored((j % 4, j * 5000) for j in range(24))
    assert layer.metrics["cohort_corr"] == pytest.approx(-1 / 3)
    assert layer.risks["synchrony"] == 100


def test_simultaneously_recorded_single_pass_and_stray_slot():
    layer = scored(((j // 10, j * 5000) for j in range(80)), recording_end=400000)
    assert layer.status == "ok" and layer.risks["synchrony"] >= 95
    assert layer.metrics["slot_order_entropy"] is None and "order" not in layer.risks
    schedule = [(j % 7, j * 5000) for j in range(140)]
    layer = scored([*schedule, (7, 700000)])
    assert layer.status == "ok" and layer.score >= 70


def test_synchronized_groups_and_merged_activity():
    # Alternating one and two taps per nonempty bucket, exactly aligned across slots.
    layer = scored(
        (slot, j * 10000 + k * 250)
        for slot in range(4)
        for j in range(24)
        for k in range(1 + j % 2)
    )
    m = layer.metrics
    assert m["window_observed_overlap_ms"] == 12 * (2050 + 2300)
    assert m["concurrent_active_slots_5s_max"] == 4 and m["multi_slot_window_rate"] == 1
    assert m["cohort_corr"] == pytest.approx(1)
    assert layer.risks["synchrony"] == 100 and layer.risks["mutex"] == 0


@pytest.mark.parametrize("extra_pause", [0, 3000])
def test_travel_floor_under_random_pauses(extra_pause):
    rng = np.random.default_rng(0)
    schedule = [(0, 0.0)]
    # Alternate 100 and 200 mm. In 80% of cases a long independent pause dominates.
    for j in range(400):
        gap = (
            rng.uniform(1700, 3000) if rng.random() < 0.8 else rng.uniform(300, 400) + 700 * (j % 2)
        )
        schedule.append(((1, 3, 2, 0)[j % 4], schedule[-1][1] + 50 + gap + extra_pause))
    layer = scored(schedule)
    m = layer.metrics
    if extra_pause:
        assert m["travel_short_count"] == 0 and m["travel_distance_corr"] is None
    else:
        assert abs(m["travel_distance_corr"]) < 0.1
    assert m["travel_floor_gap_ms"] > 600 and m["travel_floor_p"] < 0.02
    assert layer.risks["travel"] >= 90


def test_entropy_uses_attainable_destinations():
    # Each slot has two or three departures, all to different destinations.
    slots = [(j * step) % 8 for step in (1, 3, 5) for j in range(8)]
    layer = scored((slot, j * 5000) for j, slot in enumerate(slots))
    assert layer.metrics["slot_order_entropy"] == pytest.approx(1)
    assert layer.risks["order"] == 0
