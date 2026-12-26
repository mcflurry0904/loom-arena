from itertools import pairwise

import numpy as np
import pytest
from scipy import stats

from loom_arena.config import load_config
from loom_arena.engine.features import Features, Sample
from loom_arena.engine.layer2_session import STATES, session_features, timing
from loom_arena.engine.scorer import hints, score_session
from loom_arena.models import TouchStroke, UiEvent


def event(sid, kind, t, **data):
    return UiEvent(session_id=sid, event_type=kind, ts_ms=t, payload=data)


def touch(sid, t):
    return TouchStroke(
        session_id=sid, kind="tap", points=[(0, 0, t + dt, None, None, None) for dt in (0, 90)]
    )


def decisions(likes, median):
    rng = np.random.default_rng(2026)
    # A high-CV clock evades a regularity test, but is still much too fast.
    gaps = rng.lognormal(0, 0.75, 99)
    times = np.cumsum(np.r_[0, gaps * median / np.median(gaps)])
    labels = rng.permutation(["like"] * likes + ["nope"] * (100 - likes))
    events = [event("s", "swipe.decision", t, decision=d) for t, d in zip(times, labels)]
    return session_features(Sample([], [], events), load_config().analysis)


def test_fast_jittered_95_percent_likes():
    base, bot = decisions(42, 2500), decisions(95, 800)
    drift = {}
    score_session(base, bot, drift)
    m = bot.result.metrics
    assert m["iai_cv"] > 0.55 and m["ljung_box_p"] > 0.05
    assert m["decision_iai_median_sec"] == pytest.approx(0.8)
    assert m["iai_median_ratio"] == pytest.approx(0.32)
    assert m["like_ratio"] == 0.95 and m["baseline_like_ratio"] == 0.42
    assert bot.result.risks["decisions"] >= 85 and bot.result.risks["cadence"] >= 85
    assert bot.result.score >= 70
    advice = hints({"l2_session": bot.result}, {"l2_session": 1.0}, drift)
    assert any("like_ratio" in h.finding for h in advice)
    assert any("iai_median_ratio" in h.finding for h in advice)


def test_preference_shift_even_when_runs_are_plausible():
    base, bot = decisions(25, 2200), decisions(65, 2200)
    score_session(base, bot, {})
    assert bot.result.metrics["trigram_entropy"] > 0.82
    assert bot.result.metrics["runs_p"] > 0.05
    assert bot.result.risks["decisions"] >= 95


@pytest.mark.parametrize("likes", [5, 95])
def test_extreme_preference_without_reference(likes):
    bot = decisions(likes, 2300)
    score_session(Features(), bot, {})
    assert bot.result.risks["decisions"] >= 75


def test_decision_clock_ignores_key_stream_and_keeps_sessions_separate():
    strokes = [touch("chat", i * 200) for i in range(200)]
    events = [event("chat", "chat.key_press", i * 200) for i in range(200)]
    events.extend(event("chat", "chat.msg_sent", i * 4000) for i in range(10))
    deck = ["card.photo_switch", "card.detail_toggle", "swipe.decision"] * 20
    events.extend(event("deck", k, 50000 + i * 3200) for i, k in enumerate(deck))
    strokes.extend(touch("raw", 900000 + i * 1750) for i in range(20))
    result = session_features(Sample([], strokes, events[::-1]), load_config().analysis)
    assert result.values["decision_iai_sec"] == [4.0] * 9 + [3.2] * 59 + [1.75] * 19
    assert result.values["iai_sec"] == [0.2] * 199 + [1.75] * 19
    sessions = result.result.metrics["sessions"]
    assert [s["iai_source"] for s in sessions] == ["decision", "decision", "touch"]
    assert [s["ljung_box_lags"] for s in sessions] == [5, 10, 5]
    assert len(result.chart["acf"]) == 5
    assert result.result.metrics["like_ratio"] is None


def test_dynamic_ljung_box_and_distinct_markov_states():
    result = timing(np.random.default_rng(42).lognormal(size=35).tolist())
    assert len(result["acf"]) == 7
    assert result["ljung_box_p"] == pytest.approx(stats.chi2.sf(result["ljung_box_q"], 7))
    keys = ["chat.msg_received", "chat.input_focus", "swipe.rebound", "chat.scroll"]
    assert len(set(STATES.values()) | {3, 4}) == len(STATES) + 2
    events = [event("s", k, i) for i, k in enumerate(keys)]
    data = session_features(Sample([], [], events), load_config().analysis)
    p = np.array(data.result.metrics["transition_matrix"])
    np.testing.assert_allclose(p.sum(axis=1), 1)
    for a, b in pairwise(keys):
        assert np.argmax(p[STATES[a]]) == STATES[b]
