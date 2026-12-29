"""以逆投影 L2 为物理基准。L1 仅解释规划偏移，不参与执行门禁。"""

import itertools
import re
from collections import defaultdict
from math import atan2, degrees, dist
from statistics import fmean

import numpy as np
from numpy.typing import NDArray

from ..engine.features import swipe_features
from ..models import TouchStroke as Gesture
from .attribution import contact_area
from .projection import Projection
from .schemas import ActionRecord, Check, Data, Evaluation, Point, Slot, TouchStroke

Array = NDArray[np.float64]


def _dense(points: list[Point], step_mm: float = 0.5) -> list[Point]:
    """每段独立细分，避免丢失折角和改变时间采样。"""
    dense = points[:1]
    for a, b in itertools.pairwise(points):
        n = max(1, int(np.ceil(dist(a, b) / step_mm - 1e-10)))
        if n + len(dense) > 8192:
            raise ValueError("异常长的接触路径")
        x, y = a
        dx, dy = (b[0] - x) / n, (b[1] - y) / n
        dense.extend((x + i * dx, y + i * dy) for i in range(1, n))
        dense.append(b)
    return dense


def _distance(p: list[Point], q: list[Point]) -> float:
    # 离散 Fréchet 最小化所有保序配对中最坏的偏离，只需保留上一行。
    prev = [0.0] + [float("inf")] * len(q)
    for a in p:
        row = [float("inf")]
        for j, b in enumerate(q):
            row.append(max(dist(a, b), min(row[-1], prev[j], prev[j + 1])))
        prev = row
    return prev[-1]


def frechet(p: list[Point], q: list[Point], max_step: float = 0.5) -> float:
    """以毫米为单位，双方都补点，以免把采样间隔算成形状偏差。"""
    if not p or not q or max_step <= 0:
        raise ValueError("两条非空轨迹和正步长才可计算 Fréchet")
    return _distance(_dense(p, max_step), _dense(q, max_step))


def normals(p: list[Point], q: list[Point]) -> Array:
    path = np.asarray(p, dtype=float)
    v = np.diff(path, axis=0)
    offsets = np.asarray(q)[:, None, :] - path[:-1]
    fractions = (offsets * v).sum(axis=-1) / np.maximum((v * v).sum(axis=-1), 1e-20)
    residual = offsets - np.clip(fractions, 0, 1)[:, :, None] * v
    return np.asarray(np.linalg.norm(residual, axis=-1).min(axis=1), dtype=float)


def velocity(points: list[Point], times: list[float], minimum: float = 1.0) -> Array:
    """按段中点对齐到 20 个归一化时刻。合包下忽略小于 1 ms 的间隔。"""
    t = np.asarray(times, dtype=float) - times[0]
    dt = np.diff(t)
    valid = (dt >= minimum) & (dt > 0)
    if not valid.any() or t[-1] < 4:
        return np.zeros(20)
    mid = ((t[1:] + t[:-1]) / 2)[valid] / t[-1]
    speed = np.linalg.norm(np.diff(points, axis=0), axis=1)[valid] * 1000 / dt[valid]
    return np.asarray(np.interp(np.linspace(0, 1, 20), mid, speed), dtype=float)


