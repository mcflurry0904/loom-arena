"""Optional local read-only attribution. Imported labels alone cannot establish custody."""

import asyncio
import re
from math import dist
from typing import Any

import httpx

from ..storage import SessionStore


async def verify_capture(db: SessionStore, rid: str, port: int) -> None:
    """Require a unique Weaver intent/execution envelope for every completed stage stroke."""
    strokes = db.strokes(rid)
    if not strokes:
        return
    slots = {s.session_id: s.slot_id for s in db.sessions(rid)}
    start = min(s.start_ts_ms for s in strokes)
    end = max(s.end_ts_ms for s in strokes)
    matches: dict[str, str] = {}
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=2
    ) as client:
        async with asyncio.timeout(12):
            traces = (await client.get("/api/v1/traces?limit=500")).raise_for_status().json()
            for item in traces:
                tid = item["trace_id"]
                slot = item["slot_id"]
                if (
                    not re.fullmatch(r"tr_[a-f0-9]{24}", tid)
                    or slot not in slots.values()
                    or item["updated_ms"] < start
                    or item["started_ms"] > end
                ):
                    continue
                detail = (await client.get(f"/api/v1/traces/{tid}")).raise_for_status().json()
                if detail["trace_id"] != tid:
                    continue
                intent: dict[str, Any] | None = None
                for event in detail["events"]:
                    if event["slot_id"] != slot or event["trace_id"] != tid:
                        continue
                    if event["event"] == "intent":
                        intent = event
                        continue
                    if event["event"] != "executed" or intent is None:
                        continue
                    cmd = intent["payload"]["intent"]
                    payload = event["payload"]
                    before, after = intent["ts_ms"], event["ts_ms"]
                    intent = None
                    if (
                        cmd.get("type") not in ("tap", "swipe")
                        or cmd.get("phone_id") != slot
                        or payload.get("z_is_down") is not False
                        or not 0 < after - before < 30000
                    ):
                        continue
                    candidates = [
                        s
                        for s in strokes
                        if slots[s.session_id] == slot
                        and before - 10 <= s.start_ts_ms <= s.end_ts_ms <= after + 10
                        and dist(s.points[-1][:2], payload["final_px"]) <= 30
                    ]
                    if len(candidates) == 1:
                        key = candidates[0].stroke_id
                        if key in matches:
                            return
                        matches[key] = tid
    if len(matches) == len(strokes):
        db.record_traces(rid, matches)
