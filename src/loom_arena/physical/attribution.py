from math import isfinite

from .schemas import ActionRecord, RawTouchEvent, TouchStroke


def contact_area(major: float | None, minor: float | None) -> float | None:
    """Area proxy in px². Do not mix single axes (px) with complete ellipses."""
    if major is None or minor is None or not 0 < minor <= major:
        return None
    area = major * minor
    return area if isfinite(area) else None


class EventBuffer:
    """Consume serial attribution windows once, including their quiet margins."""

    def __init__(self) -> None:
        self.pending: list[RawTouchEvent] = []
        self.until: dict[str, float] = {}
        self._all_until = float("-inf")

    def push(self, event: RawTouchEvent) -> None:
        if event.t_host_ms > max(self._all_until, self.until.get(event.slot_id, self._all_until)):
            self.pending.append(event)

    def drain_events(
        self, slot_id: str, start_host_ms: float, end_host_ms: float
    ) -> list[RawTouchEvent]:
        return self._drain(slot_id, start_host_ms, end_host_ms)

    def drain_window(self, start_host_ms: float, end_host_ms: float) -> list[RawTouchEvent]:
        """Include other phones so non-target contacts can be counted."""
        return self._drain(None, start_host_ms, end_host_ms)

    def _drain(
        self, slot_id: str | None, start_host_ms: float, end_host_ms: float
    ) -> list[RawTouchEvent]:
        if not start_host_ms <= end_host_ms:
            raise ValueError("invalid attribution window")
        result = []
        future = []
        for e in self.pending:
            if (slot_id is not None and e.slot_id != slot_id) or e.t_host_ms > end_host_ms:
                future.append(e)
            elif e.t_host_ms >= start_host_ms:
                result.append(e)
        self.pending = future
        if slot_id is None:
            self._all_until = max(self._all_until, end_host_ms)
        else:
            self.until[slot_id] = max(end_host_ms, self.until.get(slot_id, end_host_ms))
        return sorted(result, key=lambda e: e.t_host_ms)


def attribute(record: ActionRecord, events: list[RawTouchEvent]) -> None:
    active: dict[int, TouchStroke] = {}
    target = record.l1_intent.get("phone_id")
    for event in sorted(events, key=lambda e: e.t_host_ms):
        if target is not None and event.slot_id != target:
            record.phantom_count += int(event.action == "down")
            continue
        key = event.pointer_id
        if event.action == "down":
            active[key] = TouchStroke(events=[event])
            record.l4_strokes.append(active[key])
        elif key in active:
            active[key].events.append(event)
            if event.action in ("up", "cancel"):
                del active[key]
        else:
            record.orphans.append(event)
    if record.status != "completed":
        return
    if not record.l4_strokes:
        record.anomalies.append("missed")
    if len(record.l4_strokes) > 1:
        record.anomalies.append("split")
    if record.orphans or any(s.events[-1].action != "up" for s in record.l4_strokes):
        record.anomalies.append("stuck")
