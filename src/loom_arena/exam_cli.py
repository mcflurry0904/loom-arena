"""Unified examination commands. Mobile tests stay on the server owning the live socket."""

import asyncio
import time
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

import httpx
import typer
from websockets.exceptions import WebSocketException

from .config import ArenaConfig, load_config, resolve_arena_config_path, strategy_directory
from .exams.registry import apply_scenario, load_catalog
from .physical.schemas import EvalReport, Exam, Mode
from .storage import SessionStore

ConfigPath = Annotated[Path | None, typer.Option("--config", "-c")]
Preset = Annotated[str | None, typer.Option("--preset", "-p")]
Port = Annotated[int | None, typer.Option(min=1, max=65535)]
MODES: dict[str, Mode] = {
    "demo": "offline_replay",
    "virtual": "virtual_stage",
    "puppet": "puppet_phone",
    "human_mirror": "human_mirror",
}


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def catalog(config: Path | None) -> dict[str, Exam]:
    # Resolve workspace overlays against the same base file as probe strategies.
    directory = strategy_directory(config).parent / "exams"
    if not directory.exists() and config is not None:
        directory = resolve_arena_config_path().parent / "exams"
    return load_catalog(directory)


def behavior_exam(cfg: ArenaConfig, exam_id: str, config: Path | None) -> None:
    if not exam_id:
        return
    paper = catalog(config).get(exam_id)
    if not paper or paper.kind != "behavioral" or exam_id == "adversarial_blind_audit":
        raise typer.BadParameter(
            "请选择刷屏、聊天或矩阵专项，自检请用 self-audit", param_hint="--exam"
        )
    apply_scenario(cfg, exam_id)


def eval_list(
    kind: Literal["physical", "behavioral"] | None = None,
    difficulty: str | None = None,
    scenario: str | None = None,
    max_seconds: Annotated[int | None, typer.Option(min=1)] = None,
    config: ConfigPath = None,
) -> None:
    """列出体能卷、行为专项和考官自检。支持按难度、场景和耗时筛选。"""
    for item in catalog(config).values():
        if (
            (kind and kind != item.kind)
            or (difficulty and difficulty != item.difficulty)
            or (scenario and scenario not in item.scenarios)
            or (max_seconds and item.seconds > max_seconds)
        ):
            continue
        size = f"{len(item.steps)} 题" if item.steps else f"{len(item.focus)} 项"
        typer.echo(f"{item.id}  {item.title}  {item.difficulty}  {size}  约 {item.seconds} 秒")


def _phone(port: int, exam: Exam, mode: Mode, slot: str) -> EvalReport:
    url = f"http://127.0.0.1:{port}/api/v1/console/"
    with httpx.Client(base_url=url, timeout=15, trust_env=False) as client:
        # A timeout may occur after a physical action was accepted. Never repost.
        response = client.post("physical", json={"exam": exam.id, "mode": mode, "slot_id": slot})
        job_id = response.raise_for_status().json()["id"]
        typer.echo(f"本机考场任务 {job_id}，请保持手机靶纸在线")
        last_step = 0
        last_progress = time.monotonic()
        while True:
            job = client.get("jobs").raise_for_status().json()
            if job.get("id") != job_id:
                raise RuntimeError("本机考场任务已变更，请在考卷库核对结果")
            if job["phase"] == "done":
                run_id = job["run_id"]
                path = f"exam-results/{quote(run_id, safe='')}.json"
                data = client.get(path).raise_for_status()
                report = EvalReport.model_validate_json(data.content)
                if report.run_id != run_id or report.mode != mode or report.suite_name != exam.id:
                    raise RuntimeError("返回记录与考试不一致")
                return report
            if job["phase"] not in ("preparing", "running", "grading"):
                raise RuntimeError(job.get("error") or "考试已中止")
            current = job.get("current")
            if current and current["step"] != last_step:
                last_step = current["step"]
                typer.echo(f"{last_step}/{current['total']}  {current['label']}")
                last_progress = time.monotonic()
            if time.monotonic() - last_progress > 180:
                raise TimeoutError("考场长时间无进展，请在控制台确认任务状态")
            time.sleep(0.25)


