"""Six script-free diagrams. Chart clipping never changes the underlying measurements."""

from html import escape
from math import hypot, isfinite, sqrt
from statistics import fmean
from typing import Any, TypeGuard

from ...report.svg_charts import BLUE, GRID, INK, RED, rect, text
from ..schemas import ActionRecord, EvalReport, Point

TEAL = "#07796C"
MUTED = "#64748B"


def _number(value: Any) -> TypeGuard[float]:
    return isinstance(value, (int, float)) and -1e9 < value < 1e9 and isfinite(value)


def _fmt(value: Any) -> str:
    if not _number(value):
        return "—"
    return f"{value:.2f}" if abs(value) < 10000 else f"{value:.2g}"


def _line(points: list[Point], color: str, width: float = 2, dash: bool = False) -> str:
    coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    pattern = ' stroke-dasharray="6 4"' if dash else ""
    return (
        f'<polyline points="{coords}" fill="none" stroke="{color}" '
        f'stroke-linecap="round" stroke-linejoin="round" stroke-width="{width}"{pattern}/>'
    )


def _dot(x: float, y: float, color: str, r: float = 4) -> str:
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{color}"/>'


def _arrow(a: Point, b: Point, color: str) -> str:
    x, y = b
    dx, dy = x - a[0], y - a[1]
    length = hypot(dx, dy)
    if length < 3:
        return _dot(x, y, color, 2)
    u, v = dx / length, dy / length
    return _line([a, b], color) + _line(
        [(x - 5 * u - 3 * v, y - 5 * v + 3 * u), b, (x - 5 * u + 3 * v, y - 5 * v - 3 * u)], color
    )


def _empty(note: str) -> str:
    return text(280, 139, "暂无可比样本", "middle", INK, 19) + text(
        280, 170, note, "middle", MUTED, 15
    )


def _screen(cx: float, cy: float, w: int, h: int, scale: float) -> str:
    return (
        f'<rect x="{cx - w * scale / 2:.2f}" y="{cy - h * scale / 2:.2f}" '
        f'width="{w * scale:.2f}" height="{h * scale:.2f}" fill="#F7F8FA" '
        'stroke="#CBD5E1" stroke-width="1.5" rx="6"/>'
    )


def _inside(point: Point, w: int, h: int) -> bool:
    x, y = point
    return 0 <= x <= w and 0 <= y <= h and _number(x) and _number(y)


def _landings(report: EvalReport) -> str:
    rows = [a for a in report.actions if a.l1_intent.get("type") == "tap" and a.l2_projected_px]
    if not rows:
        return _empty("请补测带规划回执的点击题。")
    # 不把异构槽位的像素误差混为一张热力图。
    slot = rows[0].l1_intent["phone_id"]
    w, h = report.slots[slot].screen_resolution
    scale = min(188 / w, 240 / h)
    body = _screen(129, 150, w, h, scale)
    errors = []
    marks = []
    skipped = 0
    for row in rows:
        if row.l1_intent["phone_id"] != slot:
            continue
        u, v = row.l2_projected_px[0]
        stroke = row.main
        if not stroke or not _inside((u, v), w, h) or not _inside(stroke.events[0].point, w, h):
            skipped += 1
            continue
        x, y = stroke.events[0].point
        errors.append(hypot(x - u, y - v))
        marks.append((129 + (u - w / 2) * scale, 150 + (v - h / 2) * scale, x - u, y - v))
    if not marks:
        return _empty("请检查触点是否落在屏内，补测有效的按下事件。")
    magnification = min(500, 24 / max(max(errors) * scale, 1e-8))
    for x, y, dx, dy in marks:
        body += _dot(x, y, BLUE, 4.5)
        body += _arrow(
            (x, y), (x + dx * scale * magnification, y + dy * scale * magnification), TEAL
        )
    ident = "".join(c for c in slot if c.isalnum() or c in "-_")[:10]
    body += text(270, 48, f"{ident} · {len(marks)} 次点击", color=INK, size=17)
    body += _dot(278, 85, BLUE) + text(300, 90, "L2 规划落点", size=15)
    body += _arrow((270, 116), (288, 116), TEAL) + text(300, 121, "L4 相对 L2 的实测偏差", size=15)
    body += text(270, 151, f"箭头倍率 ×{magnification:.2f}，按屏幕比例", size=14)
    body += _line([(270, 169), (538, 169)], GRID, 1)
    rms = sqrt(fmean(e * e for e in errors))
    for y, label, error in ((203, "均方根误差", rms), (234, "最大误差", max(errors))):
        body += text(270, y, label, size=15) + text(536, y, f"{_fmt(error)} px", "end", INK, 17)
    return body + text(270, 270, f"缺失或屏外触点 {skipped} 个", color=MUTED, size=14)


