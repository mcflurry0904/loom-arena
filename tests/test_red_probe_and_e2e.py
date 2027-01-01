import asyncio
import json

import httpx
import pytest
import websockets

from loom_arena.config import Probe, load_config, load_strategy
from loom_arena.engine.analyzer import analyze
from loom_arena.engine.baseline import synthetic_reference
from loom_arena.ingest.virtual_bridge import Slot
from loom_arena.models import Session
from loom_arena.red_probe.gateway_client import GatewayClient, swipe_duration
from loom_arena.red_probe.runner import run_probe
from loom_arena.red_probe.strategies import Action
from loom_arena.storage import SessionStore

SLOT = {
    "slot_id": "phone_01",
    "screen_resolution": [1080, 2400],
    "safe_margin_mm": 2,
    "calibration_points": {
        "pixel": [[0, 0], [1080, 0], [1080, 2400], [0, 2400]],
        "physical_mm": [[0, 0], [72, 0], [72, 160], [0, 160]],
    },
}


def test_speed():
    s = Slot.model_validate(SLOT)
    assert swipe_duration(s, (0, 0), (675, 0)) >= 420
    assert swipe_duration(s, (0, 0), (0, 1200)) >= 750


async def test_gateway():
    cfg = load_config(preset="virtual")
    cfg.probe = Probe(mode="gateway", slots=["phone_01"], actions_per_slot=3)
    strat = load_strategy("naive_round_robin")
    strat.scheduling.inter_action_sec_mean = 0.004
    strat.scheduling.inter_action_sec_std = 0
    live = asyncio.Queue()
    requests = []

    async def ws_handler(ws):
        await live.put(ws)
        await ws.wait_closed()

    async def http(req):
        assert req.url.path.startswith("/api/v1/racks/rack_01/")
        if req.url.path.endswith("/status"):
            return httpx.Response(200, json={"driver": "virtual", "state": "idle"})
        if req.url.path.endswith("/slots"):
            return httpx.Response(200, json={"slots": [SLOT], "trace_id": "t"})
        assert req.method == "POST" and req.url.path.endswith("/actions")
        payload = json.loads(req.content)
        action = payload["intent"]
        assert action["phone_id"] == "phone_01" and payload["options"]["seed"] >= 101
        requests.append(action)
        ws = await live.get()
        for i, step in enumerate(["down", "move", "up"]):
            x, y = action.get("pixel_xy") or action["end_px" if i else "start_px"]
            await ws.send(
                json.dumps(
                    {
                        "type": "touch",
                        "action": step,
                        "pointer_id": 0,
                        "u": int(x),
                        "v": int(y),
                        "ts_ms": len(requests) * 1000 + i * 80,
                    }
                )
            )
        await live.put(ws)
        return httpx.Response(200, json={"status": "completed", "dry_run": False})

    async with websockets.serve(ws_handler, "127.0.0.1", 0) as server:
        cfg.virtual_stage.ws_base_url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        with SessionStore(":memory:") as db:
            r = await run_probe(db, cfg, strat, httpx.MockTransport(http))
            assert len(db.strokes(r.run_id)) == 3
            assert db.sessions(r.run_id)[0].slot_pos_mm == (36, 80)
            assert r.baseline_source == "gateway_probe" and db.events(r.run_id)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"driver": "hardware"}))
    ) as client:
        with pytest.raises(ValueError):
            await GatewayClient(cfg, client).slots()


async def test_offline():
    cfg = load_config()
    with SessionStore(":memory:") as db:
        b = synthetic_reference(db)
        reports = []
        for name in ("naive_round_robin", "burst_randomized"):
            r = await run_probe(db, cfg, load_strategy(name))
            assert len(db.strokes(r.run_id)) == 8 * cfg.probe.actions_per_slot
            stages = []
            report = analyze(db, b.run_id, r.run_id, cfg.analysis, progress=stages.append)
            assert any(f"{cfg.analysis.permutation_trials} 次置换检验" in s for s in stages)
            assert [s for s in stages if "交叉验证" in s] == [
                f"正在交叉验证滑动模型（第 {i}/5 折）" for i in range(1, 6)
            ]
            reports.append(report)
            for layer in report.layers.values():
                assert all(0 <= risk <= 100 for risk in layer.risks.values())
        old, new = reports
        assert old.verdict == "HIGH_RISK" and old.total_score >= 70
        assert old.total_score - new.total_score > 15
        for k in ["l2_session", "l3_matrix"]:
            assert old.layers[k].score - new.layers[k].score > 10


