from typing import Protocol

from ..attribution import EventBuffer


class TouchSource(Protocol):
    buffer: EventBuffer

    def ensure_connected(self) -> None: ...


def ws_url(base: str) -> str:
    return "ws" + base.rstrip("/")[4:]
