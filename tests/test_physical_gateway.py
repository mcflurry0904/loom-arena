import asyncio
import json

import httpx
import pytest
import websockets

from loom_arena.config import load_config
from loom_arena.physical.gateway_client import GatewayClient, swipe_duration
from loom_arena.physical.schemas import Slot
from loom_arena.physical.sources.virtual_stage import VirtualStage


def slot(name="phone_01", width=72, height=160):
    return Slot(
        slot_id=name,
        screen_resolution=(1080, 2400),
        safe_margin_mm=2,
        calibration_points={
            "pixel": [(0, 0), (1080, 0), (1080, 2400), (0, 2400)],
            "physical_mm": [(0, 0), (width, 0), (width, height), (0, height)],
        },
    )


def test_real_size_bounds_and_infeasible_paths():
    # At fixed resolution, clamp by calibrated mm rather than px or a guessed DPI.
    start, end = (200, 1200), (875, 1200)
    assert swipe_duration(slot(), start, end, 1) >= 420
    assert swipe_duration(slot(), start, (200, 2400), 1) >= 750
    assert swipe_duration(slot(), start, end, 640) == 640
    assert swipe_duration(slot(width=130), start, end, 640) > 640
    assert swipe_duration(slot(), start, (410, 1200), 1500) <= 460  # 14 mm
    assert 1000 <= swipe_duration(slot(), (40, 40), (1040, 2360), 1800) <= 1475
    for path in ((205, 1200), (200, 7200)):
        with pytest.raises(ValueError, match="时长"):
            swipe_duration(slot(), start, path, 600)


def path(ws):
    return ws.request.path if hasattr(ws, "request") else ws.path


@pytest.fixture
async def rack():
    cfg = load_config()
    status = {"state": "idle", "driver": "virtual", "z_is_down": False}
    slots = [slot().model_dump()]
    calls = []
    channel = asyncio.Queue()

    async def socket(ws):
        assert path(ws) == "/ws/v1/racks/rack_01/events"
        await channel.put(ws)
        await ws.wait_closed()

    def http(req):
        assert req.url.path.startswith("/api/v1/racks/rack_01/")
        if req.url.path.endswith("status"):
            return httpx.Response(200, json=status)
        if req.url.path.endswith("slots"):
            return httpx.Response(200, json={"slots": slots})
        assert req.url.path.endswith("actions") and req.method == "POST"
        trace = req.headers["X-Loom-Trace-Id"]
        calls.append(trace)
        data = json.loads(req.content)
        assert data["options"] == {
            "profile": "human_default",
            "include_plan": True,
            "dry_run": False,
        }
        assert data["intent"]["type"] == "move"
        if trace == "timeout":
            raise httpx.ReadTimeout("timeout")
        if trace == "down":
            return httpx.Response(503, text="failure")
        if trace == "reject":
            return httpx.Response(422, json={"error": {"code": "SAFETY_VIOLATION"}})
        return httpx.Response(
            200,
            json={
                "trace_id": trace,
                "rack_id": "rack_01",
                "status": "completed",
                "dry_run": trace == "dry",
                "execution": {"z_is_down": False, "gcode_lines_sent": 1},
                "plan_snapshot": {"segments": [{"kind": "rapid", "target_xy_mm": [2, 3]}]},
                "gcode_lines": ["G0 X2 Y3"],
            },
        )

    async with websockets.serve(socket, "127.0.0.1", 0) as server:
        cfg.gateway.base_url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        async with GatewayClient(cfg, transport=httpx.MockTransport(http)) as gateway:
            yield gateway, status, slots, calls, await channel.get()
        assert gateway.http.is_closed and gateway.reader.done()


async def test_no_motion_until_ready(rack):
    gateway, status, slots, calls, _ = rack
    with pytest.raises(RuntimeError):
        await gateway.action("early", {})
    for key, value in [
        ("driver", "virtual"),
        ("state", "alarm"),
        ("state", "busy"),
        ("read_only", True),
        ("z_is_down", True),
        ("active_trace_id", "someone"),
    ]:
        status["driver"] = "hardware"
        old = status.get(key)
        status[key] = value
        with pytest.raises(RuntimeError):
            await gateway.preflight("puppet_phone")
        status[key] = old
    await gateway.preflight("puppet_phone")
    with pytest.raises(RuntimeError):
        await gateway.preflight("virtual_stage")
    slots.clear()
    with pytest.raises(ValueError):
        await gateway.preflight("puppet_phone")
    assert not calls


MOVE = {"type": "move", "target_mm": [2, 3]}


