from math import ceil, dist, floor, hypot
from typing import Any

import httpx
import numpy as np

from ..config import ArenaConfig
from ..ingest.virtual_bridge import Slot, discover
from ..ingest.virtual_scene_model import bbox, center
from ..models import Session
from .strategies import Action


def swipe_duration(
    slot: Slot, start: tuple[float, float], end: tuple[float, float], sampled_ms: int = 0
) -> int:
    """按真实物理距离校验速度和持续通电时间。上下限无交集时拒绝动作。"""
    p = slot.calibration_points
    scales = []
    for a, b in ((0, 1), (0, 3)):
        scales.append(dist(p.physical_mm[a], p.physical_mm[b]) / dist(p.pixel[a], p.pixel[b]))
    length = hypot((start[0] - end[0]) * scales[0], (start[1] - end[1]) * scales[1])
    # 两个端点各可能偏移 2.5 毫米。快速端预留变速和 60 毫秒按压时间，慢速端留出 100 毫秒余量。
    min_ms = ceil(60 + 2.65 * (length + 5) * 1000 / 250)
    max_ms = min(1400 - 100, floor((length - 5) * 1000 / 20))
    if min_ms > max_ms:
        raise ValueError(f"No safe swipe duration for {length:.2f} mm on {slot.slot_id}")
    return min(max_ms, max(min_ms, sampled_ms))


class GatewayClient:
    def __init__(self, cfg: ArenaConfig, client: httpx.AsyncClient):
        self.cfg = cfg
        self.client = client
        g = cfg.gateway
        self.base = f"{g.base_url.rstrip('/')}/api/v1/racks/{g.rack_id}"

    async def _get_status(self) -> dict[str, Any]:
        url = self.base + "/status"
        try:
            response = await self.client.get(url, headers={"Connection": "close"})
        except (httpx.RemoteProtocolError, httpx.ReadError):
            response = await self.client.get(url, headers={"Connection": "close"})
        data: dict[str, Any] = response.raise_for_status().json()
        return data

    async def slots(self) -> dict[str, Slot]:
        status = await self._get_status()
        if status.get("driver") != "virtual" or status.get("state") != "idle":
            raise ValueError(
                "Expected an idle virtual rack connected to VirtualStageBridge "
                f"(got driver={status.get('driver')!r}, state={status.get('state')!r})"
            )
        return await discover(self.cfg, self.client)

    async def submit(
        self,
        slot: Slot,
        session: Session,
        action: Action,
        seed: int,
        swipe_duration_ms_range: tuple[float, float] = (430.0, 780.0),
    ) -> dict[str, Any]:
        w, h = slot.screen_resolution
        intent: dict[str, Any] = {"phone_id": slot.slot_id}
        if action.target == "swipe":
            rng = np.random.default_rng(seed)
            left = float(rng.uniform(0.16, 0.28) * w)
            right = float(rng.uniform(0.72, 0.84) * w)
            y0 = float(rng.uniform(0.32, 0.53) * h)
            y1 = float(np.clip(y0 + rng.uniform(-0.05, 0.05) * h, 0.30 * h, 0.55 * h))
            start = (left, y0) if action.like else (right, y0)
            end = (right, y1) if action.like else (left, y1)
            sampled_ms = round(float(rng.uniform(*swipe_duration_ms_range)))
            intent.update(
                type="swipe",
                start_px=start,
                end_px=end,
                duration_ms=swipe_duration(slot, start, end, sampled_ms),
            )
        else:
            box = (
                (0.36 * w, 0.65 * h, 0.64 * w, 0.74 * h)
                if action.target == "detail"
                else bbox(session.scene, action.target, w, h)
            )
            intent.update(type="tap", pixel_xy=center(box), bbox_px=box)
        response = await self.client.post(
            self.base + "/actions",
            json={"intent": intent, "options": {"seed": seed}},
            headers={"Connection": "close"},
        )
        data: dict[str, Any] = response.raise_for_status().json()
        if data.get("status") != "completed" or data.get("dry_run"):
            raise RuntimeError(
                "Gateway did not execute the action "
                f"(status={data.get('status')!r}, dry_run={data.get('dry_run')!r})"
            )
        return data
