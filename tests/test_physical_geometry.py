from math import inf, nan

import numpy as np
import pytest

from loom_arena.physical.attribution import EventBuffer, attribute, contact_area
from loom_arena.physical.clock_sync import CLOCK_ROUNDS, estimate_clock
from loom_arena.physical.projection import CalibrationError, Projection
from loom_arena.physical.schemas import ActionRecord, RawTouchEvent, Slot


@pytest.fixture
def phone():
    return Slot(
        slot_id="a",
        screen_resolution=(1080, 2400),
        safe_margin_mm=2,
        calibration_points={
            "pixel": [(0, 0), (1080, 0), (1080, 2400), (0, 2400)],
            "physical_mm": [(0, 0), (108, 0), (108, 240), (0, 240)],
        },
    )


def test_perspective_with_large_origin(phone):
    # The center maps to the intersection of diagonals of this mirrored trapezoid.
    points = phone.calibration_points
    points["physical_mm"] = [
        (1_000_000, 2_000_000),
        (1_000_108, 2_000_000),
        (1_000_054, 1_999_880),
        (1_000_000, 1_999_880),
    ]
    proj = Projection(phone)
    for px, mm in zip(points["pixel"], points["physical_mm"], strict=True):
        assert proj.pixel_to_mm(px) == pytest.approx(mm, abs=1e-7)
        assert proj.mm_to_pixel(mm) == pytest.approx(px, abs=1e-6)
    assert proj.pixel_to_mm((540, 1200)) == pytest.approx((1_000_036, 1_999_920), abs=1e-7)
    p = (321, 1234)
    assert proj.mm_to_pixel(proj.pixel_to_mm(p)) == pytest.approx(p, abs=1e-6)
    with pytest.raises(CalibrationError, match="infinity"):
        proj.pixel_to_mm((0, -2400))
    with pytest.raises(CalibrationError, match="non-finite"):
        proj.mm_to_pixel((nan, 0))


@pytest.mark.parametrize("field", ["pixel", "physical_mm"])
@pytest.mark.parametrize(
    ("corners", "error"),
    [
        ([(0, 0), (2, 0), (2, 2)], "calibration_points"),
        ([(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)], "calibration_points"),
        ([(0, 0), (2, 0), (2, nan), (0, 2)], "calibration_points"),
        ([(0, 0), (2, 0), (2, 0), (0, 2)], "strictly convex"),
        ([(0, 0), (1, 0), (2, 0), (0, 2)], "strictly convex"),
        ([(0, 0), (2, 0), (0.5, 0.5), (0, 2)], "strictly convex"),
        ([(0, 0), (2, 2), (2, 0), (0, 2)], "strictly convex"),
        ([(0, 0), (1, 0), (1, 1e-10), (0, 1e-10)], "ill-conditioned"),
    ],
)
def test_reject_bad_geometry(phone, field, corners, error):
    phone.calibration_points[field] = corners
    with pytest.raises(ValueError, match=error):
        Projection(phone)


def test_singular_inverse(phone, monkeypatch):
    def singular(_):
        raise np.linalg.LinAlgError()

    monkeypatch.setattr(np.linalg, "inv", singular)
    with pytest.raises(CalibrationError, match="singular calibration for a"):
        Projection(phone)


def test_physical_margin(phone):
    mapper = Projection(phone).mapper
    assert mapper.is_inside_phone_safe_zone("a", 2, 100)
    assert not mapper.is_inside_phone_safe_zone("a", 1.99, 100)
    assert not mapper.is_inside_phone_safe_zone("a", -5, 100)
    with pytest.raises(CalibrationError, match="unknown phone"):
        mapper.mm_to_pixel("other", (10, 10))
    phone.safe_margin_mm = 0
    assert Projection(phone).mapper.is_inside_phone_safe_zone("a", 1, 100)


