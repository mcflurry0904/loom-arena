"""托管考场和手机录制页。上报时只保存动作，评分交给后台。"""

import asyncio
import logging
import sqlite3
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import __version__
from .config import ArenaConfig, Config, Popup, load_config
from .console import install, local_only
from .exam_api import install_exams
from .ingest.stroke_assembler import StrokeAssembler
from .mobile import install_mobile
from .models import Batch, Run, Session, now_ms, uid
from .storage import SessionStore

WEB = Path(__file__).parent / "cloth_web"
WS_CLOSED = (WebSocketDisconnect, RuntimeError, OSError)
logger = logging.getLogger(__name__)


def open_console(url: str) -> bool:
    try:
        if webbrowser.open(url):
            return True
    except (webbrowser.Error, OSError):
        pass
    logger.warning("浏览器未能自动打开。请在本机浏览器访问 %s", url)
    return False


class Injection(Config):
    kind: Popup


def create_app(
    config: ArenaConfig | None = None,
    store: SessionStore | None = None,
    *,
    config_path: Path | None = None,
    open_browser: bool = False,
) -> FastAPI:
    cfg = config or load_config()
    db = store or SessionStore(cfg.arena.db_path)
    asm = StrokeAssembler()
    online: dict[str, WebSocket] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # 等服务可以接收连接再打开页面，端口冲突或启动失败时不打开其他服务。
        async def show_console() -> None:
            import httpx

            url = f"http://127.0.0.1:{cfg.arena.port}/"
            async with httpx.AsyncClient(trust_env=False, timeout=1) as client:
                for _ in range(30):
                    await asyncio.sleep(0.1)
                    try:
                        response = await client.get(url)
                        if response.is_success and "/console/arena.js" in response.text:
                            await asyncio.to_thread(open_console, url)
                            return
                    except httpx.HTTPError:
                        continue
                logger.warning("未能确认考场页面已就绪，请检查端口或手动打开 %s", url)

        browser_task = asyncio.create_task(show_console()) if open_browser else None
        try:
            yield
        finally:
            if browser_task:
                browser_task.cancel()
                with suppress(asyncio.CancelledError):
                    await browser_task
            await desk.close()
            if store is None:
                db.close()

    app = FastAPI(lifespan=lifespan)
    desk = install(app, cfg, db, online, config_path)
    app.state.phones = install_mobile(app, desk)
    install_exams(app, desk)
    app.state.store = db
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.arena.cors_allow_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(KeyError)
    async def missing(_: Request, error: KeyError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 404)

    @app.exception_handler(ValueError)
    @app.exception_handler(sqlite3.IntegrityError)
    async def conflict(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 409)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/v1/clock/ping")
    def clock() -> dict[str, float]:
        return {"server_ts_ms": now_ms()}

    @app.get("/api/v1/ingest/scene")
    def scene_settings() -> dict[str, Any]:
        return {"interference": cfg.cloth.interference.model_dump()}

    @app.get("/api/v1/cloth/config", dependencies=[Depends(local_only)])
    def settings() -> dict[str, Any]:
        return cfg.cloth.model_dump()

    @app.post("/api/v1/runs", dependencies=[Depends(local_only)])
    def run(body: Run) -> Run:
        return db.create_run(body)

    @app.get("/api/v1/runs", dependencies=[Depends(local_only)])
    def runs() -> list[dict[str, Any]]:
        return db.list_runs()

    @app.post("/api/v1/sessions")
    def register(body: Session) -> Session:
        if "role" in body.metadata:
            run = db.get_run(body.run_id)
            if body.metadata["role"] != run.role or run.baseline_source in {
                "sim_probe",
                "synthetic_reference",
            }:
                raise ValueError("Choose a web recording with a matching role")
        return db.create_session(body)

    @app.post("/api/v1/sessions/{session_id}/end")
    async def end(session_id: str) -> dict[str, Any]:
        def close_session() -> tuple[Session, int]:
            with asm.lock:
                return db.end_session(session_id), asm.flush(session_id)

        session, discarded = await asyncio.to_thread(close_session)
        ws = online.pop(session_id, None)
        if ws:
            with suppress(*WS_CLOSED):
                await ws.close()
        return {"session": session, "discarded": discarded}

    def ingest(batch: Batch, only: str | None = None) -> dict[str, int]:
        with asm.lock:
            ids = {p.session_id for p in batch.touch_points}
            ids.update(s.session_id for s in batch.strokes)
            ids.update(e.session_id for e in batch.ui_events)
            widths = {}
            for sid in ids:
                if only and sid != only:
                    raise ValueError("Session mismatch")
                session = db.get_session(sid)
                if session.ended_at_ms is not None:
                    raise ValueError("Session ended")
                widths[sid] = session.screen_w
            # 先试拼触控，等数据库整批写入成功才更新手指状态，失败重试不会丢掉按下点。
            trial = StrokeAssembler()
            trial.pending = asm.pending.copy()
            for key in {(p.session_id, p.pointer_id) for p in batch.touch_points}:
                if key in trial.pending:
                    trial.pending[key] = trial.pending[key].copy()
            strokes = list(batch.strokes)
            for p in batch.touch_points:
                if stroke := trial.feed(p, screen_w=widths[p.session_id]):
                    strokes.append(stroke)
            db.write(strokes, batch.ui_events)
            asm.pending = trial.pending
            return {"strokes": len(strokes), "ui_events": len(batch.ui_events)}

    @app.post("/api/v1/ingest/batch")
    async def batch(body: Batch) -> dict[str, int]:
        return await asyncio.to_thread(ingest, body)

    @app.websocket("/ws/cloth/{session_id}")
    async def channel(ws: WebSocket, session_id: str) -> None:
        try:
            session = await asyncio.to_thread(db.get_session, session_id)
            if session.ended_at_ms is not None:
                raise KeyError(session_id)
        except KeyError:
            with suppress(*WS_CLOSED):
                await ws.close(code=1008)
            return
        try:
            await ws.accept()
            online[session_id] = ws
            while True:
                frame = await ws.receive()
                if frame["type"] == "websocket.disconnect":
                    return
                raw = frame.get("text")
                if raw is None:
                    continue
                try:
                    payload = Batch.model_validate_json(raw)
                    counts = await asyncio.to_thread(ingest, payload, session_id)
                    await ws.send_json({"type": "ack", **counts})
                except (ValueError, KeyError, ValidationError, sqlite3.IntegrityError) as exc:
                    await ws.send_json({"type": "error", "detail": str(exc)})
        except WS_CLOSED:
            pass
        finally:
            if online.get(session_id) is ws:
                online.pop(session_id)

    @app.post("/api/v1/sessions/{session_id}/inject", dependencies=[Depends(local_only)])
    async def inject(session_id: str, body: Injection) -> dict[str, str]:
        ws = online.get(session_id)
        if ws is None:
            raise HTTPException(409, "Session offline")
        message = {"type": "interference.inject", "kind": body.kind, "interference_id": uid("pop")}
        try:
            await ws.send_json(message)
        except WS_CLOSED as exc:
            if online.get(session_id) is ws:
                online.pop(session_id)
            raise HTTPException(409, "Session offline") from exc
        return message

    @app.get("/sdk/arena-bridge.js")
    def sdk() -> FileResponse:
        return FileResponse(WEB / "arena-bridge.js", media_type="text/javascript")

    @app.get("/cloth")
    @app.get("/cloth/")
    @app.get("/cloth/swipe")
    @app.get("/cloth/chat")
    def cloth(request: Request) -> Response:
        if cfg.cloth.external_origin:
            query = f"?{request.url.query}" if request.url.query else ""
            return RedirectResponse(
                cfg.cloth.external_origin.rstrip("/") + request.url.path + query
            )
        page = request.url.path.rstrip("/").split("/")[-1]
        return FileResponse(WEB / ("index.html" if page == "cloth" else page + ".html"))

    app.mount("/cloth", StaticFiles(directory=WEB))
    return app
