"""电脑端考场。只在本机管理考卷，手机继续使用原有录制接口。"""

import asyncio
import io
import logging
import socket
from collections.abc import Callable, Coroutine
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
from websockets.exceptions import WebSocketException

from .config import ArenaConfig, Config, load_strategy
from .engine.health import valid_swipes
from .exams.models import AuditReport
from .exams.registry import apply_scenario
from .ingest.capture import record
from .models import ArenaReport, Id, Run, uid
from .storage import SessionStore
from .web import page

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
LOCAL = {"127.0.0.1", "::1", "localhost"}


def _leaf_exceptions(exc: BaseException) -> list[BaseException]:
    if isinstance(exc, BaseExceptionGroup):
        leaves: list[BaseException] = []
        for sub in exc.exceptions:
            leaves.extend(_leaf_exceptions(sub))
        return leaves
    return [exc]


def _exception_summary(exc: BaseException) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        try:
            body = exc.response.json()
        except ValueError:
            body = None
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                err_code = str(err.get("code") or "").strip()
                err_msg = str(err.get("message") or "").strip()
                detail = ": ".join(part for part in (err_code, err_msg) if part)
                if detail:
                    return f"HTTPStatusError {code} ({detail[:160]})"
            elif body.get("detail"):
                return f"HTTPStatusError {code} ({str(body['detail'])[:160]})"
        return f"HTTPStatusError {code}"
    name = type(exc).__name__
    detail = str(exc).strip()
    return f"{name}: {detail[:160]}" if detail else name


def _format_job_error(mode: str, phase: str, exc: Exception) -> str:
    root = _leaf_exceptions(exc)[0]
    summary = _exception_summary(root)
    if mode == "self-audit":
        return "自检未完成，请检查本机存储与报告目录。"
    if phase == "grading":
        return f"阅卷出错。录制仍在考卷库，请检查记录后重新分析（{summary}）。"
    if mode == "capture":
        return f"旁路录制未完成，请检查舞台、槽位配置和网络，已录动作会保留（{summary}）。"
    if mode != "gateway":
        return f"模拟未完成，请检查策略文件和数据库是否可用（{summary}）。"
    if phase == "preparing":
        if isinstance(root, ValueError) and "Expected an idle virtual rack" in str(root):
            return (
                "启动前校验失败：网关当前不是空闲的虚拟机柜，"
                f"请确认机柜为 virtual 且处于 idle 状态（{summary}）。"
            )
        if isinstance(root, ValueError) and "Missing slots" in str(root):
            return (
                "启动前校验失败：虚拟舞台缺少配置槽位，"
                f"请确认舞台已挂载全部槽位（{summary}）。"
            )
        if isinstance(root, (httpx.ConnectError, httpx.ConnectTimeout)):
            return (
                "启动前连接网关或舞台失败，"
                f"请确认本地服务在线且未被代理拦截（{summary}）。"
            )
        if isinstance(root, (WebSocketException, ConnectionError, OSError)):
            return (
                "启动前订阅虚拟舞台触控流失败，"
                f"请确认虚拟舞台服务在线（{summary}）。"
            )
        return (
            "启动前虚拟机柜环境校验失败，"
            f"请确认网关连接空闲的虚拟机柜且舞台槽位齐全（{summary}）。"
        )
    if isinstance(root, httpx.TimeoutException):
        return f"探针执行中途请求网关超时，可能是单次空移或滑动耗时过长（{summary}）。"
    if isinstance(root, TimeoutError):
        return f"探针执行中途等待虚拟舞台触控回执超时，动作可能未落到屏幕或舞台触控流阻塞（{summary}）。"
    if isinstance(root, httpx.HTTPStatusError):
        return f"探针执行中途网关返回错误响应，已中止继续下发动作（{summary}）。"
    if isinstance(root, httpx.HTTPError):
        return f"探针执行中途与网关通信中断，已中止继续下发动作（{summary}）。"
    if isinstance(root, (WebSocketException, ConnectionError, OSError)):
        return f"探针执行中途虚拟舞台触控监听中断，已中止任务（{summary}）。"
    return f"探针执行中途异常中止（{summary}）。"


class Edit(Config):
    name: Name | None = None
    make_default: bool = False


class Exam(Config):
    mode: Literal["capture", "gateway", "sim_local", "analyze", "diff", "demo", "self-audit"]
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


async def ensure_weaver_standby(cfg: ArenaConfig) -> None:
    if not cfg.weaver_url:
        return
    url = f"{cfg.weaver_url.rstrip('/')}/health"
    try:
        async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(409, "无法确认 Weaver 待命状态，请先确认 Weaver 在线且处于待命") from exc
    if not isinstance(data, dict):
        raise HTTPException(409, "Weaver 健康检查返回格式无效，禁止驱动机柜")
    if not (
        data.get("standby") is True
        and data.get("auto_cruise_enabled") is False
        and data.get("breaker") == "CLOSED"
    ):
        raise HTTPException(
            409,
            "Weaver 当前未处于待命状态（需 standby=true、auto_cruise_enabled=false、breaker=CLOSED），"
            "请先将 Weaver 切为待命再启动",
        )


