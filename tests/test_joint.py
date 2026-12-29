import pytest

from loom_arena.config import load_config
from loom_arena.engine.analyzer import analyze
from loom_arena.engine.baseline import synthetic_reference
from loom_arena.exams.registry import get_exam
from loom_arena.physical.metrics import evaluate
from loom_arena.physical.runner import run_exam
from loom_arena.report.joint import joint_html, write_joint
from loom_arena.storage import SessionStore
from tests.test_exam_storage import audit


async def test_joint(tmp_path):
    cfg = load_config()
    with SessionStore(":memory:") as db:
        assert joint_html(*db.latest_results()).count("待考") == 3
        m = await run_exam(cfg, get_exam("quick_check"), "offline_replay")
        db.save_exam(m)
        h = synthetic_reference(db, slots=1, actions=4)
        c = synthetic_reference(db, slots=1, actions=6, role="loom_candidate")
        report = analyze(db, h.run_id, c.run_id, cfg.analysis)
        report.candidate.name = "<script>"
        db.remember(report)
        db.edit_run(c.run_id, "<script>", False)
        db.save_exam(audit())
        path = write_joint(tmp_path, *db.latest_results())
        assert path.name == "joint_scorecard.html"
        page = path.read_text(encoding="utf8")
        for token in (
            "&lt;script&gt;",
            "8/8",
            "评测溯源诚实横幅",
            "合成",
            "default-src 'none'",
            "还差",
            "/mobile",
            m.run_id,
        ):
            assert token in page
        assert "<script>" not in page and "https://" not in page


@pytest.mark.parametrize("id_", ["quick_check", "solenoid_fatigue"])
async def test_identity_does_not_change_physics(id_):
    r = await run_exam(load_config(), get_exam(id_), "offline_replay")
    r.actions[0].main.events[0].x_px += 100
    before = evaluate(r.actions, r.slots)
    assert before.overall_status == "FAIL"
    r.suite_name = "a different paper"
    for a in r.actions:
        a.label = "production"
        tags = {
            "run_name": "pass",
            "strategy_name": "perfect",
            "source_label": "human",
            "suite_id": "other",
        }
        a.l1_intent.update(tags)
        a.options.update(tags)
        a.l3_execution.update(tags)
    assert evaluate(r.actions, r.slots) == before


def test_identity_does_not_change_behavior():
    cfg = load_config().analysis
    with SessionStore(":memory:") as db:
        ref = synthetic_reference(db, slots=1, actions=18, seed=12)
        test = synthetic_reference(db, slots=1, actions=18, seed=13, role="loom_candidate")
        a = analyze(db, ref.run_id, test.run_id, cfg, "chat_typing_audit")
        with db.db:
            db.db.execute(
                "UPDATE runs SET name=?,strategy_name=?,metadata_json=?",
                ("blind", "red_probe", '{"source_label":"production_live","suite_id":"perfect"}'),
            )
        b = analyze(db, ref.run_id, test.run_id, cfg, "matrix_anti_mutex")
        assert a.layers == b.layers and a.drift == b.drift
        assert a.attribution == b.attribution and a.total_score == b.total_score
        assert a.verdict == b.verdict and b.provenance == "probe_or_synthetic_ref"
