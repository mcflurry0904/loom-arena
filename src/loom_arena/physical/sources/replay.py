"""Synthetic fixture with known geometry. Real saved L4 streams can be re-scored separately."""

from datetime import UTC, datetime
from math import cos, pi
from uuid import uuid4

from ..attribution import attribute
from ..metrics import evaluate
from ..projection import Projection
from ..schemas import ActionRecord, Data, EvalReport, Plan, Point, RawTouchEvent, Slot


def replay_saved(report: EvalReport) -> EvalReport:
    """Re-slice saved contacts and remeasure without trusting previously computed scores."""
    replay = report.model_copy(deep=True)
    for a in replay.actions:
        events = a.orphans + [e for stroke in a.l4_strokes for e in stroke.events]
        a.orphans = []
        a.l4_strokes = []
        a.anomalies = []
        attribute(a, events)
    result = evaluate(replay.actions, replay.slots)
    replay.mode = "offline_replay"
    replay.banner = "内部联调参考 · 已存触控重算，原始来源为 " + report.banner
    replay.provenance = "probe_or_synthetic_ref"
    replay.mirror = None
    replay.environment["original_id"] = report.run_id
    replay.run_id = "phys_" + uuid4().hex
    replay.created_at_iso = datetime.now(UTC).isoformat()
    return replay.model_copy(update=result.model_dump() | {"checks": result.checks})


def nominal_slot(slot_id: str = "phone_01", width: int = 1080, height: int = 2400) -> Slot:
    # A browser cannot measure the panel in mm. These coordinates are for guidance only.
    return Slot(
        slot_id=slot_id,
        screen_resolution=(width, height),
        safe_margin_mm=2,
        calibration_points={
            "pixel": [(0, 0), (width, 0), (width, height), (0, height)],
            "physical_mm": [(0, 0), (72, 0), (72, 160), (0, 160)],
        },
    )


def ideal_plan(intent: Data, projection: Projection) -> Plan:
    if intent["type"] == "tap":
        p = intent["pixel_xy"]
        mm = projection.pixel_to_mm(p)
        dwell = intent["dwell_ms"]
        return Plan(
            l2_projected_px=[p],
            l2_mm=[mm],
            l2_time_ms=[0],
            dwell_ms=dwell,
            contact_mm=[mm, mm],
            contact_time_ms=[0, dwell],
        )
    a, b = (projection.pixel_to_mm(intent[key]) for key in ("start_px", "end_px"))
    points: list[Point] = []
    times = []
    for i in range(81):
        t = i / 80
        f = (1 - cos(pi * t)) / 2
        points.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))
        times.append(t * intent["duration_ms"])
    return Plan(
        l2_mm=points,
        l2_projected_px=list(map(projection.mm_to_pixel, points)),
        l2_time_ms=times,
        contact_mm=points,
        contact_time_ms=times,
    )


def replay_events(record: ActionRecord, start: float) -> list[RawTouchEvent]:
    points = record.l2_projected_px
    times = record.contact_time_ms
    if len(points) == 1:
        points = points * 2
    return [
        RawTouchEvent(
            slot_id=record.l1_intent["phone_id"],
            source="replay",
            action="down" if i == 0 else "up" if i == len(points) - 1 else "move",
            x_px=x + 0.3,
            y_px=y - 0.2,
            t_host_ms=start + t,
            t_client_ms=start + t,
        )
        for i, ((x, y), t) in enumerate(zip(points, times, strict=True))
    ]
