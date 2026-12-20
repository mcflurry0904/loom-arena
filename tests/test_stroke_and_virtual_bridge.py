import asyncio
import json

import httpx
import pytest
import websockets

from loom_arena.config import load_config
from loom_arena.ingest.stroke_assembler import StrokeAssembler
from loom_arena.ingest.virtual_bridge import VirtualStageBridge, discover
from loom_arena.ingest.virtual_scene_model import VirtualSceneModel, bbox, center
from loom_arena.models import Run, Session, TouchPoint, TouchStroke
from loom_arena.storage import SessionStore


def test_assemble():
    asm = StrokeAssembler()

    def feed(action, t, x=0, key=None):
        return asm.feed(
            TouchPoint(session_id="s", action=action, x_px=x, y_px=0, ts_ms=t, target_id=key)
        )

    assert not feed("move", 0)
    feed("down", 5)
    feed("move", 4)
    assert feed("up", 25).kind == "tap"
    feed("down", 50)
    assert feed("up", 600).kind == "swipe"
    feed("down", 700)
    feed("down", 701, key="key_a")
    assert feed("up", 790).kind == "key_tap"
    feed("down", 800)
    assert not feed("cancel", 900)
    assert not feed("up", 1000)
    feed("down", 5000)
    assert not feed("up", 20000)
    feed("down", 20001)
    assert asm.flush("s") == 1


def test_scene():
    def stroke(x, y, t=0, dx=0):
        return TouchStroke(
            session_id="s",
            kind="swipe" if dx else "tap",
            points=[(x, y, t, None, None, None), (x + dx, y, t + 200, None, None, None)],
        )

    scene = VirtualSceneModel(
        Session(run_id="r", account_id="a", slot_id="b", scene="swipe_deck", started_at_ms=0)
    )
    assert scene.show(0).payload["photo_count"] >= 2
    assert scene.handle(stroke(300, 800))[0].payload["direction"] == "prev"
    assert scene.handle(stroke(300, 1600))[0].payload["expanded"]
    assert scene.handle(stroke(300, 800, dx=30))[0].event_type == "swipe.rebound"
    assert scene.handle(stroke(300, 800, dx=350))[0].payload["decision"] == "like"
    assert scene.handle(stroke(260, 2050))[0].payload["decision"] == "nope"
    assert not scene.handle(stroke(0, 0))
    scene.scene = "chat_dm"

    def press(k, t):
        return scene.handle(stroke(*center(bbox("chat_dm", k, 1080, 2400)), t))

    assert press("key_a", 300)[-1].payload["key"] == "a"
    assert press("key_b", 600)[0].payload["flight_ms"] == 100
    assert press("key_backspace", 1000)[0].payload["is_backspace"]
    assert press("btn_send", 1400)[0].payload["char_count"] == 1
    assert press("quick_1", 7000)[0].event_type == "chat.msg_received"
    assert scene.handle(stroke(100, 500, 8000, 100))[0].event_type == "chat.scroll"


@pytest.mark.parametrize("mode", ["mock_phone", "stage", "failed_handshake"])
async def test_bridge(mode, monkeypatch):
    connect = websockets.connect

    def connect_with_failure(url, **kwargs):
        if "/mock-phone/" in url:
            raise OSError("mock-phone endpoint unavailable")
        return connect(url, **kwargs)

    if mode == "failed_handshake":
        monkeypatch.setattr(websockets, "connect", connect_with_failure)

    async def handler(ws):
        path = ws.request.path if hasattr(ws, "request") else ws.path
        is_stage = path == "/ws/stage"
        assert is_stage == (mode != "mock_phone")
        await ws.send(b"binary")
        await ws.send("bad")
        await ws.send('{"type":"state_tick"}')
        for i, action in enumerate(["down", "move", "up"]):
            await ws.send(
                json.dumps(
                    {
                        "type": "mock_phone_touch" if is_stage else "touch",
                        "action": action,
                        "slot_id": "a",
                        "u": 800 - i * 200,
                        "v": 600,
                        "pointer_id": 2,
                        "ts_ms": 10.5 + i * 100,
                    }
                )
            )
        await ws.wait_closed()

    cfg = load_config()
    with SessionStore(":memory:") as db:
        r = db.create_run(Run(name="test", role="loom_candidate", baseline_source="gateway_probe"))
        s = db.create_session(
            Session(
                run_id=r.run_id, slot_id="a", account_id="a", scene="swipe_deck", started_at_ms=0
            )
        )
        async with websockets.serve(handler, "127.0.0.1", 0) as server:
            cfg.virtual_stage.ws_base_url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            cfg.virtual_stage.prefer_mock_phone_ws = mode != "stage"
            bridge = VirtualStageBridge(cfg, db, [s])
            async with bridge.listen():
                await asyncio.wait_for(bridge.received["a"].get(), 2)
            assert db.strokes(r.run_id)[0].start_ts_ms == 10.5
            assert db.events(r.run_id)[1].payload["decision"] == "nope"


async def test_discover():
    def mock(req):
        if req.url.port == 8760:
            return httpx.Response(503)
        pts = [[0, 0], [1, 0], [1, 1], [0, 1]]
        return httpx.Response(
            200,
            json=[
                {
                    "slot_id": "p",
                    "screen_resolution": [100, 200],
                    "safe_margin_mm": 2,
                    "calibration_points": {"pixel": pts, "physical_mm": pts},
                }
            ],
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        assert (await discover(load_config(), client))["p"].center == (0.5, 0.5)
