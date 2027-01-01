import asyncio
import math
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from websockets.exceptions import ConnectionClosed
from websockets.frames import Close

from loom_arena.config import load_config
from loom_arena.models import now_ms
from loom_arena.physical.attribution import contact_area
from loom_arena.server import create_app
from loom_arena.storage import SessionStore

API = "/api/v1/console/"
START = {"mode": "human_mirror", "exam": "quick_check"}
SWITCH = API + "phones/phone_01/switch"


@pytest.fixture
def local(tmp_path):
    cfg = load_config()
    cfg.arena.artifacts_dir = tmp_path
    with (
        SessionStore(":memory:") as store,
        TestClient(
            create_app(cfg, store=store), base_url="http://127.0.0.1", client=("127.0.0.1", 3210)
        ) as c,
    ):
        yield c


def sync(ws, mode="puppet", bad=False):
    ws.send_json(
        {"type": "hello", "slot_id": "phone_01", "mode": mode, "width": 390, "height": 844}
    )
    for i in range(5):
        ping = ws.receive_json()
        assert ping["type"] == "sync_ping" and ping["seq"] == i
        t = now_ms() + 30000
        ws.send_json({"type": "sync_pong", "seq": -1 if bad else i, "b": t, "c": t})
    ready = ws.receive_json()
    assert ready["type"] == "sync_ready" and ready["rounds"] == 5


def test_boundaries():
    with (
        SessionStore(":memory:") as db,
        TestClient(
            create_app(store=db), base_url="http://192.168.1.6", client=("192.168.1.8", 3456)
        ) as c,
    ):
        for path in (
            "/mobile",
            "/puppet/",
            "/mobile-assets/channel.js",
            "/cloth/swipe",
            "/cloth/chat",
        ):
            assert c.get(path).status_code == 200
        for path in (API + "phones", API + "settings", "/api/v1/runs", "/"):
            assert c.get(path).status_code == 403
        for path in (SWITCH, API + "physical", "/api/v1/runs", "/api/v1/sessions/foo/inject"):
            assert c.post(path, json=START).status_code == 403
        assert c.post("/api/v1/ingest/batch", json={}).status_code == 200
        with c.websocket_connect("/ws/mobile") as ws:
            sync(ws, "mobile")
            ws.send_json({"type": "switch_mode"})
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()


def test_switch(local):
    c = local
    with c.websocket_connect("/ws/mobile") as ws:
        sync(ws, "cloth")
        ws.send_json(
            {
                "type": "checklist",
                "counts": {"cards": 4, "swipes": 3, "replies": 1, "interruptions": 0},
            }
        )
        assert c.post(SWITCH, json={"mode": "puppet"}).is_success
        assert ws.receive_json()["mode"] == "puppet"
        assert c.get(API + "phones").json()[0]["counts"]["swipes"] == 3
        with c.websocket_connect("/ws/mobile") as duplicate, pytest.raises(WebSocketDisconnect):
            sync(duplicate)
    assert c.get(API + "phones").json() == []
    assert c.post(API + "physical", json=START).status_code == 409
    assert c.post(API + "physical", json={**START, "exam": "feed_scroll_audit"}).status_code == 409
    with c.websocket_connect("/ws/mobile") as invalid, pytest.raises(WebSocketDisconnect):
        sync(invalid, bad=True)


