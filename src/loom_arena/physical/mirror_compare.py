"""按题目目标配对两次考试，比较同一意图下实际手势的分布。"""

import itertools
from collections import defaultdict
from math import dist, isclose, sqrt
from statistics import fmean

import numpy as np

from .attribution import contact_area
from .schemas import ActionRecord, Data, EvalReport, MirrorComparison


def _target(a: ActionRecord, report: EvalReport) -> list[float]:
    w, h = report.slots[a.l1_intent["phone_id"]].screen_resolution
    coords = ("pixel_xy",) if a.l1_intent["type"] == "tap" else ("start_px", "end_px")
    return [v / size for k in coords for v, size in zip(a.l1_intent[k], (w, h), strict=True)]


def _samples(a: ActionRecord, report: EvalReport) -> dict[str, float]:
    stroke = a.main
    if not stroke or a.anomalies or a.status != "completed":
        return {}
    result: dict[str, float] = {}
    w = report.slots[a.l1_intent["phone_id"]].screen_resolution[0]
    first = stroke.events[0]
    if a.l1_intent["type"] == "tap":
        # 目的在于观察两者相对同一提示的分布，必须包括机器的规划偏移。
        error = dist(a.l1_intent["pixel_xy"], first.point)
        result["landing_radius_px"] = error * 1080 / w
        result["dwell_ms"] = stroke.duration
    else:
        for key in ("velocity_peak_ratio", "tremor_psd_ratio"):
            if (value := a.metrics.get(key)) is not None:
                result[key] = value
    # 每笔取中位数，避免长按的高采样率支配全部统计。
    valid = [e for e in stroke.events if contact_area(e.touch_major, e.touch_minor) is not None]
    if valid:
        for axis in ("touch_major", "touch_minor"):
            result[axis] = float(np.median([getattr(e, axis) for e in valid])) * 1080 / w
    return result


def _summary(values: list[float]) -> Data:
    if not values:
        return {"n": 0, "median": None, "p10": None, "p90": None, "rms": None}
    lo, median, hi = map(float, np.percentile(values, [10, 50, 90]))
    return {
        "n": len(values),
        "median": median,
        "p10": lo,
        "p90": hi,
        "rms": sqrt(fmean(v**2 for v in values)),
    }


def compare(machine: EvalReport, human: EvalReport) -> MirrorComparison:
    if machine.mode == "human_mirror" or human.mode != "human_mirror":
        raise ValueError("请选择机器卷和人手同卷")
    if not machine.actions or len(machine.actions) != len(human.actions):
        raise ValueError("两次考试的动作数量不一致或为空")
    left: dict[str, list[float]] = defaultdict(list)
    right: dict[str, list[float]] = defaultdict(list)
    paired: dict[str, list[tuple[float, float]]] = defaultdict(list)
    out = MirrorComparison(machine_id=machine.run_id, human_id=human.run_id, metrics={})
    for a, b in zip(machine.actions, human.actions, strict=True):
        if (
            a.group != b.group
            or a.direction != b.direction
            or a.l1_intent.get("dwell_ms") != b.l1_intent.get("dwell_ms")
            or any(
                x is None or y is None or not isclose(x, y, abs_tol=1e-6)
                for x, y in itertools.zip_longest(_target(a, machine), _target(b, human))
            )
        ):
            raise ValueError("题序、方向或归一化起终点不一致，无法同卷比较")
        x_values, y_values = _samples(a, machine), _samples(b, human)
        if a.anomalies or b.anomalies or not a.main or not b.main:
            out.notes.append(f"第 {a.group} 题有漏点或断触，已排除不完整配对。")
            continue
        for key, value in x_values.items():
            left[key].append(value)
            if key in y_values:
                paired[key].append((value, y_values[key]))
        for key, value in y_values.items():
            right[key].append(value)
    out.notes.append(
        "落点以相对 L1 靶心的半径计算，接触长短轴取每笔中位数，均换算为 1080 px 屏宽。"
        "原生桥提供实测椭圆，浏览器半径为近似量。速度峰值和 6–15 Hz 微颤沿用行为指标。"
    )
    for key in (
        "landing_radius_px",
        "velocity_peak_ratio",
        "tremor_psd_ratio",
        "dwell_ms",
        "touch_major",
        "touch_minor",
    ):
        pairs = paired[key]
        machine_stats = _summary(left[key])
        human_stats = _summary(right[key])
        delta = None
        if pairs:
            x_arr, y_arr = np.array(pairs).T
            delta = float(np.median(x_arr) - np.median(y_arr))
        out.metrics[key] = {
            "machine": machine_stats,
            "human": human_stats,
            "paired": len(pairs),
            "delta_median": delta,
        }
        if delta is None:
            out.notes.append(f"{key} 缺少至少 1 组有效配对，请在相同题目下补录两端样本。")
    return out
