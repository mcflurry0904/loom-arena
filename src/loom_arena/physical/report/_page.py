from collections.abc import Iterable, Sequence
from pathlib import Path

from pydantic import BaseModel

from ...report.html_writer import STYLE, fmt, safe

MODULES = {
    "touch_health": "触控完整性",
    "grid_accuracy": "落点精度",
    "swipe_fidelity": "滑动保真度",
    "backlash": "双向背隙",
    "timing_solenoid": "电磁铁时序",
    "relay": "跨槽接力",
}
METRICS = {
    "samples": "完成动作数",
    "execution_errors": "执行异常数",
    "unobserved": "未观测到触控",
    "miss_rate": "漏点率",
    "split_touch_rate": "断触率",
    "stuck_touch_rate": "粘手率",
    "contact_area_cv": "接触面积变异系数",
    "rms_mm": "落点均方根误差",
    "rms_px": "落点均方根误差",
    "max_mm": "最大落点误差",
    "max_px": "最大落点误差",
    "frechet_mm": "最大 Fréchet 距离",
    "frechet_px": "最大 Fréchet 距离",
    "mean_normal_mm": "最大单笔平均法向误差",
    "mean_normal_px": "最大单笔平均法向误差",
    "velocity_corr": "最低速度相关系数",
    "sample_rate_hz": "最低采样率",
    "backlash_x_mm": "X 轴回程差",
    "backlash_y_mm": "Y 轴回程差",
    "mean_dwell_bias_ms": "平均按压偏差",
    "dwell_rmse_ms": "按压均方根误差",
    "slope": "脉宽回归斜率",
    "burst_success_rate": "连点成功率",
    "burst_safety_violation": "触发连点保护",
    "burst_min_gap_ms": "最短连点间隔",
    "settling_error_mm": "空移后平均余震误差",
    "cross_slot_phantom_count": "非目标槽串扰触控数",
    "slot_rms_spread_mm": "槽间均方根误差极差",
}
FLAGS = {
    "IMPROVED": "改善",
    "REGRESSED": "回归",
    "UNCHANGED": "持平",
    "N/A": "N/A",
}
EXTRA = """
main{max-width:1280px}
.FAIL{background:#FEE2E2;color:#991B1B}
.flags{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0}
.flag{background:#F7F8FA;border:1px solid #E5E7EB;padding:6px 9px;font-size:14px}
.plots{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
figure{border:1px solid #E5E7EB;margin:0;background:#FFFFFF;break-inside:avoid}
figcaption{font-weight:600;background:#F7F8FA;border-bottom:1px solid #E5E7EB;padding:9px 14px}
svg{width:100%;min-width:0;height:auto}
td:first-child,td:nth-child(2){text-align:left;font-family:inherit}
th:nth-child(2){text-align:left}
textarea{resize:vertical;border:1px solid #E5E7EB;width:100%;min-height:10em;padding:14px;
background:#F7F8FA;color:#111827;font:14px/1.5 Consolas,monospace}
pre{white-space:pre-wrap}
@media (max-width:900px){.plots{grid-template-columns:1fr}}
"""


def badge(status: str) -> str:
    return f'<em class="{safe(status)}">{safe(FLAGS.get(status, status))}</em>'


def results(heads: Sequence[str], rows: Iterable[tuple[Sequence[object], str]]) -> str:
    columns = "".join(f"<th>{safe(title)}</th>" for title in heads)
    body = []
    for row, status in rows:
        cells = "".join(f"<td>{safe(fmt(value))}</td>" for value in row)
        body.append(f"<tr>{cells}<td>{badge(status)}</td></tr>")
    return (
        f'<div class="scroll"><table><thead><tr>{columns}</tr></thead>'
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def page(title: str, banner: str, body: str) -> str:
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:;">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{safe(title)}</title>
<style>{STYLE}{EXTRA}</style></head><body><main>
<aside class="notice"><strong>评测溯源诚实横幅</strong>　{safe(banner)}</aside>
{body}<footer><strong>Loom Arena</strong><small>体能考场 · 离线存档</small></footer>
</main></body></html>"""


def save_pair(model: BaseModel, html: str, directory: Path, stem: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{stem}.json").write_text(model.model_dump_json(indent=2), encoding="utf8")
    path = directory / f"{stem}.html"
    path.write_text(html, encoding="utf8")
    return path
