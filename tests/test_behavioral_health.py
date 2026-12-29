import pytest

from loom_arena.config import load_config
from loom_arena.engine.analyzer import analyze
from loom_arena.engine.baseline import synthetic_reference
from loom_arena.engine.health import valid_swipes
from loom_arena.models import ArenaReport, Run, Session, TouchStroke, UiEvent
from loom_arena.storage import SessionStore


@pytest.fixture
def records():
    with SessionStore(":memory:") as store:
        base = store.create_run(
            Run(name="标准卷", role="human_baseline", baseline_source="recorded_human")
        )
        test = store.create_run(
            Run(
                name="Weaver",
                role="loom_candidate",
                baseline_source="gateway_probe",
                metadata={"capture": {"duration_sec": 90}, "source_label": "production_live"},
            )
        )
        for r in (base, test):
            store.create_session(
                Session(
                    session_id=r.run_id,
                    slot_id="a",
                    account_id="a",
                    run_id=r.run_id,
                    scene="mixed",
                    device_kind="virtual_stage" if r == test else "real_phone",
                )
            )
        yield store, base.run_id, test.run_id, load_config().analysis


def swipe(sid, dt=16, n=6, dx=10):
    return TouchStroke(
        session_id=sid,
        kind="swipe",
        points=[(dx * i, 2, dt * i, None, None, None) for i in range(n)],
    )


def test_exact_ml_gate_and_snapshot_defaults(records):
    db, base, cand, _ = records
    db.write([swipe(base), swipe(base, 15), swipe(base, 22, 5), swipe(base, dx=0)])
    assert valid_swipes(db, base) == 1
    report = analyze(*records, exam_id="feed_scroll_audit")
    assert report.provenance == "virtual_stage" and "虚拟闭环参考" in report.banner
    assert report.health["valid_swipes"] == 1 and report.health["ml_missing"] == 19
    assert report.health["refill_url"] == f"/mobile?run_id={base}"
    assert any("还差 19 条" in g for g in report.health["gaps"])
    db.write([swipe(base) for _ in range(19)] + [swipe(cand) for _ in range(6)])
    assert valid_swipes(db, base) == 20
    flat = analyze(*records)
    assert not flat.health["ml_ready"] and any("缺少变化" in g for g in flat.health["gaps"])
    old = ArenaReport.model_validate(
        report.model_dump(exclude={"health", "exam_id", "banner", "provenance"})
    )
    assert old.health == {} and "内部联调参考" in old.banner
    with db.db:
        db.db.execute("UPDATE runs SET metadata_json='{}' WHERE run_id=?", (cand,))
    assert analyze(*records).provenance == "probe_or_synthetic_ref"


def event(sid, kind, timestamp, **payload):
    return UiEvent(session_id=sid, event_type=kind, ts_ms=timestamp, payload=payload)


def test_paper_changes_evidence_only(records):
    db, _, cand, _ = records
    db.write(
        events=[
            event(cand, "swipe.decision", i * 1000, card_complexity=1, dwell_before_decision_ms=i)
            for i in range(16)
        ]
        + [
            event(cand, "chat.key_press", i * 1000, flight_ms=100, prev_key_dist_px=i)
            for i in range(10)
        ]
    )
    default = analyze(*records)
    feed = analyze(*records, "feed_scroll_audit")
    chat = analyze(*records, "chat_typing_audit")
    matrix = analyze(*records, "matrix_anti_mutex")
    for other in (feed, chat, matrix):
        assert other.layers == default.layers
        assert other.total_score == default.total_score and other.verdict == default.verdict
        assert len(other.health["focus"]) == 5
    assert any("无变化" in g for g in feed.health["gaps"])
    assert any("Fitts" in g for g in chat.health["gaps"])
    assert any("45 秒" in g for g in matrix.health["gaps"])
    with pytest.raises(ValueError, match="exam"):
        analyze(*records, "unknown")


@pytest.mark.parametrize("constant", [False, True])
def test_sustained_session_change(records, constant):
    db, _, cand, _ = records
    times = [i * 5000 for i in range(9)] + [40000 + 10000 * i for i in range(1, 5)]
    if constant:
        times[:5] = [0] * 5
        db.write([swipe(cand)])
    db.write(events=[event(cand, "chat.msg_sent", ts) for ts in times])
    matrix = analyze(*records, "matrix_anti_mutex")
    assert matrix.health["rhythm_drift"]["median_change"] == (None if constant else 1)


def test_synthetic_and_short_chat(records):
    db, _, cand, cfg = records
    other = synthetic_reference(db, slots=1, actions=1)
    chat = analyze(db, other.run_id, cand, cfg, "chat_typing_audit")
    assert "合成标准卷" in chat.banner and chat.health["refill_url"] == "/mobile"
    assert any("还差 8 次" in g for g in chat.health["gaps"])
