"""用内嵌矢量图画体检单，同一幅图里的两组数据必须共用刻度。"""

from html import escape
from math import hypot
from typing import Any

import numpy as np

from ..models import ArenaReport

BLUE = "#2563EB"
RED = "#DC2626"
GRID = "#E5E7EB"
INK = "#111827"
LABELS = {
    "l1_micro": "手部动作",
    "l2_session": "刷屏节奏",
    "l3_matrix": "多机配合",
    "ensemble_ml": "综合模型",
}
Series = dict[str, Any]


def text(
    x: float, y: float, value: str, anchor: str = "start", color: str = "#4B5563", size: int = 13
) -> str:
    return f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" fill="{color}" font-size="{size}">{escape(value)}</text>'


def rect(x: float, y: float, w: float, h: float, color: str, opacity: float = 1) -> str:
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="1.5" fill="{color}" opacity="{opacity}"/>'


def svg(title: str, body: str, height: int = 281) -> str:
    return f'<svg role="img" viewBox="0 0 960 {height}"><title>{escape(title)}</title>{body}</svg>'


def gauges(report: ArenaReport, old: ArenaReport | None = None) -> str:
    body = ""
    for i, (key, label) in enumerate(LABELS.items()):
        y = i * 48 + 16
        body += text(10, y + 10, label, color=INK, size=16)
        body += text(182, y + 10, f"{report.weights.get(key, 0):.0%}", "end")
        body += rect(210, y, 620, 12, GRID)
        score = report.layers[key].score
        if score is not None:
            # 对比图颜色代表前后两次。单卷图才用颜色区分风险高低。
            color = RED if old or score > 65 else "#B45309" if score > 35 else "#15803D"
            body += rect(210, y, 6.2 * score, 12, color)
        if old:
            previous = old.layers[key].score
            if previous is not None:
                body += rect(210, y - 7, 6.2 * previous, 5, BLUE)
        body += text(935, y + 12, "N/A" if score is None else f"{score:.2f}", "end", INK, 17)
    return svg("分项风险与有效权重", body, 194)


def fmt(n: float) -> str:
    return f"{n:.3g}" if abs(n) < 1000 else f"{n:.0f}"


def _robust_cap(values: list[float]) -> tuple[float | None, int]:
    if len(values) < 10:
        return None, 0
    q = 0.98 if len(values) >= 50 else 0.95
    p_hi = float(np.quantile(values, q, method="lower"))
    raw_max = max(values)
    if p_hi <= 0 or raw_max <= 2.5 * p_hi:
        return None, 0
    cap = max(1.0, p_hi * 1.15)
    clipped = sum(v > cap for v in values)
    return (cap, clipped) if clipped > 0 else (None, 0)


