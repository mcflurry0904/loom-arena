"""从手机落库到网页阅卷，所有测试只使用临时库和本地页面。"""

import socket
import sqlite3
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from functools import partial

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from loom_arena import console, web
from loom_arena.cli import _console_port, app
from loom_arena.config import load_config, resolve_arena_config_path
from loom_arena.engine.baseline import synthetic_reference
from loom_arena.ingest.virtual_bridge import VirtualStageBridge
from loom_arena.models import Run, Session, TouchStroke
from loom_arena.server import create_app
from loom_arena.storage import SessionStore
from tests.test_capture import frame
from tests.test_red_probe_and_e2e import SLOT

API = "/api/v1/console/"
local_client = partial(TestClient, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def phone(db):
    r = db.create_run(Run(name="午休", role="human_baseline", baseline_source="recorded_human"))
    s = db.create_session(
        Session(run_id=r.run_id, account_id="a", slot_id="phone_01", scene="swipe_deck")
    )
    return r.run_id, s.session_id


def tap(db, sid):
    db.write(
        [
            TouchStroke(
                session_id=sid,
                kind="tap",
                points=[(1, 1, 0, None, None, None), (1, 1, 80, None, None, None)],
            )
        ]
    )


def wait(client, phase="done"):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        job = client.get(API + "jobs").json()
        if job["phase"] in {phase, "done", "failed"}:
            assert job["phase"] == phase, job
            return job
        time.sleep(0.03)
    pytest.fail("任务没有按期完成")


def test_upgrade_and_record(tmp_path, monkeypatch):
    filename = tmp_path / "old.db"
    with SessionStore(filename) as db:
        rid, sid = phone(db)
    # 模拟升级前的四表数据库，原来记录的编号与时间都要保留。
    with sqlite3.connect(filename) as conn:
        conn.executescript("DROP TABLE arena_results; DROP TABLE arena_default;")
    conn.close()
    monkeypatch.setattr(console, "phone_hosts", lambda _bind: ["192.168.1.22"])
    with SessionStore(filename) as db, local_client(create_app(store=db)) as c:
        home = c.get("/")
        assert home.status_code == 200 and web.is_console(home.text)
        assert home.text == c.get("/console/index.html").text
        assert "default-src 'self'" in home.headers["content-security-policy"]
        assert "'unsafe-eval'" not in home.headers["content-security-policy"]
        assert c.get(API + "settings").json()["port"] == 8790
        assert c.get(API + "library").json()["default"] is None
        route = API + "runs/" + rid
        assert c.patch(route, json={"make_default": True}).status_code == 409
        assert c.patch(route, json={"name": "  "}).status_code == 422
        assert c.patch(route, json={"role": "loom_candidate"}).status_code == 422
        assert c.get(API + "qr", params={"host": "example.com", "run_id": rid}).status_code == 400
        qr = c.get(API + "qr", params={"host": "192.168.1.22", "run_id": rid})
        assert qr.content.startswith(b"\x89PNG")
        with c.websocket_connect("/ws/cloth/" + sid) as ws:
            with pytest.raises(KeyError):
                db.get_run("missing")
            ws.send_json(
                {
                    "strokes": [
                        {
                            "session_id": sid,
                            "kind": "tap",
                            "points": [[1, 1, 0, None, None, None], [2, 3, 88, None, None, None]],
                        }
                    ]
                }
            )
            assert ws.receive_json()["strokes"] == 1
            live = c.get(API + "activity", params={"run_id": rid}).json()
            assert live["online"] == 1 and live["slots"] == {"phone_01": 1}
            assert c.delete(route).status_code == 409
        assert c.post("/api/v1/sessions/" + sid + "/end").is_success
        assert c.get(API + "activity", params={"run_id": rid}).json()["ended"]
        assert c.patch(route, json={"name": "  周末实录  ", "make_default": True}).is_success
        for headers in (
            {"Origin": "https://example.com"},
            {"Host": "outside.test"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            assert c.delete(route, headers=headers).status_code == 403
    with SessionStore(filename) as db, local_client(create_app(store=db)) as c:
        data = c.get(API + "library").json()
        assert data["default"] == rid and data["runs"][0]["name"] == "周末实录"
        assert db.strokes(rid)[0].duration_ms == 88
        assert c.delete(route).is_success
        assert c.get(API + "library").json() == {"runs": [], "default": None}
        assert c.delete(route).status_code == 404


def test_reports_and_roles(tmp_path):
    overlay = tmp_path / "config.yml"
    overlay.write_text(
        f"base_config: {resolve_arena_config_path().as_posix()}\narena: {{port: 18791, host: 127.0.0.1}}\n",
        encoding="utf8",
    )
    cfg = load_config(overlay)
    with (
        SessionStore(":memory:") as db,
        local_client(create_app(cfg, db, config_path=overlay)) as c,
    ):
        settings = c.get(API + "settings").json()
        assert not settings["hosts"] and settings["port"] == 18791
        ref = synthetic_reference(db, slots=1, actions=10).run_id
        assert c.patch(API + "runs/" + ref, json={"make_default": True}).status_code == 409

        def start(mode, **kw):
            return c.post(API + "jobs", json={"mode": mode, "baseline": ref, **kw})

        assert start("gateway").status_code == 409
        assert start("capture").status_code == 409
        assert start("sim_local", strategy="../invalid").status_code == 422
        assert start("sim_local", actions=0).status_code == 422
        assert start("analyze", candidate=ref).status_code == 409
        ids = []
        for strategy in ["naive_round_robin", "burst_randomized"]:
            assert (
                start(
                    "sim_local", strategy=strategy, name="报告 <script>alert(0)</script>", actions=8
                ).status_code
                == 202
            )
            job = wait(c)
            assert sum(job["slots"].values()) == 64
            ids.append(job["candidate"])
        old, new = ids
        assert c.patch(API + "runs/" + old, json={"make_default": True}).status_code == 409
        assert start("diff", candidate=old, previous=old).status_code == 409
        assert start("diff", candidate=new, previous=old, exam_id="").is_success
        wait(c)
        for candidate in (old, new):
            report = db.result(candidate, ref)
            assert report.exam_id == "" and report.health["focus"] == {}
        assert start("analyze", candidate=new).is_success
        wait(c)
        params = {"candidate": new, "baseline": ref}
        raw = c.get(API + "report.json", params=params).json()
        assert raw["baseline_source"] == "synthetic_reference" and raw["counts"]["strokes"] == 64
        html = c.get(API + "report", params=params).text
        assert "专业明细" in html and "合成参考卷" in html and "暴露风险分" in html
        assert "<script" not in html and "&lt;script&gt;" in html
        assert html.count("<math ") == 9 and html.count("<svg ") == 5
        lessons = c.get(API + "lessons").text
        assert (
            lessons.count("<math ")
            == lessons.count('class="example"')
            == lessons.count("<table>")
            == 14
        )
        for word in (
            "LDLJ",
            "6–15 Hz",
            "费茨",
            "Ljung",
            "环形平移",
            "Wasserstein",
            "OOF",
            "方差坍缩",
        ):
            assert word in lessons
        diff = c.get(API + "report", params={**params, "previous": old, "download": "true"})
        assert "arena_diff.html" in diff.headers["content-disposition"]
        assert "前后对比" in diff.text
        assert c.delete(API + "runs/" + ref).is_success
        assert c.get(API + "report", params=params).status_code == 404
        assert db.strokes(new)


def test_read_only_capture_and_concurrency(monkeypatch):
    calls = []

    def http(req):
        calls.append((req.method, req.url.path))
        if req.url.path == "/api/slots":
            return httpx.Response(200, json=[SLOT])
        if req.url.path.endswith("/status"):
            return httpx.Response(200, json={"driver": "virtual", "state": "idle"})
        return httpx.Response(200, json={"slots": [SLOT]})

    @asynccontextmanager
    async def stage(bridge):
        bridge.consume(frame("down", 100, 40), "phone_01")
        bridge.consume(frame("up", 250, 180), "phone_01")
        yield

    monkeypatch.setattr(
        httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(http))
    )
    monkeypatch.setattr(VirtualStageBridge, "listen", stage)
    with SessionStore(":memory:") as db, local_client(create_app(store=db)) as c:
        rid, sid = phone(db)
        tap(db, sid)
        db.end_session(sid)
        assert c.get(API + "environment").json() == {"stage": ["phone_01"], "gateway": "ready"}
        body = {"mode": "capture", "duration": 30, "baseline": rid}
        assert c.post(API + "jobs", json=body).status_code == 202
        job = wait(c, "running")
        assert job["duration"] == 30 and job["slots"]["phone_01"] == 1
        assert c.post(API + "jobs", json=body).status_code == 409
        assert c.delete(API + "runs/" + rid).status_code == 409
        assert c.post(API + "jobs/other/stop").status_code == 409
        assert c.post(API + "jobs/" + job["id"] + "/stop").is_success
        result = wait(c)
        assert result["ended"] and db.result(result["candidate"], rid).total_score is None
        assert all(method == "GET" for method, _ in calls)


async def test_offline_environment(monkeypatch):
    async def offline(request):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(
        httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(offline))
    )
    assert await console.environment(load_config()) == {"stage": [], "gateway": "offline"}


@pytest.mark.parametrize(
    ("extra", "ready"),
    [
        ({}, True),
        ({"state": "busy"}, False),
        ({"z_is_down": True}, False),
        ({"read_only": True}, False),
        ({"readonly": True}, False),
        ({"active_trace_id": "moving"}, False),
        ({"rack_id": "wrong"}, False),
    ],
)
async def test_hardware_indicator_is_read_only(monkeypatch, extra, ready):
    def respond(request):
        assert request.method == "GET"
        if request.url.path == "/api/slots":
            return httpx.Response(200, json=[])
        status = {"driver": "hardware", "state": "idle", "z_is_down": False}
        return httpx.Response(200, json={**status, **extra})

    monkeypatch.setattr(
        httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond))
    )
    assert await console.environment(load_config()) == {
        "gateway": "nonvirtual", "stage": [], "hardware_ready": ready
    }