def test_mirror(local, tmp_path):
    c = local
    with c.websocket_connect("/ws/mobile") as ws:
        sync(ws)
        assert c.post(API + "physical", json=START).status_code == 202
        assert c.post(API + "physical", json=START).status_code == 409
        assert c.post(SWITCH, json={"mode": "cloth"}).status_code == 409
        for number in range(1, 10):
            prompt = ws.receive_json()
            assert prompt["step"] == number and prompt["type"] == "step_prompt"
            intent = prompt["intent"]
            a = intent.get("pixel_xy") or intent["start_px"]
            b = intent.get("end_px", a)
            t = now_ms() + 30000
            duration = intent.get("duration_ms") or intent["dwell_ms"]
            events = [
                {
                    "action": "down" if i == 0 else "up" if i == 20 else "move",
                    "x_px": a[0] + (b[0] - a[0]) * i / 20,
                    "y_px": a[1] + (b[1] - a[1]) * i / 20,
                    "ts_ms": t + duration * i / 20,
                    "native": True,
                    "touch_major": 8,
                    "touch_minor": 4,
                }
                for i in range(21)
            ]
            ws.send_json({"type": "touch_batch", "trace": "old", "events": events})
            ws.send_json({"type": "touch_batch", "trace": prompt["trace"], "events": events})
            feedback = ws.receive_json()
            assert feedback["type"] == "step_feedback" and feedback["error_px"] == 0
        assert ws.receive_json()["type"] == "exam_end"
        job = c.get(API + "jobs").json()
        assert (tmp_path / job["run_id"] / "physical_report.html").is_file()
        result = c.app.state.store.exam_result(job["run_id"])
        assert len(result.actions) == 9
        assert result.actions[-1].main.duration == pytest.approx(200)
        assert result.environment["clocks"]["phone_01"]["offset_ms"] == pytest.approx(
            30000, abs=100
        )


def test_disconnect(local):
    with local.websocket_connect("/ws/mobile") as ws:
        sync(ws)
        local.post(API + "physical", json=START)
        p = ws.receive_json()
        ws.send_json(
            {
                "type": "touch_batch",
                "trace": p["trace"],
                "events": [{"action": "move", "x_px": 4, "y_px": 1}] * 3,
            }
        )
        ws.send_json({"type": "touch_batch", "trace": p["trace"], "events": []})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    for _ in range(100):
        if local.get(API + "jobs").json()["phase"] == "failed":
            break
        time.sleep(0.01)
    assert local.get(API + "jobs").json()["phase"] == "failed"
    assert not local.app.state.store.exam_library()


def test_ingest_circular_contact_preserves_area_across_aspect_ratios(local):
    with local.websocket_connect("/ws/mobile") as ws:
        sync(ws)
        device = local.app.state.phones.online["phone_01"]
        device.screen = (1080, 2400)
        device.phone.trace = "tr_circle"
        t = now_ms() + 30000
        ws.send_json(
            {
                "type": "touch_batch",
                "trace": "tr_circle",
                "events": [
                    {
                        "action": "down",
                        "x_px": 195,
                        "y_px": 422,
                        "ts_ms": t,
                        "touch_major": 8.0,
                        "touch_minor": 8.0,
                    },
                    {
                        "action": "up",
                        "x_px": 195,
                        "y_px": 422,
                        "ts_ms": t + 50,
                        "touch_major": 8.0,
                        "touch_minor": 8.0,
                    },
                ],
            }
        )
        for _ in range(50):
            if len(device.phone.buffer.pending) >= 2:
                break
            time.sleep(0.01)
        events = device.phone.buffer.pending
        assert len(events) == 2
        expected_scale = math.sqrt((1080 / 390) * (2400 / 844))
        for event in events:
            assert event.touch_major == pytest.approx(8.0 * expected_scale)
            assert event.touch_minor == pytest.approx(8.0 * expected_scale)
            assert event.touch_major >= event.touch_minor
            assert contact_area(event.touch_major, event.touch_minor) == pytest.approx(
                (8.0 * expected_scale) ** 2
            )


