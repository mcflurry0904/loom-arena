import asyncio
import json
from functools import partial
from unittest.mock import AsyncMock

import httpx
import pytest
import yaml
from typer.testing import CliRunner

from loom_arena.cli import app
from loom_arena.config import load_config, resolve_arena_config_path
from loom_arena.engine.baseline import synthetic_reference
from loom_arena.exams.models import AuditReport
from loom_arena.exams.registry import get_exam
from loom_arena.physical.runner import run_exam
from loom_arena.physical.schemas import EvalReport
from loom_arena.storage import SessionStore


@pytest.fixture
def cfg(tmp_path):
    path = tmp_path / "runtime.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "base_config": str(resolve_arena_config_path()),
                "arena": {
                    "db_path": str(tmp_path / "local.db"),
                    "port": 19070,
                    "artifacts_dir": str(tmp_path),
                },
                "probe": {"slots": ["p"]},
            }
        ),
        encoding="utf8",
    )
    return path


def invoke(cfg, *args, code=0):
    result = CliRunner().invoke(app, [*map(str, args), "--config", str(cfg)])
    assert result.exit_code == code, (result.output, result.exception)
    return result.output


def test_list_and_validate_overlay(cfg):
    assert "考卷 10" in invoke(cfg, "validate-config", "--preset", "virtual")
    assert len(invoke(cfg, "eval-list").splitlines()) == 10
    text = invoke(
        cfg, "eval-list", "--max-seconds", 30, "--kind", "physical", "--scenario", "human_mirror"
    )
    assert "quick_check" in text and len(text.splitlines()) == 1
    invoke(cfg, "eval-run", "--exam", "feed_scroll_audit", code=2)
    invoke(cfg, "probe", "--exam", "adversarial_blind_audit", code=2)


def test_cli_physical_archive_replay_and_comparison(cfg, tmp_path, monkeypatch):
    a, b, c = [tmp_path / x for x in ("first", "second", "comparison")]
    assert "内部联调参考" in invoke(
        cfg, "eval-run", "--exam", "quick_check", "--mode", "demo", "--output", a
    )
    source = a / "physical_report.json"
    original = EvalReport.model_validate_json(source.read_bytes())
    original.overall_status = "FAIL"
    source.write_text(original.model_dump_json(), encoding="utf8")
    assert "PASS" in invoke(cfg, "eval-run", "--replay", source, "--output", b)
    invoke(cfg, "eval-run", "--replay", source, "--mode", "puppet", code=2)
    invoke(cfg, "eval-run", "--replay", source, "--exam", "standard_physical", code=2)
    dest = b / "physical_report.json"
    exported = tmp_path / "export.html"
    assert "UNCHANGED" in invoke(cfg, "eval-diff", source, dest, "--output", c, "--html", exported)
    assert exported.read_bytes() == (c / "physical_diff.html").read_bytes()
    assert (c / "physical_diff.json").exists()
    invoke(cfg, "eval-diff", cfg, dest, code=2)
    with SessionStore(load_config(cfg).arena.db_path) as db:
        latest, first = db.exam_library()
        assert db.exam_result(latest["run_id"]).environment["original_id"] == first["run_id"]
    fake = AsyncMock(
        return_value=original.model_copy(update={"mode": "virtual_stage", "run_id": "new"})
    )
    monkeypatch.setattr("loom_arena.physical.runner.run_exam", fake)
    invoke(cfg, "eval-run", "--exam", "quick_check", "--mode", "virtual", "--slot", "p")
    assert fake.await_args.args[2:] == ("virtual_stage", "p")