def test_gateway_refuses_hardware(monkeypatch):
    requests = []

    def hardware(request):
        requests.append(request.method)
        return httpx.Response(200, json={"driver": "hardware", "state": "idle"})

    factory = httpx.AsyncClient

    def mock_client(**kwargs):
        kwargs["transport"] = httpx.MockTransport(hardware)
        return factory(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    with SessionStore(":memory:") as db, local_client(create_app(store=db)) as c:
        rid, sid = phone(db)
        tap(db, sid)
        db.end_session(sid)
        assert c.get(API + "environment").json()["gateway"] == "nonvirtual"
        assert c.post(API + "jobs", json={"mode": "gateway", "baseline": rid}).is_success
        assert "虚拟机柜" in wait(c, "failed")["error"]
        assert set(requests) == {"GET"}


def test_labels_are_blind_to_scoring():
    from loom_arena.engine.analyzer import analyze

    cfg = load_config().analysis
    with SessionStore(":memory:") as db:
        base = synthetic_reference(db, seed=1, slots=1, actions=20)
        test = synthetic_reference(db, seed=2, slots=1, actions=20, role="loom_candidate")
        original = analyze(db, base.run_id, test.run_id, cfg)
        with db.db:
            db.db.execute(
                "UPDATE runs SET name=?, strategy_name=?, baseline_source=? WHERE run_id=?",
                ("看起来像机器的名字", "naive_round_robin", "sim_probe", test.run_id),
            )
        renamed = analyze(db, base.run_id, test.run_id, cfg)
        assert original.layers == renamed.layers
        assert original.total_score == renamed.total_score
        assert original.verdict == renamed.verdict


def test_open_console_after_ready(tmp_path, monkeypatch):
    config = tmp_path / "workspace.yml"
    config.write_text(
        f"base_config: {resolve_arena_config_path().as_posix()}\n"
        f"arena: {{port: 18791, db_path: {tmp_path.as_posix()}/browser.db}}\n",
        encoding="utf8",
    )
    opened = threading.Event()
    urls = []

    def launch(url):
        urls.append(url)
        opened.set()
        return True

    def serve(application, host, port):
        assert (host, port) == ("127.0.0.1", 18987)
        monkeypatch.setattr(
            httpx,
            "AsyncClient",
            partial(httpx.AsyncClient, transport=httpx.ASGITransport(app=application)),
        )
        with local_client(application) as client:
            assert client.get(API + "settings").json()["port"] == 18987
            assert opened.wait(5)

    monkeypatch.setattr(uvicorn, "run", serve)
    monkeypatch.setattr(webbrowser, "open", launch)
    args = ["serve", "--config", str(config), "--host", "127.0.0.1", "--port", "18987", "--open"]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, (result.exception, result.output)
    assert urls == ["http://127.0.0.1:18987/"]


def test_launch_checks_loopback_and_reuses_arena(monkeypatch):
    # 即使通配地址仍能监听，浏览器访问的本机端口也可能已由 Weaver 占用。
    with socket.socket() as existing, socket.socket() as spare:
        existing.bind(("127.0.0.1", 0))
        existing.listen()
        port = existing.getsockname()[1]
        spare.bind(("127.0.0.1", 0))
        fallback = spare.getsockname()[1]
        spare.close()
        opened = []
        monkeypatch.setattr(webbrowser, "open", lambda url: opened.append(url) or True)
        page = "<title>Weaver</title>"
        monkeypatch.setattr(httpx, "get", lambda *a, **kw: httpx.Response(200, text=page))
        assert _console_port("0.0.0.0", (port, fallback)) == fallback
        assert not opened
        page = '<script src="/console/arena.js"></script>'
        assert _console_port("0.0.0.0", (port, fallback)) is None
        assert opened == [f"http://127.0.0.1:{port}/"]


def test_launch_does_not_override_explicit_port(monkeypatch):
    with socket.socket() as existing:
        existing.bind(("127.0.0.1", 0))
        existing.listen()
        port = existing.getsockname()[1]
        monkeypatch.setattr(httpx, "get", lambda *a, **kw: httpx.Response(200, text="Other"))
        monkeypatch.setattr(uvicorn, "run", lambda *a, **kw: pytest.fail("端口不可用时不应启动"))
        result = CliRunner().invoke(app, ["serve", "--port", str(port), "--open"])
        assert result.exit_code == 1
        assert str(port) in result.output


@pytest.mark.parametrize(
    ("kind", "expected_tokens"),
    [
        ("read_error", ("ReadError", "通信中断")),
        ("read_timeout", ("ReadTimeout", "超时")),
        ("http_503", ("503", "RACK_BUSY")),
        ("ws_disconnect", ("ConnectionError", "监听中断")),
        ("receipt_timeout", ("TimeoutError", "触控回执超时")),
    ],
)
def test_gateway_midrun_errors_surface_real_cause_and_log_traceback(
    monkeypatch, caplog, kind, expected_tokens
):
    import logging

    from loom_arena.config import load_strategy

    cfg = load_config()
    cfg.probe.slots = ["phone_01"]
    cfg.gateway.timeout_sec = 0.15 if kind == "receipt_timeout" else 5.0
    fast_strat = load_strategy("naive_round_robin")
    fast_strat.scheduling.inter_action_sec_mean = 0.005
    fast_strat.scheduling.inter_action_sec_std = 0.0

    post_count = 0

    def handle(request):
        nonlocal post_count
        if request.url.path.endswith("/status"):
            return httpx.Response(200, json={"driver": "virtual", "state": "idle"})
        if request.url.path.endswith("/slots"):
            return httpx.Response(200, json={"slots": [SLOT]})
        post_count += 1
        if post_count == 2:
            if kind == "read_error":
                raise httpx.ReadError("")
            if kind == "read_timeout":
                raise httpx.ReadTimeout("read timed out")
            if kind == "http_503":
                return httpx.Response(
                    503, json={"error": {"code": "RACK_BUSY", "message": "rack in use"}}
                )
        return httpx.Response(200, json={"status": "completed", "dry_run": False})

    orig_client = httpx.AsyncClient

    def mock_client(**kwargs):
        kwargs["transport"] = httpx.MockTransport(handle)
        return orig_client(**kwargs)

    @asynccontextmanager
    async def mock_listen(bridge):
        async def feed():
            await asyncio.sleep(0.02)
            bridge.consume(frame("down", 100, 100), "phone_01")
            bridge.consume(frame("up", 180, 100), "phone_01")
            if kind == "ws_disconnect":
                await asyncio.sleep(0.03)
                raise ConnectionError("Virtual stage disconnected")

        import asyncio

        async with asyncio.TaskGroup() as group:
            task = group.create_task(feed())
            try:
                yield
            finally:
                task.cancel()

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    monkeypatch.setattr(VirtualStageBridge, "listen", mock_listen)
    monkeypatch.setattr(console, "load_strategy", lambda *a, **kw: fast_strat)

    with (
        caplog.at_level(logging.ERROR),
        SessionStore(":memory:") as db,
        local_client(create_app(cfg, db)) as c,
    ):
        rid, sid = phone(db)
        tap(db, sid)
        db.end_session(sid)
        assert (
            c.post(
                API + "jobs", json={"mode": "gateway", "baseline": rid, "actions": 2}
            ).status_code
            == 202
        )
        job = wait(c, "failed")
    assert "请确认网关连接空闲的虚拟机柜" not in job["error"]
    for token in expected_tokens:
        assert token in job["error"], (kind, job["error"])
    assert any(
        "考场任务未完成" in rec.getMessage() and rec.exc_info is not None for rec in caplog.records
    )


def test_gateway_preflight_missing_slots_error(monkeypatch):
    def handle(request):
        if request.url.path.endswith("/status"):
            return httpx.Response(200, json={"driver": "virtual", "state": "idle"})
        return httpx.Response(200, json={"slots": [SLOT]})

    orig_client = httpx.AsyncClient

    def mock_client(**kwargs):
        kwargs["transport"] = httpx.MockTransport(handle)
        return orig_client(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    with SessionStore(":memory:") as db, local_client(create_app(store=db)) as c:
        rid, sid = phone(db)
        tap(db, sid)
        db.end_session(sid)
        assert c.post(API + "jobs", json={"mode": "gateway", "baseline": rid}).is_success
        job = wait(c, "failed")
        assert "启动前校验失败" in job["error"]
        assert "缺少配置槽位" in job["error"]
        assert "Missing slots" in job["error"]


@pytest.mark.parametrize(
    ("weaver_payload", "expected_status", "expected_standby", "should_allow"),
    [
        (None, "offline", False, False),
        (
            {"standby": False, "auto_cruise_enabled": False, "breaker": "CLOSED", "run_mode": "autopilot"},
            "busy",
            False,
            False,
        ),
        (
            {"standby": True, "auto_cruise_enabled": True, "breaker": "CLOSED", "run_mode": "standby"},
            "busy",
            False,
            False,
        ),
        (
            {"standby": True, "auto_cruise_enabled": False, "breaker": "OPEN", "run_mode": "standby"},
            "busy",
            False,
            False,
        ),
        (
            {"standby": True, "auto_cruise_enabled": False, "breaker": "CLOSED", "run_mode": "standby"},
            "standby",
            True,
            True,
        ),
    ],
)
def test_gateway_start_and_environment_check_weaver_standby(
    monkeypatch, weaver_payload, expected_status, expected_standby, should_allow
):
    cfg = load_config()
    cfg.weaver_url = "http://127.0.0.1:8790"
    trust_env_flags = []

    def handle(request):
        if request.url.port == 8790 and request.url.path == "/health":
            if weaver_payload is None:
                raise httpx.ConnectError("weaver offline")
            return httpx.Response(200, json=weaver_payload)
        if request.url.path == "/api/slots":
            return httpx.Response(200, json=[SLOT])
        if request.url.path.endswith("/status"):
            return httpx.Response(200, json={"driver": "virtual", "state": "idle"})
        return httpx.Response(200, json={"slots": [SLOT]})

    orig_client = httpx.AsyncClient

    def mock_client(**kwargs):
        trust_env_flags.append(kwargs.get("trust_env"))
        kwargs["transport"] = httpx.MockTransport(handle)
        return orig_client(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    with SessionStore(":memory:") as db, local_client(create_app(cfg, db)) as c:
        rid, sid = phone(db)
        tap(db, sid)
        db.end_session(sid)

        env = c.get(API + "environment").json()
        assert env["weaver"]["status"] == expected_status
        assert env["weaver"]["standby"] is expected_standby
        assert env["weaver"]["hint"]

        resp = c.post(API + "jobs", json={"mode": "gateway", "baseline": rid})
        if should_allow:
            assert resp.status_code == 202
            wait(c, "failed")  # missing remaining slots from SLOT fixture, reaches runner
        else:
            assert resp.status_code == 409
            assert "Weaver" in resp.json()["detail"]
        assert all(flag is False for flag in trust_env_flags)
