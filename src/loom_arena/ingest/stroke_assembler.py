from math import hypot
from threading import RLock

from ..models import TouchPoint, TouchStroke


class StrokeAssembler:
    """Keep pointers isolated across sessions. Never synthesize a missing release."""

    def __init__(self, timeout_ms: float = 5000):
        self.pending: dict[tuple[str, int], list[TouchPoint]] = {}
        self.timeout_ms = timeout_ms
        self.lock = RLock()

    def flush(self, sid: str) -> int:
        with self.lock:
            keys = [key for key in self.pending if key[0] == sid]
            for key in keys:
                del self.pending[key]
            return len(keys)

    def feed(self, p: TouchPoint, screen_w: int = 1080) -> TouchStroke | None:
        with self.lock:
            key = p.session_id, p.pointer_id
            if p.action == "down":
                self.pending[key] = [p]
                return None
            seq = self.pending.get(key)
            if not seq:
                return None
            if (
                p.action == "cancel"
                or p.ts_ms - seq[-1].ts_ms > self.timeout_ms
                or len(seq) >= 10000
            ):
                self.pending.pop(key)
                return None
            if p.ts_ms < seq[-1].ts_ms:
                return None
            seq.append(p)
            if p.action != "up":
                return None
            self.pending.pop(key)
            first = seq[0]
            # Web sessions use CSS pixels, stage sessions use device pixels.
            threshold = max(12.0, 0.022 * screen_w)
            tap = (
                hypot(first.x_px - p.x_px, first.y_px - p.y_px) < threshold
                and p.ts_ms - first.ts_ms < 500
            )
            return TouchStroke(
                session_id=p.session_id,
                points=[x.compact() for x in seq],
                kind=("key_tap" if (first.target_id or "").startswith("key_") else "tap")
                if tap
                else "swipe",
                target_id=first.target_id,
                target_bbox_px=first.target_bbox_px,
            )
