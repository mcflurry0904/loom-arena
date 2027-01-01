"""Local management of the unified catalog, archived snapshots and comparisons."""

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from .config import Config
from .console import Desk, Name, local_only
from .console import Exam as JobRequest
from .exams.audit_report import audit_html
from .exams.models import AuditReport
from .exams.registry import list_exams
from .physical.mirror_compare import compare
from .physical.report import report_html
from .physical.report.eval_diff import diff_html
from .physical.schemas import EvalReport, Exam
from .report.joint import joint_html


class Rename(Config):
    name: Name


def _page(content: str, name: str, download: bool) -> HTMLResponse:
    headers = {"Cache-Control": "no-store"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{name}.html"'
    return HTMLResponse(content, headers=headers)


def install_exams(app: FastAPI, desk: Desk) -> None:
    api = APIRouter(prefix="/api/v1/console", dependencies=[Depends(local_only)])
    db = desk.db

    @api.get("/exams")
    def exams(
        kind: Literal["physical", "behavioral"] | None = None,
        difficulty: str | None = None,
        scenario: str | None = None,
        max_seconds: int | None = None,
    ) -> list[Exam]:
        return list_exams(
            kind=kind, difficulty=difficulty, scenario=scenario, max_seconds=max_seconds
        )

    @api.get("/exam-results")
    def archive() -> list[dict[str, Any]]:
        return db.exam_library()

    @api.patch("/exam-results/{rid}")
    async def rename(rid: str, body: Rename) -> None:
        async with desk.guard:
            await asyncio.to_thread(db.rename_exam, rid, body.name)

    @api.delete("/exam-results/{rid}")
    async def delete(rid: str) -> None:
        if desk.guard.locked():
            raise HTTPException(409, "考场正在处理任务，请等任务结束后再删除考卷。")
        async with desk.guard:
            if desk.busy:
                raise HTTPException(409, "请先结束考试，再删除考卷。")
            await asyncio.to_thread(db.delete_exam, rid)

    @api.post("/self-audit")
    async def audit() -> AuditReport:
        # 兼容同步调用者。网页直接用 /jobs 接回同一种自检，断开请求不取消阅卷。
        await desk.start(JobRequest(mode="self-audit"))
        job, task = desk.job, desk.task
        assert task is not None
        await asyncio.shield(task)
        if "error" in job:
            raise HTTPException(500, job["error"])
        report = await asyncio.to_thread(db.exam_result, job["run_id"])
        assert isinstance(report, AuditReport)
        return report

    def physical(rid: str) -> EvalReport:
        report = db.exam_result(rid)
        if not isinstance(report, EvalReport):
            raise HTTPException(409, "请使用体能卷")
        return report

    @api.get("/exam-results/{rid}.json")
    def snapshot(rid: str) -> EvalReport | AuditReport:
        return db.exam_result(rid)

    @api.get("/exam-results/{rid}.html", response_class=HTMLResponse)
    def view(
        rid: str, previous: str | None = None, human: str | None = None, download: bool = False
    ) -> HTMLResponse:
        current = db.exam_result(rid)
        if isinstance(current, AuditReport):
            if previous or human:
                raise ValueError("考官自检不能与体能卷对比")
            return _page(audit_html(current), "self_audit", download)
        if previous:
            if previous == rid or human:
                raise ValueError("请指定两份不同的体能卷")
            return _page(diff_html(physical(previous), current), "physical_diff", download)
        if human:
            current.mirror = compare(current, physical(human))
        return _page(report_html(current), "physical_report", download)

    @api.get("/joint_scorecard.html", response_class=HTMLResponse)
    def joint(download: bool = False) -> HTMLResponse:
        return _page(joint_html(*db.latest_results()), "joint_scorecard", download)

    app.include_router(api)
