import numpy as np

from loom_arena.config import load_config
from loom_arena.engine.features import Sample
from loom_arena.engine.layer3_matrix import matrix, mutex, overlap
from loom_arena.models import Session, TouchStroke


def test_wrapped_overlap():
    assert overlap(np.array([8.0, 1.0]), np.array([3.0, 6.0]), 10) == 2
    m = mutex({"a": [(0.0, 10.0), (2.0, 7.0)], "b": [(1.0, 3.0)]}, 40, 2)
    assert m["observed_overlap_ms"] == 2 and m["expected_overlap_ms"] > 1.99


def test_matrix():
    cfg = load_config().analysis
    slots = [
        Session(
            run_id="r",
            slot_id=str(i),
            account_id=str(i),
            scene="mixed",
            slot_pos_mm=(i * i * 10, 0),
        )
        for i in range(8)
    ]
    rng = np.random.default_rng(45)

    def action(i, t):
        return TouchStroke(
            session_id=slots[i].session_id,
            kind="tap",
            points=[(0, 0, t, None, None, None), (0, 0, t + 150, None, None, None)],
        )

    assert matrix(Sample(slots, [action(0, 0)], []), cfg).result.status == "not_applicable"
    assert (
        matrix(Sample(slots, [action(0, 0), action(1, 100)], []), cfg).result.status
        == "insufficient_data"
    )
    t = 0
    strokes = []
    for j in range(400):
        i = j % 8
        t += 150 + abs(i * i - ((j - 1) % 8) ** 2) * 10 + rng.uniform(120, 190)
        strokes.append(action(i, t))
    m = matrix(Sample(slots, strokes, []), cfg).result.metrics
    assert m["overlap_rate"] == 0 and m["mutex_p_value"] < 0.02 and m["permutation_trials"] == 400
    assert (
        m["travel_distance_corr"] > 0.8
        and m["slot_order_entropy"] == 0
        and m["macro_batch_size"] == 1
    )
    assert m["sub100_rate"] == 0 and m["switch_floor_ms"] > 100
    independent = [action(i, t) for i in range(8) for t in rng.uniform(0, 50000, 50)]
    m = matrix(Sample(slots, independent, []), cfg).result.metrics
    assert m["mutex_p_value"] > 0.02 and m["overlap_rate"] > 0 and m["slot_order_entropy"] > 0.8


def test_no_concurrent_recording_window():
    cfg = load_config().analysis
    sessions = [
        Session(run_id="r", slot_id=str(i), account_id=str(i), scene="mixed") for i in range(2)
    ]
    strokes = [
        TouchStroke(
            session_id=s.session_id,
            kind="tap",
            points=[(0, 0, t, None, None, None), (0, 0, t + 100, None, None, None)],
        )
        for i, s in enumerate(sessions)
        for t in range(i * 60000, i * 60000 + 5000, 500)
    ]
    assert matrix(Sample(sessions, strokes, []), cfg).result.status == "not_applicable"
