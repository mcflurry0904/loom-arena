from math import ceil, dist, hypot
from typing import Any

import httpx

from ..config import ArenaConfig
from ..ingest.virtual_bridge import Slot, discover
from ..ingest.virtual_scene_model import bbox, center
from ..models import Session
from .strategies import Action


def swipe_duration(slot: Slot, start: tuple[float, float], end: tuple[float, float]) -> int:
    """Include S-profile headroom, endpoint jitter and both dwell segments."""
    p = slot.calibration_points
    scales = []
    for a, b in ((0, 1), (0, 3)):
        scales.append(dist(p.physical_mm[a], p.physical_mm[b]) / dist(p.pixel[a], p.pixel[b]))
    length = hypot((start[0] - end[0]) * scales[0], (start[1] - end[1]) * scales[1])
    return ceil(60 + 2.65 * (length + 5) * 1000 / 250)


class GatewayClient:
    def __init__(self, cfg: ArenaConfig, client: httpx.AsyncClient):
        self.cfg = cfg
        self.client = client
        g = cfg.gateway
        self.base = f"{g.base_url.rstrip('/')}/api/v1/racks/{g.rack_id}"

    async def slots(self) -> dict[str, Slot]:
        status = (await self.client.get(self.base + "/status")).raise_for_status().json()
        if status.get("driver") != "virtual" or status.get("state") != "idle":
            raise ValueError("Expected an idle virtual rack connected to VirtualStageBridge")
        return await discover(self.cfg, self.client)

    async def submit(
        self, slot: Slot, session: Session, action: Action, seed: int
    ) -> dict[str, Any]:
        w, h = slot.screen_resolution
        intent: dict[str, Any] = {"phone_id": slot.slot_id}
        if action.target == "swipe":
            start, end = (0.2 * w, 0.4 * h), (0.8 * w, 0.4 * h)
            if not action.like:
                start, end = end, start
            intent.update(
                type="swipe",
                start_px=start,
                end_px=end,
                duration_ms=swipe_duration(slot, start, end),
            )
        else:
            box = (
                (0.36 * w, 0.65 * h, 0.64 * w, 0.74 * h)
                if action.target == "detail"
                else bbox(session.scene, action.target, w, h)
            )
            intent.update(type="tap", pixel_xy=center(box), bbox_px=box)
        response = await self.client.post(
            self.base + "/actions", json={"intent": intent, "options": {"seed": seed}}
        )
        data: dict[str, Any] = response.raise_for_status().json()
        if data.get("status") != "completed" or data.get("dry_run"):
            raise RuntimeError("Gateway did not execute the action")
        return data