def test_physical_starts_in_preparing_phase_then_runs(local, monkeypatch):
    gate1 = threading.Event()
    gate2 = threading.Event()
    entered = threading.Event()
    prompted = threading.Event()

    async def fake_run_exam(cfg, exam, mode, slot_id="phone_01", *, phones=None, notify=None, **_):
        entered.set()
        assert await asyncio.to_thread(gate1.wait, 5)
        await notify(
            {
                "type": "step_prompt",
                "exam": exam.title,
                "step": 1,
                "total": 1,
                "mode": mode,
                "trace": "tr_1",
                "label": "点击",
                "intent": {"phone_id": slot_id},
                "screen": [390, 844],
            }
        )
        prompted.set()
        assert await asyncio.to_thread(gate2.wait, 5)
        raise RuntimeError("stop after prompt")

    monkeypatch.setattr("loom_arena.mobile.run_exam", fake_run_exam)
    with local.websocket_connect("/ws/mobile") as ws:
        sync(ws)
        resp = local.post(API + "physical", json=START)
        assert resp.status_code == 202
        assert resp.json()["phase"] == "preparing"
        assert entered.wait(5)
        assert local.get(API + "jobs").json()["phase"] == "preparing"
        gate1.set()
        assert prompted.wait(5)
        assert local.get(API + "jobs").json()["phase"] == "running"
        gate2.set()
        for _ in range(100):
            if local.get(API + "jobs").json()["phase"] == "failed":
                break
            time.sleep(0.01)


@pytest.mark.parametrize(
    "exc",
    [
        RuntimeError("WebSocket is not connected"),
        OSError("socket closed"),
        ConnectionClosed(Close(1006, ""), None),
    ],
)
def test_switch_returns_409_when_websocket_closed(local, exc):
    with local.websocket_connect("/ws/mobile") as ws:
        sync(ws, "cloth")
        device = local.app.state.phones.online["phone_01"]

        async def broken_send(_payload):
            raise exc

        device.phone.send = broken_send  # type: ignore[method-assign]
        resp = local.post(SWITCH, json={"mode": "puppet"})
        assert resp.status_code == 409
        assert "断开" in resp.json()["detail"]


@pytest.mark.parametrize("mode", ["puppet_phone", "virtual_stage"])
@pytest.mark.parametrize(
    ("weaver_payload", "should_allow"),
    [
        (None, False),
        ({"standby": False, "auto_cruise_enabled": False, "breaker": "CLOSED"}, False),
        ({"standby": True, "auto_cruise_enabled": True, "breaker": "CLOSED"}, False),
        ({"standby": True, "auto_cruise_enabled": False, "breaker": "OPEN"}, False),
        ({"standby": True, "auto_cruise_enabled": False, "breaker": "CLOSED"}, True),
    ],
)
def test_physical_start_checks_weaver_standby(
    tmp_path, monkeypatch, mode, weaver_payload, should_allow
):
    cfg = load_config()
    cfg.arena.artifacts_dir = tmp_path
    cfg.weaver_url = "http://127.0.0.1:8790"

    def handler(req):
        assert req.url.path == "/health"
        if weaver_payload is None:
            raise httpx.ConnectError("offline")
        return httpx.Response(200, json=weaver_payload)

    orig_client = httpx.AsyncClient
    trust_env_flags = []

    def mock_client(**kwargs):
        trust_env_flags.append(kwargs.get("trust_env"))
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_client(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)
    monkeypatch.setattr("loom_arena.mobile.run_exam", lambda *a, **kw: asyncio.sleep(0))

    with (
        SessionStore(":memory:") as store,
        TestClient(
            create_app(cfg, store=store), base_url="http://127.0.0.1", client=("127.0.0.1", 3210)
        ) as c,
        c.websocket_connect("/ws/mobile") as ws,
    ):
        sync(ws)
        resp = c.post(API + "physical", json={"mode": mode, "exam": "quick_check"})
        if should_allow:
            assert resp.status_code == 202
            assert resp.json()["phase"] == "preparing"
        else:
            assert resp.status_code == 409
            assert "Weaver" in resp.json()["detail"]
        assert trust_env_flags == [False]
        # Wait for background task cleanup when launched
        if should_allow:
            for _ in range(50):
                if c.get(API + "jobs").json()["phase"] in ("done", "failed"):
                    break
                time.sleep(0.01)
