"""旁路录制只读舞台。所有槽位订阅成功后才开始倒计时。"""

import asyncio
from collections.abc import Callable
from contextlib import ExitStack, suppress

import typer

from ..config import ArenaConfig
from ..models import Run, Session
from ..storage import SessionStore


async def record(
    db: SessionStore,
    cfg: ArenaConfig,
    run: Run,
    duration: float,
    slots: str | None,
    ready: Callable[[], None] | None = None,
    stop: asyncio.Event | None = None,
    *,
    weaver_port: int | None = None,
    verifying: Callable[[], None] | None = None,
) -> int:
    import httpx

    from ..red_probe.strategies import scenes
    from .virtual_bridge import VirtualStageBridge, discover

    timeout = httpx.Timeout(cfg.gateway.timeout_sec, connect=min(5.0, cfg.gateway.timeout_sec))
    async with httpx.AsyncClient(
        timeout=timeout,
        trust_env=False,
        limits=httpx.Limits(max_keepalive_connections=0),
        headers={"Connection": "close"},
    ) as client:
        layout = await discover(cfg, client)
    selected = list(layout) if slots is None else [s.strip() for s in slots.split(",")]
    if not selected or not all(selected) or len(set(selected)) != len(selected):
        raise typer.BadParameter("Expected one or more unique slot IDs", param_hint="--slots")
    missing = set(selected) - layout.keys()
    if missing:
        raise typer.BadParameter(f"Unknown slots: {sorted(missing)}", param_hint="--slots")

    projection = scenes(cfg.probe.model_copy(update={"slots": selected}))
    run.metadata["capture"] = {"duration_sec": duration, "scenes": projection}
    sessions = [
        Session(
            run_id=run.run_id,
            account_id=sid,
            slot_id=sid,
            scene=scene,
            device_kind="virtual_stage",
            screen_w=layout[sid].screen_resolution[0],
            screen_h=layout[sid].screen_resolution[1],
            slot_pos_mm=layout[sid].center,
        )
        for sid, scene in projection.items()
    ]
    bridge = VirtualStageBridge(cfg, db, sessions, track_receipts=False)
    db.create_run(run)
    with ExitStack() as opened:
        for session in sessions:
            db.create_session(session)
            opened.callback(db.end_session, session.session_id)
        try:
            async with bridge.listen():
                if ready:
                    ready()
                else:
                    typer.echo(
                        f"{run.run_id}  recording {', '.join(selected)} for {duration:g}s (Ctrl+C to save)"
                    )
                if stop is None:
                    await asyncio.sleep(duration)
                else:
                    with suppress(TimeoutError):
                        await asyncio.wait_for(stop.wait(), duration)
        except (asyncio.CancelledError, KeyboardInterrupt):
            if ready:
                raise
            # 命令行收到 Ctrl+C 时，保留已经抬手的动作，逐个结束会话。
            typer.echo("Interrupted, saving completed strokes.")
    if weaver_port:
        from .weaver import verify_capture

        if verifying:
            verifying()
        # Unavailable or incomplete evidence leaves the capture at virtual grade.
        with suppress(httpx.HTTPError, OSError, KeyError, ValueError, TypeError, AttributeError):
            await verify_capture(db, run.run_id, weaver_port)
    return bridge.stroke_count