async def test_gateway_swipe_diversity():
    cfg = load_config(preset="virtual")
    slot = Slot.model_validate(SLOT)
    w, h = slot.screen_resolution
    session = Session(
        run_id="r", account_id="phone_01", slot_id="phone_01", scene="swipe_deck", screen_w=w, screen_h=h
    )
    intents = []

    async def http(req):
        payload = json.loads(req.content)
        intents.append(payload["intent"])
        return httpx.Response(200, json={"status": "completed", "dry_run": False})

    async with httpx.AsyncClient(transport=httpx.MockTransport(http)) as client:
        gateway = GatewayClient(cfg, client)
        for i in range(12):
            like = i % 2 == 0
            await gateway.submit(
                slot, session, Action("swipe", 500.0, like=like), 100 + i, (430.0, 900.0)
            )
    assert len({tuple(item["start_px"]) for item in intents}) > 5
    assert len({tuple(item["end_px"]) for item in intents}) > 5
    assert len({item["duration_ms"] for item in intents}) > 3
    for i, item in enumerate(intents):
        sx, sy = item["start_px"]
        ex, ey = item["end_px"]
        assert 0.10 * w <= sx <= 0.90 * w and 0.10 * w <= ex <= 0.90 * w
        assert 0.30 * h <= sy <= 0.55 * h and 0.30 * h <= ey <= 0.55 * h
        assert (ex > sx) == (i % 2 == 0)
        assert item["duration_ms"] >= swipe_duration(slot, (sx, sy), (ex, ey))


async def test_gateway_ignores_proxy_env_for_loopback(monkeypatch):
    import socket

    import uvicorn
    from fastapi import FastAPI, Request

    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(key, "http://127.0.0.1:1")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)

    cfg = load_config(preset="virtual")
    cfg.probe = Probe(mode="gateway", slots=["phone_01"], actions_per_slot=2)
    strat = load_strategy("naive_round_robin")
    strat.scheduling.inter_action_sec_mean = 0.01
    strat.scheduling.inter_action_sec_std = 0.0
    live: asyncio.Queue[object] = asyncio.Queue()
    requests: list[dict[str, object]] = []

    async def ws_handler(ws):
        await live.put(ws)
        await ws.wait_closed()

    api = FastAPI()

    @api.get("/api/v1/racks/rack_01/status")
    async def status():
        return {"driver": "virtual", "state": "idle"}

    @api.get("/api/v1/racks/rack_01/slots")
    async def slots():
        return {"slots": [SLOT], "trace_id": "t"}

    @api.post("/api/v1/racks/rack_01/actions")
    async def actions(req: Request):
        payload = await req.json()
        action = payload["intent"]
        requests.append(action)
        ws = await live.get()
        for i, step in enumerate(["down", "move", "up"]):
            x, y = action.get("pixel_xy") or action["end_px" if i else "start_px"]
            await ws.send(
                json.dumps(
                    {
                        "type": "touch",
                        "action": step,
                        "pointer_id": 0,
                        "u": int(x),
                        "v": int(y),
                        "ts_ms": len(requests) * 1000 + i * 80,
                    }
                )
            )
        await live.put(ws)
        return {"status": "completed", "dry_run": False}

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(api, host="127.0.0.1", port=port, log_level="error"))
    server_task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.02)
        async with websockets.serve(ws_handler, "127.0.0.1", 0) as ws_server:
            cfg.gateway.base_url = f"http://127.0.0.1:{port}"
            cfg.virtual_stage.ws_base_url = (
                f"ws://127.0.0.1:{ws_server.sockets[0].getsockname()[1]}"
            )
            with SessionStore(":memory:") as db:
                run = await run_probe(db, cfg, strat)
                assert len(db.strokes(run.run_id)) == 2
                assert len(requests) == 2
    finally:
        server.should_exit = True
        await server_task


