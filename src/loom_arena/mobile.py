"""LAN telemetry, five-round clock handshake and loopback-only remote control."""

import asyncio
import logging
import math
from contextlib import suppress
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import Field
from websockets.exceptions import ConnectionClosed

from .config import Config
from .console import Desk, ensure_weaver_standby, local_only
from .exams.registry import get_exam
from .models import now_ms
from .physical.clock_sync import CLOCK_ROUNDS, estimate_clock
from .physical.report import write_report
from .physical.runner import run_exam
from .physical.schemas import Data, Mode, RawTouchEvent
from .physical.sources.puppet_web import PuppetPhone
from .physical.sources.replay import nominal_slot
from .web import page

SlotId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Screen = Annotated[int, Field(ge=100, le=16384)]
CLOSED = (WebSocketDisconnect, RuntimeError, OSError, ConnectionClosed)


class Hello(Config):
    type: Literal["hello"]
    mode: Literal["mobile", "puppet", "cloth"]
    slot_id: SlotId
    width: Screen
    height: Screen
    dpr: float = Field(default=1, gt=0, le=16)
    run_id: str = Field(default="", max_length=128)


class Remote(Config):
    mode: Literal["mobile", "puppet", "cloth", "swipe", "chat"]
    run_id: str | None = None


class Start(Config):
    exam: str
    mode: Mode
    slot_id: SlotId = "phone_01"


class Counts(Config):
    cards: int = Field(ge=0)
    swipes: int = Field(ge=0)
    replies: int = Field(ge=0)
    interruptions: int = Field(ge=0)


class ScreenPoint(Config):
    pointer_id: int = 0
    action: Literal["down", "move", "up", "cancel"]
    x_px: float
    y_px: float
    ts_ms: float | None = None
    touch_major: float | None = None
    touch_minor: float | None = None
    pressure: float | None = None
    native: bool = False


