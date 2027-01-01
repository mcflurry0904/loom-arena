import asyncio
from collections.abc import Callable

import httpx
import numpy as np

from ..config import ArenaConfig, Strategy
from ..ingest.virtual_bridge import VirtualStageBridge
from ..models import Run, Session, uid
from ..storage import SessionStore
from .gateway_client import GatewayClient
from .local_sim import simulate
from .strategies import Planner, scenes, schedule


async def gateway_probe(
    store: SessionStore,
    cfg: ArenaConfig,
    strategy: Strategy,
    run: Run,
    client: httpx.AsyncClient,
    *,
    ready: Callable[[], None] | None = None,
) -> None:
    gateway = GatewayClient(cfg, client)
    slots = await gateway.slots()
    missing = set(cfg.probe.slots) - slots.keys()
    if missing:
        raise ValueError(
            f"Missing slots {sorted(missing)}. Use virtual-loom serve --preset matrix_8"
        )
    sessions = []
    rng = np.random.default_rng(strategy.seed)
    planner = Planner(strategy, rng)
    for slot, scene in scenes(cfg.probe).items():
        w, h = slots[slot].screen_resolution
        sessions.append(
            store.create_session(
                Session(
                    run_id=run.run_id,
                    account_id=slot,
                    slot_id=slot,
                    scene=scene,
                    screen_w=w,
                    screen_h=h,
                    device_kind="virtual_stage",
                    slot_pos_mm=slots[slot].center,
                )
            )
        )
    bridge = VirtualStageBridge(cfg, store, sessions)
    last = None
    try:
        async with bridge.listen():
            if ready:
                ready()
            for i, slot in enumerate(schedule(cfg.probe, strategy, rng)):
                model = bridge.scenes[slot]
                action = planner.choose(model, last is not None and last != slot)
                if last:
                    await asyncio.sleep(action.wait_ms / 1000)
                last = slot
                await gateway.submit(
                    slots[slot],
                    model.session,
                    action,
                    strategy.seed + i,
                    strategy.kinematics_sim.swipe_duration_ms_range,
                )
                await asyncio.wait_for(bridge.received[slot].get(), cfg.gateway.timeout_sec)
    finally:
        for session in sessions:
            store.end_session(session.session_id)


async def run_probe(
    store: SessionStore,
    cfg: ArenaConfig,
    strategy: Strategy,
    transport: httpx.AsyncBaseTransport | None = None,
    *,
    run_id: str | None = None,
    name: str | None = None,
    ready: Callable[[], None] | None = None,
) -> Run:
    local = cfg.probe.mode == "sim_local"
    run = store.create_run(
        Run(
            run_id=run_id or uid("run"),
            name=name or strategy.name,
            role="loom_candidate",
            strategy_name=strategy.name,
            baseline_source="sim_probe" if local else "gateway_probe",
            metadata={"plan": cfg.probe.model_dump(), "strategy": strategy.model_dump()},
        )
    )
    if local:
        await asyncio.to_thread(simulate, store, cfg, strategy, run)
    else:
        timeout = httpx.Timeout(
            cfg.gateway.timeout_sec, connect=min(5.0, cfg.gateway.timeout_sec)
        )
        async with httpx.AsyncClient(
            timeout=timeout,
            trust_env=False,
            limits=httpx.Limits(max_keepalive_connections=0),
            headers={"Connection": "close"},
            transport=transport,
        ) as client:
            await gateway_probe(store, cfg, strategy, run, client, ready=ready)
    return run