def _swipe(a: ActionRecord, s: TouchStroke, proj: Projection) -> None:
    m = a.metrics
    px = [e.point for e in s.events]
    mm = list(map(proj.pixel_to_mm, px))
    plan, measured = _dense(a.l2_mm), _dense(mm)
    m["frechet_mm"] = _distance(plan, measured)
    # 必须先在真实的毫米空间细化，再通过 H⁻¹ 投影回 px。
    m["frechet_px"] = _distance(
        list(map(proj.mm_to_pixel, plan)), list(map(proj.mm_to_pixel, measured))
    )
    for name, p, q in (("px", a.l2_projected_px, px), ("mm", a.l2_mm, mm)):
        d = normals(p, q)
        m[f"mean_normal_{name}"] = float(d.mean())
        m[f"max_normal_{name}"] = float(np.max(d))
    line = [proj.pixel_to_mm(a.l1_intent[k]) for k in ("start_px", "end_px")]
    m["planned_max_arc_mm"] = float(np.max(normals(line, a.l2_mm)))
    planned_times = a.contact_time_ms or a.l2_time_ms
    m["planned_jitter_ms"] = planned_times[-1] - a.l1_intent["duration_ms"]
    m["point_count"] = len(px)
    times = [e.t_host_ms for e in s.events]
    m["sample_rate_hz"] = (len(set(times)) - 1) * 1000 / s.duration if s.duration >= 4 else 0
    v = velocity(a.contact_mm or a.l2_mm, planned_times, 0)
    w = velocity(mm, times)
    m.update(l2_velocity=v.tolist(), l4_velocity=w.tolist())
    if min(v.std(), w.std()) < 1e-8:
        m.update(velocity_corr=None, velocity_note="速度方差接近零或时间采样不足")
    else:
        m["velocity_corr"] = float(np.corrcoef(v, w)[0, 1])
    m.update(velocity_peak_ratio=None, tremor_psd_ratio=None)
    if len(px) >= 6 and m["sample_rate_hz"] >= 30:
        # 与行为分析共用去趋势、Welch 频谱与峰速位置定义。
        gesture = Gesture(
            session_id=a.trace_id,
            kind="swipe",
            points=[(e.x_px, e.y_px, e.t_host_ms, None, None, None) for e in s.events],
        )
        features = swipe_features(gesture, proj.slot.screen_resolution[0])
        if features:
            for key in ("velocity_peak_ratio", "tremor_psd_ratio"):
                m[key] = features[0][key]


def _measure(a: ActionRecord, proj: Projection, s: TouchStroke) -> None:
    q = s.events[0].point
    swipe = a.l1_intent["type"] == "swipe"
    intent = a.l1_intent["start_px" if swipe else "pixel_xy"]
    for unit, plan, observed, target in (
        ("px", a.l2_projected_px[0], q, intent),
        ("mm", a.l2_mm[0], proj.pixel_to_mm(q), proj.pixel_to_mm(intent)),
    ):
        a.metrics[f"error_{unit}"] = dist(plan, observed)
        a.metrics[f"delta_{unit}"] = [observed[0] - plan[0], observed[1] - plan[1]]
        a.metrics[f"plan_error_{unit}"] = dist(plan, target)
    if s.events[-1].action == "up":
        a.metrics["observed_ms"] = s.duration
        if not swipe:
            a.metrics["dwell_error_ms"] = s.duration - a.dwell_ms
            a.metrics["planned_jitter_ms"] = a.dwell_ms - a.l1_intent["dwell_ms"]
    if swipe:
        _swipe(a, s, proj)


def _grid(rows: list[ActionRecord]) -> Data:
    data: Data = {"samples": len(rows)}
    for unit in ("px", "mm"):
        delta = np.array([a.metrics[f"delta_{unit}"] for a in rows])
        errors = np.linalg.norm(delta, axis=1)
        data[f"bias_{unit}"] = delta.mean(axis=0).tolist()
        data[f"rms_{unit}"] = float(np.sqrt(np.mean(errors**2)))
        data[f"max_{unit}"] = float(errors.max())
        planned = [a.metrics[f"plan_error_{unit}"] for a in rows]
        data[f"mean_plan_error_{unit}"] = fmean(planned)
        data[f"max_plan_error_{unit}"] = max(planned)
    p = np.array([a.l2_projected_px[0] for a in rows])
    q = p + np.array([a.metrics["delta_px"] for a in rows])
    x, y = (p - p.mean(axis=0)).T
    u, v = (q - q.mean(axis=0)).T
    data["estimated_rotation_deg"] = (
        degrees(atan2(x @ v - y @ u, x @ u + y @ v)) if x @ x + y @ y > 1e-8 else None
    )
    return data