async def test_gateway_survives_server_short_keepalive_without_read_error():
    import socket

    import uvicorn
    from fastapi import FastAPI, Request

    cfg = load_config(preset="virtual")
    cfg.probe = Probe(mode="gateway", slots=["phone_01"], actions_per_slot=6)
    strat = load_strategy("naive_round_robin")
    strat.scheduling.inter_action_sec_mean = 0.145
    strat.scheduling.inter_action_sec_std = 0.0
    live: asyncio.Queue[object] = asyncio.Queue()
    conn_headers: list[str] = []
    requests: list[dict[str, object]] = []

    async def ws_handler(ws):
        await live.put(ws)
        await ws.wait_closed()

    api = FastAPI()

    @api.get("/api/v1/racks/rack_01/status")
    async def status(req: Request):
        conn_headers.append(req.headers.get("connection", "").lower())
        return {"driver": "virtual", "state": "idle"}

    @api.get("/api/v1/racks/rack_01/slots")
    async def slots(req: Request):
        conn_headers.append(req.headers.get("connection", "").lower())
        return {"slots": [SLOT], "trace_id": "t"}

    @api.post("/api/v1/racks/rack_01/actions")
    async def actions(req: Request):
        conn_headers.append(req.headers.get("connection", "").lower())
        payload = await req.json()
        action = payload["intent"]
        requests.append(action)
        ws = await live.get()
        for i, step in enumerate(["down", "move", "up"]):
            x, y = action.get("pixel_xy") or action["end_px" if i else "start_px"]
            await ws.send(
                json.dumps(
                    {
                        "type": "touch",
                        "action": step,
                        "pointer_id": 0,
                        "u": int(x),
                        "v": int(y),
                        "ts_ms": len(requests) * 1000 + i * 80,
                    }
                )
            )
        await live.put(ws)
        return {"status": "completed", "dry_run": False}

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    config = uvicorn.Config(
        api, host="127.0.0.1", port=port, log_level="error", timeout_keep_alive=0.15
    )
    server = uvicorn.Server(config)
    server_task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.02)
        async with websockets.serve(ws_handler, "127.0.0.1", 0) as ws_server:
            cfg.gateway.base_url = f"http://127.0.0.1:{port}"
            cfg.virtual_stage.ws_base_url = (
                f"ws://127.0.0.1:{ws_server.sockets[0].getsockname()[1]}"
            )
            with SessionStore(":memory:") as db:
                run = await run_probe(db, cfg, strat)
                assert len(db.strokes(run.run_id)) == 6
                assert len(requests) == 6
                assert conn_headers and all(h == "close" for h in conn_headers)
    finally:
        server.should_exit = True
        await server_task


@pytest.mark.parametrize("exc_cls", [httpx.ReadError, httpx.RemoteProtocolError])
async def test_gateway_client_retries_idempotent_status_get_but_never_retries_post(exc_cls):
    cfg = load_config(preset="virtual")
    slot = Slot.model_validate(SLOT)
    session = Session(
        run_id="r",
        account_id="phone_01",
        slot_id="phone_01",
        scene="swipe_deck",
        screen_w=1080,
        screen_h=2400,
    )
    get_calls = 0
    post_calls = 0

    async def http(req: httpx.Request) -> httpx.Response:
        nonlocal get_calls, post_calls
        assert req.headers.get("connection", "").lower() == "close"
        if req.url.path.endswith("/status"):
            get_calls += 1
            if get_calls == 1:
                raise exc_cls("dropped")
            return httpx.Response(200, json={"driver": "virtual", "state": "idle"})
        if req.url.path.endswith("/slots"):
            return httpx.Response(200, json={"slots": [SLOT], "trace_id": "t"})
        post_calls += 1
        raise exc_cls("dropped")

    async with httpx.AsyncClient(transport=httpx.MockTransport(http)) as client:
        gateway = GatewayClient(cfg, client)
        assert "phone_01" in await gateway.slots()
        assert get_calls == 2
        with pytest.raises(exc_cls):
            await gateway.submit(slot, session, Action("btn_like", 0.0, like=True), 101)
        assert post_calls == 1


async def test_gateway_client_never_retries_post_on_read_timeout():
    cfg = load_config(preset="virtual")
    slot = Slot.model_validate(SLOT)
    session = Session(
        run_id="r",
        account_id="phone_01",
        slot_id="phone_01",
        scene="swipe_deck",
        screen_w=1080,
        screen_h=2400,
    )
    post_calls = 0

    async def http(req: httpx.Request) -> httpx.Response:
        nonlocal post_calls
        post_calls += 1
        raise httpx.ReadTimeout("timed out")

    async with httpx.AsyncClient(transport=httpx.MockTransport(http)) as client:
        gateway = GatewayClient(cfg, client)
        with pytest.raises(httpx.ReadTimeout):
            await gateway.submit(slot, session, Action("btn_like", 0.0, like=True), 101)
        assert post_calls == 1
