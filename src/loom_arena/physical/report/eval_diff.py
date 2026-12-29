"""Compare execution gates only. Planning deviations have no better/worse direction."""

from math import isclose
from pathlib import Path

from ...report.html_writer import safe
from ..schemas import Change, Check, EvalReport, PhysicalDiff
from ._page import METRICS, MODULES, badge, page, results, save_pair


def _trend(before: Check | None, after: Check | None) -> str:
    if (
        not before
        or not after
        or before.value is None
        or after.value is None
        or "N/A" in (before.status, after.status)
    ):
        return "N/A"
    if before.status != after.status:
        return "REGRESSED" if after.status == "FAIL" else "IMPROVED"
    x, y = before.value, after.value
    if before.metric == "samples":
        return "UNCHANGED"
    if before.metric == "slope":
        cost = abs(y - 1) - abs(x - 1)
    elif before.metric == "mean_dwell_bias_ms":
        cost = abs(y) - abs(x)
    elif before.threshold.startswith("≥"):
        cost = x - y
    else:
        cost = y - x
    if isclose(cost, 0, abs_tol=1e-9):
        return "UNCHANGED"
    return "REGRESSED" if cost > 0 else "IMPROVED"


def diff(old: EvalReport, new: EvalReport) -> PhysicalDiff:
    before = {(c.module, c.metric): c for c in old.checks}
    after = {(c.module, c.metric): c for c in new.checks}
    changes = []
    for key in dict.fromkeys([*before, *after]):
        a, b = before.get(key), after.get(key)
        x = a.value if a else None
        y = b.value if b else None
        changes.append(
            Change(
                module=key[0],
                metric=key[1],
                old=x,
                new=y,
                delta=y - x if x is not None and y is not None else None,
                trend=_trend(a, b),
            )
        )
    banner = f"前次　{old.banner}　/　后次　{new.banner}"
    if old.suite_name != new.suite_name or old.mode != new.mode or old.slots != new.slots:
        banner += "　考卷、模式或标定条件不同，差值仅作参考。"
    return PhysicalDiff(before=old.run_id, after=new.run_id, changes=changes, banner=banner)


def _render(old: EvalReport, new: EvalReport, report: PhysicalDiff) -> str:
    improved = sum(c.trend == "IMPROVED" for c in report.changes)
    regressed = sum(c.trend == "REGRESSED" for c in report.changes)
    missing = sum(c.trend == "N/A" for c in report.changes)
    body = f"""<header><div><small>Loom Arena　/　体能前后对比</small>
    <h1>{improved} 项改善　{regressed} 项回归　{missing} 项缺测</h1></div>
    <div>{badge(old.overall_status)} → {badge(new.overall_status)}</div></header>
    <p>前次　{safe(old.suite_name)}　{safe(old.mode)}　{safe(report.before)}</p>
    <p>后次　{safe(new.suite_name)}　{safe(new.mode)}　{safe(report.after)}</p>
    <h2>执行保真度 · L4 对 L2</h2>
    <p>差值为后次减前次。优先看是否跨过门槛。误差越小越好，相关性与采样率越高越好。
    脉宽斜率看离 1 的距离，按压偏差看离 0 的距离。
    两次均有样本时，数量变化只列差值。缺项记作 N/A。</p>"""
    body += results(
        ["模块", "指标", "代码", "原值", "新值", "差值", "变化"],
        (
            (
                (
                    MODULES.get(c.module, c.module),
                    METRICS.get(c.metric, c.metric),
                    c.metric,
                    c.old,
                    c.new,
                    f"{c.delta:+.5g}" if c.delta is not None else None,
                ),
                c.trend,
            )
            for c in report.changes
        ),
    )
    return page("体能前后对比", report.banner, body)


def diff_html(old: EvalReport, new: EvalReport) -> str:
    return _render(old, new, diff(old, new))


def write_diff(old: EvalReport, new: EvalReport, directory: Path) -> Path:
    report = diff(old, new)
    return save_pair(report, _render(old, new, report), directory, "physical_diff")
