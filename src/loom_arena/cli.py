"""命令行和网页共用采集、评分和报告。"""

import asyncio
import re
import socket
from math import isfinite
from pathlib import Path
from typing import Annotated

import typer

from .config import (
    ArenaConfig,
    Mode,
    load_config,
    load_strategy,
    resolve_arena_config_path,
    strategy_directory,
)
from .exam_cli import (
    ConfigPath,
    Port,
    Preset,
    behavior_exam,
    catalog,
    eval_diff,
    eval_list,
    eval_run,
    self_audit,
    timestamp,
)
from .ingest.capture import record as _capture
from .models import ArenaReport, Run
from .storage import SessionStore

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
for command in (eval_list, eval_run, eval_diff, self_audit):
    app.command()(command)


@app.command()
def validate_config(config: ConfigPath = None, preset: Preset = None) -> None:
    """检查配置、预设、考试策略和考卷库。"""
    cfg = load_config(config, preset)
    path = resolve_arena_config_path(config)
    names = [
        load_strategy(file.stem, path).name
        for file in sorted(strategy_directory(path).glob("*.yaml"))
    ]
    total = len(catalog(path))
    typer.echo(
        f"OK {path} [{preset or 'default'}] :{cfg.arena.port} {', '.join(names)}  考卷 {total}"
    )


def _console_port(bind: str, ports: tuple[int, ...]) -> int | None:
    """双击启动时，先确认浏览器要访问的地址没有被其他服务占用。"""
    import httpx

    from .server import open_console

    for port in ports:
        # Windows 可能允许 0.0.0.0 监听成功，但 127.0.0.1 仍然指向 Weaver。
        try:
            for host in dict.fromkeys(("127.0.0.1", bind)):
                with socket.socket() as probe:
                    probe.bind((host, port))
            return port
        except OSError:
            pass

        url = f"http://127.0.0.1:{port}/"
        try:
            response = httpx.get(url, timeout=1.5, trust_env=False)
            if response.is_success and "/console/arena.js" in response.text:
                typer.echo(f"考场已经启动，正在打开 {url}")
                if not open_console(url):
                    raise typer.Exit(1)
                return None
        except httpx.HTTPError:
            pass
        typer.echo(f"端口 {port} 已被其他服务占用或不可用。")

    typer.echo("请用 loom-arena serve --open --port 8792 指定一个空闲端口。", err=True)
    raise typer.Exit(1)


@app.command()
def serve(
    config: ConfigPath = None,
    preset: Preset = None,
    host: str | None = None,
    port: int | None = None,
    open_browser: Annotated[
        bool, typer.Option("--open", help="启动成功后打开电脑控制台。")
    ] = False,
) -> None:
    """打开考场服务，同时提供电脑控制台和手机录制页。"""
    import uvicorn

    from .server import create_app

    cfg = load_config(config, preset)
    bind = host or cfg.arena.host
    listen_port = port or cfg.arena.port
    if open_browser and bind in {"0.0.0.0", "127.0.0.1", "localhost"}:
        # 仅独立默认启动可以换端口，工作区、预设和显式参数保持原样。
        fallback = listen_port == 8790 and config is None and preset is None and port is None
        selected = _console_port(bind, (8790, 8791) if fallback else (listen_port,))
        if selected is None:
            return
        if selected != listen_port:
            typer.echo(f"已为考场改用端口 {selected}，原来的服务会继续运行。")
        listen_port = selected
    local = "127.0.0.1" if bind == "0.0.0.0" else bind
    cfg.arena.host, cfg.arena.port = bind, listen_port
    typer.echo(f"考场控制台  http://{local}:{listen_port}/")
    typer.echo(f"手机统一入口  http://{local}:{listen_port}/mobile")
    typer.echo(f"Cloth  http://{local}:{listen_port}/cloth/    SQLite  {cfg.arena.db_path}")
    uvicorn.run(
        create_app(cfg, config_path=config, open_browser=open_browser),
        host=bind,
        port=listen_port,
    )


@app.command()
def runs(config: ConfigPath = None, preset: Preset = None) -> None:
    """列出考卷的编号、备注、来源与动作数。"""
    with SessionStore(load_config(config, preset).arena.db_path) as db:
        for r in db.list_runs():
            typer.echo(
                f"{r['run_id']}  {r['name']}  {r['baseline_source']}  sessions={r['session_count']} strokes={r['stroke_count']} events={r['event_count']}"
            )


@app.command()
def export(run_id: str, path: Path, config: ConfigPath = None) -> None:
    """导出一份考卷的原始数据。"""
    with SessionStore(load_config(config).arena.db_path) as db:
        db.export_jsonl(run_id, path)


@app.command()
def replay(path: Path, config: ConfigPath = None) -> None:
    """导入录制文件，保留原始来源和编号。"""
    with SessionStore(load_config(config).arena.db_path) as db:
        typer.echo(db.import_jsonl(path).run_id)


def report_run(
    store: SessionStore,
    cfg: ArenaConfig,
    baseline: str,
    candidate: str,
    output: Path | None = None,
    exam: str = "",
) -> ArenaReport:
    from .engine.analyzer import analyze as compare_runs
    from .report.html_writer import score, write_html
    from .report.json_writer import write_json

    report = compare_runs(store, baseline, candidate, cfg.analysis, exam)
    name = re.sub(r"[^\w-]", "_", report.candidate.name)
    directory = output or cfg.arena.artifacts_dir / f"{timestamp()}_{name}"
    write_json(report, directory / "arena_report.json")
    write_html(report, directory / "arena_report.html")
    store.remember(report)
    typer.echo(report.banner)
    if report.health["gaps"]:
        typer.echo("\n".join(report.health["gaps"]))
        typer.echo(f"补录入口 {report.health['refill_url']}")
    typer.echo(f"{name}  {report.verdict}  {score(report.total_score)}  {report.baseline_source}")
    typer.echo(str(directory / "arena_report.html"))
    return report


