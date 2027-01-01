"""四张原始记录表保持原样。默认卷和报告单独保存，删除卷子时一起清理。"""

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from threading import RLock
from typing import Any, Self

from .exams.models import AuditReport
from .models import ArenaReport, Run, Session, TouchStroke, UiEvent, now_ms
from .physical.mirror_compare import compare
from .physical.schemas import EvalReport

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
CREATE TABLE IF NOT EXISTS arena_default(
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 run_id TEXT NOT NULL REFERENCES runs ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS arena_results(
 candidate TEXT REFERENCES runs ON DELETE CASCADE,
 baseline TEXT REFERENCES runs ON DELETE CASCADE,
 created REAL NOT NULL, score REAL, verdict TEXT, report TEXT NOT NULL,
 PRIMARY KEY(candidate, baseline));
CREATE TABLE IF NOT EXISTS exam_results(
 run_id TEXT PRIMARY KEY,
 kind TEXT NOT NULL CHECK(kind IN ('physical','human_mirror','audit')),
 exam_id TEXT NOT NULL, mode TEXT NOT NULL, title TEXT NOT NULL, created REAL NOT NULL,
 verdict TEXT NOT NULL, provenance TEXT NOT NULL, report TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS exam_recent ON exam_results(kind,exam_id,created DESC);
CREATE TABLE IF NOT EXISTS capture_traces(
 run_id TEXT REFERENCES runs ON DELETE CASCADE,
 stroke_id TEXT PRIMARY KEY REFERENCES touch_strokes ON DELETE CASCADE,
 trace_id TEXT NOT NULL);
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

    def record_traces(self, rid: str, traces: dict[str, str]) -> None:
        with self.lock, self.db:
            self.db.executemany(
                "INSERT INTO capture_traces VALUES(?,?,?)",
                [(rid, sid, tid) for sid, tid in traces.items()],
            )

    def verified_traces(self, rid: str) -> dict[str, str]:
        with self.lock:
            return dict(
                self.db.execute(
                    "SELECT stroke_id,trace_id FROM capture_traces WHERE run_id=?", (rid,)
                )
            )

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

    def check_reference(self, rid: str, *, human_only: bool = False) -> None:
        with self.lock:
            run = self.get_run(rid)
            if run.role != "human_baseline" or (
                human_only and run.baseline_source != "recorded_human"
            ):
                raise ValueError("请选择真人录制的标准卷。")
            if not self.db.execute(
                "SELECT 1 FROM touch_strokes WHERE run_id=? LIMIT 1", (rid,)
            ).fetchone():
                raise ValueError("这份标准卷还没有动作，请先在手机上录制。")

    def edit_run(self, rid: str, name: str | None, make_default: bool) -> None:
        with self.lock, self.db:
            self.get_run(rid)
            if make_default:
                self.check_reference(rid, human_only=True)
                self.db.execute("INSERT OR REPLACE INTO arena_default VALUES(1,?)", (rid,))
            if name is not None:
                self.db.execute("UPDATE runs SET name=? WHERE run_id=?", (name, rid))

    def remember(self, report: ArenaReport) -> None:
        data = report.model_dump_json()
        with self.lock, self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO arena_results VALUES(?,?,?,?,?,?)",
                (
                    report.candidate.run_id,
                    report.baseline.run_id,
                    report.created_at_ms,
                    report.total_score,
                    report.verdict,
                    data,
                ),
            )

    def save_exam(self, report: EvalReport | AuditReport) -> None:
        """Append an immutable snapshot. Pair compatible human attempts by target geometry."""
        with self.lock, self.db:
            if isinstance(report, AuditReport):
                fields = (
                    "audit",
                    "adversarial_blind_audit",
                    "offline_replay",
                    "考官自检",
                    report.verdict,
                )
            else:
                kind = "human_mirror" if report.mode == "human_mirror" else "physical"
                fields = (
                    kind,
                    report.suite_name,
                    report.mode,
                    report.summary["title"],
                    report.overall_status,
                )
                if kind == "physical" and not report.mirror:
                    for row in self.db.execute(
                        "SELECT report FROM exam_results WHERE kind='human_mirror' AND exam_id=? ORDER BY created DESC",
                        (report.suite_name,),
                    ):
                        human = EvalReport.model_validate_json(row[0])
                        try:
                            report.mirror = compare(report, human)
                        except ValueError:
                            continue
                        break
            self.db.execute(
                "INSERT INTO exam_results VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    report.run_id,
                    *fields[:4],
                    now_ms(),
                    fields[4],
                    report.provenance,
                    report.model_dump_json(),
                ),
            )

    def exam_library(self) -> list[dict[str, Any]]:
        with self.lock:
            return [
                dict(r)
                for r in self.db.execute(
                    "SELECT run_id,kind,exam_id,mode,title,created,verdict,provenance FROM exam_results ORDER BY created DESC,rowid DESC"
                )
            ]

    def rename_exam(self, rid: str, name: str) -> None:
        """Only the archive label is editable. Keep the original report and exports intact."""
        with self.lock, self.db:
            changed = self.db.execute("UPDATE exam_results SET title=? WHERE run_id=?", (name, rid))
            if not changed.rowcount:
                raise KeyError(rid)

    def delete_exam(self, rid: str) -> None:
        """Remove one archived snapshot, leaving exports and other snapshots intact."""
        with self.lock, self.db:
            changed = self.db.execute("DELETE FROM exam_results WHERE run_id=?", (rid,))
            if not changed.rowcount:
                raise KeyError(rid)

    def exam_result(self, rid: str) -> EvalReport | AuditReport:
        with self.lock:
            row = self.db.execute(
                "SELECT kind,report FROM exam_results WHERE run_id=?", (rid,)
            ).fetchone()
            if not row:
                raise KeyError(rid)
            if row[0] == "audit":
                return AuditReport.model_validate_json(row[1])
            return EvalReport.model_validate_json(row[1])

    def latest_results(self) -> tuple[EvalReport | None, ArenaReport | None, AuditReport | None]:
        with self.lock:
            rows = self.exam_library()
            machine = next((r for r in rows if r["kind"] == "physical"), None)
            audit = next((r for r in rows if r["kind"] == "audit"), None)
            a = self.exam_result(audit["run_id"]) if audit else None
            p = self.exam_result(machine["run_id"]) if machine else None
            b = self.db.execute(
                "SELECT candidate,baseline FROM arena_results ORDER BY created DESC LIMIT 1"
            ).fetchone()
            return (
                p if isinstance(p, EvalReport) else None,
                self.result(*b) if b else None,
                a if isinstance(a, AuditReport) else None,
            )

    def result(self, candidate: str, baseline: str) -> ArenaReport:
        with self.lock:
            row = self.db.execute(
                "SELECT report FROM arena_results WHERE candidate=? AND baseline=?",
                (candidate, baseline),
            ).fetchone()
            if not row:
                raise KeyError(candidate)
            report = ArenaReport.model_validate_json(row[0])
            # 改备注不必重新算分。快照保留当时的来源、样本数和权重。
            report.candidate.name = self.get_run(candidate).name
            report.baseline.name = self.get_run(baseline).name
            return report

    def library(self, connected: set[str]) -> dict[str, Any]:
        with self.lock:
            default = self.db.execute("SELECT run_id FROM arena_default").fetchone()
            results = self.db.execute(
                "SELECT candidate,baseline,created,score,verdict FROM arena_results ORDER BY created"
            )
            latest = {r["candidate"]: dict(r) for r in results}
            live = {
                s["run_id"]
                for s in self.db.execute(
                    "SELECT run_id, session_id FROM sessions WHERE ended_at_ms IS NULL"
                )
                if s["session_id"] in connected
            }
            runs = self.list_runs()
            for r in runs:
                r.pop("metadata")
                r.update(online=r["run_id"] in live, report=latest.get(r["run_id"]))
            return {"runs": runs, "default": default[0] if default else None}

    def activity(self, rid: str, connected: set[str]) -> dict[str, Any]:
        with self.lock:
            sessions = self.sessions(rid)
            slots = dict.fromkeys((s.slot_id for s in sessions), 0)
            slots.update(
                self.db.execute(
                    "SELECT slot_id,count(*) FROM touch_strokes WHERE run_id=? GROUP BY slot_id",
                    (rid,),
                ).fetchall()
            )
            return {
                "slots": slots,
                "online": sum(s.session_id in connected for s in sessions),
                "ended": bool(sessions) and all(s.ended_at_ms is not None for s in sessions),
                "sessions": len(sessions),
            }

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