class Device:
    def __init__(self, hello: Hello, phone: PuppetPhone):
        self.hello = hello
        self.phone = phone
        self.screen = phone.slot.screen_resolution
        self.counts: Data = {}
        self.step: Data = {}
        self.received: dict[int, float] = {}

    def status(self) -> Data:
        return {
            **self.hello.model_dump(exclude={"type"}),
            "counts": self.counts,
            "step": self.step,
            "rtt_ms": self.phone.clock.rtt_median_ms,
            "rounds": self.phone.clock.rounds,
        }

    def ingest(self, msg: Data) -> None:
        if msg.get("type") == "checklist" and self.hello.mode == "cloth":
            self.counts = Counts.model_validate(msg["counts"]).model_dump()
            return
        if self.hello.mode != "puppet" or msg.get("type") != "touch_batch":
            raise ValueError("手机只能上报采集数据")
        rows = msg["events"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 256:
            raise ValueError("触控包超限")
        if msg.get("trace", "") != self.phone.trace:
            return  # ignore delayed samples from the previous question
        w, h = self.screen
        sx, sy = w / self.hello.width, h / self.hello.height
        scale = math.sqrt(sx * sy)
        points = []
        for raw in rows:
            row = ScreenPoint.model_validate(raw)
            now = now_ms()
            t = row.ts_ms - self.phone.clock.offset_ms if row.ts_ms is not None else now
            if abs(t - now) > 10000:
                raise ValueError("触控时间超出同步窗口")
            if (
                row.ts_ms is None
                and row.action == "move"
                and t - self.received.get(row.pointer_id, 0) < 4
            ):
                continue
            self.received[row.pointer_id] = t
            major = row.touch_major * scale if row.touch_major else None
            minor = row.touch_minor * scale if row.touch_minor else None
            if major is not None and minor is not None and minor > major:
                major, minor = minor, major
            points.append(
                RawTouchEvent(
                    slot_id=self.hello.slot_id,
                    action=row.action,
                    pointer_id=row.pointer_id,
                    x_px=row.x_px * sx,
                    y_px=row.y_px * sy,
                    t_client_ms=row.ts_ms if row.ts_ms is not None else now,
                    t_host_ms=t,
                    touch_major=major,
                    touch_minor=minor,
                    pressure=row.pressure,
                    source="native_bridge" if row.native else "puppet_phone",
                )
            )
        self.phone.ingest(self.phone.trace, points)


async def synchronize(ws: WebSocket) -> Device:
    hello = Hello.model_validate(await ws.receive_json())
    rounds = []
    for seq in range(CLOCK_ROUNDS):
        a = now_ms()
        await ws.send_json({"type": "sync_ping", "seq": seq, "a": a})
        pong = await ws.receive_json()
        d = now_ms()
        if pong["type"] != "sync_pong" or pong["seq"] != seq:
            raise ValueError("时钟应答顺序错误")
        rounds.append((a, float(pong["b"]), float(pong["c"]), d))
    clock = estimate_clock(rounds)
    return Device(
        hello,
        PuppetPhone(nominal_slot(hello.slot_id, hello.width, hello.height), clock, ws.send_json),
    )


class Phones:
    def __init__(self, desk: Desk):
        self.desk = desk
        self.online: dict[str, Device] = {}

    async def channel(self, ws: WebSocket) -> None:
        await ws.accept()
        device = None
        try:
            device = await asyncio.wait_for(synchronize(ws), 10)
            slot = device.hello.slot_id
            if slot in self.online:
                await ws.close(1008, "槽位已占用，请切换槽号")
                return
            self.online[slot] = device
            await ws.send_json({**device.status(), "type": "sync_ready"})
            while True:
                device.ingest(await ws.receive_json())
        except CLOSED:
            pass
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            with suppress(*CLOSED):
                await ws.close(1008, "手机上报格式或时钟无效")
        finally:
            if device:
                device.phone.close()
                if self.online.get(device.hello.slot_id) is device:
                    self.online.pop(device.hello.slot_id)

    async def switch(self, slot: str, body: Remote) -> None:
        if self.desk.busy and self.desk.job.get("mode") == "physical":
            raise HTTPException(409, "体能考进行中")
        if body.run_id and self.desk.db.get_run(body.run_id).baseline_source != "recorded_human":
            raise ValueError("请选择真人标准卷")
        device = self.online[slot]
        try:
            await device.phone.send({"type": "switch_mode", **body.model_dump()})
        except CLOSED as exc:
            device.phone.close()
            if self.online.get(slot) is device:
                self.online.pop(slot, None)
            raise HTTPException(409, "手机连接已断开") from exc

    async def start(self, body: Start) -> Data:
        desk = self.desk
        async with desk.guard:
            if desk.busy:
                raise HTTPException(409, "已有考试正在进行")
            if get_exam(body.exam).kind != "physical":
                raise ValueError("请选择体能卷")
            if body.mode in ("puppet_phone", "virtual_stage"):
                await ensure_weaver_standby(desk.cfg)
            devices = {k: d for k, d in self.online.items() if d.hello.mode == "puppet"}
            if body.mode in ("puppet_phone", "human_mirror"):
                if body.slot_id not in devices:
                    raise ValueError("请先将目标手机切换到提线靶纸")
            else:
                devices = {}
            return desk.launch(
                self.run(body, devices),
                "physical",
                "正在检查槽位并准备题目",
                phase="preparing",
                exam=body.exam,
                execution=body.mode,
                events=[],
            )

    async def run(self, body: Start, devices: dict[str, Device]) -> None:
        desk = self.desk
        job = desk.job
        active: set[str] = set()

        async def notify(msg: Data) -> None:
            job["events"].append(msg)
            if msg["type"] == "step_prompt":
                job["phase"] = "running"
                job["current"] = msg
                job["detail"] = f"第 {msg['step']}/{msg['total']} 题 · {msg['label']}"
                key = msg["intent"]["phone_id"]
                if key in devices:
                    active.add(key)
                    devices[key].screen = tuple(msg["screen"])
                    devices[key].step = msg
            elif msg["step"] == msg["total"]:
                job.update(phase="grading", detail="正在汇总逐题测量结果")

        try:
            result = await run_exam(
                desk.cfg,
                get_exam(body.exam),
                body.mode,
                body.slot_id,
                phones={k: d.phone for k, d in devices.items()},
                notify=notify,
            )
            job.update(phase="grading", detail="正在保存测量记录与报告")
            await asyncio.to_thread(desk.db.save_exam, result)
            await asyncio.to_thread(
                write_report, result, desk.cfg.arena.artifacts_dir / result.run_id
            )
            desk.finish(run_id=result.run_id, verdict=result.overall_status)
        except Exception as exc:
            logging.getLogger(__name__).exception("体能考已中止")
            desk.finish(error=str(exc) or "等待手机响应超时，请重新开始")
        finally:
            for key in active:
                device = devices[key]
                device.step = {}
                device.phone.trace = ""
                with suppress(*CLOSED):
                    await device.phone.send(
                        {"type": "exam_end", "detail": job.get("error", "已交卷，请在电脑查看报告")}
                    )


def install_mobile(app: FastAPI, desk: Desk) -> Phones:
    phones = Phones(desk)
    api = APIRouter(prefix="/api/v1/console", dependencies=[Depends(local_only)])

    @app.get("/mobile")
    @app.get("/mobile/")
    @app.get("/mobile-assets/index.html")
    def landing() -> Response:
        return page("mobile/index.html")

    @app.get("/puppet/")
    @app.get("/puppet")
    @app.get("/mobile-assets/puppet.html")
    def puppet() -> Response:
        return page("puppet/index.html")

    @api.get("/phones")
    async def online() -> list[Data]:
        return [device.status() for device in phones.online.values()]

    api.post("/phones/{slot}/switch")(phones.switch)
    api.post("/physical", status_code=202)(phones.start)
    app.websocket("/ws/mobile")(phones.channel)
    app.include_router(api)
    return phones
