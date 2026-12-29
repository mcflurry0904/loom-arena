"""Expose the measured evidence, including missing samples and non-gating intent offsets."""

import json
from datetime import datetime
from pathlib import Path

from ...report.html_writer import fmt, safe, table
from ..schemas import Data, EvalReport
from ._page import METRICS, MODULES, badge, page, results, save_pair
from .svg_charts import charts

PLOTS = (
    "落点误差矢量",
    "双向回程背隙",
    "滑动轨迹 · L2 与 L4",
    "速度剖面 · L2 与 L4",
    "按压时长回归",
    "机手同卷对照",
)
MIRROR = {
    "landing_radius_px": "落点半径 / px",
    "velocity_peak_ratio": "速度峰值位置",
    "tremor_psd_ratio": "6–15 Hz 微颤能量比",
    "dwell_ms": "按压停留 / ms",
    "touch_major": "接触长轴 / px",
    "touch_minor": "接触短轴 / px",
}
MODE = {
    "virtual_stage": "虚拟舞台",
    "human_mirror": "人手同卷",
    "puppet_phone": "实体靶纸",
    "offline_replay": "离线回放",
}


def _mirror(report: EvalReport) -> str:
    def distribution(data: Data) -> str:
        return f"{fmt(data['median'])} [{fmt(data['p10'])}, {fmt(data['p90'])}]"

    result = report.mirror
    if not result:
        return (
            "<p>尚未配对。请在考卷库选择同一张卷的机器记录和人手同卷记录，"
            "核对起终点后生成对照。</p>"
        )
    return (
        f"<p>机器 {safe(result.machine_id)}　人手 {safe(result.human_id)}</p>"
        "<p>分布列为各侧中位数 [P10, P90]。差值只取有效配对，按机器减人手计算。</p>"
        + table(
            ["指标", "机器", "人手", "配对数", "中位数差"],
            (
                (
                    MIRROR.get(key, key),
                    distribution(row["machine"]),
                    distribution(row["human"]),
                    row["paired"],
                    row["delta_median"],
                )
                for key, row in result.metrics.items()
            ),
        )
        + "".join(f"<p>{safe(note)}</p>" for note in result.notes)
    )


def _timing(report: EvalReport) -> str:
    timing = report.modules.get("timing_solenoid")
    if not timing:
        return "<p>本卷无独立脉宽扫描。请在体能考场选择电磁铁脉宽与连点耐力卷。</p>"
    scan = timing.get("pulse_scan", [])
    body = table(
        ["样本", "本次触发下界 / ms", "回归斜率", "截距 / ms", "平均连点间隔 / ms"],
        [
            [
                timing.get(k)
                for k in ("samples", "deadband_ms", "slope", "intercept_ms", "burst_mean_gap_ms")
            ]
        ],
    )
    if scan:
        body += "<details><summary>脉宽扫描 · 请求值与实际规划可能不同</summary>"
        body += (
            table(
                ["L1 请求 / ms", "L2 规划 / ms", "L4 接触 / ms", "闭合"],
                (
                    (
                        p["requested_ms"],
                        p["planned_ms"],
                        p["measured_ms"],
                        "是" if p["closed"] else "否",
                    )
                    for p in scan
                ),
            )
            + "</details>"
        )
    if not report.patch_yaml:
        return body + (
            "<p>暂无校正补丁。至少需要 3 档有效规划脉宽且回归斜率在 0.85–1.15 之间，"
            "请补测电磁铁卷或复核时基。</p>"
        )
    scope = (
        "仅作候选值，请先独立核实释放延迟和连续通电余量，合并后须复测。"
        if report.mode == "puppet_phone" and report.provenance == "production_live"
        else "演示计算。来自回放、虚拟舞台或人手引导的拟合不能用于真实硬件校准。"
    )
    return body + (
        "<h3>machine.yaml 校正建议</h3>"
        f"<p>{scope} 单凭接触时长只能识别净延迟。</p>"
        f'<textarea aria-label="machine.yaml 校正建议" readonly>{safe(report.patch_yaml)}</textarea>'
    )