async def test_gateway_trace_and_alarm(rack):
    gateway, _, _, calls, ws = rack
    _, slots = await gateway.preflight("virtual_stage")
    assert slots == {"phone_01": slot()}
    receipt = await gateway.action("first", MOVE)
    assert receipt["gcode_lines"] == ["G0 X2 Y3"] and not receipt["dry_run"]
    await ws.send(json.dumps({"trace_id": "first", "type": "action.completed"}))
    await ws.send(json.dumps({"trace_id": "foreign", "type": "hardware.alarm"}))
    async with asyncio.timeout(2):
        while not gateway.alarms:
            await asyncio.sleep(0.005)
    assert set(gateway.events) == {"first"}
    with pytest.raises(RuntimeError, match="报警"):
        await gateway.action("next", MOVE)
    assert calls == ["first"]


async def test_rejections_are_visible_and_posts_never_retried(rack):
    gateway, _, _, calls, _ = rack
    await gateway.preflight("virtual_stage")
    assert (await gateway.action("reject", MOVE))["status"] == "rejected"
    assert (await gateway.action("down", MOVE))["error"]["http_status"] == 503
    with pytest.raises(ValueError):
        await gateway.action("dry", MOVE)
    with pytest.raises(httpx.ReadTimeout):
        await gateway.action("timeout", MOVE)
    with pytest.raises(RuntimeError):
        await gateway.action("timeout", MOVE)
    assert calls == ["reject", "down", "dry", "timeout"]


@pytest.mark.parametrize("malformed", [False, True])
async def test_lost_alarm_stream(rack, malformed):
    gateway, _, _, calls, ws = rack
    if malformed:
        await ws.send("not json")
    else:
        await ws.close()
    await asyncio.wait_for(gateway.reader, 2)
    with pytest.raises(RuntimeError, match="事件流"):
        await gateway.preflight("virtual_stage")
    assert not calls


async def test_connection_refused(unused_tcp_port):
    cfg = load_config()
    cfg.gateway.base_url = f"http://127.0.0.1:{unused_tcp_port}"
    cfg.gateway.timeout_sec = 0.2
    with pytest.raises(ConnectionError):
        async with GatewayClient(cfg):
            pytest.fail("missing alarm stream")


@pytest.mark.parametrize("multi", [False, True])
async def test_stage_routing_and_lost_channel(multi):
    cfg = load_config()
    names = ["p /?#", "p2"] if multi else ["p /?#"]
    source = VirtualStage(cfg, {name: slot(name) for name in names})
    end = asyncio.Event()

    async def stage(ws):
        assert path(ws) == ("/ws/stage" if multi else "/ws/mock-phone/p%20%2F%3F%23")
        await ws.send(b"camera")
        await ws.send("{")
        frame = {"type": "mock_phone_touch" if multi else "touch", "u": 2, "v": 3}
        await ws.send(json.dumps({"type": "state_tick"}))
        await ws.send(json.dumps(dict(frame, slot_id="unknown")))
        for name in names:
            if multi:
                frame["slot_id"] = name
            for action, ts in [("down", 0), ("up", 123.75)]:
                await ws.send(json.dumps(dict(frame, action=action, ts_ms=ts)))
        await end.wait()

    async with websockets.serve(stage, "127.0.0.1", 0) as server:
        cfg.virtual_stage.ws_base_url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        await source.connect()
        try:
            async with asyncio.timeout(2):
                while len(source.buffer.pending) < 2 * len(names):
                    await asyncio.sleep(0.005)
            source.ensure_connected()
            events = source.buffer.drain_window(0, 124)
            assert [e.slot_id for e in events] == names * 2
            assert events[0].t_host_ms == 0 and events[-1].t_client_ms == 123.75
            end.set()
            await asyncio.wait_for(source.task, 2)
            with pytest.raises(ConnectionError):
                source.ensure_connected()
        finally:
            end.set()
            await source.disconnect()
            await source.disconnect()


async def test_stage_fallback_and_coalescing(monkeypatch):
    from loom_arena.physical.sources import virtual_stage

    seen = []

    class Link:
        async def __aenter__(self):
            if len(seen) == 1:
                raise OSError
            return self

        async def __aexit__(self, *_):
            pass

        async def __aiter__(self):
            for i in range(4):
                action = ["down", "move", "move", "up"][i]
                yield json.dumps(
                    {"type": "mock_phone_touch", "slot_id": "p", "action": action, "u": i, "v": 100}
                )
            raise OSError

    def connect(url, **kwargs):
        seen.append(url)
        return Link()

    monkeypatch.setattr(virtual_stage.websockets, "connect", connect)
    monkeypatch.setattr(virtual_stage.time, "time", lambda: 42.0)
    source = VirtualStage(load_config(), {"p": slot("p")})
    await source.connect()
    await source.task
    assert seen[0].endswith("/ws/mock-phone/p") and seen[1].endswith("/ws/stage")
    assert source.fallback_count == 4
    down, up = source.buffer.drain_window(41_000, 43_000)
    assert down.t_host_ms == 42_000 and down.point == (0, 100) and up.point == (3, 100)
    await source.disconnect()
