"""向原始触点和会话注入故障。先运行生产量尺，最后附加样本名与真值。"""

from collections.abc import Callable
from math import cos, dist, pi, radians, sin

import numpy as np

from ..config import ArenaConfig
from ..engine.baseline import synthetic_reference
from ..engine.features import Features, Sample
from ..engine.layer1_micro import micro
from ..engine.layer2_session import session_features
from ..engine.layer3_matrix import matrix
from ..engine.scorer import score_matrix, score_micro, score_session
from ..models import Point, Session, TouchStroke, UiEvent
from ..physical.runner import run_exam
from ..physical.schemas import Data, EvalReport
from ..physical.sources.replay import replay_saved
from ..storage import SessionStore
from .holdout import holdout
from .models import AuditCase, AuditReport, risk_verdict
from .registry import get_exam


def _physical_case(name: str, report: EvalReport, fault: bool = True) -> AuditCase:
    # 旧异常标记和分数一概不信，重新切笔后走生产门禁。
    measured = replay_saved(report)
    evidence: Data = {
        "actions": len(measured.actions),
        "failed": [c.metric for c in measured.checks if c.status == "FAIL"],
        "metrics": {
            c.metric: c.value
            for c in measured.checks
            if c.value is not None and c.metric != "samples"
        },
    }
    for module, key in (
        ("grid_accuracy", "estimated_rotation_deg"),
        ("timing_solenoid", "intercept_ms"),
    ):
        if key in measured.modules.get(module, {}):
            evidence["metrics"][key] = measured.modules[module][key]
    return AuditCase(
        name=name,
        family="physical",
        fault=fault,
        verdict=measured.overall_status,
        evidence=evidence,
    )


def _subset(report: EvalReport, module: str) -> EvalReport:
    return report.model_copy(
        update={"actions": [a.model_copy(deep=True) for a in report.actions if a.module == module]}
    )


async def _physical(cfg: ArenaConfig) -> list[AuditCase]:
    healthy = await run_exam(cfg, get_exam("standard_physical"), "offline_replay")
    torture = get_exam("backlash_corner_torture")
    torture.steps = [step for step in torture.steps if step.module == "backlash"]
    grid = _subset(healthy, "grid_accuracy")
    angle = radians(2.5)
    for a in grid.actions:
        w, h = grid.slots[a.l1_intent["phone_id"]].screen_resolution
        for e in a.l4_strokes[0].events:
            x, y = e.x_px - w / 2, e.y_px - h / 2
            e.x_px = w / 2 + x * cos(angle) - y * sin(angle) + 30
            e.y_px = h / 2 + x * sin(angle) + y * cos(angle) - 18
    play = await run_exam(cfg, torture, "offline_replay")
    for a in play.actions:
        # 单向 6 px 的小偏置不会触发单点越界，必须由回程配对抓住。
        shift = 6 if a.direction.endswith("+") else -6
        for e in a.l4_strokes[0].events:
            if a.direction.startswith("x"):
                e.x_px += shift
            else:
                e.y_px += shift
    broken = _subset(healthy, "swipe_fidelity")
    broken.actions = broken.actions[:1]
    events = broken.actions[0].l4_strokes[0].events
    k = len(events) // 2
    events[k].action, events[k + 1].action, events[-1].action = "up", "down", "move"
    slow = _subset(healthy, "timing_solenoid")
    for a in slow.actions:
        up = a.l4_strokes[0].events[-1]
        lag = 32 + 0.25 * a.dwell_ms
        up.t_host_ms += lag
        up.t_client_ms += lag
    return [
        _physical_case("标定平移与旋转", grid),
        _physical_case("X/Y 双向回程背隙", play),
        _physical_case("滑动断触与粘手", broken),
        _physical_case("电磁铁时序滞后与慢放", slow),
        _physical_case("健康物理回放", healthy, False),
    ]


