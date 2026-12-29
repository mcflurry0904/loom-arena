import sqlite3

import pytest

from loom_arena.config import load_config
from loom_arena.exams.models import AuditCase, AuditReport, risk_verdict
from loom_arena.exams.registry import get_exam
from loom_arena.physical.runner import run_exam
from loom_arena.storage import DDL, SessionStore


def audit():
    return AuditReport(
        cases=[
            AuditCase(
                name=str(i),
                family="physical" if i < 4 or i == 8 else "behavioral",
                fault=i < 8,
                verdict="FAIL" if i < 8 else "PASS",
                evidence={},
            )
            for i in range(10)
        ],
        holdout_source="synthetic_reference",
        notes=[],
    )


async def test_six_table_migration(tmp_path):
    path = tmp_path / "old.sqlite3"
    db = sqlite3.connect(path)
    db.executescript(DDL.partition("CREATE TABLE IF NOT EXISTS exam_results")[0])
    db.execute(
        "insert into runs values('old','历史','human_baseline','recorded_human',null,12,'{}')"
    )
    db.execute("insert into arena_default values(1,'old')")
    db.commit()
    db.close()
    cfg = load_config()
    m = await run_exam(cfg, get_exam("quick_check"), "offline_replay")
    h = m.model_copy(update={"run_id": "human", "mode": "human_mirror"}, deep=True)
    mismatch = h.model_copy(update={"run_id": "different", "actions": h.actions[:-1]})
    a = audit()
    with SessionStore(path) as s:
        assert s.latest_results() == (None, None, None)
        for row in (h, mismatch, m, a):
            s.save_exam(row)
        with pytest.raises(sqlite3.IntegrityError):
            s.save_exam(a)
        assert m.mirror and m.mirror.human_id == "human"
    with SessionStore(path) as s:
        assert s.library(set())["default"] == "old" and s.get_run("old").name == "历史"
        assert s.db.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert s.db.execute("pragma foreign_key_check").fetchall() == []
        assert {r["kind"] for r in s.exam_library()} == {"human_mirror", "physical", "audit"}
        p, b, report = s.latest_results()
        assert report == a and p.run_id == m.run_id and b is None
        assert s.exam_result("human").mode == "human_mirror"
        with pytest.raises(KeyError):
            s.exam_result("unknown")


def test_no_silent_pass():
    a = audit()
    a.cases[-1].verdict = "WARN"
    assert a.summarize().verdict == "FAIL" and a.matrix["inconclusive"] == 1
    a.cases[-1].verdict = "HIGH_RISK"
    assert a.summarize().matrix["fp"] == 1
    a.cases.pop()
    with pytest.raises(ValueError):
        a.summarize()
    assert [risk_verdict(x, load_config()) for x in (None, 35, 35.1, 66)] == [
        "insufficient_data",
        "PASS",
        "WARN",
        "HIGH_RISK",
    ]


def test_offline_audit(tmp_path):
    from loom_arena.exams.audit_report import write_audit

    report = audit()
    report.cases[0].name = "<script>"
    html = write_audit(report, tmp_path).read_text(encoding="utf8")
    assert "8/8" in html and "0/2" in html and "<script>" not in html and "default-src" in html
    assert AuditReport.model_validate_json((tmp_path / "self_audit.json").read_bytes()) == report