async def environment(cfg: ArenaConfig) -> dict[str, Any]:
    gateway = cfg.gateway
    async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:

        async def read(url: str) -> Any:
            try:
                return (await client.get(url)).raise_for_status().json()
            except (httpx.HTTPError, ValueError):
                return None

        stage_req = read(cfg.virtual_stage.http_base_url.rstrip("/") + "/api/slots")
        rack_req = read(f"{gateway.base_url.rstrip('/')}/api/v1/racks/{gateway.rack_id}/status")
        if cfg.weaver_url:
            stage, rack, weaver = await asyncio.gather(
                stage_req,
                rack_req,
                read(f"{cfg.weaver_url.rstrip('/')}/health"),
            )
        else:
            stage, rack = await asyncio.gather(stage_req, rack_req)
            weaver = None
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
    if cfg.weaver_url:
        if not isinstance(weaver, dict):
            w_status = "offline"
            w_standby = False
            w_hint = "Weaver 未连接或健康检查失败，主动驱臂任务将被拒绝"
        elif (
            weaver.get("standby") is True
            and weaver.get("auto_cruise_enabled") is False
            and weaver.get("breaker") == "CLOSED"
        ):
            w_status = "standby"
            w_standby = True
            w_hint = "Weaver 已待命，可安全启动主动驱臂任务"
        else:
            w_status = "busy"
            w_standby = False
            w_hint = (
                "Weaver 未处于待命状态"
                f"（standby={bool(weaver.get('standby'))}, "
                f"auto_cruise_enabled={bool(weaver.get('auto_cruise_enabled'))}, "
                f"breaker={weaver.get('breaker', 'unknown')}），"
                "请先将 Weaver 切为待命"
            )
        result["weaver"] = {
            "status": w_status,
            "standby": w_standby,
            "auto_cruise_enabled": (
                weaver.get("auto_cruise_enabled") if isinstance(weaver, dict) else None
            ),
            "breaker": weaver.get("breaker") if isinstance(weaver, dict) else None,
            "run_mode": weaver.get("run_mode") if isinstance(weaver, dict) else None,
            "hint": w_hint,
        }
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
        self.started = 0.0
        self.guard = asyncio.Lock()

    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def launch(
        self, work: Coroutine[Any, Any, None], mode: str, detail: str, **fields: Any
    ) -> dict[str, Any]:
        """在 guard 内受理任务。总计时涵盖准备和阅卷，独立于每次采集的计时。"""
        self.started = monotonic()
        self.job = dict(id=uid("job"), mode=mode, detail=detail, **fields)
        self.task = asyncio.create_task(work)
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        job = self.job.copy()
        if job:
            now = monotonic()
            job.setdefault("total_elapsed", round(now - self.started, 2))
            if "start" in job:
                job["elapsed"] = round(now - job.pop("start"), 2)
        return job

    def finish(self, **result: Any) -> None:
        self.job.update(self.snapshot())
        self.job.pop("start", None)
        failed = "error" in result
        self.job.update(
            phase="failed" if failed else "done",
            detail="任务未完成" if failed else "报告已生成",
            **result,
        )

    def reporter(self, prefix: str = "") -> Callable[[str], None]:
        # 评分在线程内运行。只向发起这次计算的任务传递进度，在主事件循环写入。
        loop = asyncio.get_running_loop()
        job = self.job

        def notify(detail: str) -> None:
            loop.call_soon_threadsafe(job.update, {"detail": prefix + detail})

        return notify

    async def close(self) -> None:
        self.stop.set()
        if self.task:
            # 服务关闭时停止继续发动作。已经开始的本地写库和评分要等它们完成。
            if self.job["mode"] in {"physical", "gateway"} and self.job["phase"] != "grading":
                self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task

    def validate(self, exam: Exam) -> None:
        if exam.mode in ("demo", "self-audit"):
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
            if exam.mode == "gateway":
                await ensure_weaver_standby(self.cfg)
            self.stop = asyncio.Event()
            return self.launch(
                self.execute(exam),
                exam.mode,
                {
                    "demo": "正在准备离线模拟",
                    "self-audit": "正在准备自检样本",
                    "capture": "正在连接舞台并订阅触控",
                    "gateway": "正在检查虚拟机柜",
                    "sim_local": "正在准备模拟答卷",
                }.get(exam.mode, "正在读取答卷"),
                phase="preparing",
                baseline=exam.baseline,
                candidate=exam.candidate if exam.mode in ("analyze", "diff") else None,
                previous=exam.previous if exam.mode == "diff" else None,
                duration=exam.duration if exam.mode == "capture" else None,
                target=exam.actions if exam.mode in ("sim_local", "gateway") else None,
            )

    async def execute(self, exam: Exam) -> None:
        job = self.job
        try:
            if exam.mode == "self-audit":
                job.update(phase="grading", detail="正在加载考官自检程序")
                report = await asyncio.to_thread(self.audit, self.reporter())
                self.finish(run_id=report.run_id, verdict=report.verdict)
                return
            # 首次导入科学计算库可能耗时数秒，期间手机仍应能上传动作。
            if exam.mode in {"demo", "sim_local", "gateway", "capture"}:
                await asyncio.to_thread(import_module, ".red_probe.runner", __package__)
            if exam.mode == "demo":
                from .engine.baseline import synthetic_reference

                job["detail"] = "正在生成合成参考卷"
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
                    lambda: job.update(
                        phase="running", start=monotonic(), detail="正在旁路记录舞台触控"
                    ),
                    self.stop,
                    weaver_port=exam.weaver_port,
                    verifying=lambda: job.update(
                        phase="grading", detail="正在与本机 Weaver 逐笔核对触控"
                    ),
                )
            elif exam.mode in ("sim_local", "gateway"):
                await self.probe(
                    exam,
                    exam.strategy,
                    exam.name
                    or ("顺序轮换" if exam.strategy == "naive_round_robin" else "分段轮换"),
                )
            job.update(phase="grading", detail="正在核对已保存的样本")
            # 阅卷时笔数已固定。快照只查一次，后续进度查询不必等待 SQLite 锁。
            job.update(await asyncio.to_thread(self.db.activity, job["candidate"], set()))
            papers = [(job["candidate"], "正在分析机器答卷")]
            if job["previous"]:
                before, after = (
                    ("顺序轮换", "分段轮换") if exam.mode == "demo" else ("上一次答卷", "本次答卷")
                )
                papers = [
                    (job["previous"], f"正在分析{before} (1/2)"),
                    (job["candidate"], f"正在分析{after} (2/2)"),
                ]
            for rid, label in papers:
                job["detail"] = label
                await asyncio.to_thread(
                    self.grade, job["baseline"], rid, exam.exam_id, self.reporter(label + " · ")
                )
            self.finish()
        except Exception as exc:
            logging.getLogger(__name__).exception("考场任务未完成")
            self.finish(error=_format_job_error(exam.mode, job["phase"], exc))

    async def probe(self, exam: Exam, strategy: str, name: str) -> None:
        from .red_probe.runner import run_probe

        cfg = self.cfg.model_copy(deep=True)
        apply_scenario(cfg, exam.exam_id)
        cfg.probe.mode = "gateway" if exam.mode == "gateway" else "sim_local"
        cfg.probe.actions_per_slot = self.job["target"]
        if exam.mode == "demo":
            cfg.probe.slots = [f"phone_{i:02}" for i in range(1, 9)]
        rid = uid("run")
        detail = "正在执行虚拟机柜探针" if exam.mode == "gateway" else "正在生成模拟答卷"
        if exam.mode == "demo":
            detail = "正在模拟顺序轮换 (1/2)" if not self.job["previous"] else "正在模拟分段轮换 (2/2)"
        if exam.mode == "gateway":
            self.job.update(candidate=rid, detail="正在检查虚拟机柜与舞台槽位")
            await run_probe(
                self.db,
                cfg,
                load_strategy(strategy, self.path),
                run_id=rid,
                name=name,
                ready=lambda: self.job.update(phase="running", start=monotonic(), detail=detail),
            )
            return
        self.job.update(candidate=rid, phase="running", start=monotonic(), detail=detail)
        await run_probe(self.db, cfg, load_strategy(strategy, self.path), run_id=rid, name=name)

    def grade(
        self, baseline: str, candidate: str, exam_id: str, notify: Callable[[str], None]
    ) -> None:
        from .engine.analyzer import analyze

        report = analyze(self.db, baseline, candidate, self.cfg.analysis, exam_id, progress=notify)
        notify("正在保存体检单")
        self.db.remember(report)

    def audit(self, notify: Callable[[str], None]) -> AuditReport:
        from .exams.audit_report import write_audit
        from .exams.self_audit import self_audit

        report = asyncio.run(self_audit(self.cfg, self.db, notify))
        notify("正在保存自检报告")
        self.db.save_exam(report)
        write_audit(report, self.cfg.arena.artifacts_dir / report.run_id)
        return report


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
        job = desk.snapshot()
        if job.get("candidate") and "slots" not in job:
            job.update(await asyncio.to_thread(db.activity, job["candidate"], set()))
        return job

    @api.post("/jobs/{job_id}/stop")
    async def stop(job_id: str) -> None:
        if (
            desk.job.get("id") != job_id
            or not desk.busy
            or desk.job["mode"] != "capture"
            or desk.job["phase"] == "grading"
        ):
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