def _backlash(report: EvalReport) -> str:
    data = report.modules.get("backlash", {})
    means = data.get("directional_bias_mm", {})
    values = [abs(v) for v in means.values() if _number(v)]
    if not values:
        return _empty("请使用背隙与四角卷，从四个方向成对趋近同一靶心。")
    peak = max(0.05, max(values))
    body = text(130, 29, "空移趋近方向", "middle", INK, 16) + text(
        394, 29, "平均偏置（mm）", "middle", INK, 16
    )
    for radius in (42, 80):
        body += f'<circle cx="130" cy="143" r="{radius}" stroke="{GRID}" fill="none"/>'
    body += _dot(130, 143, INK)
    for i, (axis, dx, dy) in enumerate((("x+", 1, 0), ("x-", -1, 0), ("y+", 0, 1), ("y-", 0, -1))):
        color = BLUE if dx else TEAL
        body += _arrow((130 - 72 * dx, 143 - 72 * dy), (130 - 12 * dx, 143 - 12 * dy), color)
        body += text(130 - 95 * dx, 148 - 95 * dy, axis.upper(), "middle", color, 15)
        y = 73 + 47 * i
        body += text(260, y + 5, axis.upper(), color=color, size=16)
        body += _line([(300, y), (454, y)], GRID, 1)
        body += _line([(377, y - 10), (377, y + 10)], MUTED, 1)
        value = means.get(axis)
        if _number(value):
            end = 377 + 75 * value / peak
            body += _line([(377, y), (end, y)], color, 5) + _dot(end, y, color)
        body += text(537, y + 5, _fmt(value), "end", INK, 16)
    for x, k in ((135, "x"), (405, "y")):
        delta = _fmt(data.get(f"backlash_{k}_mm"))
        body += text(x, 282, f"{k.upper()} 回差  {delta} mm", "middle", INK, 17)
    return body


def _legend() -> str:
    return (
        _line([(16, 20), (46, 20)], BLUE, 3)
        + text(55, 25, "L2 规划", size=15)
        + _line([(147, 20), (177, 20)], TEAL, 3, True)
        + text(186, 25, "L4 实测", size=15)
    )


def _swipes(rows: list[ActionRecord], report: EvalReport) -> str:
    if not rows:
        return _empty("请补测至少一道带规划路径的滑动题。")

    def priority(row: ActionRecord) -> tuple[bool, float]:
        error = row.metrics.get("frechet_mm")
        return bool(row.anomalies), round(error, 3) if _number(error) else -1.0

    chosen = sorted(rows, key=priority, reverse=True)[:6]
    body = _legend() + text(
        541, 25, f"异常优先 · 展示 {len(chosen)}/{len(rows)} 题", "end", size=14
    )
    span = 540 / len(chosen)
    for i, a in enumerate(chosen):
        w, h = report.slots[a.l1_intent["phone_id"]].screen_resolution
        scale = min((span - 16) / w, 190 / h)
        cx = 10 + (i + 0.5) * span
        body += _screen(cx, 145, w, h, scale)
        paths = [a.l2_projected_px] + [[e.point for e in s.events] for s in a.l4_strokes]
        tag = "漏点" if not a.main else "断触或粘手" if a.anomalies else "完整"
        for j, points in enumerate(paths):
            if not points or not all(_inside(p, w, h) for p in points):
                tag = "屏外"
                continue
            path = [(cx + (x - w / 2) * scale, 145 + (y - h / 2) * scale) for x, y in points]
            body += _line(path, TEAL if j else BLUE, 2 if j else 4, bool(j))
            if j:
                body += _dot(*path[0], TEAL, 3)
                if a.l4_strokes[j - 1].events[-1].action != "up":
                    body += _dot(*path[-1], RED)
        body += text(cx, 264, f"第 {a.group} 题", "middle", INK, 14)
        body += text(cx, 286, tag, "middle", TEAL if tag == "完整" else RED, 13)
    return body


def _axes(xmax: float, ymax: float, percent: bool = False) -> str:
    body = ""
    for i in range(5):
        x, y = 76 + 112 * i, 239 - 42 * i
        body += _line([(76, y), (524, y)], GRID, 1)
        body += text(66, y + 5, f"{ymax * i / 4:.3g}", "end", size=14)
        unit = "%" if percent else ""
        body += text(x, 264, f"{xmax * i / 4:.3g}{unit}", "middle", size=14)
    return body + _line([(76, 71), (76, 239), (524, 239)], MUTED, 1)


def _velocity(rows: list[ActionRecord]) -> str:
    def valid(a: ActionRecord) -> bool:
        for k in ("l2_velocity", "l4_velocity"):
            seq = a.metrics.get(k)
            if (
                not isinstance(seq, list)
                or len(seq) < 2
                or not all(_number(v) and v >= 0 for v in seq)
            ):
                return False
        return True

    comparable = [a for a in rows if valid(a)]
    if not comparable:
        return _empty("请补录同时含规划和实测速度的滑动。")

    def corr(a: ActionRecord) -> float:
        value = a.metrics.get("velocity_corr")
        return value if _number(value) else 2.0

    a = min(comparable, key=corr)
    planned, observed = a.metrics["l2_velocity"], a.metrics["l4_velocity"]
    peak = max(1.0, *planned, *observed)
    body = _legend() + _axes(100, peak, True)
    body += text(
        540,
        25,
        f"第 {a.group} 题 · 最低相关 r = {_fmt(a.metrics.get('velocity_corr'))}",
        "end",
        INK,
        15,
    )
    body += text(76, 55, "速度（mm/s）", size=14)
    for seq, color, dash in ((planned, BLUE, False), (observed, TEAL, True)):
        points = [(76 + 448 * i / (len(seq) - 1), 239 - 168 * v / peak) for i, v in enumerate(seq)]
        body += _line(points, color, 3, dash)
    return body + text(300, 295, "接触时程（各自归一化）", "middle", size=15)


