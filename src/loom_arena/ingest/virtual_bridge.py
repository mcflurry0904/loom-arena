"""只读订阅舞台。旧舞台缺少源时间时抑制同包的近零间隔运动帧。"""

import asyncio
import json
from collections.abc import AsyncIterable, AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from urllib.parse import quote

import httpx
import websockets
from pydantic import BaseModel, Field, PositiveInt, ValidationError
from websockets.exceptions import WebSocketException

from ..config import ArenaConfig
from ..models import Session, TouchPoint, now_ms
from ..storage import SessionStore
from .stroke_assembler import StrokeAssembler
from .virtual_scene_model import VirtualSceneModel


class Calibration(BaseModel):
    pixel: list[tuple[float, float]] = Field(min_length=4, max_length=4)
    physical_mm: list[tuple[float, float]] = Field(min_length=4, max_length=4)


class Slot(BaseModel):
    slot_id: str
    screen_resolution: tuple[PositiveInt, PositiveInt]
    calibration_points: Calibration
    safe_margin_mm: float

    @property
    def center(self) -> tuple[float, float]:
        pts = self.calibration_points.physical_mm
        return sum(x for x, y in pts) / 4, sum(y for x, y in pts) / 4


async def discover(config: ArenaConfig, client: httpx.AsyncClient) -> dict[str, Slot]:
    g = config.gateway
    try:
        response = await client.get(
            f"{g.base_url.rstrip('/')}/api/v1/racks/{g.rack_id}/slots",
            headers={"Connection": "close"},
        )
        rows = response.raise_for_status().json()["slots"]
    except httpx.HTTPError:
        response = await client.get(
            config.virtual_stage.http_base_url.rstrip("/") + "/api/slots",
            headers={"Connection": "close"},
        )
        rows = response.raise_for_status().json()
    return {s.slot_id: s for s in map(Slot.model_validate, rows)}


class VirtualStageBridge:
    def __init__(
        self,
        config: ArenaConfig,
        store: SessionStore,
        sessions: list[Session],
        *,
        track_receipts: bool = True,
    ):
        self.stage = config.virtual_stage
        self.store = store
        self.scenes = {s.slot_id: VirtualSceneModel(s) for s in sessions}
        self.assembler = StrokeAssembler()
        self.stroke_count = 0
        self.fallback_samples: dict[tuple[str, int], float] = {}
        # 主动探针每个动作都要等触控回执，旁路录制不发动作也不用等。
        self.received = {key: asyncio.Queue[str]() for key in self.scenes} if track_receipts else {}

    def consume(self, raw: str | bytes, slot_id: str | None = None) -> None:
        if isinstance(raw, bytes):
            return
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get("type") != (
                "touch" if slot_id else "mock_phone_touch"
            ):
                return
            slot = slot_id or data["slot_id"]
            scene = self.scenes[slot]
            stamp = data.get("ts_ms")
            if stamp is None:
                stamp = now_ms()
                key = (slot, data["pointer_id"])
                if data["action"] == "move" and stamp - self.fallback_samples.get(key, 0) < 4:
                    return
                self.fallback_samples[key] = stamp
            point = TouchPoint(
                session_id=scene.session.session_id,
                pointer_id=data["pointer_id"],
                ts_ms=stamp,
                action=data["action"],
                x_px=data["u"],
                y_px=data["v"],
            )
        except (KeyError, TypeError, ValidationError, json.JSONDecodeError):
            return
        stroke = self.assembler.feed(point, screen_w=scene.session.screen_w)
        if stroke:
            events = scene.handle(stroke)
            self.store.write([stroke], events)
            self.stroke_count += 1
            if slot in self.received:
                self.received[slot].put_nowait(stroke.stroke_id)

    async def _read(self, stream: AsyncIterable[str | bytes], slot: str | None) -> None:
        async for frame in stream:
            self.consume(frame, slot)
        raise ConnectionError("Virtual stage disconnected")

    @asynccontextmanager
    async def listen(self) -> AsyncIterator[None]:
        base = self.stage.ws_base_url.rstrip("/")
        async with AsyncExitStack() as stack:
            streams: dict[str | None, AsyncIterable[str | bytes]] = {}
            if self.stage.prefer_mock_phone_ws:
                try:
                    for sid in self.scenes:
                        url = f"{base}/ws/mock-phone/{quote(sid, safe='')}"
                        streams[sid] = await stack.enter_async_context(
                            websockets.connect(url, open_timeout=4)
                        )
                except (OSError, WebSocketException):
                    await stack.aclose()
                    streams.clear()
            if not streams:
                streams[None] = await stack.enter_async_context(
                    websockets.connect(base + "/ws/stage", open_timeout=4)
                )
            self.store.write(events=[scene.show(scene.shown) for scene in self.scenes.values()])
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(self._read(ws, slot)) for slot, ws in streams.items()]
                try:
                    yield
                finally:
                    for task in tasks:
                        task.cancel()
