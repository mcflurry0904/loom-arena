"""Serial production actions. Never retry an ambiguous POST, reset a rack or home it."""

import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterable
from contextlib import AsyncExitStack
from math import ceil, dist, floor, isfinite
from types import TracebackType
from typing import Self

import httpx
import websockets
from websockets.exceptions import WebSocketException

from ..config import ArenaConfig
from .projection import Projection
from .schemas import Data, GatewayReceipt, Point, Slot
from .sources.base import ws_url


def swipe_duration(slot: Slot, start: Point, end: Point, requested_ms: float) -> int:
    """Bound explicit human_default motion time in the calibrated plane."""
    projection = Projection(slot)
    length = dist(projection.pixel_to_mm(start), projection.pixel_to_mm(end))
    # Each endpoint can move 2.5 mm. Bound the Bézier arc by its control polygon
    # (control offsets <= .15 L, abscissas .25–.40 and .60–.75). Tremor can
    # displace each sample by at most hypot(.13,.032)*1.60 < .215 mm.
    # At most 80 segments, start + end dwell 10–28 ms. Rates are mm/min.
    longest = 1.084 * (length + 5) + 80 * 2 * 0.215
    shortest = length - 5
    fast = ceil(28 + longest * 60_000 / 15_000)
    # 25 ms engage delay plus 25 ms reserve for rounding inside the 1500 ms budget.
    slow = min(1450, floor(10 + shortest * 60_000 / 1200))
    if fast > slow or not isfinite(requested_ms):
        raise ValueError(f"{slot.slot_id} 滑动 {length:.2f} mm 无安全时长，请调整端点")
    # Leave headroom for the velocity peak on shorter paths. On long diagonals
    # the gateway itself redistributes the time per segment under the feed cap.
    return min(slow, max(fast, ceil(9.4 * length), round(requested_ms)))


class GatewayClient:
    def __init__(
        self, cfg: ArenaConfig, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        g = cfg.gateway
        self.rack = g.rack_id
        self.base = f"{g.base_url.rstrip('/')}/api/v1/racks/{self.rack}/"
        self.url = f"{ws_url(g.base_url)}/ws/v1/racks/{self.rack}/events"
        self.timeout = g.timeout_sec
        self.transport = transport
        self.stack = AsyncExitStack()
        self.events: dict[str, list[Data]] = defaultdict(list)
        self.alarms: list[Data] = []
        self.warning = ""
        self.ready = False
        self.sent: set[str] = set()

    async def __aenter__(self) -> Self:
        try:
            stream = await self.stack.enter_async_context(
                websockets.connect(self.url, open_timeout=self.timeout)
            )
        except (OSError, WebSocketException) as exc:
            raise ConnectionError(f"无法订阅网关报警事件，已停止发考。{exc}") from exc
        timeout = httpx.Timeout(self.timeout, connect=min(5.0, self.timeout))
        self.http = await self.stack.enter_async_context(
            httpx.AsyncClient(
                base_url=self.base,
                timeout=timeout,
                trust_env=False,
                limits=httpx.Limits(max_keepalive_connections=0),
                headers={"Connection": "close"},
                transport=self.transport,
            )
        )
        self.reader = asyncio.create_task(self._read(stream))
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.ready = False
        self.reader.cancel()
        await asyncio.gather(self.reader, return_exceptions=True)
        await self.stack.aclose()

    async def _read(self, stream: AsyncIterable[str | bytes]) -> None:
        try:
            async for raw in stream:
                event = json.loads(raw)
                if event["type"] == "hardware.alarm":
                    self.alarms.append(event)
                if event.get("trace_id") in self.sent:
                    self.events[event["trace_id"]].append(event)
        except (WebSocketException, OSError, KeyError, TypeError, ValueError):
            self.warning = "网关事件流中断或格式错误"
        else:
            self.warning = "网关事件流已关闭"

    def _check_alarms(self) -> None:
        if self.alarms or self.warning:
            raise RuntimeError(self.warning or "网关硬件报警，已停止派发")

    async def preflight(self, mode: str) -> tuple[Data, dict[str, Slot]]:
        self.ready = False
        expected = {"virtual_stage": "virtual", "puppet_phone": "hardware"}.get(mode)
        status = (await self.http.get("status")).raise_for_status().json()
        if (
            not expected
            or status.get("driver") != expected
            or status.get("rack_id", self.rack) != self.rack
            or status.get("state") != "idle"
            or status.get("z_is_down") is not False
            or status.get("active_trace_id")
            or status.get("read_only")
            or status.get("readonly")
        ):
            raise RuntimeError(f"需要空闲、已抬笔且可执行的 {expected} 机柜。未复位或下发动作")
        rows = (await self.http.get("slots")).raise_for_status().json()["slots"]
        slots = {slot.slot_id: slot for slot in map(Slot.model_validate, rows)}
        if not slots or "" in slots or len(slots) != len(rows):
            raise ValueError("网关未挂载槽位或槽号冲突")
        self._check_alarms()
        self.ready = True
        return status, slots

    async def action(self, trace: str, intent: Data) -> Data:
        self._check_alarms()
        if not self.ready or not trace or trace in self.sent:
            raise RuntimeError("网关尚未通过预检，或 trace 重复")
        self.sent.add(trace)
        response = await self.http.post(
            "actions",
            headers={"X-Loom-Trace-Id": trace},
            json={
                "intent": intent,
                "options": {"profile": "human_default", "include_plan": True, "dry_run": False},
            },
        )
        if response.is_error:
            try:
                body = response.json()
            except ValueError:
                body = response.text[:500]
            return {
                "status": "rejected" if response.status_code in (400, 422) else "error",
                "error": {"http_status": response.status_code, "body": body},
            }
        data: Data = response.raise_for_status().json()
        receipt = GatewayReceipt.model_validate(data)
        if (
            receipt.trace_id != trace
            or data.get("rack_id", self.rack) != self.rack
            or data.get("dry_run") is not False
            or receipt.execution.get("z_is_down") is not False
        ):
            raise ValueError("网关回执与动作不符，或压头未抬起")
        return data
