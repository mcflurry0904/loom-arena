import sqlite3

import pytest

from loom_arena.config import Probe, load_config, load_strategy, resolve_arena_config_path
from loom_arena.models import Run, Session, TouchStroke, UiEvent
from loom_arena.storage import SessionStore


def test_config(tmp_path, monkeypatch):
    file = resolve_arena_config_path()
    monkeypatch.chdir(tmp_path)
    assert resolve_arena_config_path() == file
    assert load_config(file).arena.port == 8790
    assert load_config(preset="virtual").probe.mode == "gateway"
    web = load_config(preset="cloth_web").cloth.interference
    assert web.default_probability == 0.15 and len(web.types) == 3
    for name in ["naive_round_robin", "burst_randomized"]:
        assert load_strategy(name).name == name
    with pytest.raises(ValueError):
        load_config(preset="../foo")
    with pytest.raises(ValueError):
        Probe(slots=["a", "a"])


def test_workspace_overlay(tmp_path, monkeypatch):
    import shutil

    from loom_arena.config import strategy_directory

    project = tmp_path / "loom-arena"
    shutil.copytree(resolve_arena_config_path().parent, project / "config")
    runtime = tmp_path / "loom-workspace" / ".runtime"
    runtime.mkdir(parents=True)
    overlay = runtime / "loom-arena.yaml"
    overlay.write_text(
        "base_config: ../../loom-arena/config/arena.yaml\n"
        "arena: {host: 127.0.0.1, port: 18791}\n"
        "gateway: {base_url: 'http://127.0.0.1:18760'}\n"
        "virtual_stage: {ws_base_url: 'ws://127.0.0.1:18770'}\n"
        "probe: {mode: gateway, actions_per_slot: 24}\n",
        encoding="utf8",
    )
    monkeypatch.chdir(runtime)
    cfg = load_config(overlay)
    assert cfg.arena.port == 18791 and cfg.gateway.base_url.endswith(":18760")
    assert cfg.virtual_stage.ws_base_url.endswith(":18770")
    assert cfg.probe.actions_per_slot == 24 and cfg.probe.mode == "gateway"
    assert cfg.arena.db_path == project / "data/loom_arena.sqlite3"
    assert cfg.arena.artifacts_dir == project / "artifacts"
    assert strategy_directory(overlay) == project / "config/probes"
    assert load_strategy("burst_randomized", overlay).name == "burst_randomized"
    web = load_config(overlay, "cloth_web")
    assert web.cloth.interference.default_probability == 0.15
    assert web.arena.port == 18791 and web.arena.host == "127.0.0.1"
    assert load_config(overlay, "virtual").gateway.base_url == cfg.gateway.base_url
    assert cfg.weaver_url is None
    overlay.write_text(
        "base_config: ../../loom-arena/config/arena.yaml\n"
        "weaver_url: 'http://127.0.0.1:8790'\n",
        encoding="utf8",
    )
    assert load_config(overlay).weaver_url == "http://127.0.0.1:8790"
    overlay.write_text(
        "base_config: ../../loom-arena/config/arena.yaml\n"
        "weaver_url: 'ftp://127.0.0.1:8790'\n",
        encoding="utf8",
    )
    with pytest.raises(ValueError):
        load_config(overlay)
    overlay.write_text("base_config: loom-arena.yaml", encoding="utf8")
    with pytest.raises(ValueError, match="Nested"):
        load_config(overlay)


def test_roundtrip(tmp_path):
    path = tmp_path / "replay.jsonl"
    with SessionStore(tmp_path / "a.db") as db:
        assert db.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert db.db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        run = db.create_run(
            Run(name="样本", role="human_baseline", baseline_source="synthetic_reference")
        )
        rid = run.run_id
        session = db.create_session(
            Session(run_id=rid, account_id="a", slot_id="b", scene="mixed", slot_pos_mm=(20, 30))
        )
        sid = session.session_id
        strokes = [
            TouchStroke(
                session_id=sid,
                kind="tap",
                points=[(5, 5, i, None, None, None), (5, 5, i + 80, 1, 2, 0.5)],
            )
            for i in range(1000)
        ]
        events = [
            UiEvent(session_id=sid, event_type="test", ts_ms=i, payload={"n": i})
            for i in range(1000)
        ]
        db.write(strokes, events)
        assert db.strokes(rid, sid) == strokes and db.events(rid, slot_id="b") == events
        assert not db.events(rid, slot_id="c")
        with pytest.raises(sqlite3.IntegrityError):
            db.write([strokes[0].model_copy(update={"stroke_id": "new"})], events[:1])
        assert db.list_runs()[0]["stroke_count"] == 1000
        closed = db.end_session(sid)
        with pytest.raises(ValueError):
            db.write(strokes)
        db.export_jsonl(rid, path)
    with SessionStore(":memory:") as other:
        assert other.import_jsonl(path) == run
        assert (
            other.sessions(rid) == [closed]
            and other.strokes(rid) == strokes
            and other.events(rid) == events
        )
        other.delete_run(rid)
        assert not other.strokes(rid)
        with pytest.raises(KeyError):
            other.get_run(rid)


def test_source():
    with pytest.raises(ValueError):
        Run(name="fake", role="human_baseline", baseline_source="sim_probe")
    with SessionStore(":memory:") as db:
        run = db.create_run(
            Run(name="real", role="human_baseline", baseline_source="recorded_human")
        )
        with pytest.raises(ValueError):
            db.create_session(
                Session(
                    run_id=run.run_id,
                    account_id="a",
                    slot_id="b",
                    scene="mixed",
                    device_kind="sim_local",
                )
            )
