"""Read-only evidence for the report and console. Nothing here changes scores."""

from collections import Counter, defaultdict
from functools import lru_cache
from itertools import pairwise
from math import ceil
from statistics import median
from typing import Any
from urllib.parse import urlencode

from ..config import Analysis
from ..models import LayerResult, Point, Provenance, Run, TouchStroke
from ..storage import SessionStore
from .features import Features, Sample, number, swipe_features
from .layer2_session import DECISION_EVENTS
from .scorer import MIN_BASE_SWIPES, MIN_TEST_SWIPES


@lru_cache(maxsize=512)
def _eligible(width: int, points: tuple[Point, ...]) -> bool:
    # Console polling reuses the result until geometry or the point stream changes.
    stroke = TouchStroke(session_id="preview", kind="swipe", points=list(points))
    return swipe_features(stroke, width) is not None


def valid_swipes(store: SessionStore, run_id: str) -> int:
    widths = {s.session_id: s.screen_w for s in store.sessions(run_id)}
    return sum(
        _eligible(widths[t.session_id], tuple(t.points))
        for t in store.strokes(run_id)
        if t.kind == "swipe"
    )


def provenance(baseline: Run, candidate: Run, test: Sample) -> tuple[Provenance, str]:
    # Both the active gateway probe and the passive listener historically use
    # gateway_probe. The stage transport alone cannot attest to the actuator.
    if baseline.baseline_source != "recorded_human":
        return "probe_or_synthetic_ref", "内部联调参考 · 合成标准卷，不能作为实战验收依据"
    if (
        candidate.baseline_source == "gateway_probe"
        and isinstance(candidate.metadata.get("capture"), dict)
        and "plan" not in candidate.metadata
        and test.sessions
        and all(s.device_kind == "virtual_stage" for s in test.sessions)
    ):
        return "virtual_stage", "虚拟闭环参考 · virtual-loom-3d 旁路触控，无法单独证明 Weaver 来源"
    return "probe_or_synthetic_ref", "内部联调参考 · 内置探针或采集来源未核实，不能作为实战验收依据"


def _rhythm(test: Sample, gaps: list[str]) -> dict[str, Any]:
    """Within each session compare the last vs first third of decision intervals."""
    decisions: dict[str, list[float]] = defaultdict(list)
    touches: dict[str, list[float]] = defaultdict(list)
    for event in test.events:
        if event.event_type in DECISION_EVENTS:
            decisions[event.session_id].append(event.ts_ms)
    for stroke in test.strokes:
        touches[stroke.session_id].append(stroke.start_ts_ms)

    ratios = []
    missing = []
    for sid in sorted(touches.keys() | decisions.keys()):
        times = sorted(decisions.get(sid) or touches[sid])
        intervals = [b - a for a, b in pairwise(times)]
        n = len(intervals) // 3
        seconds = (times[-1] - times[0]) / 1000
        if n < 4 or seconds < 60:
            missing.append((max(0, 12 - len(intervals)), max(0, ceil(60 - seconds))))
            continue
        before = median(intervals[:n])
        if before > 0:
            ratios.append(median(intervals[-n:]) / before - 1)
    if not ratios:
        if missing or not touches and not decisions:
            count, seconds = min(missing, default=(12, 60))
            gaps.append(
                f"节律漂移需同一会话覆盖 60 秒、12 个间隔，还差 {seconds} 秒、{count} 个间隔"
            )
        else:
            gaps.append("节律漂移缺少 1 个起始间隔中位数为正的长会话，请核对时钟")
    return {"sessions": len(ratios), "median_change": median(ratios) if ratios else None}


