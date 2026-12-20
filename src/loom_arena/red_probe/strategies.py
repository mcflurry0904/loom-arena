"""Seeded, screen-free workload plans shared by both lab transports."""

from collections.abc import Iterator
from dataclasses import dataclass
from math import dist, log, log1p, log2, sqrt

import numpy as np

from ..config import Probe, Strategy
from ..ingest.virtual_scene_model import VirtualSceneModel, bbox, center
from ..models import Scene


def scenes(plan: Probe) -> dict[str, Scene]:
    n = round(len(plan.slots) * plan.scenario_mix.swipe_deck)
    return {slot: "swipe_deck" if i < n else "chat_dm" for i, slot in enumerate(plan.slots)}


def schedule(plan: Probe, strategy: Strategy, rng: np.random.Generator) -> Iterator[str]:
    cfg = strategy.scheduling
    if cfg.policy == "round_robin":
        for _ in range(plan.actions_per_slot):
            yield from plan.slots
        return
    left = dict.fromkeys(plan.slots, plan.actions_per_slot)
    last = None
    while left:
        pool = [k for k in left if k != last] or list(left)
        weights = np.array([left[k] for k in pool], dtype=float)
        slot = str(rng.choice(pool, p=weights / weights.sum()))
        length = min(
            left[slot], int(rng.integers(cfg.burst_actions_min, cfg.burst_actions_max + 1))
        )
        for _ in range(length):
            yield slot
        last = slot
        left[slot] -= length
        if not left[slot]:
            del left[slot]


@dataclass
class Action:
    target: str
    wait_ms: float
    like: bool = False


class Planner:
    def __init__(self, strategy: Strategy, rng: np.random.Generator):
        self.cfg = strategy
        self.rng = rng
        self.previous: dict[str, bool] = {}

    def choose(self, model: VirtualSceneModel, switch: bool) -> Action:
        s, k, b = self.cfg.scheduling, self.cfg.kinematics_sim, self.cfg.behavior
        slot = model.session.slot_id
        rng = self.rng
        sigma = sqrt(log1p((s.inter_action_sec_std / s.inter_action_sec_mean) ** 2))
        pause = 1000 * rng.lognormal(log(s.inter_action_sec_mean) - sigma * sigma / 2, sigma)
        extra = 1000 * rng.uniform(*s.inter_slot_extra_pause_sec) if switch else 0.0
        if model.scene == "chat_dm":
            if model.count >= 7:
                target = "btn_send"
            elif model.count and rng.random() < k.backspace_prob:
                target = "key_backspace"
            else:
                target = "key_" + str(rng.choice(list("qwertyuiopasdfghjklzxcvbnm")))
            if model.previous and not switch:
                xy = center(
                    bbox(model.scene, target, model.session.screen_w, model.session.screen_h)
                )
                difficulty = log2(
                    1 + dist(xy, model.previous[1]) / (model.session.screen_w * 0.092)
                )
                pause = rng.normal(k.key_flight_ms_mean, k.key_flight_ms_std * 0.65)
                if s.content_adaptive:
                    pause += (difficulty - 2) * 60
            elif s.content_adaptive:
                pause += 1500 + model.incoming * 36
            return Action(target, max(80, pause) + extra)
        if s.content_adaptive:
            pause *= 0.28 + model.card["complexity"] * 1.6
        if not model.expanded and rng.random() < b.detail_open_prob:
            return Action("detail", pause + extra)
        like = bool(rng.random() < b.like_ratio)
        if slot in self.previous and rng.random() < b.streak_alternating_bias:
            like = not self.previous[slot]
        self.previous[slot] = like
        target = "swipe" if rng.random() < 0.58 else "btn_like" if like else "btn_nope"
        return Action(target, pause + extra, like)