def _timing(report: EvalReport) -> str:
    data = report.modules.get("timing_solenoid", {})
    scan = data.get("pulse_scan", [])
    points = []
    for row in scan:
        x, y = row.get("planned_ms"), row.get("measured_ms")
        if row.get("closed") and _number(x) and _number(y) and x >= 0 and y >= 0:
            points.append((x, y))
    if not points:
        return _empty("请补测至少两档按压，需完整按下和抬起。")
    upper = max(10.0, max(max(p) for p in points)) * 1.08

    def xy(x: float, y: float) -> Point:
        return 76 + 448 * x / upper, 239 - 168 * y / upper

    body = _axes(upper, upper) + _line([xy(0, 0), xy(upper, upper)], MUTED, 1.5, True)
    body += text(76, 55, "L4 接触（ms）", size=14)
    body += text(300, 295, "L2 规划停留（ms）", "middle", size=15)
    slope, offset = data.get("slope"), data.get("intercept_ms")
    if _number(slope) and _number(offset):
        # Restrict the line to the visible quadrant without SVG ID collisions.
        xs = [0.0, upper]
        if abs(slope) > 1e-12:
            xs.extend([-offset / slope, (upper - offset) / slope])
        fit = [
            xy(t, slope * t + offset)
            for t in sorted(xs)
            if 0 <= t <= upper and -1e-7 <= slope * t + offset <= upper + 1e-7
        ]
        if len(fit) >= 2:
            body += _line(fit, BLUE)
        label = f"回归斜率 {_fmt(slope)}"
    else:
        label = "有效档位不足"
    body += _line([(18, 20), (45, 20)], BLUE) + text(54, 25, label, size=15)
    body += _dot(233, 20, TEAL) + text(245, 25, f"有效 {len(points)}/{len(scan)} 次", size=15)
    body += _line([(412, 20), (439, 20)], MUTED, 1.5, True) + text(446, 25, "理想等时", size=15)
    for p in points:
        body += _dot(*xy(*p), TEAL, 4.5)
    return body


def _mirror(report: EvalReport) -> str:
    if report.mirror is None:
        return _empty("在考卷库配对机器卷与相同起终点的人手同卷。")
    body = text(16, 26, "中位数 · 每行独立量程", color=INK, size=15)
    body += text(438, 26, "机器", "end", BLUE, 16) + text(537, 26, "人手", "end", TEAL, 16)
    for i, (key, label) in enumerate(
        (
            ("landing_radius_px", "落点半径（px）"),
            ("velocity_peak_ratio", "峰速位置（%）"),
            ("tremor_psd_ratio", "微颤占比（%）"),
            ("dwell_ms", "停留（ms）"),
            ("touch_major", "长轴（px）"),
            ("touch_minor", "短轴（px）"),
        )
    ):
        y = 58 + i * 39
        row = report.mirror.metrics.get(key, {})
        medians = [row.get(k, {}).get("median") for k in ("machine", "human")]
        ratio = key.endswith("ratio")
        peak = 1.0 if ratio else max([0.01] + [v for v in medians if _number(v)])
        body += text(16, y + 5, label, size=14)
        for value, color, x, dy in ((medians[0], BLUE, 438, -5), (medians[1], TEAL, 537, 5)):
            body += rect(146, y + dy - 3, 194, 6, GRID)
            if _number(value) and 0 <= value <= peak:
                body += rect(146, y + dy - 3, 194 * value / peak, 6, color)
                val = _fmt(value * 100 if ratio else value)
            else:
                val = "—"
            body += text(x, y + 5, val, "end", color, 15)
    return body + text(16, 297, "像素按 1080 屏宽折算，横线表示缺少样本。", size=14)


def charts(report: EvalReport) -> list[str]:
    swipes = [a for a in report.actions if a.l1_intent.get("type") == "swipe" and a.l2_projected_px]
    panels = [
        ("落点误差矢量", _landings(report)),
        ("双向回程背隙", _backlash(report)),
        ("滑动轨迹叠图", _swipes(swipes, report)),
        ("速度剖面", _velocity(swipes)),
        ("电磁铁回归", _timing(report)),
        ("机手同卷", _mirror(report)),
    ]
    return [
        f'<svg role="img" viewBox="0 0 560 310"><title>{escape(title)}</title>{body}</svg>'
        for title, body in panels
    ]
