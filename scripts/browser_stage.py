"""浏览器验收用的只读舞台。仅在临时考场的配置里启用，合成触点不能用于实测。"""

import asyncio
import socket
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from math import cos, pi, sin
from threading import Event, Thread

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect


@dataclass
class Stage:
    config: dict[str, dict[str, str]]
    online: Event = field(default_factory=Event)


@contextmanager
def stage() -> Iterator[Stage]:
    """默认离线，online.set() 后可发现两台虚拟手机。网关也指向这里，无控制接口。"""
    app = FastAPI()
    slots = [
        {
            "slot_id": f"phone_{i + 1:02}",
            "screen_resolution": [390, 844],
            "safe_margin_mm": 2,
            "calibration_points": {
                "pixel": [[0, 0], [390, 0], [390, 844], [0, 844]],
                "physical_mm": [[x, 0], [x + 72, 0], [x + 72, 160], [x, 160]],
            },
        }
        for i, x in enumerate((0, 100))
    ]

    @app.get("/api/slots")
    async def layout():
        return slots if mock.online.is_set() else []

    @app.websocket("/ws/mock-phone/{slot_id}")
    async def stream(ws: WebSocket, slot_id: str) -> None:
        if not mock.online.is_set() or slot_id not in {s["slot_id"] for s in slots}:
            await ws.close()
            return
        await ws.accept()
        # 两路在同一窗口内有重叠，使用舞台源时间，不靠网络包的到达间隔计时。
        delay = 0.05 if slot_id == "phone_02" else 0.0
        start, epoch = time.monotonic() + delay, time.time() + delay
        try:
            for swipe in range(20):
                for i in range(11):
                    t = i / 10
                    offset = swipe * 0.20 + t * (0.14 + 0.01 * (swipe % 4))
                    await asyncio.sleep(max(0.0, start + offset - time.monotonic()))
                    if not mock.online.is_set():
                        await ws.close()
                        return
                    await ws.send_json(
                        {
                            "type": "touch",
                            "action": "down" if i == 0 else "up" if i == 10 else "move",
                            "pointer_id": 0,
                            "ts_ms": (epoch + offset) * 1000,
                            "u": 195 + (-1) ** swipe * 120 * cos(pi * t),
                            "v": 360 + (6 + swipe % 5) * sin(pi * t),
                        }
                    )
            # 旁路会在计时结束或用户提前交卷时主动退订。
            await ws.receive()
        except WebSocketDisconnect:
            pass

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        host = f"127.0.0.1:{listener.getsockname()[1]}"
        mock = Stage(
            {
                "gateway": {"base_url": f"http://{host}"},
                "virtual_stage": {
                    "http_base_url": f"http://{host}",
                    "ws_base_url": f"ws://{host}",
                },
            }
        )
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() >= deadline:
                    raise RuntimeError("验收舞台未能启动")
                time.sleep(0.02)
            yield mock
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive(), "验收舞台未能关闭"