def _backlash(rows: list[ActionRecord]) -> Data:
    # 在相同槽位的同一锚点内做差，消除每个位置的固定标定偏差。
    pairs: dict[tuple[str, Point], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    offsets: dict[str, list[float]] = defaultdict(list)
    for a in rows:
        anchor = a.l1_intent["pixel_xy"]
        key = a.l1_intent["phone_id"], (anchor[0], anchor[1])
        d = a.metrics["delta_mm"][0 if a.direction.startswith("x") else 1]
        pairs[key][a.direction].append(d)
        offsets[a.direction].append(d)
    result: Data = {
        "samples": len(rows),
        "directional_bias_mm": {d: fmean(values) for d, values in offsets.items()},
    }
    for axis in ("x", "y"):
        pos, neg = axis + "+", axis + "-"
        diffs = [fmean(g[pos]) - fmean(g[neg]) for g in pairs.values() if pos in g and neg in g]
        result[f"{axis}_pairs"] = len(diffs)
        result[f"signed_{axis}_mm"] = fmean(diffs) if diffs else None
        result[f"backlash_{axis}_mm"] = abs(fmean(diffs)) if diffs else None
    return result


def _relay(rows: list[ActionRecord]) -> Data:
    grouped: dict[str, list[ActionRecord]] = defaultdict(list)
    for a in rows:
        grouped[a.l1_intent["phone_id"]].append(a)
        a.metrics["settling_error_mm"] = a.metrics["error_mm"]
    summaries = {slot: _grid(group) for slot, group in grouped.items()}
    rms = [scope["rms_mm"] for scope in summaries.values()]
    return {
        "samples": len(rows),
        "settling_error_mm": fmean(a.metrics["settling_error_mm"] for a in rows) if rows else None,
        "slot_rms_spread_mm": max(rms) - min(rms) if len(rms) > 1 else None,
        "slots": summaries,
    }


def _delays(rows: list[ActionRecord]) -> tuple[float, float, str]:
    delays = {}
    for a in rows:
        for line, after in itertools.pairwise(a.gcode_lines):
            cmd = line.split(" ")[0]
            dwell = re.fullmatch(r"G4 P(\d+(?:\.\d+)?)", after)
            if cmd in ("M3", "M5") and dwell:
                delays[cmd] = float(dwell[1]) * 1000
    if len(delays) == 2:
        return delays["M3"], delays["M5"], "来自 G-code 的 M3 / M5 后等待"
    return 25.0, 25.0, "缺少完整 G-code，假设两项原值均为 25 ms，使用前须核对"


def _timing(actions: list[ActionRecord], out: Evaluation) -> Data:
    pulses = [a for a in actions if not a.burst and a.status == "completed"]
    good = [a for a in pulses if "observed_ms" in a.metrics and not a.anomalies]
    bad = [a.dwell_ms for a in pulses if a not in good]
    # human_default 会重采样请求脉宽，用实际 L2 脉宽定义可观测的稳定区。
    floor = min((a.dwell_ms for a in good if a.dwell_ms > max(bad, default=-1)), default=None)
    data: Data = {
        "samples": len(good),
        "deadband_ms": floor,
        "pulse_scan": [
            {
                "requested_ms": a.l1_intent["dwell_ms"],
                "planned_ms": a.dwell_ms,
                "measured_ms": a.metrics.get("observed_ms"),
                "closed": a in good,
            }
            for a in pulses
        ],
    }
    if pulses:
        out.recommendations.append(
            "触发下界是本次所有更长脉宽均成功的最短 L2 样本。未实际规划的脉宽仍需补测。"
        )
    if good:
        req = np.array([a.dwell_ms for a in good])
        obs = np.array([a.metrics["observed_ms"] for a in good])
        data.update(
            mean_dwell_bias_ms=float((obs - req).mean()),
            dwell_rmse_ms=float(np.sqrt(np.mean((obs - req) ** 2))),
        )
        if np.ptp(req) > 1e-8:
            slope, bias = map(float, np.polyfit(req, obs, 1))
            data.update(slope=slope, intercept_ms=bias)
            if not 0.85 <= slope <= 1.15:
                out.recommendations.append("时序斜率异常，先复核时基与固件定时，暂勿调整电磁铁。")
            elif len(set(req)) >= 3:
                engage, release, source = _delays(good)
                out.patch_yaml = (
                    f"# {source}\n"
                    "# 仅在释放延迟已核实、时基正常时试用，合并到原 z_actuator 并复测\n"
                    f"z_actuator:\n  engage_delay_ms: {max(0, engage - bias):.1f}\n"
                    f"  release_delay_ms: {release:.1f}\n"
                )
                out.recommendations.append(
                    "截距只表明接触净偏置。补丁保留释放延迟，反向修正吸合等待，"
                    "最小取零。请用高速录像分别核实两项延迟，并复核连续通电上限。"
                )
            else:
                out.recommendations.append("生成校正建议至少需要 3 档有效脉宽，尚缺 1 档。")
    bursts = [a for a in actions if a.burst]
    if bursts:
        closed = [a for a in bursts if "observed_ms" in a.metrics and not a.anomalies]
        gaps = [
            (b.interval_ms, second.events[0].t_host_ms - first.events[-1].t_host_ms)
            for a, b in itertools.pairwise(bursts)
            if a.group == b.group
            and a in closed
            and b in closed
            and (first := a.main)
            and (second := b.main)
        ]
        data.update(
            burst_success_rate=len(closed) / len(bursts),
            burst_safety_violation=any("SAFETY_VIOLATION" in str(a.error) for a in bursts),
            burst_min_gap_ms=min((gap for _, gap in gaps), default=None),
            burst_mean_gap_ms=fmean(gap for _, gap in gaps) if gaps else None,
            burst_gaps_ms=[{"target_ms": t, "observed_ms": gap} for t, gap in gaps],
        )
    return data


def _health(rows: list[ActionRecord]) -> Data:
    result: Data = {"samples": len(rows)}
    for anomaly, name in (
        ("missed", "miss_rate"),
        ("split", "split_touch_rate"),
        ("stuck", "stuck_touch_rate"),
    ):
        result[name] = sum(anomaly in a.anomalies for a in rows) / len(rows) if rows else None
    areas = [
        value
        for a in rows
        for s in a.l4_strokes
        for e in s.events
        if (value := contact_area(e.touch_major, e.touch_minor)) is not None
    ]
    result.update(
        contact_samples=len(areas),
        contact_area_cv=float(np.std(areas) / np.mean(areas)) if len(areas) >= 2 else None,
    )
    return result


def evaluate(actions: list[ActionRecord], slots: dict[str, Slot]) -> Evaluation:
    out = Evaluation()
    warnings: set[str] = set()
    projections = {slot: Projection(model) for slot, model in slots.items()}
    completed = [a for a in actions if a.status == "completed"]
    measured: list[ActionRecord] = []
    for a in actions:
        a.metrics.clear()
        if a.status == "completed" and (stroke := a.main):
            _measure(a, projections[a.l1_intent["phone_id"]], stroke)
            measured.append(a)

    def gate(
        module: str, metric: str, bound: float, *, lower: bool = False, optional: bool = False
    ) -> None:
        value = out.modules[module].get(metric)
        unit = metric.split("_")[-1]
        threshold = f"≥ {bound:g}" if lower else f"≤ {bound:g}"
        ok = value is not None and (value >= bound if lower else abs(value) <= bound)
        if metric == "mean_dwell_bias_ms":
            threshold = "|x| " + threshold
        if metric == "slope":
            ok = value is not None and 0.85 <= value <= 1.15
            threshold = "0.85 ≤ a ≤ 1.15"
        out.checks.append(
            Check(
                module=module,
                metric=metric,
                unit=unit if unit in ("px", "mm", "ms", "hz") else "",
                value=value,
                threshold=threshold,
                status="N/A" if value is None else "PASS" if ok else "FAIL",
            )
        )
        if value is None and not optional:
            out.recommendations.append(f"{metric} 样本不足，请补测对应项目。")
            warnings.add(module)

    health = out.modules["touch_health"] = _health(completed)
    health["execution_errors"] = len(actions) - len(completed)
    health["unobserved"] = len(completed) - len(measured)
    gate("touch_health", "samples", 1, lower=True)
    for key in (
        "execution_errors",
        "unobserved",
        "miss_rate",
        "split_touch_rate",
        "stuck_touch_rate",
    ):
        gate("touch_health", key, 0)
    gate("touch_health", "contact_area_cv", 0.35, optional=True)
    if health["contact_area_cv"] is None:
        out.recommendations.append(
            f"接触椭圆缺 {2 - health['contact_samples']} 个有效样本，"
            "请接入支持双轴的原生桥或浏览器触摸事件补测。"
        )

    taps = [a for a in measured if a.l1_intent["type"] == "tap"]
    if taps:
        out.modules["grid_accuracy"] = _grid(taps)
        for key, limit in (("rms_mm", 1.5), ("max_mm", 2.5), ("rms_px", 15), ("max_px", 28)):
            gate("grid_accuracy", key, limit)

    swipes = [a for a in measured if a.l1_intent["type"] == "swipe"]
    if swipes:
        swipe = out.modules["swipe_fidelity"] = {"samples": len(swipes)}
        for key, limit in (
            ("frechet_mm", 2),
            ("frechet_px", 22),
            ("mean_normal_mm", 1.2),
            ("mean_normal_px", 12),
            ("velocity_corr", 0.7),
            ("sample_rate_hz", 30),
        ):
            lower = key in ("velocity_corr", "sample_rate_hz")
            values = [a.metrics[key] for a in swipes if a.metrics[key] is not None]
            swipe[key] = (min if lower else max)(values) if values else None
            gate("swipe_fidelity", key, limit, lower=lower)
            if len(values) < len(swipes):
                warnings.add("swipe_fidelity")
                out.recommendations.append(f"{key} 缺 {len(swipes) - len(values)} 条有效速度曲线。")

    timing = [a for a in actions if a.module == "timing_solenoid" or a.burst]
    if timing:
        params = out.modules["timing_solenoid"] = _timing(timing, out)
        if any(not a.burst for a in timing):
            gate("timing_solenoid", "mean_dwell_bias_ms", 25)
            gate("timing_solenoid", "dwell_rmse_ms", 30)
            gate("timing_solenoid", "slope", 0.85, lower=True)
        if "burst_success_rate" in params:
            gate("timing_solenoid", "burst_success_rate", 1, lower=True)
            gate("timing_solenoid", "burst_safety_violation", 0)
            gate("timing_solenoid", "burst_min_gap_ms", 80, lower=True)

    if any(a.module == "backlash" for a in actions):
        out.modules["backlash"] = _backlash([a for a in measured if a.module == "backlash"])
        gate("backlash", "backlash_x_mm", 0.5)
        gate("backlash", "backlash_y_mm", 0.5)
    if any(a.module == "relay" for a in actions):
        relay = out.modules["relay"] = _relay([a for a in measured if a.module == "relay"])
        relay["cross_slot_phantom_count"] = sum(a.phantom_count for a in actions)
        gate("relay", "settling_error_mm", 1.5)
        gate("relay", "cross_slot_phantom_count", 0)
        gate("relay", "slot_rms_spread_mm", 1, optional=True)
        if len(relay["slots"]) < 2:
            out.recommendations.append("单槽退化为同槽对角空移，跨槽一致性至少还需 1 个活跃槽位。")

    if warnings:
        out.overall_status = "WARN"
    for name, data in out.modules.items():
        failed = any(c.module == name and c.status == "FAIL" for c in out.checks)
        data["status"] = "FAIL" if failed else "WARN" if name in warnings else "PASS"
        if failed:
            out.overall_status = "FAIL"
    return out