def _check_baseline(db: SessionStore, baseline: str | None) -> None:
    if baseline is None:
        return
    try:
        run = db.get_run(baseline)
    except KeyError as exc:
        raise typer.BadParameter(f"Unknown baseline run: {baseline}") from exc
    if run.role != "human_baseline":
        raise typer.BadParameter("Expected a baseline run")


@app.command()
def probe(
    strategy: str = "naive_round_robin",
    config: ConfigPath = None,
    preset: Preset = None,
    mode: Mode | None = None,
    actions_per_slot: Annotated[int | None, typer.Option(min=1)] = None,
    baseline: str | None = None,
    exam: str = "",
) -> None:
    """运行内置探针，选择离线模拟或空闲虚拟机柜。"""
    from .red_probe.runner import run_probe

    cfg = load_config(config, preset)
    behavior_exam(cfg, exam, config)
    if mode:
        cfg.probe.mode = mode
    if actions_per_slot:
        cfg.probe.actions_per_slot = actions_per_slot
    with SessionStore(cfg.arena.db_path) as db:
        _check_baseline(db, baseline)
        run = asyncio.run(run_probe(db, cfg, load_strategy(strategy, config)))
        typer.echo(f"{run.run_id}  {run.baseline_source}  strokes={len(db.strokes(run.run_id))}")
        if baseline:
            report_run(db, cfg, baseline, run.run_id, exam=exam)


@app.command()
def capture(
    duration: Annotated[float, typer.Option(help="Recording time in seconds.")] = 60,
    name: str = "weaver_live",
    slots: Annotated[
        str | None, typer.Option(help="Comma-separated IDs, default all discovered.")
    ] = None,
    baseline: str | None = None,
    config: ConfigPath = None,
    preset: Preset = None,
    exam: str = "",
    weaver_port: Port = None,
) -> None:
    """只读旁路录制。用 --weaver-port 核验巡航来源，--exam 选择行为专项。"""
    import httpx
    from websockets.exceptions import WebSocketException

    if not isfinite(duration) or duration <= 0:
        raise typer.BadParameter("Expected a positive finite duration", param_hint="--duration")
    if not 1 <= len(name.strip()) <= 128:
        raise typer.BadParameter("Expected 1 to 128 characters", param_hint="--name")
    cfg = load_config(config, preset)
    behavior_exam(cfg, exam, config)
    run = Run(name=name.strip(), role="loom_candidate", baseline_source="gateway_probe")
    with SessionStore(cfg.arena.db_path) as db:
        _check_baseline(db, baseline)
        try:
            count = asyncio.run(_capture(db, cfg, run, duration, slots, weaver_port=weaver_port))
        except* (httpx.HTTPError, WebSocketException, OSError) as exc:
            typer.echo(f"Capture failed: {exc.exceptions[0]}", err=True)
            raise typer.Exit(1) from exc
        typer.echo(f"{run.run_id}  {run.baseline_source}  strokes={count}")
        if baseline:
            report_run(db, cfg, baseline, run.run_id, exam=exam)


@app.command("evaluate")
@app.command()
def analyze(
    baseline: Annotated[str, typer.Option()],
    candidate: Annotated[str, typer.Option()],
    config: ConfigPath = None,
    preset: Preset = None,
    output: Path | None = None,
    exam: str = "",
) -> None:
    """比较标准卷和待测卷，导出 JSON 和单文件体检报告。"""
    cfg = load_config(config, preset)
    behavior_exam(cfg, exam, config)
    with SessionStore(cfg.arena.db_path) as db:
        report_run(db, cfg, baseline, candidate, output, exam)


def display_diff(old: ArenaReport, new: ArenaReport, html: Path | None) -> None:
    from .report.diff import changes, raw_changes, write_diff

    typer.echo("指标                    原值       新值       变化   判定")
    for change in changes(old, new):
        label, a, b, d, state = change.row()
        color = {"IMPROVED": "green", "REGRESSED": "red"}.get(state)
        typer.secho(f"{label:<18} {a:>10} {b:>10} {d:>10}   {state}", fg=color)
    for key in ("l2_session", "l3_matrix"):
        for name, x, y, delta in raw_changes(old, new, key):
            typer.echo(f"{name:<24} {x:>10.4g} {y:>10.4g} {delta:>+10.4g}")
    if html:
        write_diff(old, new, html)
        typer.echo(str(html))


@app.command()
def diff(old_json: Path, new_json: Path, html: Path | None = None) -> None:
    """比较两份报告，查看哪些分数发生变化。"""
    from .report.json_writer import read_json

    display_diff(read_json(old_json), read_json(new_json), html)


@app.command()
def demo_offline(config: ConfigPath = None, preset: Preset = None) -> None:
    """生成合成参考卷、两份机器考卷和离线对比报告。"""
    from .engine.baseline import synthetic_reference
    from .red_probe.runner import run_probe

    cfg = load_config(config, preset)
    cfg.probe.mode = "sim_local"
    root = cfg.arena.artifacts_dir / (timestamp() + "_demo")
    with SessionStore(cfg.arena.db_path) as db:
        base = synthetic_reference(db, seed=cfg.analysis.random_seed)
        typer.echo(f"synthetic_reference  {base.run_id}")
        results = []
        for name in ("naive_round_robin", "burst_randomized"):
            run = asyncio.run(run_probe(db, cfg, load_strategy(name, config)))
            results.append(report_run(db, cfg, base.run_id, run.run_id, root / name))
        display_diff(results[0], results[1], root / "arena_diff.html")
