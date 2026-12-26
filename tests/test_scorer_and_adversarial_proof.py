import json

import numpy as np
import pytest

from loom_arena.config import load_config
from loom_arena.engine.analyzer import analyze
from loom_arena.engine.baseline import compare, simulated_swipe, simulated_tap, synthetic_reference
from loom_arena.engine.features import Features
from loom_arena.engine.scorer import ensemble, score_matrix
from loom_arena.ingest.virtual_scene_model import VirtualSceneModel
from loom_arena.models import Run, Session
from loom_arena.storage import SessionStore


def mechanical(store):
    rng = np.random.default_rng(9)
    run = store.create_run(Run(name="control", role="loom_candidate", baseline_source="sim_probe"))
    for i in range(8):
        s = store.create_session(
            Session(
                run_id=run.run_id,
                slot_id=str(i),
                account_id=str(i),
                scene="swipe_deck",
                started_at_ms=0,
                slot_pos_mm=(96 * (i % 4), 184 * (i // 4)),
            )
        )
        scene = VirtualSceneModel(s)
        strokes = []
        events = [scene.show(0)]
        for j in range(48):
            ts = (8 * j + i) * 900 + rng.uniform(0, 15)
            if j % 3 == 0:
                t = simulated_tap(s, ts, "btn_like" if j % 2 else "btn_nope", rng, 15, 10, 80)
            else:
                t = simulated_swipe(s.session_id, ts, 500, bool(j % 2), rng, 0, True)
            events.extend(scene.handle(t))
            strokes.append(t)
        store.write(strokes, events)
    return run


def test_proof():
    cfg = load_config().analysis
    with SessionStore(":memory:") as db:
        ref = synthetic_reference(db, seed=1, actions=48)
        hold = synthetic_reference(db, seed=782, actions=48, role="loom_candidate")
        human = analyze(db, ref.run_id, hold.run_id, cfg)
        assert human.verdict == "PASS" and human.total_score <= 35, human.total_score
        test = mechanical(db)
        bot = analyze(db, ref.run_id, test.run_id, cfg)
        assert bot.total_score >= 70 and bot.verdict == "HIGH_RISK", bot.total_score
        assert all(layer.score > 50 for layer in bot.layers.values())
        assert {h.target_repo for h in bot.hints} == {"loom-gateway", "weaver"}
        assert any("motion/kinematics.py" in h.parameter for h in bot.hints)
        assert bot.baseline_source == "synthetic_reference"
        assert sum(bot.attribution.values()) == pytest.approx(bot.total_score)
        assert any("mutex_p_value" in hint.finding for hint in bot.hints)
        assert bot.layers["l1_micro"].risks["boundary"] > 75
        json.dumps(bot.model_dump(), allow_nan=False)
        with pytest.raises(ValueError):
            analyze(db, test.run_id, hold.run_id, cfg)


def test_degenerate():
    assert compare([], []) is None
    assert compare([1.0] * 20, [2.0] * 20).score > 90
    assert ensemble([[0.0]] * 30, [[0.0]] * 10, 1).score is None
    with SessionStore(":memory:") as db:
        ref = synthetic_reference(db, slots=1, actions=0)
        cand = synthetic_reference(db, slots=1, actions=1, role="loom_candidate")
        report = analyze(db, ref.run_id, cand.run_id, load_config().analysis)
        assert report.verdict == "insufficient_data" and report.total_score is None
        assert report.layers["l3_matrix"].status == "not_applicable"


def test_matrix_floor_mutex_gating():
    def run_score(suppression: float, p_value: float) -> float:
        f = Features()
        f.result.status = "ok"
        f.result.metrics.update(
            mutex_suppression=suppression,
            mutex_p_value=p_value,
            switch_floor_ms=400.0,
            sub100_rate=0.0,
            travel_distance_corr=None,
            travel_p=None,
            slot_order_entropy=1.0,
            macro_batch_size=4.0,
            cohort_cosine=0.4,
        )
        f.chart["lanes"] = {"phone_01": [(0, 100)], "phone_02": [(500, 600)]}
        score_matrix(f)
        return f.result.risks["floor"]

    assert run_score(-0.05, 0.5) <= 25.0
    assert run_score(1.0, 0.0025) == 100.0
