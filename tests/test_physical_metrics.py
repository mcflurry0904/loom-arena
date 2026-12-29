"""故障在坐标、时序或笔画层注入，不能用标签暗示答案。"""

from math import cos, radians, sin

import numpy as np
import pytest
import yaml

from loom_arena.physical.attribution import attribute
from loom_arena.physical.metrics import evaluate, frechet, velocity
from loom_arena.physical.mirror_compare import compare
from loom_arena.physical.projection import Projection
from loom_arena.physical.schemas import ActionRecord, EvalReport
from loom_arena.physical.sources.replay import ideal_plan, nominal_slot, replay_events

SLOTS = {"s": nominal_slot("s"), "b": nominal_slot("b", 720, 1600)}


def action(
    module="grid_accuracy",
    xy=(300, 600),
    duration=85,
    start=0,
    slot="s",
    direction="",
    burst=False,
    interval=0,
):
    intent = {"phone_id": slot, "type": "tap", "pixel_xy": xy, "dwell_ms": duration}
    if module == "swipe_fidelity":
        intent = {
            "phone_id": slot,
            "type": "swipe",
            "start_px": xy,
            "end_px": (800, 600),
            "duration_ms": 500,
        }
    plan = ideal_plan(intent, Projection(SLOTS[slot]))
    record = ActionRecord(
        module=module,
        label="普通题",
        trace_id="case",
        l1_intent=intent,
        status="completed",
        direction=direction,
        burst=burst,
        interval_ms=interval,
        **plan.model_dump(),
    )
    attribute(record, replay_events(record, start))
    return record


def test_rotation_translation_and_independent_planning():
    rows = [action(xy=(x, y)) for x in (200, 500, 800) for y in (200, 1100, 2000)]
    for row in rows:
        row.l1_intent["pixel_xy"] = [100, 100]
        row.label = "error"
    healthy = evaluate(rows, SLOTS)
    assert healthy.overall_status == "PASS"
    assert healthy.modules["grid_accuracy"]["mean_plan_error_mm"] > 20
    assert rows[0].metrics["error_px"] < 0.5
    t = radians(3.2)
    for row in rows:
        x, y = row.l2_projected_px[0]
        for e in row.main.events:
            e.x_px = cos(t) * x - sin(t) * y + 31
            e.y_px = sin(t) * x + cos(t) * y - 26
    result = evaluate(rows, SLOTS)
    assert result.overall_status == "FAIL"
    assert result.modules["grid_accuracy"]["estimated_rotation_deg"] == pytest.approx(3.2)


def test_bidirectional_backlash_isolates_small_biases():
    rows = []
    for xy in ((200, 600), (540, 1200), (800, 1800)):
        for d in ("x+", "x-", "y+", "y-"):
            a = action("backlash", xy=xy, direction=d)
            sign = 1 if d.endswith("+") else -1
            for e in a.main.events:
                if d.startswith("x"):
                    e.x_px += 6 * sign
                else:
                    e.y_px -= 5 * sign
            rows.append(a)
    result = evaluate(rows, SLOTS)
    assert result.overall_status == "FAIL"
    assert result.modules["grid_accuracy"]["status"] == "PASS"
    metrics = result.modules["backlash"]
    assert metrics["backlash_x_mm"] == pytest.approx(0.8)
    assert metrics["backlash_y_mm"] == pytest.approx(2 / 3)
    assert metrics["signed_y_mm"] < 0
    assert metrics["x_pairs"] == metrics["y_pairs"] == 3
    assert evaluate(rows[:1], SLOTS).overall_status == "WARN"


def test_swipe_geometry_and_velocity():
    # 稀疏规划的中点相距 30 px，不能被计入误差。
    assert frechet([(0, 0), (4, 0), (4, 4)], [(0, 0), (2, 0), (4, 0), (4, 2), (4, 4)]) == 0
    with pytest.raises(ValueError):
        frechet([], [(0, 0)])
    with pytest.raises(ValueError):
        frechet([(0, 0), (1e6, 0)], [(0, 0)])
    a = action("swipe_fidelity")
    result = evaluate([a], SLOTS)
    assert result.overall_status == "PASS"
    assert a.metrics["point_count"] == len(a.main.events)
    assert a.metrics["velocity_corr"] == pytest.approx(1)
    assert 0.4 < a.metrics["velocity_peak_ratio"] < 0.6
    assert a.metrics["tremor_psd_ratio"] < 0.01
    assert a.metrics["frechet_px"] < 0.5
    for e in a.main.events:
        e.y_px += 90
    assert evaluate([a], SLOTS).overall_status == "FAIL"
    assert a.metrics["max_normal_mm"] >= 5
    assert not np.any(velocity([(0, 0), (500, 0)], [10, 10.1]))
    for e in a.main.events:
        e.t_host_ms = 10
    assert evaluate([a], SLOTS).overall_status == "FAIL"
    assert a.metrics["velocity_corr"] is None and a.metrics["sample_rate_hz"] == 0