def test_cli_mobile_job_fetches_once_without_local_duplicate(cfg, tmp_path, monkeypatch):
    record = asyncio.run(run_exam(load_config(cfg), get_exam("quick_check"), "offline_replay"))
    record.mode = "human_mirror"
    calls = []
    queue = [
        {"id": "job"},
        {"id": "job", "phase": "preparing"},
        {"id": "job", "phase": "running", "current": {"step": 4, "total": 9, "label": "点击"}},
        {"id": "job", "phase": "grading"},
        {"id": "job", "phase": "done", "run_id": record.run_id},
        record.model_dump(mode="json"),
    ]

    def handle(req):
        calls.append((req.method, req.url.path))
        assert req.url.host == "127.0.0.1" and req.url.port == 19071
        if req.method == "POST":
            assert json.loads(req.content) == {
                "mode": "human_mirror",
                "slot_id": "p",
                "exam": "quick_check",
            }
        return httpx.Response(200, json=queue.pop(0))

    monkeypatch.setattr(
        httpx, "Client", partial(httpx.Client, transport=httpx.MockTransport(handle))
    )
    output = invoke(
        cfg,
        "eval-run",
        "--exam",
        "quick_check",
        "--mode",
        "human_mirror",
        "--slot-id",
        "p",
        "--port",
        19071,
        "--output",
        tmp_path,
    )
    assert "4/9" in output and record.run_id in output
    assert calls == [
        ("POST", "/api/v1/console/physical"),
        ("GET", "/api/v1/console/jobs"),
        ("GET", "/api/v1/console/jobs"),
        ("GET", "/api/v1/console/jobs"),
        ("GET", "/api/v1/console/jobs"),
        ("GET", f"/api/v1/console/exam-results/{record.run_id}.json"),
    ]
    assert (tmp_path / "physical_report.html").exists()
    assert not (tmp_path / "local.db").exists()


@pytest.mark.parametrize("error", ["timeout", "rejected", "replaced", "failed"])
def test_cli_never_resubmits_on_ambiguous_action(cfg, monkeypatch, error):
    posts = []

    def handle(req):
        assert req.url.port == 19070
        if req.method == "POST":
            posts.append(req)
            if error == "timeout":
                raise httpx.ReadTimeout("interrupted")
            if error == "rejected":
                return httpx.Response(409, json={"detail": "busy"})
            return httpx.Response(202, json={"id": "job"})
        return httpx.Response(
            200, json={"id": "other" if error == "replaced" else "job", "phase": "failed"}
        )

    monkeypatch.setattr(
        httpx, "Client", partial(httpx.Client, transport=httpx.MockTransport(handle))
    )
    out = invoke(cfg, "eval-run", "--exam", "quick_check", "--mode", "puppet", code=1)
    assert len(posts) == 1 and "未自动重试" in out


def test_cli_audit_success_and_failing_exit_code(cfg, tmp_path, monkeypatch):
    out = invoke(cfg, "self-audit", "--output", tmp_path)
    assert "捕获 8/8" in out and "误报 0/2" in out and "synthetic_reference" in out
    report = AuditReport.model_validate_json((tmp_path / "self_audit.json").read_bytes())
    with SessionStore(load_config(cfg).arena.db_path) as db:
        assert db.exam_result(report.run_id).matrix == report.matrix
    report.cases[0].verdict = "PASS"
    failed = AuditReport(cases=report.cases, notes=[], holdout_source=report.holdout_source)
    monkeypatch.setattr("loom_arena.exams.self_audit.self_audit", AsyncMock(return_value=failed))
    assert "捕获 7/8" in invoke(cfg, "self-audit", code=1)
    with SessionStore(load_config(cfg).arena.db_path) as db:
        assert db.exam_result(failed.run_id).verdict == "FAIL"


def test_cli_evaluate_alias_and_specialized_scenes(cfg, tmp_path, monkeypatch):
    with SessionStore(load_config(cfg).arena.db_path) as db:
        ref = synthetic_reference(db, slots=1, actions=10).run_id
    invoke(cfg, "probe", "--exam", "chat_typing_audit", "--actions-per-slot", 12, "--baseline", ref)
    with SessionStore(load_config(cfg).arena.db_path) as db:
        rid = next(r["run_id"] for r in db.list_runs() if r["role"] == "loom_candidate")
        assert db.sessions(rid)[0].scene == "chat_dm"
        assert db.result(rid, ref).exam_id == "chat_typing_audit"
    out = invoke(
        cfg,
        "evaluate",
        "--exam",
        "matrix_anti_mutex",
        "--baseline",
        ref,
        "--candidate",
        rid,
        "--output",
        tmp_path,
    )
    assert "补录入口 /mobile" in out
    assert (
        json.loads((tmp_path / "arena_report.json").read_text(encoding="utf8"))["exam_id"]
        == "matrix_anti_mutex"
    )
    capture = AsyncMock(return_value=0)
    monkeypatch.setattr("loom_arena.cli._capture", capture)
    invoke(cfg, "capture", "--exam", "feed_scroll_audit", "--weaver-port", 18980)
    assert capture.await_args.args[1].probe.scenario_mix.swipe_deck == 1
    assert capture.await_args.kwargs["weaver_port"] == 18980
