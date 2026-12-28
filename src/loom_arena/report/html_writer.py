"""单文件体检单。外部输入先转义，图表、公式和展开的明细离线可读。"""

from collections.abc import Iterable, Sequence
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from ..models import ArenaReport, Run
from .lessons import LESSONS, cards
from .svg_charts import LABELS, charts

STYLE = """
*{box-sizing:border-box}body{background:#FFFFFF;color:#111827;font:15px/1.55 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums;margin:0}
main{max-width:1100px;margin:auto;padding:16px 3% 48px;overflow-wrap:anywhere}
header,footer,.legend{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px}
header{border-top:3px solid #2563EB;padding-top:18px}
h1{font-size:clamp(22px,4vw,34px);letter-spacing:-.03em;line-height:1.25;margin:12px 0}
h2{font-size:21px;margin:34px 0 12px;border-top:1px solid #E5E7EB;padding-top:18px}
h3{font-size:16px;margin:22px 0 10px}
small,p,footer{color:#4B5563}small,code,td,th{font-size:13px}p{margin:6px 0}
b,code,td,svg{font-family:Consolas,monospace}b{font-size:32px}
em{display:inline-block;font-style:normal;font-weight:700;padding:4px 10px;border-radius:5px}
.PASS,.IMPROVED{background:#DCFCE7;color:#15803D}.WARN,.notice{background:#FEF3C7;color:#92400E}
.HIGH_RISK,.REGRESSED{background:#FEE2E2;color:#B91C1C}.notice{padding:12px 16px;margin:16px 0;border-left:3px solid #B45309}
.legend{justify-content:flex-start;gap:24px;font-size:14px;padding:10px 0}
.legend span:first-child{color:#2563EB}.legend span:last-child{color:#DC2626}
figure,.scroll{margin:10px 0 16px;overflow:auto}
svg{display:block;width:100%;min-width:715px}table{width:100%;border-collapse:collapse;text-align:right;white-space:nowrap}
th,td{padding:9px 12px;border-bottom:1px solid #E5E7EB}
th,article{background:#F7F8FA}th:first-child,td:first-child{text-align:left}
article{margin:8px 0;padding:14px 16px;border-left:3px solid #CBD5E1;break-inside:avoid}
article code{font-weight:bold}footer{margin-top:35px;border-top:1px solid #E5E7EB;padding-top:14px}
code,small,h1{overflow-wrap:anywhere}
details{border:1px solid #E5E7EB;border-radius:8px;padding:12px 16px;margin:10px 0}
summary,a{cursor:pointer;color:#2457B8;font-weight:600}
summary:focus-visible,a:focus-visible{outline:2px solid #2563EB}
.lesson{margin:14px 0 8px}.lesson table{white-space:normal;text-align:left}
.lesson th{width:24%}.lesson td{font:14px/1.7 system-ui}
.lesson p{font-size:16px;color:#111827}
.equation{overflow:auto;background:#F7F8FA;color:#17479F;padding:20px;margin:18px 0;font-size:23px}
math{min-width:max-content;margin:auto}
p.example{color:#374151;font-size:15px;border-left:3px solid #2563EB;padding:4px 14px;margin:16px 0}
nav{display:flex;flex-wrap:wrap;gap:12px 22px;font-size:14px}nav a{text-decoration:none}
nav a:hover{text-decoration:underline}section{padding-top:4px}
@media(max-width:580px){details{padding:10px}.equation{font-size:19px}.lesson th,.lesson td{padding:6px}.lesson th{width:30%}}
@media print{main{padding:0}figure,article,tr{break-inside:avoid}svg{min-width:0}th,td{padding:5px;font-size:10px}h2,h3{break-after:avoid}}
"""


def safe(value: Any) -> str:
    return escape(str(value)).replace("https://", "https&#58;//").replace("http://", "http&#58;//")


def fmt(x: Any) -> str:
    if x is None:
        return "N/A"
    if isinstance(x, float):
        return f"{x:.5g}"
    return str(x)


def score(x: float | None) -> str:
    return "N/A" if x is None else f"{x:.2f}"


def table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    heads = "".join(f"<th>{safe(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{safe(fmt(v))}</td>" for v in row) + "</tr>" for row in rows
    )
    return (
        f'<div class="scroll"><table><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>'
        if body
        else "<p>暂无可比较样本</p>"
    )


