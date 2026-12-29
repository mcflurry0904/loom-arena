from collections import Counter, defaultdict
from math import dist

import pytest
import yaml

from loom_arena.config import load_config
from loom_arena.exams.registry import get_exam, list_exams, load_catalog
from loom_arena.physical.projection import Projection
from loom_arena.physical.runner import prepare, run_exam
from loom_arena.physical.sources.replay import nominal_slot

PHYSICAL = {
    "quick_check": (9, 9),
    "standard_physical": (24, 28),
    "backlash_corner_torture": (24, 24),
    "solenoid_fatigue": (17, 27),
    "multi_slot_relay": (16, 16),
    "puppet_human_mirror": (20, 22),
}


def test_catalog_filters_and_validation(tmp_path):
    assert [x.id for x in list_exams(kind="behavioral")] == [
        "feed_scroll_audit",
        "chat_typing_audit",
        "matrix_anti_mutex",
        "adversarial_blind_audit",
    ]
    assert len(list_exams()) == 10
    assert [x.id for x in list_exams(scenario="human_mirror")] == list(PHYSICAL)
    assert [x.id for x in list_exams(difficulty="基础", max_seconds=30)] == ["quick_check"]
    assert [x.id for x in list_exams(kind="behavioral", scenario="chat_dm")] == [
        "chat_typing_audit"
    ]
    with pytest.raises(ValueError, match="未注册"):
        get_exam("../arena")
    quick = get_exam("quick_check")
    quick.steps.clear()
    assert len(get_exam("quick_check").steps) == 9  # An edited run cannot mutate the cache.
    file = tmp_path / "physical" / "quick_check.yaml"
    file.parent.mkdir()
    with pytest.raises(FileNotFoundError):
        load_catalog(tmp_path)
    for patch in ({"id": "renamed"}, {"scenarios": ["x", "x"]}, {"steps": []}):
        data = get_exam("quick_check").model_dump(mode="json") | patch
        file.write_text(yaml.safe_dump(data), encoding="utf8")
        with pytest.raises(ValueError):
            load_catalog(tmp_path)


def test_question_mix():
    standard = get_exam("standard_physical").steps
    assert len({s.start for s in standard if s.module == "grid_accuracy"}) == 9
    assert sum(s.end is not None for s in standard) == 6
    assert [s.duration_ms for s in standard[15:23]] == [50, 50, 85, 85, 150, 150, 300, 300]
    assert standard[-1].count == 5
    torture = get_exam("backlash_corner_torture").steps
    by_anchor = defaultdict(set)
    for step in torture:
        if step.direction:
            by_anchor[step.start].add(step.direction)
    assert len(by_anchor) == 3
    assert all(group == {"x+", "x-", "y+", "y-"} for group in by_anchor.values())
    assert sum(s.edge for s in torture) == 8
    assert torture[-1].end == torture[-2].start and torture[-1].start == torture[-2].end
    pulse = get_exam("solenoid_fatigue").steps
    assert {s.duration_ms for s in pulse if s.count == 1} == {30, 45, 60, 85, 150, 300, 500}
    assert [(s.count, s.interval_ms) for s in pulse[-3:]] == [(2, 260), (3, 180), (8, 130)]
    mirror = get_exam("puppet_human_mirror")
    assert mirror.seconds == 45 and sum(s.count == 2 for s in mirror.steps) == 2
    assert sum(s.end is not None for s in mirror.steps) == 9
    assert mirror.steps[-3].end == mirror.steps[-2].start
    assert mirror.steps[-2].end == mirror.steps[-1].start


@pytest.mark.parametrize("width,height,w_mm,h_mm", [(360, 780, 48, 110), (1440, 3120, 112, 238)])
def test_every_paper_respects_calibration_and_motion_limits(width, height, w_mm, h_mm):
    slot = nominal_slot("device", width, height)
    slot.calibration_points["physical_mm"] = [(1, 0), (w_mm, 1), (w_mm, h_mm), (0, h_mm)]
    p = Projection(slot)
    for exam in list_exams(kind="physical"):
        groups = prepare(exam, {"device": slot}, "device")
        for step, group in zip(exam.steps, groups, strict=True):
            action = group[0]
            intent = action.l1_intent
            start = p.pixel_to_mm(intent.get("start_px") or intent["pixel_xy"])
            assert p.mapper.is_inside_phone_safe_zone("device", *start)
            if step.edge:
                assert min(start[0], start[1], w_mm - start[0], h_mm - start[1]) <= 4
            if step.direction:
                assert dist(start, action.approach_mm) == pytest.approx(10)
            if step.end:
                end = p.pixel_to_mm(intent["end_px"])
                length = dist(start, end)
                assert p.mapper.is_inside_phone_safe_zone("device", *end)
                if step.length_mm:
                    assert length == pytest.approx(14)
                assert intent["duration_ms"] >= (length + 5) * 60_000 / 15_000 + 28
                assert intent["duration_ms"] <= (length - 5) * 60_000 / 1200 + 10
                assert intent["duration_ms"] + 25 <= 1500


def test_relay_visits_each_mounted_slot_twice_starting_with_longest_jump():
    slots = {}
    for i in range(8):
        s = nominal_slot(f"p{i}", 720 + 10 * i, 1600 + 20 * i)
        s.calibration_points["physical_mm"] = [
            (x + i % 4 * 100, y + i // 4 * 180) for x, y in s.calibration_points["physical_mm"]
        ]
        slots[s.slot_id] = s
    groups = prepare(get_exam("multi_slot_relay"), slots, "p0")
    order = [group[0].l1_intent["phone_id"] for group in groups]
    assert order[:2] == ["p0", "p7"]
    assert Counter(order) == {key: 2 for key in slots}


@pytest.mark.parametrize("exam_id", PHYSICAL)
async def test_full_offline_paper(exam_id):
    exam = get_exam(exam_id)
    report = await run_exam(load_config(), exam, "offline_replay")
    assert (len(exam.steps), len(report.actions)) == PHYSICAL[exam_id]
    assert report.overall_status == "PASS"
    assert report.provenance == "probe_or_synthetic_ref"
    assert report.modules["touch_health"]["samples"] == len(report.actions)
    if exam_id == "multi_slot_relay":
        assert all(a.approach_mm for a in report.actions)
        assert "单槽" in report.environment["relay_warning"]
