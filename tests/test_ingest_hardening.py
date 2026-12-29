import json
from math import dist
from threading import Event

import httpx
import pytest
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient

from loom_arena.config import load_config
from loom_arena.ingest.virtual_bridge import Slot
from loom_arena.ingest.virtual_scene_model import VirtualSceneModel
from loom_arena.models import Run, Session, TouchStroke
from loom_arena.red_probe.gateway_client import GatewayClient, swipe_duration
from loom_arena.red_probe.strategies import Action
from loom_arena.server import create_app
from loom_arena.storage import SessionStore


@pytest.fixture
def recording():
    with (
        SessionStore(":memory:") as store,
        TestClient(
            create_app(store=store), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)
        ) as client,
    ):
        run = store.create_run(
            Run(name="web", role="human_baseline", baseline_source="recorded_human")
        )
        sessions = [
            store.create_session(
                Session(
                    run_id=run.run_id,
                    slot_id=str(w),
                    account_id=str(w),
                    scene="swipe_deck",
                    screen_w=w,
                )
            )
            for w in (390, 1080)
        ]
        yield store, client, sessions


def test_light_swipe_uses_session_width_across_batches(recording):
    store, client, sessions = recording
    for action, x, ts in [("down", 100, 0), ("up", 115, 100)]:
        points = [
            {"session_id": s.session_id, "action": action, "x_px": x, "y_px": 400, "ts_ms": ts}
            for s in sessions
        ]
        assert client.post("/api/v1/ingest/batch", json={"touch_points": points}).is_success
    assert [store.strokes(s.run_id, s.session_id)[0].kind for s in sessions] == ["swipe", "tap"]


@pytest.mark.parametrize("width", [390, 1080, 1440])
@pytest.mark.parametrize("dx,expected", [(60, "swipe.rebound"), (70, "swipe.decision")])
def test_flick_threshold_in_css_pixels(width, dx, expected):
    session = Session(run_id="r", account_id="a", slot_id="p", scene="swipe_deck", screen_w=width)
    scene = VirtualSceneModel(session)
    stroke = TouchStroke(
        session_id=session.session_id,
        kind="swipe",
        points=[
            (width / 2, 800, 0, None, None, None),
            (width / 2 + dx * width / 390, 800, 100, None, None, None),
        ],
    )
    assert scene.handle(stroke)[0].event_type == expected


@pytest.mark.parametrize("failure", [WebSocketDisconnect, RuntimeError, OSError])
def test_ws_binary_and_disconnect_on_inject_and_end(recording, failure, monkeypatch):
    store, client, sessions = recording
    sid = sessions[0].session_id
    path = f"/api/v1/sessions/{sid}"
    attempts = []

    async def disconnected(ws, *args, **kwargs):
        attempts.append(ws)
        raise failure()

    with client.websocket_connect(f"/ws/cloth/{sid}") as channel:
        channel.send_bytes(b"ignore me")
        channel.send_json({})
        assert channel.receive_json()["type"] == "ack"
        with monkeypatch.context() as patch:
            patch.setattr(WebSocket, "send_json", disconnected)
            for _ in range(2):
                response = client.post(path + "/inject", json={"kind": "match_modal"})
                assert response.status_code == 409
                assert response.json() == {"detail": "Session offline"}
            assert len(attempts) == 1  # removed the stale connection
    with client.websocket_connect(f"/ws/cloth/{sid}") as channel:
        channel.send_json({})
        assert channel.receive_json()["type"] == "ack"
        monkeypatch.setattr(WebSocket, "close", disconnected)
        assert client.post(path + "/end").status_code == 200
        assert len(attempts) == 2
        assert store.get_session(sid).ended_at_ms is not None


@pytest.mark.parametrize("failure", [WebSocketDisconnect, RuntimeError, OSError])
def test_ws_disconnect_during_ack_removes_session(recording, failure, monkeypatch):
    _, client, sessions = recording
    sid = sessions[0].session_id
    attempted = Event()

    async def disconnected(ws, payload):
        assert payload["type"] == "ack"
        attempted.set()
        raise failure()

    monkeypatch.setattr(WebSocket, "send_json", disconnected)
    with client.websocket_connect(f"/ws/cloth/{sid}") as channel:
        channel.send_json({})
        assert attempted.wait(timeout=2)
    response = client.post(f"/api/v1/sessions/{sid}/inject", json={"kind": "match_modal"})
    assert response.status_code == 409


@pytest.mark.parametrize(
    "w,h,mm_w,mm_h",
    [
        # Active screen dimensions after subtracting the four virtual profiles' bezels.
        (1206, 2622, 68.62, 146.72),
        (720, 1600, 71.3, 157),
        (1200, 2670, 68.44, 149.54),
        (720, 1280, 62, 111),
        (360, 780, 36, 78),  # narrow stress case where the speed floor dominates
    ],
)
async def test_gateway_caps_both_ends_on_small_screens(w, h, mm_w, mm_h):
    slot = Slot(
        slot_id="small",
        screen_resolution=(w, h),
        safe_margin_mm=2,
        calibration_points={
            "pixel": [(0, 0), (w, 0), (w, h), (0, h)],
            "physical_mm": [(0, 0), (mm_w, 0), (mm_w, mm_h), (0, mm_h)],
        },
    )
    session = Session(
        run_id="r", account_id="a", slot_id=slot.slot_id, scene="swipe_deck", screen_w=w, screen_h=h
    )

    def gateway(req):
        intent = json.loads(req.content)["intent"]
        duration = intent["duration_ms"]
        start, end = intent["start_px"], intent["end_px"]
        length = dist(*[(x * mm_w / w, y * mm_h / h) for x, y in (start, end)])
        assert 60 < duration <= 1300
        assert (length - 5) * 1000 / duration >= 20
        assert (length + 5) * 2.65 * 1000 / (duration - 60) <= 250
        assert duration >= swipe_duration(slot, start, end)
        return httpx.Response(200, json={"status": "completed"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(gateway)) as client:
        probe = GatewayClient(load_config(), client)
        for seed in range(12):
            action = Action("swipe", 500, like=seed % 2 == 0)
            for sample in (1, 10000):
                await probe.submit(slot, session, action, seed, (sample, sample))

    with pytest.raises(ValueError, match="No safe swipe duration"):
        swipe_duration(slot, (0, 0), (1, 0))