def document(title: str, body: str) -> str:
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:;">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{safe(title)}</title>
<style>{STYLE}</style></head><body><main>{body}
<footer><strong>Loom Arena</strong><small>离线行为评估 · 分数越高，偏离风险越大</small></footer>
</main></body></html>"""


def display_name(run: Run) -> str:
    name = run.name
    if (
        run.baseline_source == "synthetic_reference"
        and name.startswith("reference_")
        and name[10:].isdigit()
    ):
        return "合成示例 " + name[10:]
    return {
        "naive_round_robin": "顺序轮换",
        "burst_randomized": "分段轮换",
        "weaver_live": "Weaver 旁路录制",
    }.get(name, name)


def source(report: ArenaReport) -> str:
    if report.baseline_source == "synthetic_reference":
        return '<div class="notice"><strong>合成参考卷</strong>　仅用于演示，实测前请用手机录制真人标准卷。</div>'
    return "<p>参考来自手机录制的真人标准卷</p>"


def legend(a: str, b: str) -> str:
    return f'<div class="legend"><span>● {safe(a)}</span><span>● {safe(b)}</span></div>'


def metrics(report: ArenaReport, key: str) -> dict[str, Any]:
    layer = report.layers[key]
    result: dict[str, Any] = {}

    def flatten(data: dict[str, Any], prefix: str) -> None:
        for name, v in data.items():
            if name in ("contributions", "sessions", "transition_matrix", "target_stats"):
                continue
            if isinstance(v, dict):
                flatten(v, prefix + name + " / ")
            else:
                result[prefix + name] = v

    flatten(layer.metrics, "")
    return result


def classroom() -> str:
    nav = "".join(
        f'<a href="#lesson{i}">{i + 1}. {t.title.split(" · ")[0]}</a>'
        for i, t in enumerate(LESSONS)
    )
    sections = "".join(
        f'<section id="lesson{i}"><h2>{i + 1}. {t.title}</h2>{t.render()}</section>'
        for i, t in enumerate(LESSONS)
    )
    return document("考官公式课", f"<nav>{nav}</nav>{sections}")


def save(html: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf8")


def recommendations(report: ArenaReport) -> str:
    body = "<h2>下一步先查哪里</h2>"
    if not report.hints:
        return body + "<p>本次没有单项达到提示线。请先确认各项都有足够的动作。</p>"
    for h in report.hints[:5]:
        body += f"""<article><strong>{safe(h.finding.split("　")[0])}</strong>
        <small>　占总分 {h.contribution:.2f} 分</small><p>去 <code>{safe(h.target_repo)}</code>　{safe(h.recommendation)}</p>
        <details><summary>查看实测证据和参数</summary><code>{safe(h.parameter)}</code><p>{safe(h.finding)}</p></details></article>"""
    return body


VERDICTS = {
    "PASS": "偏差较小",
    "WARN": "有些差异值得复核",
    "HIGH_RISK": "偏差明显",
    "insufficient_data": "暂时无法判断",
}
READING = {
    "l1_micro": "看滑动的速度峰值是否总在同一时刻，点击是否挤在一圈边界上。黄带标出 6–15 Hz 的细微摆动。",
    "l2_session": "看操作间隔有没有固定节拍，内容更多时是否也多看一会儿。柱子越集中，时间越整齐。",
    "l3_matrix": "每行代表一台手机。对齐的色块表示同时触屏，轮流出现可能是同一只机械臂在换机。",
    "ensemble_ml": "把一次滑动的八个特征放在一起看。既查过于离群的动作，也查整批动作是否像重复播放。",
}
MISSING = {
    "l1_micro": "请补录有连续采样点的滑动、同一按钮上的点击或连续打字。",
    "l2_session": "请在同一场景里多做几次决定，避免把操作拆成太多小段。",
    "l3_matrix": "至少要有两台手机在同一时间段内反复操作。",
    "ensemble_ml": "需要至少 20 次参考滑动、6 次待测滑动，并且参考特征有足够变化。",
}


def report_html(report: ArenaReport) -> str:
    c = report.counts
    when = (
        datetime.fromtimestamp(report.created_at_ms / 1000)
        .astimezone()
        .strftime("%Y-%m-%d %H:%M %z")
    )
    title = display_name(report.candidate)
    focus = max(
        report.weights, key=lambda k: report.weights[k] * (report.layers[k].score or 0), default=""
    )
    conclusion = (
        f"对总分影响最大的是{LABELS[focus]}。本次有 {len(report.weights)} 项参与计分。"
        if focus
        else "请先补录动作，再重新分析。"
    )
    reference = "合成参考卷" if report.baseline_source == "synthetic_reference" else "真人标准卷"
    origin = "离线模拟" if report.candidate.baseline_source == "sim_probe" else "采集记录"
    if report.candidate.baseline_source == "synthetic_reference":
        origin = "合成留出自测"
    caution = ""
    if c["baseline_strokes"] < 20:
        caution = '<div class="notice">参考动作少于 20 次，综合模型无法评分。部分检查只根据机器卷自身的规律判断，请补录后再比较。</div>'
    if "capture" in report.candidate.metadata:
        caution += '<div class="notice">旁路录制的触控来自舞台，划卡和聊天事件由槽位映射推算，请核对场景。</div>'
    figures = [f"<figure>{s}</figure>" for s in charts(report)]
    body = f"""<header><div><small>Loom Arena　/　机器考卷体检单　·　{when}</small><h1>{safe(title)}</h1>
    <p>{c["sessions"]} 段记录　{c["slots"]} 个槽位　{c["strokes"]} 次触控　{c["events"]} 条页面事件</p></div>
    <div><em class="{report.verdict}">{VERDICTS[report.verdict]}</em>　暴露风险分 <b>{score(report.total_score)}</b> / 100</div></header>
    <p>{origin}　对照 {safe(display_name(report.baseline))}（{c["baseline_strokes"]} 次触控）</p>
    {source(report)}{caution}<p>{conclusion} 分数越高，和参考行为差得越远。分数不能预测平台处罚概率。</p>
    <h2>四项检查与实际权重</h2><small>分项提示灯按 35、65 分分段，仅供阅读。总分判定遵循本次配置。</small>{figures[0]}{cards("total", report)}{recommendations(report)}"""
    for i, (key, name) in enumerate(LABELS.items()):
        layer = report.layers[key]
        flag = (
            "insufficient_data"
            if layer.score is None
            else "PASS"
            if layer.score <= 35
            else "WARN"
            if layer.score <= 65
            else "HIGH_RISK"
        )
        body += f'<h2>{name}　{score(layer.score)}　<em class="{flag}">{VERDICTS[flag]}</em></h2><p>{READING[key]}</p>'
        if layer.status != "ok":
            body += f"<p>{MISSING[key]} 此项不计入总分。</p>"
        body += cards(key, report)
        extra = ""
        if i == 0:
            body += legend(reference, "机器考卷") + figures[1] + figures[2]
            a, b = report.charts["baseline"], report.charts["candidate"]
            body += f"<small>点击目标　参考卷 {safe(a.get('target', '—'))}　机器卷 {safe(b.get('target', '—'))}　按屏宽归一至 1080 px</small>"
            targets = layer.metrics.get("target_stats", {})
            extra += table(
                ["目标", "次数", "半径中位数", "各向异性", "悬崖指数", "边缘占比", "Rayleigh D"],
                [
                    (
                        t,
                        d["n"],
                        d["radius_median"],
                        d["anisotropy"],
                        d["boundary_cliff_index"],
                        d["p_edge"],
                        d["rayleigh_ks"],
                    )
                    for t, d in targets.items()
                    if d["status"] == "ok"
                ],
            )
        if i == 1:
            body += legend(reference, "机器考卷") + figures[3]
        if i == 2:
            body += figures[4]
        body += (
            f"<details><summary>专业明细 · {name}</summary><small>状态 {layer.status}</small>"
            + extra
        )
        if i < 2:
            timing = {
                "iai_sec",
                "decision_iai_sec",
                "reaction_ms",
                "read_latency_ms",
                "content_dwell_ms",
            }
            body += table(
                ["分布", "参考卷中位数", "机器卷中位数", "KS D", "KS p", "标准化 W", "风险"],
                [
                    (k, d.baseline, d.candidate, d.ks_d, d.ks_p, d.wasserstein_norm, score(d.score))
                    for k, d in report.drift.items()
                    if (k in timing) == bool(i)
                ],
            )
        if layer.metrics:
            body += table(["原始指标", "实测值"], metrics(report, key).items())
        if layer.risks:
            body += table(
                ["风险分项", "风险分", "对总分的贡献"],
                [
                    (k, score(v), score(report.attribution.get(f"{key}.{k}")))
                    for k, v in layer.risks.items()
                ],
            )
        body += "</details>"
    body += cards("drift", report)
    body += f"<details><summary>存档编号与判定代码</summary>参考卷 {safe(report.baseline.run_id)}<br>来源 {report.baseline_source}<br>待测卷 {safe(report.candidate.run_id)}<br>{report.verdict}</details>"
    return document(title, body)


def write_html(report: ArenaReport, path: Path) -> None:
    save(report_html(report), path)