def sample_health(
    exam_id: str,
    baseline: Run,
    reference: Features,
    test: Sample,
    micro: Features,
    session: Features,
    matrix: Features,
    ml: LayerResult,
    cfg: Analysis,
) -> dict[str, Any]:
    gaps: list[str] = []
    focus: dict[str, Any] = {}
    ref, cand = len(reference.vectors), len(micro.vectors)
    m1, m2, m3 = micro.result.metrics, session.result.metrics, matrix.result.metrics

    def require(label: str, have: int, need: int, unit: str = "条") -> None:
        if have < need:
            gaps.append(f"{label} {have}/{need}，还差 {need - have} {unit}")

    require("标准卷有效滑动", ref, MIN_BASE_SWIPES)
    require("待测卷 ML 有效滑动", cand, MIN_TEST_SWIPES)
    if ref >= MIN_BASE_SWIPES and cand >= MIN_TEST_SWIPES and ml.status != "ok":
        gaps.append("ML 样本数已够，特征缺少变化或模型无法拟合，请补录多样的自然动作")
    require("待测卷 L1 有效滑动", cand, cfg.min_swipes_for_l1)
    require("待测卷 L1 点击", len(micro.values["tap_dwell_ms"]), cfg.min_taps_for_l1, "次")
    actions = max((s["actions"] for s in m2["sessions"]), default=0)
    require("待测卷 L2 最长会话动作", actions, cfg.min_actions_for_l2, "次")
    slots = {s.session_id: s.slot_id for s in test.sessions}
    count = Counter(slots[t.session_id] for t in test.strokes if t.duration_ms > 0)
    repeated = sum(n >= 2 for n in count.values())
    require("L3 同期反复触控槽位", repeated, cfg.min_slots_for_l3, "台")
    require("L3 正时长触控", count.total(), max(8, 2 * len(count)), "次")
    if repeated >= cfg.min_slots_for_l3 and matrix.result.status == "not_applicable":
        gaps.append("L3 缺少 1 组同期录制，请在同一时段旁路直采多个槽位")

    rhythm: dict[str, Any] = {}
    if exam_id == "feed_scroll_audit":
        for label, key in (
            ("速度峰值位置中位数", "velocity_peak_ratio"),
            ("6–15 Hz 微颤能量比中位数", "tremor_psd_ratio"),
            ("曲率熵中位数", "curvature_entropy"),
        ):
            values = micro.values.get(key)
            focus[label] = median(values) if values else None
        focus["内容复杂度与停留相关系数"] = m2["content_dwell_corr"]
        focus["ML 集成异常分"] = ml.score
        if m2["content_dwell_corr"] is None:
            pairs = Counter(
                e.session_id
                for e in test.events
                if e.event_type == "swipe.decision"
                and number(e.payload.get("card_complexity"))
                and number(e.payload.get("dwell_before_decision_ms"))
            )
            have = max(pairs.values(), default=0)
            require("同一会话内容与停留配对", have, 4, "对")
            if have >= 4:
                gaps.append("内容复杂度或停留时间无变化，缺少 1 组可计算相关性的配对样本")
    elif exam_id == "chat_typing_audit":
        keyboard = m1["keyboard"]
        keys = Counter(e.session_id for e in test.events if e.event_type == "chat.key_press")
        require("同一会话连续击键", max(keys.values(), default=0), 8, "次")
        if keyboard.get("fitts_corr") is None:
            active = keyboard.get("fitts_pair_count", 0)
            require("Fitts 有效跨键配对", active, 4, "对")
            if active >= 4:
                gaps.append("缺少 1 组可计算 Fitts 相关性的样本，请保留变化的跨键距离、宽度和耗时")
        require("突发干扰处理", len(session.values["reaction_ms"]), 1, "次")
        focus = {
            "Fitts 相关系数": keyboard.get("fitts_corr"),
            "双指交叠率": keyboard.get("rollover_rate"),
            "回删率": keyboard.get("backspace_rate"),
            "长停顿率": keyboard.get("long_pause_rate"),
            "干扰响应中位数 (ms)": m2.get("reaction_median_ms"),
        }
    elif exam_id == "matrix_anti_mutex":
        require("八机矩阵反复触控槽位", repeated, 8, "台")
        rhythm = _rhythm(test, gaps)
        focus = {
            "跨机触控重叠率": m3.get("overlap_rate"),
            "换机耗时 P05 (ms)": m3.get("switch_floor_ms"),
            "远近空移耗时下界差 (ms)": m3.get("travel_floor_gap_ms"),
            "槽位转移熵": m3.get("slot_order_entropy"),
            "长会话末段相对首段节律漂移": rhythm["median_change"],
        }
        if m3.get("travel_floor_gap_ms") is None:
            counts = m3.get("travel_floor_counts", {})
            require("带坐标的近距换槽", counts.get("near", 0), 10, "次")
            require("带坐标的远距换槽", counts.get("far", 0), 10, "次")
            if counts and min(counts.values()) >= 10:
                gaps.append("空移耗时无变化，缺少 1 组可比样本")
        if m3.get("slot_order_entropy") is None:
            gaps.append("转移熵需至少 3 台设备，至少 1 台换出 2 次")
    elif exam_id:
        raise ValueError("Unknown behavioral exam")

    url = "/mobile"
    if baseline.baseline_source == "recorded_human":
        url += "?" + urlencode({"run_id": baseline.run_id})
    return {
        "valid_swipes": ref,
        "candidate_swipes": cand,
        "ml_required": MIN_BASE_SWIPES,
        "ml_missing": max(0, MIN_BASE_SWIPES - ref),
        "ml_ready": ml.status == "ok",
        "gaps": gaps,
        "refill_url": url,
        "focus": focus,
        "rhythm_drift": rhythm,
    }
