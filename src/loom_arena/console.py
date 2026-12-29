"""电脑端考场。只在本机管理考卷，手机继续使用原有录制接口。"""

import asyncio
import io
import logging
import socket
from contextlib import suppress
from importlib import import_module
from ipaddress import IPv4Address
from pathlib import Path
from time import monotonic
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

import httpx
import segno
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import HTMLResponse, Response
from pydantic import Field, StringConstraints

from .config import ArenaConfig, Config, load_strategy
from .engine.health import valid_swipes
from .exams.registry import apply_scenario
from .ingest.capture import record
from .models import ArenaReport, Id, Run, uid
from .storage import SessionStore
from .web import page

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
LOCAL = {"127.0.0.1", "::1", "localhost"}


class Edit(Config):
    name: Name | None = None
    make_default: bool = False


class Exam(Config):
    mode: Literal["capture", "gateway", "sim_local", "analyze", "diff", "demo"]
    baseline: Id | None = None
    candidate: Id | None = None
    previous: Id | None = None
    name: Name | None = None
    exam_id: Literal["", "feed_scroll_audit", "chat_typing_audit", "matrix_anti_mutex"] = ""
    weaver_port: int | None = Field(default=None, ge=1, le=65535)
    duration: int = Field(default=60, ge=1, le=3600)
    actions: int = Field(default=24, ge=1, le=500)
    strategy: Literal["naive_round_robin", "burst_randomized"] = "naive_round_robin"