def test_swipe_split_stuck_and_missing():
    a = action("swipe_fidelity")
    events = a.l4_strokes.pop().events
    events[12].action = "up"
    events[13].action = "down"
    attribute(a, events[:-1])
    b = action()
    b.l4_strokes.clear()
    attribute(b, [])
    result = evaluate([a, b], SLOTS)
    assert result.overall_status == "FAIL"
    for key in ("split_touch_rate", "stuck_touch_rate", "miss_rate"):
        assert result.modules["touch_health"][key] == 0.5


def test_regression_drift_and_net_delay_patch():
    rows = [action("timing_solenoid", duration=d) for d in (30, 45, 60, 85, 150, 300, 500)]
    for a in rows:
        a.main.events[-1].t_host_ms += 8
    assert "25 ms" in evaluate(rows, SLOTS).patch_yaml
    rows[0].l4_strokes.clear()
    attribute(rows[0], [])
    rows[1].gcode_lines = ["M3 S1000", "G4 P0.030", "G4 P0.045", "M5", "G4 P0.019"]
    result = evaluate(rows, SLOTS)
    assert result.modules["timing_solenoid"]["deadband_ms"] == 45
    assert yaml.safe_load(result.patch_yaml) == {
        "z_actuator": {"engage_delay_ms": 22, "release_delay_ms": 19}
    }
    assert evaluate(rows[1:3], SLOTS).patch_yaml == ""
    for a in rows[1:]:
        a.main.events[-1].t_host_ms = a.dwell_ms * 1.35 + 33
    drift = evaluate(rows[1:], SLOTS)
    assert drift.overall_status == "FAIL"
    assert drift.patch_yaml == ""
    assert drift.modules["timing_solenoid"]["slope"] == pytest.approx(1.35)
    assert drift.modules["timing_solenoid"]["intercept_ms"] == pytest.approx(33)


def test_burst_cooldown_and_safety():
    rows = [action(burst=True, interval=130, start=t) for t in (0, 215, 430)]
    ok = evaluate(rows, SLOTS)
    assert ok.overall_status == "PASS"
    assert ok.modules["timing_solenoid"]["burst_min_gap_ms"] == 130
    rows[1].main.events[-1].t_host_ms += 60
    assert evaluate(rows, SLOTS).overall_status == "FAIL"
    rows[1].status = "rejected"
    rows[1].error = {"code": "SAFETY_VIOLATION"}
    assert evaluate(rows, SLOTS).modules["timing_solenoid"]["burst_safety_violation"]
    assert evaluate([], SLOTS).overall_status == "FAIL"


def test_relay_and_phantom():
    a = action("relay")
    b = action("relay", slot="b")
    assert evaluate([a], SLOTS).modules["relay"]["slot_rms_spread_mm"] is None
    a.phantom_count = 2
    result = evaluate([a, b], SLOTS)
    assert result.overall_status == "FAIL"
    relay = result.modules["relay"]
    assert relay["cross_slot_phantom_count"] == 2
    assert 0 < relay["slot_rms_spread_mm"] < 0.1
    assert relay["settling_error_mm"] == pytest.approx((0.13**0.5 / 15 + 0.13**0.5 / 10) / 2)


def report(mode):
    actions = [action(), action("swipe_fidelity")]
    for a in actions:
        for e in a.main.events:
            e.touch_major, e.touch_minor = 10, 8
    result = evaluate(actions, SLOTS)
    assert result.modules["touch_health"]["contact_area_cv"] == 0
    return EvalReport(
        mode=mode,
        slots=SLOTS,
        provenance="probe_or_synthetic_ref",
        banner="测试",
        run_id=mode,
        suite_name="any",
        created_at_iso="",
        environment={},
        summary={},
        actions=actions,
        **result.model_dump(),
    )


def test_mirror_comparison():
    machine = report("offline_replay")
    human = report("human_mirror")
    human.actions[0].main.events[0].x_px += 18
    comp = compare(machine, human)
    assert comp.metrics["landing_radius_px"]["delta_median"] < -17
    assert comp.metrics["touch_major"]["machine"]["median"] == 10
    assert comp.metrics["velocity_peak_ratio"]["human"]["n"] == 1
    for a in (machine.actions[0], human.actions[1]):
        for e in a.main.events:
            e.touch_minor = None
    # 两端都有独立椭圆样本，但来自不同题目，不能直接相减。
    unpaired = compare(machine, human).metrics["touch_major"]
    assert unpaired["machine"]["n"] == unpaired["human"]["n"] == 1
    assert unpaired["paired"] == 0 and unpaired["delta_median"] is None
    human.actions[-1].anomalies = ["stuck"]
    assert compare(machine, human).metrics["velocity_peak_ratio"]["delta_median"] is None
    human.actions[0].l1_intent["pixel_xy"] = (800, 700)
    with pytest.raises(ValueError, match="起终点"):
        compare(machine, human)
    with pytest.raises(ValueError, match="机器"):
        compare(human, machine)
    human.actions.pop()
    with pytest.raises(ValueError, match="数量"):
        compare(machine, human)
