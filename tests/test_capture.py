import asyncio
import json
from contextlib import asynccontextmanager
from functools import partial

import httpx
import pytest
import websockets
import yaml
from typer.testing import CliRunner

from loom_arena.cli import app
from loom_arena.config import resolve_arena_config_path
from loom_arena.engine.baseline import synthetic_reference
from loom_arena.ingest.virtual_bridge import VirtualStageBridge
from loom_arena.report.json_writer import read_json
from loom_arena.storage import SessionStore


@pytest.fixture
def rack(tmp_path, monkeypatch):
    requests = []
    layout = [
        {
            "slot_id": sid,
            "screen_resolution": [390, 844],
            "safe_margin_mm": 2,
            "calibration_points": {
                "pixel": [[0, 0], [390, 0], [390, 844], [0, 844]],
                "physical_mm": [[x, 0], [x + 70, 0], [x + 70, 150], [x, 150]],
            },
        }
        for sid, x in [("phone_01", 0), ("phone_02", 100)]
    ]

    def handle(request):
        requests.append((request.method, str(request.url)))
        return httpx.Response(200, json={"slots": layout})

    client = partial(httpx.AsyncClient, transport=httpx.MockTransport(handle))
    monkeypatch.setattr(httpx, "AsyncClient", client)

    def args(port=1):
        overlay = tmp_path / "runtime.yaml"
        overlay.write_text(
            yaml.safe_dump(
                {
                    "base_config": str(resolve_arena_config_path()),
                    "arena": {
                        "db_path": str(tmp_path / "capture.db"),
                        "artifacts_dir": str(tmp_path),
                    },
                    "gateway": {"base_url": "http://mock:18760", "rack_id": "r8"},
                    "virtual_stage": {"ws_base_url": f"ws://127.0.0.1:{port}"},
                }
            ),
            encoding="utf8",
        )
        return ["capture", "--config", str(overlay), "--preset", "virtual"]

    return args, requests


def frame(action, ts, x):
    return json.dumps(
        {"type": "touch", "action": action, "ts_ms": ts, "pointer_id": 0, "u": x, "v": 300}
    )


async def test_capture_read_only_cli_and_report(rack, tmp_path):
    args, requests = rack
    subscriptions, commands = [], []

    async def stage(ws):
        subscriptions.append(ws.request.path if hasattr(ws, "request") else ws.path)
        await ws.send(frame("down", 1000.25, 170))
        await ws.send(frame("move", 1050.25, 180))
        await ws.send(frame("up", 1100.25, 186))
        await ws.send(frame("down", 1200, 40))  # No release before capture ends.
        async for command in ws:
            commands.append(command)

    with SessionStore(tmp_path / "capture.db") as db:
        baseline = synthetic_reference(db, slots=1, actions=20)
    async with websockets.serve(stage, "127.0.0.1", 0) as server:
        options = args(server.sockets[0].getsockname()[1])
        options += ["--duration", "0.25", "--name", "live", "--slots", "phone_02"]
        options += ["--baseline", baseline.run_id]
        result = await asyncio.to_thread(CliRunner().invoke, app, options)
    assert result.exit_code == 0, (result.output, result.exception)
    assert requests == [("GET", "http://mock:18760/api/v1/racks/r8/slots")]
    assert subscriptions == ["/ws/mock-phone/phone_02"] and commands == []
    report = read_json(next(tmp_path.glob("*_live/arena_report.json")))
    assert report.baseline == baseline and report.counts["strokes"] == 1
    assert report.candidate.role == "loom_candidate" and report.candidate.name == "live"
    assert report.candidate.baseline_source == "gateway_probe"
    rid = report.candidate.run_id
    assert rid in result.output and "strokes=1" in result.output
    assert str(next(tmp_path.glob("*_live/arena_report.html"))) in result.output
    with SessionStore(tmp_path / "capture.db") as db:
        (s,) = db.sessions(rid)
        assert (s.slot_id, s.device_kind, s.slot_pos_mm) == ("phone_02", "virtual_stage", (135, 75))
        assert (s.screen_w, s.screen_h) == (390, 844) and s.ended_at_ms is not None
        (stroke,) = db.strokes(rid)
        assert stroke.start_ts_ms == 1000.25 and stroke.kind == "swipe"
        assert any(event.event_type == "swipe.rebound" for event in db.events(rid))


async def test_capture_disconnected_stage_preserves_partial_run(rack, tmp_path):
    args, _ = rack

    async def disconnect(ws):
        await ws.send(frame("down", 200, 100))
        await ws.send(frame("up", 360, 280))

    async with websockets.serve(disconnect, "127.0.0.1", 0) as server:
        options = args(server.sockets[0].getsockname()[1])
        options += ["--slots", "phone_01", "--duration", "2"]
        result = await asyncio.to_thread(CliRunner().invoke, app, options)
    assert result.exit_code == 1 and "Capture failed" in result.output
    with SessionStore(tmp_path / "capture.db") as db:
        (run,) = db.list_runs()
        assert run["stroke_count"] == 1 and run["run_id"] in result.output
        assert db.sessions(run["run_id"])[0].ended_at_ms is not None


def test_capture_ctrl_c_finalizes_all_discovered_slots(rack, tmp_path, monkeypatch):
    args, _ = rack

    @asynccontextmanager
    async def interrupt(bridge):
        bridge.consume(frame("down", 800, 100), "phone_01")
        bridge.consume(frame("up", 1100, 280), "phone_01")
        # First SIGINT in asyncio.run cancels the main task.
        asyncio.current_task().cancel()
        yield

    monkeypatch.setattr(VirtualStageBridge, "listen", interrupt)
    result = CliRunner().invoke(app, args())
    assert result.exit_code == 0 and "Interrupted" in result.output
    with SessionStore(tmp_path / "capture.db") as db:
        (run,) = db.list_runs()
        assert run["name"] == "weaver_live" and run["stroke_count"] == 1
        sessions = db.sessions(run["run_id"])
        assert {s.slot_id for s in sessions} == {"phone_01", "phone_02"}
        assert all(s.ended_at_ms is not None for s in sessions)


@pytest.mark.parametrize(
    "option",
    [
        ["--duration", "0"],
        ["--duration", "nan"],
        ["--name", " "],
        ["--slots", "phone_01, phone_01"],
        ["--slots", "unknown"],
        ["--baseline", "unknown"],
    ],
)
def test_capture_invalid_options_do_not_start_a_run(rack, tmp_path, option):
    args, _ = rack
    result = CliRunner().invoke(app, args() + option)
    assert result.exit_code == 2, (result.output, result.exception)
    with SessionStore(tmp_path / "capture.db") as db:
        assert not db.list_runs()
