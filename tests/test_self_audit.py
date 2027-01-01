import json

import pytest

from loom_arena.config import load_config
from loom_arena.exams import self_audit as audit
from loom_arena.exams.models import AuditReport, risk_verdict
from loom_arena.storage import SessionStore


async def test_audit_replays_and_measures_raw_inputs():
    cfg = load_config()
    with SessionStore(":memory:") as store:
        stages = []
        result = await audit.self_audit(cfg, store, stages.append)
        assert [stage.split()[-1] for stage in stages] == ["(1/3)", "(2/3)", "(3/3)"]
        assert not store.list_runs()
    assert result.matrix == {"tp": 8, "fn": 0, "tn": 2, "fp": 0, "inconclusive": 0}
    assert result.verdict == "PASS"
    assert result.provenance == "probe_or_synthetic_ref"
    assert result.holdout_source == "synthetic_reference"
    assert "/mobile" in "".join(result.notes)
    assert [case.verdict for case in result.cases] == ["FAIL"] * 4 + ["HIGH_RISK"] * 4 + [
        "PASS"
    ] * 2
    rows = [case.evidence for case in result.cases]
    assert rows[0]["metrics"]["estimated_rotation_deg"] == pytest.approx(2.5)
    assert set(rows[1]["failed"]) == {"backlash_x_mm", "backlash_y_mm"}
    assert rows[1]["metrics"]["backlash_x_mm"] == pytest.approx(0.8)
    assert {"split_touch_rate", "stuck_touch_rate"}.issubset(rows[2]["failed"])
    assert rows[3]["metrics"]["slope"] == pytest.approx(1.25)
    assert rows[3]["metrics"]["intercept_ms"] == pytest.approx(32)
    # 匀速与余弦有不同的 jerk，不允许把同一条轨迹重名提交两次。
    assert rows[4]["ldlj_mean"] > rows[5]["ldlj_mean"]
    assert rows[5]["velocity_peak_ratio"] == pytest.approx(0.5)
    assert rows[5]["tremor_psd_ratio"] < 1e-6
    assert rows[6]["iai_cv"] == 0
    assert rows[7]["observed_overlap_ms"] == 0 < rows[7]["expected_overlap_ms"]
    assert rows[7]["mutex_p_value"] < 0.02
    assert not rows[8]["failed"]
    assert rows[9]["score"] == pytest.approx(sum(rows[9]["fold_scores"]) / 2)
    assert json.loads(json.dumps(result.model_dump(), allow_nan=False))["matrix"]["tp"] == 8

    # 原始判定发生变化时，不能沿用旧成绩单。
    data = result.model_dump()
    data["cases"][0]["verdict"] = "PASS"
    data["cases"][-1]["verdict"] = "HIGH_RISK"
    data["cases"][-2]["verdict"] = "WARN"
    changed = AuditReport.model_validate(data)
    assert changed.verdict == "FAIL"
    assert changed.matrix == {"tp": 7, "fn": 1, "tn": 0, "fp": 1, "inconclusive": 1}
    with pytest.raises(ValueError, match="盲测"):
        AuditReport.model_validate({**data, "cases": data["cases"][:-1]})


def test_disabled_scorers_leave_faults_undetected(monkeypatch):
    cfg = load_config()
    for key in ("score_micro", "score_session", "score_matrix"):
        monkeypatch.setattr(audit, key, lambda *_: None)
    measured = audit._behavioral(cfg)
    assert all(case.verdict == "insufficient_data" for case in measured)
    assert risk_verdict(35, cfg) == "PASS"
    assert risk_verdict(65, cfg) == "WARN"
    assert risk_verdict(66, cfg) == "HIGH_RISK"
