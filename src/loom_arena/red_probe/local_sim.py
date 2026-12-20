"""Fast, single-head simulation. Logical time only, no sleeps or I/O outside SQLite."""

from math import dist

import numpy as np

from ..config import ArenaConfig, Strategy
from ..engine.baseline import simulated_swipe, simulated_tap
from ..ingest.virtual_scene_model import VirtualSceneModel, bbox
from ..models import Run, Session, TouchStroke
from ..storage import SessionStore
from .strategies import Planner, scenes, schedule


def simulate(db: SessionStore, cfg: ArenaConfig, strategy: Strategy, run: Run) -> None:
    rng = np.random.default_rng(strategy.seed)
    planner = Planner(strategy, rng)
    k, b = strategy.kinematics_sim, strategy.behavior
    ts = 1700000000000.0
    models = {}
    events = []
    strokes = []
    for i, (slot, scene) in enumerate(scenes(cfg.probe).items()):
        s = db.create_session(
            Session(
                run_id=run.run_id,
                slot_id=slot,
                account_id=slot,
                scene=scene,
                device_kind="sim_local",
                slot_pos_mm=(56 + 96 * (i % 4), 100 + 184 * (i // 4)),
                started_at_ms=ts,
            )
        )
        models[slot] = VirtualSceneModel(s)
        events.append(models[slot].show(ts))
    last = None
    for j, slot in enumerate(schedule(cfg.probe, strategy, rng)):
        model = models[slot]
        s = model.session
        action = planner.choose(model, last is not None and last != slot)
        if last and last != slot:
            ts += (
                1000
                * dist(s.slot_pos_mm or (0, 0), models[last].session.slot_pos_mm or (0, 0))
                / 300
            )
        ts += action.wait_ms
        last = slot
        if action.target == "swipe":
            stroke = simulated_swipe(
                s.session_id,
                ts,
                rng.uniform(*k.swipe_duration_ms_range),
                action.like,
                rng,
                k.tremor_amplitude_px,
                k.bezier_smooth_only,
            )
        elif action.target == "detail":
            stroke = TouchStroke(
                session_id=s.session_id,
                kind="tap",
                points=[(540, 1650, ts, None, None, None), (540, 1650, ts + 85, None, None, None)],
            )
        else:
            dwell = max(35, rng.normal(88, 4 if k.bezier_smooth_only else 24))
            stroke = simulated_tap(
                s, ts, action.target, rng, k.tap_sigma_px, k.tap_hard_clip_px, dwell
            )
        events.extend(model.handle(stroke))
        strokes.append(stroke)
        ts = stroke.end_ts_ms
        prefs = cfg.cloth.interference
        if prefs.enabled and rng.random() < prefs.default_probability:
            kind = str(rng.choice(prefs.types))
            events.append(
                model.event(
                    "interference.shown",
                    ts,
                    interference_id=str(j),
                    kind=kind,
                    dismiss_bbox_px=bbox("overlay", kind, s.screen_w, s.screen_h),
                )
            )
            delay = max(60, rng.normal(b.popup_reaction_ms_mean, b.popup_reaction_ms_std))
            ts += delay
            events.append(
                model.event(
                    "interference.dismissed",
                    ts,
                    interference_id=str(j),
                    kind=kind,
                    reaction_ms=delay,
                    success=True,
                )
            )
    db.write(strokes, events)
    for model in models.values():
        db.end_session(model.session.session_id, ts)
