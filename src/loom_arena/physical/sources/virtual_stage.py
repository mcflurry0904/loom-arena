"""Passive stage receiver. Subscribe to exactly one channel per exam."""

import asyncio
import json
import time
from collections.abc import AsyncIterable
from contextlib import AsyncExitStack
from urllib.parse import quote

import websockets
from websockets.exceptions import WebSocketException

from ...config import ArenaConfig
from ..attribution import EventBuffer
from ..schemas import Data, RawTouchEvent, Slot


class VirtualStage:
    def __init__(self, cfg: ArenaConfig, slots: dict[str, Slot]) -> None:
        self.cfg = cfg.virtual_stage
        self.slots = slots
        self.buffer = EventBuffer()
        self.stack = AsyncExitStack()
        self.task: asyncio.Task[None] | None = None
        self.fallback_count = 0
        self.last_sample: dict[tuple[str, int], float] = {}

    async def connect(self) -> None:
        prefix = self.cfg.ws_base_url.rstrip("/") + "/ws/"
        single = None
        if len(self.slots) == 1 and self.cfg.prefer_mock_phone_ws:
            single = next(iter(self.slots))
            try:
                url = prefix + "mock-phone/" + quote(single, safe="")
                stream = await self.stack.enter_async_context(
                    websockets.connect(url, open_timeout=4)
                )
            except (WebSocketException, OSError):
                single = None
        if single is None:
            # A relay needs the other slots' down events as well, to detect crosstalk.
            stream = await self.stack.enter_async_context(
                websockets.connect(prefix + "stage", open_timeout=4)
            )
        self.task = asyncio.create_task(self._read(stream, single))

    async def _read(self, stream: AsyncIterable[str | bytes], single: str | None) -> None:
        try:
            async for raw in stream:
                if isinstance(raw, bytes):
                    continue
                try:
                    msg = json.loads(raw)
                    if isinstance(msg, dict):
                        self._parse(msg, single)
                except (KeyError, TypeError, ValueError):
                    continue
        except (WebSocketException, OSError):
            return

    def _parse(self, msg: Data, single: str | None) -> None:
        if msg.get("type") != ("touch" if single else "mock_phone_touch"):
            return
        slot = msg.get("slot_id", single)
        if slot not in self.slots or (single and slot != single):
            return
        stamp = msg.get("ts_ms")
        if stamp is None:
            stamp = msg.get("timestamp_ms")
        fallback = stamp is None
        if stamp is None:
            self.fallback_count += 1
            stamp = time.time() * 1000
        point = RawTouchEvent(
            slot_id=slot,
            action=msg["action"],
            x_px=msg["u"],
            y_px=msg["v"],
            pointer_id=msg.get("pointer_id", 0),
            t_host_ms=stamp,
            t_client_ms=stamp,
            source="virtual_stage",
        )
        key = (slot, point.pointer_id)
        # Old stage builds lack capture times. A single TCP read may then expose
        # dozens of samples in a microsecond. Retain both contact boundaries, but
        # never treat such a burst as measured high-frequency motion.
        if (
            fallback
            and point.action == "move"
            and point.t_host_ms - self.last_sample.get(key, -1e10) < 4
        ):
            return
        self.last_sample[key] = point.t_host_ms
        self.buffer.push(point)

    def ensure_connected(self) -> None:
        if self.task is None or self.task.done():
            raise ConnectionError("虚拟舞台触控流未连接或已断开")

    async def disconnect(self) -> None:
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
        await self.stack.aclose()
