"""One serialized writer, WAL readers and transactional JSONL replay."""

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from threading import RLock
from typing import Any, Self

from .models import Run, Session, TouchStroke, UiEvent, now_ms

DDL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS runs(
 run_id TEXT PRIMARY KEY, name TEXT, role TEXT, baseline_source TEXT,
 strategy_name TEXT, created_at_ms REAL, metadata_json TEXT);
CREATE TABLE IF NOT EXISTS sessions(
 session_id TEXT PRIMARY KEY, run_id TEXT REFERENCES runs ON DELETE CASCADE,
 account_id TEXT, slot_id TEXT, scene TEXT, device_kind TEXT, screen_w INTEGER, screen_h INTEGER,
 slot_pos_x_mm REAL, slot_pos_y_mm REAL, started_at_ms REAL, ended_at_ms REAL, metadata_json TEXT);
CREATE TABLE IF NOT EXISTS touch_strokes(
 stroke_id TEXT PRIMARY KEY, session_id TEXT REFERENCES sessions ON DELETE CASCADE,
 run_id TEXT, slot_id TEXT, account_id TEXT, kind TEXT, start_ts_ms REAL, end_ts_ms REAL,
 duration_ms REAL, start_x REAL,start_y REAL,end_x REAL,end_y REAL,
 target_id TEXT, target_bbox_json TEXT, has_native_ellipse INTEGER, points_json TEXT);
CREATE TABLE IF NOT EXISTS ui_events(
 event_id TEXT PRIMARY KEY, session_id TEXT REFERENCES sessions ON DELETE CASCADE,
 run_id TEXT, slot_id TEXT, account_id TEXT, scene TEXT, event_type TEXT, ts_ms REAL, payload_json TEXT);
