import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial

import httpx
from fastapi.testclient import TestClient

from loom_arena.config import load_config
from loom_arena.engine.analyzer import analyze
from loom_arena.ingest.capture import record
from loom_arena.ingest.virtual_bridge import VirtualStageBridge
from loom_arena.ingest.weaver import verify_capture
from loom_arena.models import Run, Session
from loom_arena.server import create_app
from loom_arena.storage import SessionStore
from tests.test_console import API, local_client, phone, tap, wait
from tests.test_exam_storage import audit as audit_fixture
from tests.test_mobile import START, sync
from tests.test_red_probe_and_e2e import SLOT


def test_archive_round_trip(tmp_path):
    cfg = load_config()
    cfg.arena.artifacts_dir = tmp_path
    with SessionStore(":memory:") as db, local_client(create_app(cfg, store=db)) as c:
        assert len(c.get(API + "exams").json()) == 10
        assert len(c.get(API + "exams?kind=physical").json()) == 6
        assert c.get(API + "qr?host=127.0.0.1").content.startswith(b"\x89PNG")
        assert c.get(API + "exam-results").json() == []
        assert c.get(API + "joint_scorecard.html").text.count("待考") == 3
        ids = []
        for _ in range(2):
            body = {"mode": "offline_replay", "exam": "quick_check"}
            assert c.post(API + "physical", json=body).status_code == 202
            job = wait(c)
            ids.append(job["run_id"])
            assert len(job["events"]) == 18
            assert (tmp_path / ids[-1] / "physical_report.html").is_file()
        url = API + "exam-results/" + ids[1]
        original = c.get(url + ".json").json()
        assert original["overall_status"] == "PASS"
        assert c.patch(url, json={"name": "  "}).status_code == 422
        assert c.patch(url, json={"name": "A", "make_default": True}).status_code == 422
        assert c.patch(url, json={"name": "  装机复查  "}).is_success
        assert c.get(API + "exam-results").json()[0]["title"] == "装机复查"
        assert c.get(url + ".json").json() == original
        assert "评测溯源" in c.get(url + ".html").text
        diff = c.get(url + ".html?previous=" + ids[0] + "&download=true")
        assert "physical_diff.html" in diff.headers["content-disposition"]
        assert c.get(url + ".html?previous=" + ids[1]).status_code == 409
        h = db.exam_result(ids[0]).model_copy(
            update={"mode": "human_mirror", "run_id": "challenge"}
        )
        db.save_exam(h)
        assert "有效配对" in c.get(url + ".html?human=challenge").text
        a = c.post(API + "self-audit").json()
        assert a["matrix"]["tp"] == 8 and a["matrix"]["fp"] == 0
        assert len(c.get(API + "exam-results").json()) == 4
        audit = API + "exam-results/" + a["run_id"] + ".html"
        assert "捕获 8/8" in c.get(audit).text
        assert c.get(audit + "?human=challenge").status_code == 409
        assert c.get(url + ".html?previous=" + a["run_id"]).status_code == 409
        joint = c.get(API + "joint_scorecard.html?download=true")
        assert (
            "捕获 8/8" in joint.text and "joint_scorecard" in joint.headers["content-disposition"]
        )
        assert c.get(API + "exam-results/missing.html").status_code == 404
        for headers in (
            {"Origin": "https://example.com"},
            {"Host": "outside.test"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            assert c.delete(url, headers=headers).status_code == 403
            assert c.patch(url, json={"name": "test"}, headers=headers).status_code == 403
        for rid in ("challenge", a["run_id"], ids[1]):
            endpoint = API + "exam-results/" + rid
            assert c.delete(endpoint).is_success
            assert c.get(endpoint + ".json").status_code == 404
            assert c.patch(endpoint, json={"name": "test"}).status_code == 404
            assert c.delete(endpoint).status_code == 404
        assert [e["run_id"] for e in c.get(API + "exam-results").json()] == [ids[0]]
        assert db.latest_results() == (db.exam_result(ids[0]), None, None)
        assert (tmp_path / ids[1] / "physical_report.html").is_file()
        assert db.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.db.execute("PRAGMA foreign_key_check").fetchall()


def test_delete_blocked_during_physical_and_audit(tmp_path, monkeypatch):
    cfg = load_config()
    cfg.arena.artifacts_dir = tmp_path
    entered, resume = threading.Event(), threading.Event()

    async def slow_audit(cfg, db, progress):
        progress("正在复核独立样本")
        entered.set()
        assert resume.wait(10)
        return audit_fixture()

    monkeypatch.setattr("loom_arena.exams.self_audit.self_audit", slow_audit)
    with SessionStore(":memory:") as db, local_client(create_app(cfg, store=db)) as c:
        snapshot = audit_fixture()
        db.save_exam(snapshot)
        rid, sid = phone(db)
        tap(db, sid)
        db.end_session(sid)
        url = API + "exam-results/" + snapshot.run_id
        with ThreadPoolExecutor(max_workers=1) as pool:
            audit = pool.submit(c.post, API + "self-audit")
            try:
                assert entered.wait(10)
                job = c.get(API + "jobs").json()
                assert job["mode"] == "self-audit" and job["phase"] == "grading"
                assert job["detail"] == "正在复核独立样本"
                assert c.post(API + "jobs", json={"mode": "demo"}).status_code == 409
                assert c.delete(url).status_code == 409
                assert c.delete(API + "runs/" + rid).status_code == 409
            finally:
                resume.set()
            result = audit.result()
            assert result.is_success and result.json()["run_id"] == wait(c)["run_id"]
        with c.websocket_connect("/ws/mobile") as ws:
            sync(ws)
            assert c.post(API + "physical", json=START).status_code == 202
            assert c.delete(url).status_code == 409
            assert db.exam_result(snapshot.run_id) == snapshot
        wait(c, "failed")
        assert c.delete(url).is_success


def test_audit_job_reports_failure_and_releases_desk(tmp_path, monkeypatch):
    cfg = load_config()
    cfg.arena.artifacts_dir = tmp_path

    async def broken(*args):
        raise RuntimeError("audit interrupted")

    with SessionStore(":memory:") as db, local_client(create_app(cfg, store=db)) as c:
        with monkeypatch.context() as patch:
            patch.setattr("loom_arena.exams.self_audit.self_audit", broken)
            assert c.post(API + "self-audit").status_code == 500
            failed = wait(c, "failed")
            assert "自检" in failed["error"] and not db.exam_library()
        response = c.post(API + "jobs", json={"mode": "self-audit"})
        assert response.status_code == 202
        started = response.json()
        assert started["phase"] == "preparing" and "自检" in started["detail"]
        job = wait(c)
        assert job["id"] == started["id"] != failed["id"]
        assert started["total_elapsed"] < job["total_elapsed"]
        assert c.get(API + "jobs").json()["total_elapsed"] == job["total_elapsed"]
        assert db.exam_result(job["run_id"]).matrix["tp"] == 8


def test_remote_blocked():
    with (
        SessionStore(":memory:") as db,
        TestClient(
            create_app(store=db), base_url="http://127.0.0.1", client=("192.168.1.10", 50)
        ) as c,
    ):
        for route in ("exams", "exam-results", "exam-results/id.json", "joint_scorecard.html"):
            assert c.get(API + route).status_code == 403
        assert c.post(API + "self-audit").status_code == 403
        assert c.post(API + "jobs", json={"mode": "self-audit"}).status_code == 403
        assert c.delete(API + "exam-results/any").status_code == 403
        assert c.get("/api/v1/cloth/config").status_code == 403
        assert "interference" in c.get("/api/v1/ingest/scene").json()


async def test_trace_proof_cannot_be_imported(tmp_path, monkeypatch):
    trace = "tr_" + "a" * 24
    key = {"slot_id": "phone_01", "trace_id": trace}
    envelope = [
        {
            **key,
            "event": "intent",
            "ts_ms": 1000,
            "payload": {"intent": {"type": "tap", "phone_id": "phone_01"}},
        },
        {
            **key,
            "event": "executed",
            "ts_ms": 1220,
            "payload": {"final_px": [42, 20], "z_is_down": False},
        },
    ]

    def fixture(req):
        assert req.method == "GET"
        if req.url.path.endswith("/slots"):
            return httpx.Response(200, json={"slots": [SLOT]})
        assert req.url.port == 18790
        if req.url.path == "/api/v1/traces":
            return httpx.Response(200, json=[{**key, "started_ms": 990, "updated_ms": 1300}])
        assert req.url.path.endswith(trace)
        return httpx.Response(200, json={"trace_id": trace, "events": envelope})

    @asynccontextmanager
    async def listen(bridge):
        for action, t in (("down", 1040), ("up", 1150)):
            bridge.consume(
                json.dumps(
                    {
                        "type": "touch",
                        "u": 42,
                        "v": 20,
                        "action": action,
                        "ts_ms": t,
                        "pointer_id": 1,
                    }
                ),
                "phone_01",
            )
        yield

    monkeypatch.setattr(
        httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(fixture))
    )
    monkeypatch.setattr(VirtualStageBridge, "listen", listen)
    cfg = load_config()
    run = Run(name="test", role="loom_candidate", baseline_source="gateway_probe")
    with SessionStore(":memory:") as db:
        base, sid = phone(db)
        tap(db, sid)
        assert await record(db, cfg, run, 0.001, None, weaver_port=18790) == 1
        report = analyze(db, base, run.run_id, cfg.analysis)
        assert (
            report.provenance == "production_live"
            and trace in report.health["weaver_traces"].values()
        )
        rid = run.run_id
        path = tmp_path / "old.jsonl"
        db.export_jsonl(rid, path)
        db.delete_run(rid)
        db.import_jsonl(path)
        assert analyze(db, base, rid, cfg.analysis).provenance == "virtual_stage"
        envelope.extend(envelope.copy())
        await verify_capture(db, rid, 18790)
        assert db.verified_traces(rid) == {}


async def test_legacy_stage_clock(monkeypatch):
    with SessionStore(":memory:") as db:
        r = db.create_run(Run(name="test", role="loom_candidate", baseline_source="gateway_probe"))
        session = db.create_session(
            Session(run_id=r.run_id, slot_id="a", account_id="a", scene="chat_dm")
        )
        bridge = VirtualStageBridge(load_config(), db, [session])
        stamps = iter([100, 101, 117, 170])
        monkeypatch.setattr("loom_arena.ingest.virtual_bridge.now_ms", lambda: next(stamps))
        for action in ("down", "move", "move", "up"):
            bridge.consume(
                json.dumps({"type": "touch", "u": 30, "v": 60, "pointer_id": 0, "action": action}),
                "a",
            )
        assert [p[2] for p in db.strokes(r.run_id)[0].points] == [100, 117, 170]
