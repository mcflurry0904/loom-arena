from xml.etree import ElementTree

import pytest

from loom_arena.config import load_config
from loom_arena.exams.registry import get_exam
from loom_arena.physical.mirror_compare import compare
from loom_arena.physical.report.svg_charts import charts
from loom_arena.physical.runner import run_exam


def checked(report):
    svgs = charts(report)
    assert len(svgs) == 6
    for svg in svgs:
        root = ElementTree.fromstring(svg)
        assert root.tag == "svg" and root.findtext("title") and root.get("role") == "img"
        assert root.get("viewBox") == "0 0 560 310"
        assert not any(
            s in svg.lower() for s in ("http:", "https:", "url(", "<script", "nan", "inf")
        )
        for path in root.iter("polyline"):
            for xy in path.get("points").split():
                x, y = map(float, xy.split(","))
                assert 0 <= x <= 560 and 0 <= y <= 310
    return svgs


@pytest.fixture
async def replay():
    return await run_exam(load_config(), get_exam("quick_check"), "offline_replay")


async def test_native_plots(replay):
    initial = replay.model_dump_json()
    placement, compass, paths, speed, fit, mirror = checked(replay)
    assert replay.model_dump_json() == initial
    assert "L2 规划落点" in placement and "0.36 px" in placement
    assert "四个方向" in compass and "考卷库" in mirror
    assert "L4 实测" in paths and "2/2" in paths
    assert "1.00" in speed and "回归斜率 1.00" in fit
    other = replay.model_copy(deep=True, update={"mode": "human_mirror", "run_id": "h"})
    replay.mirror = compare(replay, other)
    test = await run_exam(load_config(), get_exam("backlash_corner_torture"), "offline_replay")
    assert "X 回差" in checked(test)[1]
    assert "峰速位置" in checked(replay)[-1]


async def test_missing_and_extreme_values(replay):
    taps = [a for a in replay.actions if a.l1_intent["type"] == "tap"]
    swipes = [a for a in replay.actions if a.l1_intent["type"] == "swipe"]
    taps[0].main.events[0].x_px = 1e300
    taps[1].l1_intent["phone_id"] = "elsewhere"
    taps[2].main.events[0].x_px, taps[2].main.events[0].y_px = taps[2].l2_projected_px[0]
    swipes[0].main.events[0].x_px = -1e300
    swipes[1].main.events[-1].action = "cancel"
    swipes[1].anomalies = ["stuck"]
    for row in swipes:
        row.metrics["l4_velocity"] = [1e300, float("nan")]
    replay.modules["timing_solenoid"]["slope"] = float("inf")
    replay.modules["backlash"] = {"directional_bias_mm": {"x+": 1}}
    placement, _, paths, speed, fit, _ = checked(replay)
    assert "屏外触点 1 个" in placement and "屏外" in paths and "粘手" in paths
    assert "暂无可比样本" in speed and "有效档位不足" in fit
    for a in taps:
        a.l4_strokes = []
    assert "屏内" in checked(replay)[0]
    replay.actions.clear()
    replay.modules.clear()
    assert all("暂无可比样本" in svg for svg in checked(replay))