CREATE INDEX IF NOT EXISTS session_run ON sessions(run_id);
CREATE INDEX IF NOT EXISTS stroke_time ON touch_strokes(run_id,start_ts_ms);
CREATE INDEX IF NOT EXISTS event_time ON ui_events(run_id,ts_ms);
"""


def encode(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _decode(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["metadata"] = json.loads(data.pop("metadata_json"))
    if "slot_pos_x_mm" in data:
        x, y = data.pop("slot_pos_x_mm"), data.pop("slot_pos_y_mm")
        data["slot_pos_mm"] = None if x is None else (x, y)
    return data


class SessionStore:
    def __init__(self, path: Path | str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(DDL)
        self.lock = RLock()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        with self.lock:
            self.db.close()

    def _insert_run(self, r: Run) -> None:
        self.db.execute(
            "INSERT INTO runs VALUES(?,?,?,?,?,?,?)",
            (
                r.run_id,
                r.name,
                r.role,
                r.baseline_source,
                r.strategy_name,
                r.created_at_ms,
                encode(r.metadata),
            ),
        )

    def create_run(self, r: Run) -> Run:
        with self.lock, self.db:
            self._insert_run(r)
        return r

    def get_run(self, run_id: str) -> Run:
        with self.lock:
            row = self.db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not row:
                raise KeyError(run_id)
            return Run(**_decode(row))

    def list_runs(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.db.execute("""SELECT r.*,
                (SELECT count(*) FROM sessions WHERE run_id=r.run_id) AS session_count,
                (SELECT count(*) FROM touch_strokes WHERE run_id=r.run_id) AS stroke_count,
                (SELECT count(*) FROM ui_events WHERE run_id=r.run_id) AS event_count
                FROM runs r ORDER BY created_at_ms DESC""")
            return [_decode(row) for row in rows]

    def delete_run(self, run_id: str) -> None:
        with self.lock, self.db:
            self.db.execute("DELETE FROM runs WHERE run_id=?", (run_id,))

    def _insert_session(self, s: Session) -> None:
        run = self.get_run(s.run_id)
        if run.baseline_source == "recorded_human" and s.device_kind in (
            "virtual_stage",
            "sim_local",
        ):
            raise ValueError("Simulated sources cannot be recorded_human")
        self.db.execute(
            "INSERT INTO sessions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                s.session_id,
                s.run_id,
                s.account_id,
                s.slot_id,
                s.scene,
                s.device_kind,
                s.screen_w,
                s.screen_h,
                *(s.slot_pos_mm or (None, None)),
                s.started_at_ms,
                s.ended_at_ms,
                encode(s.metadata),
            ),
        )

    def create_session(self, s: Session) -> Session:
        with self.lock, self.db:
            self._insert_session(s)
        return s

    def get_session(self, sid: str) -> Session:
        with self.lock:
            row = self.db.execute("SELECT * FROM sessions WHERE session_id=?", (sid,)).fetchone()
            if not row:
                raise KeyError(sid)
            return Session(**_decode(row))

    def sessions(self, run_id: str) -> list[Session]:
        with self.lock:
            return [
                Session(**_decode(r))
                for r in self.db.execute(
                    "SELECT * FROM sessions WHERE run_id=? ORDER BY started_at_ms", (run_id,)
                )
            ]

    def end_session(self, sid: str, ts: float | None = None) -> Session:
        with self.lock, self.db:
            self.db.execute(
                "UPDATE sessions SET ended_at_ms=COALESCE(ended_at_ms,?) WHERE session_id=?",
                (ts if ts is not None else now_ms(), sid),
            )
            return self.get_session(sid)

    def _write(
        self, strokes: Iterable[TouchStroke], events: Iterable[UiEvent], replay: bool = False
    ) -> None:
        cache: dict[str, Session] = {}

        def info(sid: str) -> Session:
            if sid not in cache:
                cache[sid] = self.get_session(sid)
                if not replay and cache[sid].ended_at_ms is not None:
                    raise ValueError("Session ended")
            return cache[sid]

        def stroke_row(t: TouchStroke) -> tuple[Any, ...]:
            s = info(t.session_id)
            return (
                t.stroke_id,
                s.session_id,
                s.run_id,
                s.slot_id,
                s.account_id,
                t.kind,
                t.start_ts_ms,
                t.end_ts_ms,
                t.duration_ms,
                *t.points[0][:2],
                *t.points[-1][:2],
                t.target_id,
                encode(t.target_bbox_px),
                t.has_native_ellipse,
                encode(t.points),
            )

        def event_row(e: UiEvent) -> tuple[Any, ...]:
            s = info(e.session_id)
            return (
                e.event_id,
                s.session_id,
                s.run_id,
                s.slot_id,
                s.account_id,
                s.scene,
                e.event_type,
                e.ts_ms,
                encode(e.payload),
            )

        self.db.executemany(
            "INSERT INTO touch_strokes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            map(stroke_row, strokes),
        )
        self.db.executemany(
            "INSERT INTO ui_events VALUES(?,?,?,?,?,?,?,?,?)", map(event_row, events)
        )

    def write(self, strokes: Iterable[TouchStroke] = (), events: Iterable[UiEvent] = ()) -> None:
        with self.lock, self.db:
            self._write(strokes, events)

    def _rows(
        self, run_id: str, sid: str | None, slot: str | None, table: str, order: str
    ) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(
                f"""SELECT * FROM {table} WHERE run_id=?
                AND (? IS NULL OR session_id=?) AND (? IS NULL OR slot_id=?) ORDER BY {order}""",
                (run_id, sid, sid, slot, slot),
            ).fetchall()

    def strokes(
        self, run_id: str, session_id: str | None = None, slot_id: str | None = None
    ) -> list[TouchStroke]:
        return [
            TouchStroke(
                stroke_id=r["stroke_id"],
                session_id=r["session_id"],
                kind=r["kind"],
                points=json.loads(r["points_json"]),
                target_id=r["target_id"],
                target_bbox_px=json.loads(r["target_bbox_json"]),
            )
            for r in self._rows(run_id, session_id, slot_id, "touch_strokes", "start_ts_ms")
        ]

    def events(
        self, run_id: str, session_id: str | None = None, slot_id: str | None = None
    ) -> list[UiEvent]:
        return [
            UiEvent(
                event_id=r["event_id"],
                session_id=r["session_id"],
                event_type=r["event_type"],
                ts_ms=r["ts_ms"],
                payload=json.loads(r["payload_json"]),
            )
            for r in self._rows(run_id, session_id, slot_id, "ui_events", "ts_ms")
        ]

    def export_jsonl(self, run_id: str, path: Path) -> None:
        with self.lock, path.open("w", encoding="utf8") as out:
            for kind, rows in (
                ("run", [self.get_run(run_id)]),
                ("session", self.sessions(run_id)),
                ("stroke", self.strokes(run_id)),
                ("event", self.events(run_id)),
            ):
                for obj in rows:
                    out.write(encode([kind, obj.model_dump(by_alias=True)]) + "\n")

    def import_jsonl(self, path: Path) -> Run:
        with self.lock, self.db, path.open(encoding="utf8") as src:
            kind, data = json.loads(next(src, "[]"))
            if kind != "run":
                raise ValueError("Missing run")
            run = Run.model_validate(data)
            self._insert_run(run)
            seen: set[str] = set()
            for line in src:
                kind, data = json.loads(line)
                if kind == "session" and data["run_id"] == run.run_id:
                    self._insert_session(Session.model_validate(data))
                    seen.add(data["session_id"])
                elif kind in ("stroke", "event") and data["session_id"] in seen:
                    if kind == "stroke":
                        self._write([TouchStroke.model_validate(data)], [], True)
                    else:
                        self._write([], [UiEvent.model_validate(data)], True)
                else:
                    raise ValueError("Unexpected record")
            return run