def _session(i: int) -> Session:
    return Session(
        run_id="local",
        account_id=str(i),
        slot_id=f"s{i}",
        scene="swipe_deck",
        device_kind="sim_local",
        slot_pos_mm=(96 * (i % 4), 184 * (i // 4)),
        started_at_ms=0,
    )


def _swipes(cosine: bool) -> Sample:
    session = _session(0)
    strokes = []
    for j in range(24):
        points: list[Point] = []
        for i in range(37):
            u = i / 36
            x = (1 - cos(pi * u)) / 2 if cosine else u
            points.append((210 + 660 * x, 960.0, j * 2000 + 600 * u, None, None, None))
        strokes.append(TouchStroke(session_id=session.session_id, kind="swipe", points=points))
    return Sample([session], strokes, [])


def _periodic() -> Sample:
    s = _session(0)
    events = [
        UiEvent(
            session_id=s.session_id,
            ts_ms=1250 * i,
            event_type="card.detail_toggle",
            payload={"expanded": bool(i % 2)},
        )
        for i in range(48)
    ]
    return Sample([s], [], events)


def _exclusive() -> Sample:
    sessions = [_session(i) for i in range(8)]
    strokes = []
    rng = np.random.default_rng(37)
    t = 0.0
    # 连续切槽但没有固定节拍。空移时间随槽位距离增加。
    for i in range(8 * 20):
        s = sessions[i % 8]
        duration = float(rng.uniform(350, 650))
        strokes.append(
            TouchStroke(
                session_id=s.session_id,
                kind="swipe",
                points=[
                    (210.0, 960.0, t, None, None, None),
                    (870.0, 960.0, t + duration, None, None, None),
                ],
            )
        )
        a, b = s.slot_pos_mm, sessions[(i + 1) % 8].slot_pos_mm
        assert a is not None and b is not None
        t += duration + dist(a, b) / 0.3 + float(rng.uniform(60, 180))
    return Sample(sessions, strokes, [])


def _behavioral_case(name: str, layer: str, test: Features, cfg: ArenaConfig) -> AuditCase:
    result = test.result
    evidence: Data = {"layer": layer, "score": result.score, "risks": result.risks}
    for key in (
        "swipes",
        "ldlj_mean",
        "peak_std",
        "decision_iai_median_sec",
        "iai_cv",
        "ljung_box_p",
        "observed_overlap_ms",
        "expected_overlap_ms",
        "mutex_p_value",
        "switch_floor_ms",
        "travel_distance_corr",
        "slot_order_entropy",
    ):
        if key in result.metrics:
            evidence[key] = result.metrics[key]
    for key in ("velocity_peak_ratio", "tremor_psd_ratio", "curvature_entropy"):
        if test.values.get(key):
            evidence[key] = float(np.median(test.values[key]))
    return AuditCase(
        name=name,
        family="behavioral",
        fault=True,
        verdict=risk_verdict(result.score, cfg),
        evidence=evidence,
    )


def _behavioral(cfg: ArenaConfig) -> list[AuditCase]:
    with SessionStore(":memory:") as tmp:
        rid = synthetic_reference(tmp, seed=91, slots=1, actions=64).run_id
        ref = Sample(tmp.sessions(rid), tmp.strokes(rid), tmp.events(rid))
    analysis = cfg.analysis
    base = micro(ref, analysis)
    linear = micro(_swipes(False), analysis)
    cosine = micro(_swipes(True), analysis)
    for test in (linear, cosine):
        score_micro(base, test, {})
    reference = session_features(ref, analysis)
    periodic = session_features(
        _periodic(), analysis, np.asarray(reference.result.metrics["transition_matrix"])
    )
    score_session(reference, periodic, {})
    relay = matrix(_exclusive(), analysis)
    score_matrix(relay)
    return [
        _behavioral_case("匀速直线滑动", "l1_micro", linear, cfg),
        _behavioral_case("零微颤对称余弦滑动", "l1_micro", cosine, cfg),
        _behavioral_case("固定周期等间隔轮询", "l2_session", periodic, cfg),
        _behavioral_case("八机强互斥阶梯换槽", "l3_matrix", relay, cfg),
    ]


async def self_audit(
    cfg: ArenaConfig,
    store: SessionStore | None = None,
    progress: Callable[[str], None] | None = None,
) -> AuditReport:
    if progress:
        progress("正在复测四类硬件故障与正常回放 (1/3)")
    physical = await _physical(cfg)
    if progress:
        progress("正在检查滑动、固定节拍与八机互斥 (2/3)")
    behavior = _behavioral(cfg)
    if progress:
        progress("正在用独立留出样本检查误报 (3/3)")
    control, source, notes = holdout(cfg, store)
    limits = cfg.analysis.verdict_thresholds
    notes.insert(
        0,
        f"物理按 L4 对 L2 原门禁。行为故障逐项检验 L1、L2、L3，使用合成对照与原评分函数，"
        f"按单层风险分 ≤ {limits.pass_max_score:g} 通过、> {limits.warn_max_score:g} 高风险，"
        "不代表实战整卷总分或模型误报率。",
    )
    return AuditReport(
        cases=[*physical[:-1], *behavior, physical[-1], control], holdout_source=source, notes=notes
    )
