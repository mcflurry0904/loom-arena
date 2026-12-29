from math import isfinite
from statistics import median

from .schemas import ClockSyncResult

CLOCK_ROUNDS = 5


def estimate_clock(rounds: list[tuple[float, float, float, float]]) -> ClockSyncResult:
    """Estimate client minus host in ms using the three lowest-latency exchanges.

    Each tuple contains host send, client receive, client send, host receive.
    Allow sub-millisecond clock rounding, never accept reversed timestamps.
    """
    if not rounds:
        raise ValueError("clock sync requires at least one round")
    samples = []
    for a, b, c, d in rounds:
        if not all(map(isfinite, (a, b, c, d))) or c < b or d < a:
            raise ValueError("invalid clock timestamps")
        rtt = (d - a) - (c - b)
        if rtt < -1:
            raise ValueError("negative clock round trip")
        samples.append((max(0.0, rtt), ((b - a) + (c - d)) / 2))
    samples.sort(key=lambda pair: pair[0])
    return ClockSyncResult(
        offset_ms=median(offset for _, offset in samples[:3]),
        rtt_median_ms=median(rtt for rtt, _ in samples),
        rounds=len(samples),
    )
