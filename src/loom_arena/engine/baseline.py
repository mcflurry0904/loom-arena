"""Distribution tests and deterministic reference fixtures, never human recordings."""

import math
from typing import Literal

import numpy as np
from scipy import stats

from ..ingest.virtual_scene_model import VirtualSceneModel, bbox, center
from ..models import Drift, Point, Run, Session, TouchStroke, UiEvent
from ..storage import SessionStore
from .features import EPS


def compare(base: list[float], candidate: list[float]) -> Drift | None:
    if min(len(base), len(candidate)) < 6:
        return None
    ks = stats.ks_2samp(base, candidate)
    w = float(stats.wasserstein_distance(base, candidate) / (stats.iqr(base) + EPS))
    score = 100 * np.clip(0.55 * ks.statistic + 0.45 * np.tanh(0.65 * w), 0, 1)
    return Drift(
        baseline=float(np.median(base)),
        candidate=float(np.median(candidate)),
        ks_d=float(ks.statistic),
        ks_p=float(ks.pvalue),
        wasserstein_norm=w,
        score=float(score),
    )


def simulated_swipe(
    sid: str,
    start: float,
    duration: float,
    like: bool,
    rng: np.random.Generator,
    tremor: float,
    smooth: bool = False,
) -> TouchStroke:
    u = np.linspace(0, 1, round(duration * 0.06) + 1)
    if smooth:
        progress = (1 - np.cos(np.pi * u)) / 2
        curve = 65.0
    else:
        progress = stats.beta.cdf(u, *rng.uniform(1.3, 3.3, 2))
        curve = rng.normal(60, 45)
    x = 540 + (progress - 0.5) * (660 if like else -660)
    y = 960 + curve * 4 * progress * (1 - progress)
    if tremor:
        phase = rng.uniform(0, 2 * np.pi)
        wave = np.sin(phase + u * duration * 0.001 * 2 * np.pi * rng.uniform(7, 12))
        y += tremor * (wave + rng.normal(0, 0.35, len(u)))
        x += rng.normal(0, 0.28 * tremor, len(u))
    points: list[Point] = [
        (float(a), float(b), start + float(t) * duration, None, None, None)
        for a, b, t in zip(x, y, u)
    ]
    return TouchStroke(session_id=sid, kind="swipe", points=points)


def simulated_tap(
    s: Session,
    start: float,
    target: str,
    rng: np.random.Generator,
    sigma: float,
    clip: float,
    dwell: float,
) -> TouchStroke:
    box = bbox(s.scene, target, s.screen_w, s.screen_h)
    a, b, c, d = box
    x, y = center(box)
    offset = rng.normal(size=2) * min(sigma, (c - a) / 5, (d - b) / 5)
    offset *= min(1, clip / max(EPS, np.linalg.norm(offset)))
    x += float(offset[0])
    y += float(offset[1])
    return TouchStroke(
        session_id=s.session_id,
        kind="tap",
        points=[(x, y, start, None, None, None), (x, y, start + dwell, None, None, None)],
    )


def synthetic_reference(
    store: SessionStore,
    seed: int = 42,
    slots: int = 8,
    actions: int = 80,
    role: Literal["human_baseline", "loom_candidate"] = "human_baseline",
) -> Run:
    rng = np.random.default_rng(seed)
    run = store.create_run(
        Run(
            name=f"reference_{seed}",
            role=role,
            baseline_source="synthetic_reference",
            metadata={"seed": seed},
        )
    )
    epoch = 1700000000000.0
    for i in range(slots):
        chat = i % 4 == 3
        ts = epoch + rng.uniform(0, 2500)
        s = store.create_session(
            Session(
                run_id=run.run_id,
                scene="chat_dm" if chat else "swipe_deck",
                account_id=f"ref_{i}",
                slot_id=f"phone_{i + 1:02}",
                slot_pos_mm=(56 + 96 * (i % 4), 100 + 184 * (i // 4)),
                started_at_ms=ts,
                device_kind="sim_local",
            )
        )
        model = VirtualSceneModel(s)
        strokes = []
        events: list[UiEvent] = [model.show(ts)]
        for j in range(actions):
            if chat:
                target = (
                    "btn_send"
                    if j % 10 == 9
                    else "key_" + str(rng.choice(list("qwertyuiopasdfghjklzxcvbnm")))
                )
                if j % 10 in range(2, 8) and rng.random() < 0.1:
                    target = "key_backspace"
                xy = center(bbox("chat_dm", target, 1080, 2400))
                if model.previous:
                    ts += max(
                        35,
                        rng.normal(
                            100 + 58 * math.log2(1 + math.dist(xy, model.previous[1]) / 100), 42
                        ),
                    )
                else:
                    ts += rng.uniform(4200, 6300)
            else:
                ts += rng.lognormal(0.3, 0.75) * 1000 * (0.35 + model.card["complexity"] * 1.8)
                if rng.random() < 0.06:
                    ts += rng.uniform(6000, 15000)
                target = "btn_like" if rng.random() < 0.42 else "btn_nope"
            if not chat and rng.random() < 0.62:
                stroke = simulated_swipe(
                    s.session_id,
                    ts,
                    rng.uniform(370, 850),
                    target == "btn_like",
                    rng,
                    rng.uniform(0.65, 1.8),
                )
            else:
                stroke = simulated_tap(s, ts, target, rng, 26, 90, max(35, rng.normal(90, 26)))
            events.extend(model.handle(stroke))
            strokes.append(stroke)
            ts = stroke.end_ts_ms
            if not chat and rng.random() < 0.1:
                delay = max(350, rng.normal(890, 255))
                events.append(
                    model.event(
                        "interference.shown",
                        ts,
                        interference_id=str(j),
                        kind="match_modal",
                        dismiss_bbox_px=bbox("overlay", "match_modal", 1080, 2400),
                    )
                )
                ts += delay
                events.append(
                    model.event(
                        "interference.dismissed",
                        ts,
                        interference_id=str(j),
                        kind="match_modal",
                        success=True,
                        reaction_ms=delay,
                    )
                )
        store.write(strokes, events)
        store.end_session(s.session_id, ts)
    return run