def test_extract_contact_timeline(phone):
    proj = Projection(phone)
    segments = [
        {"kind": "dwell", "duration_ms": 300},
        {"kind": "rapid", "target_xy_mm": [5, 4]},
        {"kind": "rapid", "target_xy_mm": [10, 20]},
        {"kind": "z_down"},
        {"kind": "dwell", "duration_ms": 50},
        {"kind": "z_up"},
    ]
    tap = proj.extract({"segments": segments})
    assert tap.dwell_ms == 50 and tap.l2_projected_px[0] == pytest.approx((100, 200))
    segments.insert(-1, {"kind": "linear", "duration_ms": 100, "target_xy_mm": [10, 30]})
    segments.insert(-1, {"kind": "dwell", "duration_ms": 25})
    swipe = proj.extract({"segments": segments})
    assert swipe.dwell_ms == 75 and swipe.speed_mm_s == [100]
    assert swipe.l2_time_ms == [0, 150] and swipe.contact_time_ms == [0, 50, 150, 175]
    assert swipe.contact_mm == [(10, 20), (10, 20), (10, 30), (10, 30)]
    assert swipe.l2_projected_px[-1] == pytest.approx((100, 300))
    with pytest.raises(ValueError, match="incomplete"):
        proj.extract({"segments": segments[:-1]})
    with pytest.raises(ValueError, match="missing rapid"):
        proj.extract({"segments": segments[3:]})
    with pytest.raises(ValueError, match="invalid contact"):
        proj.extract({"segments": segments[:4] + [{"kind": "linear"}]})


def test_clock_filters_high_latency_outliers():
    rounds = [
        (0, 102, 104, 6),
        (0, 151, 152, 55),
        (0, 101, 103, 4),
        (0, 103, 104, 7),
        (0, 103, 104, 98),
    ]
    clock = estimate_clock(rounds)
    assert clock.rounds == CLOCK_ROUNDS == 5
    assert clock.offset_ms == 100 and clock.rtt_median_ms == 6
    assert estimate_clock([(0, 1, 2.5, 1)]).rtt_median_ms == 0


@pytest.mark.parametrize(
    "samples", [[], [(0, 1, 2, nan)], [(0, 2, 1, 3)], [(4, 1, 2, 3)], [(0, 1, 7, 2)]]
)
def test_invalid_clock(samples):
    with pytest.raises(ValueError):
        estimate_clock(samples)


def event(t, kind, slot="a", pointer=0):
    return RawTouchEvent(
        slot_id=slot,
        action=kind,
        pointer_id=pointer,
        x_px=0,
        y_px=1,
        t_client_ms=t,
        t_host_ms=t,
        source="replay",
    )


def record(status="completed"):
    return ActionRecord(
        trace_id="x", status=status, label="", module="", l1_intent={"phone_id": "a"}
    )


def test_quiet_windows_filter_stale_and_consume_once():
    buf = EventBuffer()
    for t, kind in enumerate(["up", "down", "up", "down", "move", "up", "down", "cancel"]):
        buf.push(event(t, kind))
    buf.push(event(3, "down", "b"))
    first = record()
    attribute(first, buf.drain_events("a", 1, 5))
    assert first.anomalies == ["split"] and first.main.duration == 2
    buf.push(event(5, "up"))
    assert buf.drain_window(2, 5) == [event(3, "down", "b")]
    buf.push(event(4, "up", "new"))
    assert not buf.drain_window(2, 5)
    second = record()
    attribute(second, buf.drain_window(4, 8))
    assert second.anomalies == ["stuck"] and not second.orphans
    assert not buf.pending
    with pytest.raises(ValueError):
        buf.drain_window(5, 4)


def test_cross_slot_phantoms_never_merge():
    r = record()
    attribute(r, [event(9, "up"), event(1, "down"), event(2, "down", "b"), event(4, "up", "b")])
    assert r.main.duration == 8 and not r.anomalies
    assert r.phantom_count == 1 and not r.orphans
    missed = record()
    attribute(missed, [event(2, "down", "b")])
    assert missed.phantom_count == 1 and missed.anomalies == ["missed"]
    rejected = record("rejected")
    attribute(rejected, [])
    assert not rejected.anomalies


def test_incomplete_strokes():
    r = record()
    attribute(r, [event(1, "move")])
    assert r.anomalies == ["missed", "stuck"] and len(r.orphans) == 1
    r = record()
    attribute(r, [event(1, "down"), event(2, "down", pointer=1), event(3, "up")])
    assert r.anomalies == ["split", "stuck"]
    assert r.main.duration == 2 and len(r.l4_strokes[1].events) == 1


def test_contact_units_and_validity():
    assert contact_area(3, 2) == 6
    for bad in [(1, None), (None, 1), (nan, 1), (inf, 1), (1, 2), (3, 0), (1, -1)]:
        assert contact_area(*bad) is None
