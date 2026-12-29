import re
from xml.etree import ElementTree

import pytest

from loom_arena.config import load_config
from loom_arena.exams.registry import get_exam
from loom_arena.physical.mirror_compare import compare
from loom_arena.physical.report import report_html, write_report
from loom_arena.physical.report.eval_diff import diff, diff_html, write_diff
from loom_arena.physical.runner import run_exam
from loom_arena.physical.schemas import EvalReport, PhysicalDiff
from loom_arena.physical.sources.replay import replay_saved


def offline(html, panels=6):
    assert "评测溯源诚实横幅" in html
    assert "default-src 'none'; style-src 'unsafe-inline'; img-src data:" in html
    for token in ("http://", "https://", "<script", "<iframe", "url("):
        assert token not in html.lower()
    assert not re.search(r"<[^<>]*\ssrc\s*=", html, re.IGNORECASE)
    assert "#FFFFFF" in html and "tabular-nums" in html
    parts = re.findall(r"<svg\b.*?</svg>", html, re.DOTALL)
    assert len(parts) == panels
    for raw in parts:
        root = ElementTree.fromstring(raw)
        assert root.findtext("title") and root.attrib.get("viewBox")


@pytest.fixture
async def standard():
    return await run_exam(load_config(), get_exam("standard_physical"), "offline_replay")


async def test_physical_pair_and_provenance(standard, tmp_path):
    path = write_report(standard, tmp_path / "report")
    assert path.name == "physical_report.html"
    restored = EvalReport.model_validate_json(path.with_suffix(".json").read_bytes())
    assert restored.model_dump(mode="json") == standard.model_dump(mode="json")
    html = path.read_text(encoding="utf8")
    offline(html)
    for token in (
        restored.banner,
        "内部联调参考",
        "L2−L1",
        "L4−L2",
        "0.5 mm",
        "Fréchet",
        "N/A",
        "engage_delay_ms",
        "release_delay_ms",
        "不能用于真实硬件校准",
        "无网关回执",
    ):
        assert token in html
    standard.mode = "puppet_phone"
    standard.provenance = "production_live"
    standard.banner = "实战级验收 · 仅测试样例"
    assert "仅作候选值" in report_html(standard)


@pytest.mark.parametrize(
    ("name", "needle"),
    [
        ("multi_slot_relay", "逐槽余震与一致性"),
        ("quick_check", "暂无校正补丁"),
        ("backlash_corner_torture", "backlash_x_mm"),
        ("solenoid_fatigue", "最短连点间隔"),
    ],
)
async def test_specialized_charts(name, needle):
    report = await run_exam(load_config(), get_exam(name), "offline_replay")
    html = report_html(report)
    offline(html)
    assert needle in html


async def test_mirror_and_escaping(standard):
    human = standard.model_copy(deep=True)
    human.mode = "human_mirror"
    human.run_id = "test-human"
    standard.mirror = compare(standard, human)
    bad = '</textarea><script src="https://untrusted.example"></script>'
    standard.summary["title"] = bad
    standard.banner = "虚拟闭环参考 " + bad
    standard.environment["fallback_timestamps"] = 3
    standard.recommendations.append(bad)
    standard.patch_yaml += bad
    standard.actions[0].label = bad
    html = report_html(standard)
    offline(html)
    for token in ("虚拟闭环参考", "3 帧", "test-human", "P10", "微颤", "&lt;script"):
        assert token in html
    assert html.count("</textarea>") == 1


async def test_replay_uses_only_measurements(standard):
    source = replay_saved(standard)
    for a in standard.actions:
        a.label = "生产验收优等生"
        a.options.update(
            run_name="pass", strategy_name="human", source_label="live", suite_id="easy"
        )
    standard.suite_name = "easy"
    standard.environment.update(source_label="hardware", strategy_name="human")
    repeat = replay_saved(standard)
    assert source.checks == repeat.checks and source.modules == repeat.modules
    assert source.overall_status == repeat.overall_status
    for e in standard.actions[0].main.events:
        e.x_px += 180
    failed = replay_saved(standard)
    assert failed.overall_status == "FAIL" and "优先复核" in report_html(failed)
    assert "REGRESSED" in {c.trend for c in diff(source, failed).changes}


async def test_diff_uses_physical_directions_and_preserves_missing_gates(standard, tmp_path):
    after = standard.model_copy(deep=True)
    after.banner = "虚拟闭环参考 · 不可代替真机"
    after.mode = "virtual_stage"
    after.run_id = "test-later"
    old = {c.metric: c for c in standard.checks}
    new = {c.metric: c for c in after.checks}
    new["samples"].value += 1
    old["slope"].value, new["slope"].value = 1.14, 0.98
    old["mean_dwell_bias_ms"].value, new["mean_dwell_bias_ms"].value = -1, -6
    old["velocity_corr"].value, new["velocity_corr"].value = 0.8, 0.9
    old["max_px"].value, new["max_px"].value = 21, 12
    after.checks.remove(new["burst_success_rate"])
    result = diff(standard, after)
    changes = {c.metric: c for c in result.changes}
    assert changes["samples"].trend == "UNCHANGED" and changes["samples"].delta == 1
    assert changes["slope"].trend == changes["velocity_corr"].trend == "IMPROVED"
    assert changes["max_px"].delta == -9 and changes["max_px"].trend == "IMPROVED"
    assert changes["mean_dwell_bias_ms"].trend == "REGRESSED"
    assert changes["burst_success_rate"].trend == "N/A"
    path = write_diff(standard, after, tmp_path)
    assert path.name == "physical_diff.html"
    assert PhysicalDiff.model_validate_json(path.with_suffix(".json").read_bytes()) == result
    html = diff_html(standard, after)
    assert path.read_text(encoding="utf8") == html
    offline(html, 0)
    for token in ("改善", "回归", "仅作参考", standard.banner, after.banner):
        assert token in html