def local_only(request: Request) -> None:
    # 录制接口允许外部页面跨域上报。管理接口单独检查连接来源、Host 和浏览器源。
    origin = request.headers.get("origin")
    if (
        not request.client
        or request.client.host not in LOCAL
        or request.url.hostname not in LOCAL
        or (origin and origin != f"{request.url.scheme}://{request.url.netloc}")
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        raise HTTPException(403, "请在服务所在电脑用 127.0.0.1 打开控制台。")


def phone_hosts(bind: str) -> list[str]:
    if bind in LOCAL:
        return []
    if bind != "0.0.0.0":
        return [bind]
    try:
        addresses = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    ips = {IPv4Address(str(item[4][0])) for item in addresses}
    return [
        str(ip)
        for ip in sorted(ips, key=lambda addr: (not str(addr).startswith("192.168."), addr))
        if ip.is_private and not ip.is_loopback and not ip.is_link_local and not ip.is_unspecified
    ]


async def environment(cfg: ArenaConfig) -> dict[str, Any]:
    gateway = cfg.gateway
    async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:

        async def read(url: str) -> Any:
            try:
                return (await client.get(url)).raise_for_status().json()
            except (httpx.HTTPError, ValueError):
                return None

        stage, rack = await asyncio.gather(
            read(cfg.virtual_stage.http_base_url.rstrip("/") + "/api/slots"),
            read(f"{gateway.base_url.rstrip('/')}/api/v1/racks/{gateway.rack_id}/status"),
        )
    slots = (
        [s["slot_id"] for s in stage if isinstance(s, dict) and s.get("slot_id")]
        if isinstance(stage, list)
        else []
    )
    status = "offline"
    if isinstance(rack, dict) and "driver" in rack:
        status = (
            "nonvirtual"
            if rack["driver"] != "virtual"
            else ("ready" if rack.get("state") == "idle" else "busy")
        )
    result: dict[str, Any] = {"stage": slots, "gateway": status}
    if isinstance(rack, dict) and rack.get("driver") == "hardware":
        # 只读指示灯。实际派发仍由 GatewayClient 重新检查状态、槽位和警报。
        result["hardware_ready"] = (
            rack.get("rack_id", gateway.rack_id) == gateway.rack_id
            and rack.get("state") == "idle"
            and rack.get("z_is_down") is False
            and not rack.get("active_trace_id")
            and not rack.get("read_only")
            and not rack.get("readonly")
        )
    return result


class Desk:
    """一台考场同时只跑一次考试。刷新网页仍可接回任务，阅卷不阻塞手机上报。"""

    def __init__(self, cfg: ArenaConfig, db: SessionStore, path: Path | None):
        self.cfg = cfg
        self.db = db
        self.path = path
        self.task: asyncio.Task[None] | None = None
        self.stop = asyncio.Event()
        self.job: dict[str, Any] = {}
        self.guard = asyncio.Lock()

    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    async def close(self) -> None:
        self.stop.set()
        if self.task:
            # 服务关闭时停止继续发动作。已经开始的本地写库和评分要等它们完成。
            if self.job["mode"] in {"physical", "gateway"} and self.job["phase"] != "grading":
                self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task

    def validate(self, exam: Exam) -> None:
        if exam.mode == "demo":
            return
        if not exam.baseline:
            raise ValueError("请先选一份标准卷。")
        self.db.check_reference(exam.baseline, human_only=exam.mode in ("capture", "gateway"))
        if exam.mode in ("analyze", "diff"):
            if exam.mode == "diff" and exam.previous == exam.candidate:
                raise ValueError("请选两份不同的机器考卷。")
            ids = [exam.candidate, exam.previous] if exam.mode == "diff" else [exam.candidate]
            for rid in ids:
                if not rid or self.db.get_run(rid).role != "loom_candidate":
                    raise ValueError("待测位置只能放机器考卷。")

    async def start(self, exam: Exam) -> dict[str, Any]:
        async with self.guard:
            if self.busy:
                raise HTTPException(409, "已有考试在进行，请等它结束。")
            await asyncio.to_thread(self.validate, exam)
            self.stop = asyncio.Event()
            self.job = {
                "id": uid("job"),
                "mode": exam.mode,
                "phase": "preparing",
                "baseline": exam.baseline,
                "candidate": exam.candidate,
                "previous": exam.previous if exam.mode == "diff" else None,
                "duration": exam.duration if exam.mode == "capture" else None,
                "target": exam.actions if exam.mode in ("sim_local", "gateway") else None,
            }
            self.task = asyncio.create_task(self.execute(exam))
            return self.job.copy()

    async def execute(self, exam: Exam) -> None:
        job = self.job
        try:
            # 首次导入科学计算库可能耗时数秒，期间手机仍应能上传动作。
            if exam.mode in {"demo", "sim_local", "gateway", "capture"}:
                await asyncio.to_thread(import_module, ".red_probe.runner", __package__)
            if exam.mode == "demo":
                from .engine.baseline import synthetic_reference

                ref = await asyncio.to_thread(
                    synthetic_reference, self.db, self.cfg.analysis.random_seed
                )
                job["baseline"] = ref.run_id
                job["target"] = 80
                await self.probe(exam, "naive_round_robin", "示例 · 顺序轮换")
                job["previous"] = job["candidate"]
                await self.probe(exam, "burst_randomized", "示例 · 分段轮换")
            elif exam.mode == "capture":
                capture_cfg = self.cfg.model_copy(deep=True)
                apply_scenario(capture_cfg, exam.exam_id)
                run = Run(
                    name=exam.name or "旁路录制",
                    role="loom_candidate",
                    baseline_source="gateway_probe",
                )
                job["candidate"] = run.run_id
                await record(
                    self.db,
                    capture_cfg,
                    run,
                    exam.duration,
                    None,
                    lambda: job.update(phase="running", start=monotonic()),
                    self.stop,
                    weaver_port=exam.weaver_port,
                )
            elif exam.mode in ("sim_local", "gateway"):
                await self.probe(
                    exam,
                    exam.strategy,
                    exam.name
                    or ("顺序轮换" if exam.strategy == "naive_round_robin" else "分段轮换"),
                )
            job["phase"] = "grading"
            for rid in (job["previous"], job["candidate"]):
                if rid:
                    await asyncio.to_thread(self.grade, job["baseline"], rid, exam.exam_id)
            job["phase"] = "done"
        except Exception:
            logging.getLogger(__name__).exception("考场任务未完成")
            job["error"] = (
                "阅卷出错。录制仍在考卷库，请检查记录后重新分析。"
                if job["phase"] == "grading"
                else "没有收到预期的触控。请检查舞台、槽位配置和网络，已录动作会保留。"
                if exam.mode == "capture"
                else "请确认网关连接空闲的虚拟机柜，舞台包含配置的全部槽位，且没有其他程序在操作。"
                if exam.mode == "gateway"
                else "模拟未完成，请检查策略文件和数据库是否可用。"
            )
            job["phase"] = "failed"

    async def probe(self, exam: Exam, strategy: str, name: str) -> None:
        from .red_probe.runner import run_probe

        cfg = self.cfg.model_copy(deep=True)
        apply_scenario(cfg, exam.exam_id)
        cfg.probe.mode = "gateway" if exam.mode == "gateway" else "sim_local"
        cfg.probe.actions_per_slot = self.job["target"]
        if exam.mode == "demo":
            cfg.probe.slots = [f"phone_{i:02}" for i in range(1, 9)]
        rid = uid("run")
        self.job.update(candidate=rid, phase="running", start=monotonic())
        await run_probe(self.db, cfg, load_strategy(strategy, self.path), run_id=rid, name=name)

    def grade(self, baseline: str, candidate: str, exam_id: str = "") -> None:
        from .engine.analyzer import analyze

        self.db.remember(analyze(self.db, baseline, candidate, self.cfg.analysis, exam_id))


def install(
    app: FastAPI,
    cfg: ArenaConfig,
    db: SessionStore,
    online: dict[str, WebSocket],
    path: Path | None,
) -> Desk:
    desk = Desk(cfg, db, path)
    api = APIRouter(prefix="/api/v1/console", dependencies=[Depends(local_only)])

    @app.get("/", dependencies=[Depends(local_only)])
    @app.get("/console/index.html", dependencies=[Depends(local_only)])
    def home() -> Response:
        return page("index.html")

    @api.get("/library")
    async def library() -> dict[str, Any]:
        result = await asyncio.to_thread(db.library, set(online))
        rid = result["default"]
        if rid:
            result["valid_swipes"] = await asyncio.to_thread(valid_swipes, db, rid)
        return result

    @api.get("/environment")
    async def check() -> dict[str, Any]:
        return await environment(cfg)

    @api.get("/settings")
    def settings() -> dict[str, Any]:
        return {
            "hosts": phone_hosts(cfg.arena.host),
            "port": cfg.arena.port,
            "local_only": cfg.arena.host in LOCAL,
            "slots": cfg.probe.slots,
            "actions": cfg.probe.actions_per_slot,
            "mode": cfg.probe.mode,
            "thresholds": cfg.analysis.verdict_thresholds.model_dump(),
        }

    @api.get("/qr")
    def qr(host: str, run_id: str | None = None) -> Response:
        if host not in ["127.0.0.1", *phone_hosts(cfg.arena.host)] or (
            run_id and db.get_run(run_id).baseline_source != "recorded_human"
        ):
            raise HTTPException(400, "请选择当前电脑的局域网地址和真人卷。")
        link = f"http://{host}:{cfg.arena.port}/mobile"
        if run_id:
            link += "?" + urlencode({"run_id": run_id})
        data = io.BytesIO()
        segno.make_qr(link).save(data, kind="png", scale=6, dark="#111827", light="#fff")
        return Response(data.getvalue(), media_type="image/png")

    @api.get("/activity")
    async def activity(run_id: str) -> dict[str, Any]:
        await asyncio.to_thread(db.get_run, run_id)
        data = await asyncio.to_thread(db.activity, run_id, set(online))
        data["valid_swipes"] = await asyncio.to_thread(valid_swipes, db, run_id)
        return data

    @api.patch("/runs/{rid}")
    async def edit(rid: str, body: Edit) -> None:
        async with desk.guard:
            await asyncio.to_thread(db.edit_run, rid, body.name, body.make_default)

    @api.delete("/runs/{rid}")
    async def delete(rid: str) -> None:
        async with desk.guard:
            await asyncio.to_thread(db.get_run, rid)
            if desk.busy or (await asyncio.to_thread(db.activity, rid, set(online)))["online"]:
                raise HTTPException(409, "请先结束录制或考试，再删除考卷。")
            await asyncio.to_thread(db.delete_run, rid)

    @api.post("/jobs", status_code=202)
    async def start(body: Exam) -> dict[str, Any]:
        return await desk.start(body)

    @api.get("/jobs")
    async def progress() -> dict[str, Any]:
        job = desk.job.copy()
        if job.get("candidate"):
            job.update(await asyncio.to_thread(db.activity, job["candidate"], set()))
        if "start" in job:
            job["elapsed"] = round(monotonic() - job.pop("start"), 2)
        return job

    @api.post("/jobs/{job_id}/stop")
    async def stop(job_id: str) -> None:
        if desk.job.get("id") != job_id or not desk.busy or desk.job["mode"] != "capture":
            raise HTTPException(409, "这次录制已经结束。")
        desk.stop.set()

    def result(candidate: str, baseline: str) -> ArenaReport:
        return db.result(candidate, baseline)

    @api.get("/lessons", response_class=HTMLResponse)
    def lessons() -> str:
        from .report.html_writer import classroom

        return classroom()

    @api.get("/report", response_class=HTMLResponse)
    def report(
        candidate: str, baseline: str, previous: str | None = None, download: bool = False
    ) -> HTMLResponse:
        from .report.diff import diff_html
        from .report.html_writer import report_html

        current = result(candidate, baseline)
        html = diff_html(result(previous, baseline), current) if previous else report_html(current)
        headers = {"Cache-Control": "no-store"}
        if download:
            name = "arena_diff" if previous else "arena_report"
            headers["Content-Disposition"] = f'attachment; filename="{name}.html"'
        return HTMLResponse(html, headers=headers)

    @api.get("/report.json")
    def report_json(candidate: str, baseline: str) -> ArenaReport:
        return result(candidate, baseline)

    app.include_router(api)
    return desk