def _ledger(report: EvalReport) -> str:
    return table(
        [
            "题号",
            "动作",
            "槽位",
            "L2−L1 落点 / px",
            "L2−L1 时长 / ms",
            "L3 回执",
            "L4−L2 落点 / px",
            "L4−L2 按压 / ms",
            "Fréchet / mm",
            "异常",
        ],
        (
            (
                a.group,
                a.label,
                a.l1_intent.get("phone_id"),
                a.metrics.get("plan_error_px"),
                a.metrics.get("planned_jitter_ms"),
                a.status if a.l3_execution or a.status != "completed" else "无网关回执",
                a.metrics.get("error_px"),
                a.metrics.get("dwell_error_ms"),
                a.metrics.get("frechet_mm"),
                "、".join(a.anomalies) or a.error or "—",
            )
            for a in report.actions
        ),
    )


def report_html(report: EvalReport) -> str:
    title = str(report.summary.get("title") or report.suite_name)
    try:
        when = datetime.fromisoformat(report.created_at_iso).strftime("%Y-%m-%d %H:%M:%S %z")
    except ValueError:
        when = report.created_at_iso
    failed = [c for c in report.checks if c.status == "FAIL"]
    missing = sum(c.status == "N/A" for c in report.checks)
    body = f"""<header><div><small>{MODE[report.mode]}　/　{safe(when)}</small>
    <h1>{safe(title)}</h1><p>{len(report.actions)} 次动作　{len(failed)} 项未通过　{missing} 项缺测</p></div>
    <div>{badge(report.overall_status)}</div></header>
    <p>执行保真度按 L4 触控与 L2 规划核对。L2 相对 L1 的拟人化偏移单列观察，不参与门禁。
    人手同卷以引导轨迹代替 L2，毫米值为估算。</p>"""
    if failed:
        names = "、".join(dict.fromkeys(METRICS.get(c.metric, c.metric) for c in failed))
        body += f'<div class="notice"><strong>优先复核</strong>　{safe(names)}</div>'
    if report.environment.get("fallback_timestamps"):
        count = report.environment["fallback_timestamps"]
        body += f'<div class="notice">{safe(count)} 帧缺少源时间戳，回退到接收时间。请复核采样率与速度。</div>'
    body += '<div class="flags">'
    for module, title_cn in MODULES.items():
        status = str(report.modules.get(module, {}).get("status", "N/A"))
        body += f'<span class="flag">{title_cn}　{badge(status)}</span>'
    body += "</div>"
    body += "".join(f"<p>{safe(note)}</p>" for note in report.recommendations)
    body += "<h2>轨迹与时序</h2><p>滑动在毫米平面按 0.5 mm 细分，再计算离散 Fréchet 距离。</p>"
    body += (
        '<div class="plots">'
        + "".join(
            f"<figure><figcaption>{caption}</figcaption>{svg}</figure>"
            for caption, svg in zip(PLOTS, charts(report), strict=True)
        )
        + "</div>"
    )
    body += "<h2>机手贴脸对照</h2>" + _mirror(report)
    body += "<h2>电磁铁脉宽与死区</h2>" + _timing(report)
    relay = report.modules.get("relay", {}).get("slots")
    if relay:
        body += "<h2>逐槽余震与一致性</h2>" + table(
            ["槽位", "样本", "落点均方根 / mm", "最大偏差 / mm", "方向偏差 [X,Y] / mm"],
            (
                (k, d["samples"], d["rms_mm"], d["max_mm"], list(map(fmt, d["bias_mm"])))
                for k, d in relay.items()
            ),
        )
    body += "<h2>门禁明细</h2><p>N/A 表示缺测或本卷不适用，不能据此认定该项通过。</p>"
    body += results(
        ["模块", "测量项", "代码", "实测", "单位", "门槛", "判定"],
        (
            (
                (
                    MODULES.get(c.module, c.module),
                    METRICS.get(c.metric, c.metric),
                    c.metric,
                    c.value,
                    c.unit,
                    c.threshold,
                ),
                c.status,
            )
            for c in report.checks
        ),
    )
    body += "<h2>四层逐题对账</h2>" + _ledger(report)
    details = {
        "run_id": report.run_id,
        "mode": report.mode,
        "provenance": report.provenance,
        "environment": report.environment,
        "modules": report.modules,
    }
    raw = safe(json.dumps(details, ensure_ascii=False, indent=2, allow_nan=False))
    body += f"<details><summary>环境与原始指标</summary><pre>{raw}</pre></details>"
    return page(title, report.banner, body)


def write_report(report: EvalReport, directory: Path) -> Path:
    return save_pair(report, report_html(report), directory, "physical_report")
