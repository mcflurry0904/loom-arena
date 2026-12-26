"""Command line entry point for recording, replay and offline comparisons."""

import asyncio
import re
from contextlib import ExitStack
from datetime import datetime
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
from .models import ArenaReport, Run, Session
from .storage import SessionStore

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
ConfigPath = Annotated[Path | None, typer.Option("--config", "-c")]
Preset = Annotated[str | None, typer.Option("--preset", "-p")]


@app.command()
def validate_config(config: ConfigPath = None, preset: Preset = None) -> None:
    """Validate the arena, selected preset and all named strategies."""
    cfg = load_config(config, preset)
    path = resolve_arena_config_path(config)
    names = [
        load_strategy(file.stem, path).name
        for file in sorted(strategy_directory(path).glob("*.yaml"))
    ]
    typer.echo(f"OK {path} [{preset or 'default'}] :{cfg.arena.port} {', '.join(names)}")


@app.command()
def serve(
    config: ConfigPath = None,
    preset: Preset = None,
    host: str | None = None,
    port: int | None = None,
) -> None:
    """Serve the two web scenes, recorder and ingestion API."""
    import uvicorn

    from .server import create_app

    cfg = load_config(config, preset)
    bind = host or cfg.arena.host
    listen_port = port or cfg.arena.port
    local = "127.0.0.1" if bind == "0.0.0.0" else bind
    typer.echo(f"Cloth  http://{local}:{listen_port}/cloth/    SQLite  {cfg.arena.db_path}")
    uvicorn.run(create_app(cfg), host=bind, port=listen_port)


@app.command()
def runs(config: ConfigPath = None, preset: Preset = None) -> None:
    """List stored run IDs, provenance and counts."""
    with SessionStore(load_config(config, preset).arena.db_path) as db:
        for r in db.list_runs():
            typer.echo(
                f"{r['run_id']}  {r['name']}  {r['baseline_source']}  sessions={r['session_count']} strokes={r['stroke_count']} events={r['event_count']}"
            )


@app.command()
def export(run_id: str, path: Path, config: ConfigPath = None) -> None:
    """Export one run as JSONL."""
    with SessionStore(load_config(config).arena.db_path) as db:
        db.export_jsonl(run_id, path)


@app.command()
def replay(path: Path, config: ConfigPath = None) -> None:
    """Import a JSONL recording without changing its provenance or IDs."""
    with SessionStore(load_config(config).arena.db_path) as db:
        typer.echo(db.import_jsonl(path).run_id)


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def report_run(
    store: SessionStore, cfg: ArenaConfig, baseline: str, candidate: str, output: Path | None = None
) -> ArenaReport:
    from .engine.analyzer import analyze as compare_runs
    from .report.html_writer import score, write_html
    from .report.json_writer import write_json

    report = compare_runs(store, baseline, candidate, cfg.analysis)
    name = re.sub(r"[^\w-]", "_", report.candidate.name)
    directory = output or cfg.arena.artifacts_dir / f"{timestamp()}_{name}"
    write_json(report, directory / "arena_report.json")
    write_html(report, directory / "arena_report.html")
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
) -> None:
    """Execute a seeded simulation or a probe against a virtual rack."""
    from .red_probe.runner import run_probe

    cfg = load_config(config, preset)
    if mode:
        cfg.probe.mode = mode
    if actions_per_slot:
        cfg.probe.actions_per_slot = actions_per_slot
    with SessionStore(cfg.arena.db_path) as db:
        _check_baseline(db, baseline)
        run = asyncio.run(run_probe(db, cfg, load_strategy(strategy, config)))
        typer.echo(f"{run.run_id}  {run.baseline_source}  strokes={len(db.strokes(run.run_id))}")
        if baseline:
            report_run(db, cfg, baseline, run.run_id)


async def _capture(
    db: SessionStore, cfg: ArenaConfig, run: Run, duration: float, slots: str | None
) -> int:
    import httpx

    from .ingest.virtual_bridge import VirtualStageBridge, discover
    from .red_probe.strategies import scenes

    async with httpx.AsyncClient(timeout=cfg.gateway.timeout_sec) as client:
        layout = await discover(cfg, client)
    selected = list(layout) if slots is None else [s.strip() for s in slots.split(",")]
    if not selected or not all(selected) or len(set(selected)) != len(selected):
        raise typer.BadParameter("Expected one or more unique slot IDs", param_hint="--slots")
    missing = set(selected) - layout.keys()
    if missing:
        raise typer.BadParameter(f"Unknown slots: {sorted(missing)}", param_hint="--slots")

    projection = scenes(cfg.probe.model_copy(update={"slots": selected}))
    run.metadata["capture"] = {"duration_sec": duration, "scenes": projection}
    sessions = [
        Session(
            run_id=run.run_id,
            account_id=sid,
            slot_id=sid,
            scene=scene,
            device_kind="virtual_stage",
            screen_w=layout[sid].screen_resolution[0],
            screen_h=layout[sid].screen_resolution[1],
            slot_pos_mm=layout[sid].center,
        )
        for sid, scene in projection.items()
    ]
    bridge = VirtualStageBridge(cfg, db, sessions, track_receipts=False)
    db.create_run(run)
    with ExitStack() as opened:
        for session in sessions:
            db.create_session(session)
            opened.callback(db.end_session, session.session_id)
        try:
            async with bridge.listen():
                typer.echo(
                    f"{run.run_id}  recording {', '.join(selected)} for {duration:g}s (Ctrl+C to save)"
                )
                await asyncio.sleep(duration)
        except (asyncio.CancelledError, KeyboardInterrupt):
            # asyncio.run turns the first Ctrl+C into cancellation of this CLI task.
            typer.echo("Interrupted, saving completed strokes.")
    return bridge.stroke_count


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
) -> None:
    """Record virtual stage touches without sending any control commands."""
    import httpx
    from websockets.exceptions import WebSocketException

    if not isfinite(duration) or duration <= 0:
        raise typer.BadParameter("Expected a positive finite duration", param_hint="--duration")
    if not 1 <= len(name.strip()) <= 128:
        raise typer.BadParameter("Expected 1 to 128 characters", param_hint="--name")
    cfg = load_config(config, preset)
    run = Run(name=name.strip(), role="loom_candidate", baseline_source="gateway_probe")
    with SessionStore(cfg.arena.db_path) as db:
        _check_baseline(db, baseline)
        try:
            count = asyncio.run(_capture(db, cfg, run, duration, slots))
        except* (httpx.HTTPError, WebSocketException, OSError) as exc:
            typer.echo(f"Capture failed: {exc.exceptions[0]}", err=True)
            raise typer.Exit(1) from exc
        typer.echo(f"{run.run_id}  {run.baseline_source}  strokes={count}")
        if baseline:
            report_run(db, cfg, baseline, run.run_id)


@app.command()
def analyze(
    baseline: Annotated[str, typer.Option()],
    candidate: Annotated[str, typer.Option()],
    config: ConfigPath = None,
    preset: Preset = None,
    output: Path | None = None,
) -> None:
    """Analyze an existing pair of runs and write JSON + HTML."""
    cfg = load_config(config, preset)
    with SessionStore(cfg.arena.db_path) as db:
        report_run(db, cfg, baseline, candidate, output)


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
    """Compare two JSON reports."""
    from .report.json_writer import read_json

    display_diff(read_json(old_json), read_json(new_json), html)


@app.command()
def demo_offline(config: ConfigPath = None, preset: Preset = None) -> None:
    """Generate a synthetic reference, two candidates and an offline diff."""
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
