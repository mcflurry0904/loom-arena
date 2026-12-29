"""A synchronized, single-slot channel. Closing a phone cancels pending waits."""

import asyncio
from collections.abc import Awaitable, Callable

from ..attribution import EventBuffer
from ..schemas import ClockSyncResult, Data, RawTouchEvent, Slot

Notify = Callable[[Data], Awaitable[None]]


class PuppetPhone:
    def __init__(self, slot: Slot, clock: ClockSyncResult, send: Notify):
        self.slot = slot
        self.clock = clock
        self.send = send
        self.buffer = EventBuffer()
        self.trace = ""
        self.closed = False
        self._ready = asyncio.Event()
        self._ended = 0

    def ensure_connected(self) -> None:
        if self.closed or self.clock.rounds != 5:
            raise ConnectionError("手机已断开或未完成时钟同步")

    def close(self) -> None:
        self.closed = True
        self._ready.set()

    async def prompt(self, message: Data) -> None:
        self.ensure_connected()
        if message["mode"] == "human_mirror":
            self.buffer.pending.clear()
        self.trace = message["trace"]
        self._ended = 0
        self._ready.clear()
        await self.send(message)

    def ingest(self, trace: str, events: list[RawTouchEvent]) -> None:
        self.ensure_connected()
        if self.trace and trace != self.trace:
            raise ValueError("过期题号")
        if len(self.buffer.pending) + len(events) > 5000:
            raise ValueError("触控缓冲已满")
        for event in events:
            if event.slot_id != self.slot.slot_id:
                raise ValueError("槽位不匹配")
            self.buffer.push(event)
            if event.action in ("up", "cancel"):
                self._ended += 1
                self._ready.set()

    async def collect(self, count: int, timeout: float = 45) -> list[RawTouchEvent]:
        async with asyncio.timeout(timeout):
            while self._ended < count:
                self.ensure_connected()
                await self._ready.wait()
                self._ready.clear()
        self.ensure_connected()
        events = self.buffer.pending
        self.buffer = EventBuffer()
        self.trace = ""
        return events
