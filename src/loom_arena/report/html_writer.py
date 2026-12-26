"""Escaped, script-free HTML. No third party assets or runtime dependencies."""

from collections.abc import Iterable, Sequence
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from ..models import ArenaReport
from .svg_charts import LABELS, charts

STYLE = """
*{box-sizing:border-box}body{background:#FFFFFF;color:#111827;font:15px/1.55 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums;margin:0}
main{max-width:1100px;margin:auto;padding:35px 4% 80px}
header,footer,.legend{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px}
header{border-top:4px solid #111827;padding-top:18px}
h1{font-size:clamp(22px,4vw,34px);letter-spacing:-.03em;line-height:1.25;margin:12px 0}
h2{font-size:21px;margin:34px 0 12px;border-top:1px solid #E5E7EB;padding-top:18px}
h3{font-size:16px;margin:22px 0 10px}
small,p,footer{color:#4B5563}small,code,td,th{font-size:13px}p{margin:6px 0}
b,code,td{font-family:Consolas,monospace}b{font-size:32px}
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


def document(title: str, body: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:;">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{safe(title)}</title>
<style>{STYLE}</style></head><body><main>{body}
<footer><strong>Loom Arena</strong><small>离线行为评估 · 分数越高，偏离风险越大</small></footer>
</main></body></html>""",
        encoding="utf8",
    )


def source(report: ArenaReport) -> str:
    if report.baseline_source == "synthetic_reference":
        return '<div class="notice"><strong>合成参考基线 · synthetic_reference</strong>　仅用于仿真验证。实测前请用手机录制真人基线。</div>'
    return "<p>真人录制基线 · recorded_human</p>"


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


def recommendations(report: ArenaReport) -> str:
    body = "<h2>优先复核项</h2>"
    if not report.hints:
        return body + "<p>没有达到建议阈值的可归因项目。</p>"
    for h in report.hints[:5]:
        body += f"""<article><code>{safe(h.target_repo)} / {safe(h.parameter)}</code>
        <small>　贡献 {h.contribution:.2f} 分</small><p>{safe(h.finding)}</p>{safe(h.recommendation)}</article>"""
    return body


def write_html(report: ArenaReport, path: Path) -> None:
    c = report.counts
    when = (
        datetime.fromtimestamp(report.created_at_ms / 1000)
        .astimezone()
        .strftime("%Y-%m-%d %H:%M %z")
    )
    title = report.candidate.name
    figures = [f"<figure>{s}</figure>" for s in charts(report)]
    body = f"""<header><div><small>Loom Arena　/　行为评估　·　{when}</small><h1>{safe(title)}</h1>
    <p>{c["sessions"]} 个会话　{c["slots"]} 个槽位　{c["strokes"]} 次触控　{c["events"]} 条语义事件</p></div>
    <div><em class="{report.verdict}">{report.verdict}</em>　<b>{score(report.total_score)}</b> / 100</div></header>
    {source(report)}<small>基线 {safe(report.baseline.run_id)}　候选 {safe(report.candidate.run_id)}</small>
    <h2>风险与有效权重</h2>{figures[0]}{recommendations(report)}"""
    for i, (key, name) in enumerate(LABELS.items()):
        layer = report.layers[key]
        body += f"<h2>{name}　{score(layer.score)}</h2>"
        if layer.status != "ok":
            body += f"<p>N/A · {layer.status}　此项不计入总分。</p>"
        if i == 0:
            body += legend("参考基线", "候选") + figures[1] + figures[2]
            a, b = report.charts["baseline"], report.charts["candidate"]
            body += f"<small>落点目标　基线 {safe(a.get('target', '—'))}　候选 {safe(b.get('target', '—'))}　按屏宽归一至 1080 px</small>"
            targets = layer.metrics.get("target_stats", {})
            body += table(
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
            body += legend("参考基线", "候选") + figures[3]
        if i == 2:
            body += figures[4]
        if i < 2:
            timing = {
                "iai_sec",
                "decision_iai_sec",
                "reaction_ms",
                "read_latency_ms",
                "content_dwell_ms",
            }
            body += table(
                ["分布", "基线中位数", "候选中位数", "KS D", "KS p", "标准化 W", "风险"],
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
    document(title, body, path)
