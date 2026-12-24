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
            report = analyze(db, b.run_id, r.run_id, cfg.analysis)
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