def plot(x: float, w: float, title: str, rows: list[Series], key: str) -> str:
    data = [s.get("points" if key == "radial" else key, []) for s in rows]
    if not any(data):
        return text(x, 22, title, color=INK, size=15) + text(x + w / 2, 146, "样本不足", "middle")
    xmin = ymin = 0.0
    xmax = ymax = 1.0
    clipped = 0
    if key in ("velocity", "psd"):
        xmax = 20 if key == "psd" else 1
        ymax = max(1e-8, max(max(vals, default=0) for vals in data) * 1.1)
        if key == "velocity":
            ymax = max(ymax, 1.2)
    elif key == "acf":
        xmin, xmax, ymin = 0.5, 5.5, -1
    elif key in ("iai", "radial"):
        samples = data if key == "iai" else [[hypot(a, b) for a, b in row] for row in data]
        cap, clipped = (
            _robust_cap([v for vals in samples for v in vals]) if key == "iai" else (None, 0)
        )
        if cap is not None:
            xmax = cap
            samples = [[min(v, xmax) for v in vals] for vals in samples]
        else:
            xmax = max(1, max(max(vals, default=0) for vals in samples)) * 1.01
        data = [
            (np.histogram(vals, bins=18, range=(0, xmax))[0] / max(1, len(vals))).tolist()
            for vals in samples
        ]
        ymax = max(max(vals) for vals in data) * 1.1
    else:
        points = [p for row in data for p in row]
        if key == "points":
            xmax = ymax = max(1, max(abs(v) for p in points for v in p)) * 1.08
            xmin = ymin = -xmax
        elif key == "content":
            scaled = [[(a, b / 1000) for a, b in row] for row in data]
            cap, clipped = _robust_cap([b for row in scaled for _, b in row])
            if cap is not None:
                ymax = cap
                data = [[(a, b) for a, b in row if b <= ymax] for row in scaled]
            else:
                ymax = max(1, max(p[1] for p in points) / 1000) * 1.03
                data = scaled
        elif key == "travel":
            xmax = max(1, max(p[0] for p in points)) * 1.03
            ymin = min(0, min(p[1] for p in points))
            ymax = max(1, max(p[1] for p in points)) * 1.03
    if clipped:
        title = f"{title} · 截断 {clipped} 个离群点"
    body = text(x, 22, title, color=INK, size=15)

    def px(a: float) -> float:
        return x + (a - xmin) / (xmax - xmin) * w

    def py(b: float) -> float:
        return 238 - (b - ymin) / max(1e-12, ymax - ymin) * 186

    if key == "psd":
        body += rect(px(6), 52, px(15) - px(6), 186, "#FEF3C7")
    if key == "travel" and ymin < 3000 < ymax:
        body += rect(x, py(3000), w, 238 - py(3000), "#F7F8FA")
    for i in range(5):
        v = ymin + i * (ymax - ymin) / 4
        body += rect(x, py(v), w, 1, GRID) + text(x - 7, py(v) + 4, fmt(v), "end", size=11)
        u = i + 1 if key == "acf" else xmin + i * (xmax - xmin) / 4
        body += text(px(u), 260, fmt(u), "middle")
    for j, (vals, color) in enumerate(zip(data, (BLUE, RED))):
        if not vals:
            continue
        if key in ("velocity", "psd"):
            if key == "velocity" and rows[j].get("velocity_std"):
                std = rows[j]["velocity_std"]
                band = [
                    (px(i / (len(vals) - 1)), py(max(0, min(ymax, vals[i] + sign * std[i]))))
                    for sign in (1, -1)
                    for i in (range(len(vals)) if sign == 1 else reversed(range(len(vals))))
                ]
                polygon = " ".join(f"{a:.2f},{b:.2f}" for a, b in band)
                body += f'<polygon points="{polygon}" fill="{color}" opacity=".12"/>'
            curve = " ".join(
                f"{px(i * xmax / (len(vals) - 1)):.2f},{py(v):.2f}" for i, v in enumerate(vals)
            )
            body += f'<polyline points="{curve}" fill="none" stroke="{color}" stroke-width="2.5"/>'
        elif key in ("iai", "radial", "acf"):
            step = w / len(vals)
            for i, v in enumerate(vals):
                body += rect(
                    x + (i + 0.07 + 0.43 * j) * step,
                    min(py(v), py(0)),
                    0.42 * step,
                    abs(py(v) - py(0)),
                    color,
                    0.85,
                )
        else:
            for a, b in vals:
                body += f'<circle cx="{px(a):.2f}" cy="{py(b):.2f}" r="2.7" opacity=".47" fill="{color}"/>'
    return body


def lanes(rows: list[Series]) -> str:
    body = text(18, 22, "前一分钟的触控 · 秒", color=INK, size=15)
    names = sorted(set().union(*(row.get("lanes", {}) for row in rows)))[:8]
    if not names:
        return body + text(220, 146, "N/A", "middle")
    end = max(b for row in rows for seq in row.get("lanes", {}).values() for a, b in seq)
    # 只画第一分钟，避免把短点击挤成看不清的细线。评分仍用全程。
    end = max(1, min(60000, end))
    for i, slot in enumerate(names):
        y = 52 + 23 * i
        body += text(82, y + 11, str(slot)[-10:], "end", size=12) + rect(90, y, 345, 16, "#F7F8FA")
        for j, (row, color) in enumerate(zip(rows, (BLUE, RED))):
            for a, b in row.get("lanes", {}).get(slot, []):
                if a < end:
                    body += rect(
                        90 + a * 345 / end,
                        y + (j * 8 if rows[0].get("lanes") else 0),
                        max(1, (min(end, b) - a) * 345 / end),
                        8 if rows[0].get("lanes") else 16,
                        color,
                    )
    for i in range(5):
        body += text(90 + 345 * i / 4, 260, fmt(end * i / 4000), "middle")
    return body


def charts(report: ArenaReport, old: ArenaReport | None = None) -> list[str]:
    rows = [
        old.charts["candidate"] if old else report.charts["baseline"],
        report.charts["candidate"],
    ]
    return [
        gauges(report, old),
        svg(
            "微颤频谱与速度",
            plot(66, 365, "侧向摆动能量 · Hz   /   6–15 Hz 标黄", rows, "psd")
            + plot(553, 370, "滑动进度 × 相对速度 · 阴影表示波动", rows, "velocity"),
        ),
        svg(
            "点击落点",
            plot(101, 206, "中心偏移 · px", rows, "points")
            + plot(453, 470, "离按钮中心多远 · px / 占比", rows, "radial"),
        ),
        svg(
            "会话节奏",
            plot(52, 242, "操作间隔 · 秒 / 占比", rows, "iai")
            + plot(361, 190, "错开几拍后还像不像", rows, "acf")
            + plot(627, 300, "卡片复杂度 × 停留秒数", rows, "content"),
        ),
        svg(
            "多机时间轴与换机耗时",
            lanes(rows)
            + plot(553, 370, "槽间距离 mm × 切换耗时 ms · 检验窗 ≤ 3000", rows, "travel"),
        ),
    ]
