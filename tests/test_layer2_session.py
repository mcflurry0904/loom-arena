import numpy as np

from loom_arena.config import load_config
from loom_arena.engine.features import Sample
from loom_arena.engine.layer2_session import markov, runs, session_features, timing
from loom_arena.models import UiEvent


def test_intervals():
    for seq in [[1, 1.2] * 40, [1] * 80]:
        t = timing(seq)
        assert t["ljung_box_p"] < 0.05 and t["burstiness"] < -0.7 and len(t["acf"]) == 10
    assert timing([1])["status"] == "insufficient_data"
    assert timing([1] * 40 + [100])["burstiness"] > 0
    r = runs(["like", "nope"] * 32)
    assert r["runs_p"] < 0.01 and r["trigram_entropy"] < 0.4
    assert runs(["like"] * 10)["runs_z"] is None


def test_session():
    cfg = load_config().analysis

    def event(k, t, **payload):
        return UiEvent(session_id="s", event_type=k, ts_ms=t, payload=payload)

    rng = np.random.default_rng(3)
    for adaptive in (True, False):
        events = []
        for i in range(60):
            events.extend(
                [
                    event(
                        "swipe.decision",
                        i,
                        decision="nope",
                        card_complexity=i / 60,
                        dwell_before_decision_ms=i if adaptive else rng.random(),
                    ),
                    event("chat.msg_received", i, char_count=i),
                    event("chat.input_focus", i, read_latency_ms=i * 10),
                ]
            )
        events.append(event("interference.dismissed", 71, reaction_ms=130))
        m = session_features(Sample([], [], events), cfg).result.metrics
        assert m["fast_reaction"] and m["read_corr"] > 0.99
        assert m["content_dwell_corr"] > 0.99 if adaptive else abs(m["content_dwell_corr"]) < 0.3
    base = markov([[0, 1] * 80])
    q = np.array(base["transition_matrix"])
    assert markov([[0, 1] * 80], q)["markov_jsd"] < 1e-8
    assert markov([[0, 2] * 80], q)["markov_jsd"] > 0.5