def eval_run(
    exam: Annotated[str | None, typer.Option(help="体能考卷 ID，见 eval-list。")] = None,
    mode: Literal["demo", "virtual", "puppet", "human_mirror"] = "demo",
    slot: Annotated[str, typer.Option("--slot", "--slot-id")] = "phone_01",
    port: Port = None,
    replay: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    output: Path | None = None,
    config: ConfigPath = None,
    preset: Preset = None,
) -> None:
    """运行体能卷，或用 --replay 重算 physical_report.json。手机模式先启动 serve。"""
    from .physical.report import write_report
    from .physical.runner import run_exam
    from .physical.sources.replay import replay_saved

    cfg = load_config(config, preset)
    paper = catalog(config).get(exam or "")
    execution = MODES[mode]
    if replay is not None and mode != "demo":
        raise typer.BadParameter("--replay 只支持本地重算，不能与在线模式共用")
    if replay is None and (not paper or paper.kind != "physical"):
        raise typer.BadParameter(
            "请用 eval-list --kind physical 查看可用体能卷", param_hint="--exam"
        )
    try:
        if execution in ("human_mirror", "puppet_phone"):
            assert paper
            result = _phone(port or cfg.arena.port, paper, execution, slot)
        else:
            if replay is not None:
                saved = EvalReport.model_validate_json(replay.read_bytes())
                if exam and exam != saved.suite_name:
                    raise typer.BadParameter("考卷编号与回放记录不一致")
                result = replay_saved(saved)
            else:
                assert paper
                result = asyncio.run(run_exam(cfg, paper, execution, slot))
            with SessionStore(cfg.arena.db_path) as db:
                db.save_exam(result)
        directory = output or cfg.arena.artifacts_dir / (timestamp() + "_physical")
        path = write_report(result, directory)
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        httpx.HTTPError,
        WebSocketException,
    ) as exc:
        detail = exc.response.text[:300] if isinstance(exc, httpx.HTTPStatusError) else str(exc)
        typer.echo(f"考试未完成，未自动重试。请检查本机服务与任务状态。{detail}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"{result.banner}\n{result.run_id}  {result.overall_status}  {len(result.actions)} 次动作"
    )
    typer.echo(str(path))


def eval_diff(
    old_json: Path,
    new_json: Path,
    output: Path | None = None,
    html: Path | None = None,
    config: ConfigPath = None,
    preset: Preset = None,
) -> None:
    """比较前后两份 physical_report.json，按物理门禁方向标出改善和回归。"""
    from .physical.report.eval_diff import diff, write_diff
    from .report.html_writer import fmt, save

    try:
        old = EvalReport.model_validate_json(old_json.read_bytes())
        new = EvalReport.model_validate_json(new_json.read_bytes())
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(f"无法读取体能报告。{exc}") from exc
    result = diff(old, new)
    typer.echo(result.banner)
    for row in result.changes:
        typer.echo(f"{row.module}.{row.metric}  {fmt(row.old)} → {fmt(row.new)}  {row.trend}")
    directory = output or load_config(config, preset).arena.artifacts_dir / (
        timestamp() + "_physical_diff"
    )
    path = write_diff(old, new, directory)
    if html and html.resolve() != path.resolve():
        save(path.read_text(encoding="utf8"), html)
    typer.echo(str(html or path))


def self_audit(
    config: ConfigPath = None, preset: Preset = None, output: Path | None = None
) -> None:
    """向两套尺子注入 8 类异常，复核 2 组正常对照。未全部通过时退出码为 1。"""
    from .exams.audit_report import write_audit
    from .exams.self_audit import self_audit as inspect

    cfg = load_config(config, preset)
    with SessionStore(cfg.arena.db_path) as db:
        report = asyncio.run(inspect(cfg, db))
        db.save_exam(report)
    directory = output or cfg.arena.artifacts_dir / (timestamp() + "_self_audit")
    path = write_audit(report, directory)
    m = report.matrix
    typer.echo(f"{report.banner}  留出来源 {report.holdout_source}")
    for case in report.cases:
        typer.echo(f"{'故障' if case.fault else '对照'}  {case.name}  {case.verdict}")
    for note in report.notes:
        typer.echo(note)
    typer.echo(
        f"{report.run_id}  {report.verdict}  捕获 {m['tp']}/8  漏报 {m['fn']}  "
        f"误报 {m['fp']}/2  正常通过 {m['tn']}/2  待复核 {m['inconclusive']}"
    )
    typer.echo(str(path))
    if report.verdict != "PASS":
        raise typer.Exit(1)
