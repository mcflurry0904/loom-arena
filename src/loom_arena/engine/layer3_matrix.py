"""Slot-level concurrency under a circular-shift null model."""

from collections import defaultdict
from itertools import combinations, groupby, pairwise
from math import dist

import numpy as np

from ..config import Analysis
from .features import EPS, Array, Features, Sample, entropy, spearman


def overlap(starts: Array, ends: Array, window: float) -> float:
    # Intervals were merged within each slot before rotation. A wrapped end means
    # the slot was active at time zero. Count wall time at concurrency >= 2 once.
    times = np.concatenate(([0.0], starts, ends, [window]))
    signs = np.concatenate(
        ([np.count_nonzero(ends < starts)], np.ones(len(starts)), -np.ones(len(ends)), [0])
    )
    order = times.argsort(kind="stable")
    active = np.cumsum(signs[order])[:-1]
    return float(np.diff(times[order])[active >= 2].sum())


def mutex(
    intervals: dict[str, list[tuple[float, float]]], trials: int, seed: int
) -> dict[str, float]:
    rows: list[tuple[int, float, float]] = []
    for i, slot in enumerate(sorted(intervals)):
        merged: list[tuple[float, float]] = []
        for start, end in sorted(intervals[slot]):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        rows.extend((i, a, b) for a, b in merged)
    idx, a, b = np.asarray(rows).T
    origin = a.min()
    a -= origin
    b -= origin
    window = float(b.max())
    duration = (b - a).sum()
    observed = overlap(a, b, window)
    generator = np.random.default_rng(seed)
    perm = []
    ids = idx.astype(int)
    for _ in range(trials):
        shifts = generator.uniform(0, window, len(intervals))[ids]
        x = (a + shifts) % window
        y = x + (b - a)
        # Include full-window intervals explicitly (their two endpoints coincide).
        full = (b - a) >= window
        x[full] = 0.0
        y[full] = window
        perm.append(overlap(x, np.where(y > window, y - window, y), window))
    expected = float(np.mean(perm))
    return {
        "observed_overlap_ms": observed,
        "expected_overlap_ms": expected,
        "overlap_rate": float(observed / (duration + EPS)),
        "mutex_suppression": 1 - observed / (expected + EPS),
        "mutex_p_value": (1 + sum(p <= observed + EPS for p in perm)) / (1 + trials),
        "permutation_trials": trials,
    }


def travel_floor(travel: list[tuple[float, float]], cfg: Analysis) -> tuple[float, float] | None:
    # Keep long pauses here. Restricting the sample to 3 s can censor the far group.
    if len(travel) < 20:
        return None
    distances, gaps = np.asarray(sorted(travel), dtype=float).T
    # Split as close to the median as possible without splitting tied distances.
    cuts = np.flatnonzero(np.diff(distances) > EPS) + 1
    if not cuts.size or np.ptp(gaps) <= EPS:
        return None
    cut = int(cuts[np.argmin(abs(cuts * 2 - len(gaps)))])
    if min(cut, len(gaps) - cut) < 10:
        return None

    def gap(values: Array) -> float:
        return float(np.quantile(values[cut:], 0.1) - np.quantile(values[:cut], 0.1))

    observed = gap(gaps)
    rng = np.random.default_rng(cfg.random_seed)
    # A single long pause in a small bin should not imply distance-dependent travel.
    exceed = sum(
        gap(gaps[rng.permutation(len(gaps))]) >= observed - EPS
        for _ in range(cfg.permutation_trials)
    )
    return observed, (1 + exceed) / (1 + cfg.permutation_trials)


def cohort_corr(buckets: Array, size: float) -> float | None:
    # The omitted all-zero columns contribute only to the denominator of the means.
    corr = []
    for x, y in combinations(buckets, 2):
        var = (x @ x - x.sum() ** 2 / size) * (y @ y - y.sum() ** 2 / size)
        if var > EPS:
            corr.append((x @ y - x.sum() * y.sum() / size) / np.sqrt(var))
    return float(np.mean(corr)) if corr else None


def matrix(sample: Sample, cfg: Analysis) -> Features:
    out = Features()
    sessions = {s.session_id: s for s in sample.sessions}
    active = [t for t in sorted(sample.strokes, key=lambda s: s.start_ts_ms) if t.duration_ms > 0]
    intervals: dict[str, list[tuple[float, float]]] = defaultdict(list)
    labels = []
    for t in active:
        slot = sessions[t.session_id].slot_id
        intervals[slot].append((t.start_ts_ms, t.end_ts_ms))
        labels.append(slot)
    n = len(intervals)
    if n < cfg.min_slots_for_l3:
        out.result.status = "not_applicable"
        return out
    repeated_slots = sum(len(v) >= 2 for v in intervals.values())
    if len(active) < max(8, 2 * n) or repeated_slots < cfg.min_slots_for_l3:
        return out
    # Distinguish non-overlapping recordings from a simultaneous capture where
    # the head visited each phone just once, in a single long batch.
    windows = sorted((v[0][0], max(b for _, b in v)) for v in intervals.values())
    if all(a[1] <= b[0] for a, b in pairwise(windows)):
        recording = [sessions[sid] for sid in {t.session_id for t in active}]
        if not all(
            s.started_at_ms <= windows[0][0]
            and s.ended_at_ms is not None
            and s.ended_at_ms >= windows[-1][1]
            for s in recording
        ):
            out.result.status = "not_applicable"
            return out
    m = out.result.metrics
    out.result.status = "ok"
    m.update(mutex(intervals, cfg.permutation_trials, cfg.random_seed))
    expanded = {slot: [(a - 500, b + 1500) for a, b in spans] for slot, spans in intervals.items()}
    # Merge within each slot before rotating, exactly as for touch intervals.
    window = mutex(expanded, cfg.permutation_trials, cfg.random_seed)
    m.update({f"window_{k}": v for k, v in window.items() if k != "permutation_trials"})
    switches = []
    travel = []
    order = np.zeros((n, n))
    ids = {name: i for i, name in enumerate(intervals)}
    for prev, cur in pairwise(active):
        a, b = sessions[prev.session_id], sessions[cur.session_id]
        if a.slot_id == b.slot_id:
            continue
        order[ids[a.slot_id], ids[b.slot_id]] += 1
        delta = cur.start_ts_ms - prev.end_ts_ms
        switches.append(delta)
        if a.slot_pos_mm and b.slot_pos_mm:
            travel.append((dist(a.slot_pos_mm, b.slot_pos_mm), delta))
    short = [pair for pair in travel if pair[1] <= 3000]
    rho = spearman(short)
    # Concurrent touches cannot represent physical movement of a single head.
    floor = travel_floor([pair for pair in travel if pair[1] >= 0], cfg)
    # A row with k observations can visit at most k destinations. One departure
    # supplies no evidence either way about the choice of the next slot.
    rows = [(row, int(row.sum())) for row in order if row.sum() >= 2]
    departures = sum(k for _, k in rows)
    m.update(
        switch_floor_ms=float(np.quantile(switches, 0.05)),
        sub100_rate=float(np.mean(np.array(switches) < 100)),
        travel_distance_corr=rho[0] if rho else None,
        travel_p=rho[1] if rho else None,
        travel_floor_gap_ms=floor[0] if floor else None,
        travel_floor_p=floor[1] if floor else None,
        travel_status="ok" if rho or floor else "insufficient_data",
        travel_short_count=len(short),
        slot_order_entropy=sum(k * entropy(row, min(n - 1, k)) for row, k in rows) / departures
        if departures and n > 2
        else None,
        macro_batch_size=len(labels) / sum(1 for _ in groupby(labels)),
    )
    start = active[0].start_ts_ms
    # Sparse time buckets avoid memory use proportional to the gaps between sessions.
    times = np.floor([(t.start_ts_ms - start) / 5000 for t in active])
    occupied, cols = np.unique(times, return_inverse=True)
    buckets = np.zeros((n, len(occupied)))
    np.add.at(buckets, ([ids[k] for k in labels], cols), 1)
    unit = buckets / np.linalg.norm(buckets, axis=1, keepdims=True)
    counts = np.count_nonzero(buckets, axis=0)
    by_slot = np.count_nonzero(buckets, axis=1).astype(float)
    size = float(times.max() + 1)
    # Expected number of co-active pairs under independent placement. This is
    # small for sparse recordings even if every nonempty bucket has just one slot.
    expected_pairs = (by_slot.sum() ** 2 - by_slot @ by_slot) / (2 * size)
    observed_pairs = (counts * (counts - 1)).sum() / 2
    m.update(
        concurrent_active_slots_5s_max=int(counts.max()),
        multi_slot_window_rate=float(np.mean(counts >= 2)),
        # Use sqrt(expected) as a conservative scale for the pair count deficit.
        cohort_exclusion_z=float((expected_pairs - observed_pairs) / np.sqrt(expected_pairs)),
        cohort_cosine=float(np.mean([x @ y for x, y in combinations(unit, 2)])),
        cohort_corr=cohort_corr(buckets, size),
        cohort_active_corr=cohort_corr(buckets, len(occupied)),
    )
    out.chart.update(
        travel=travel[:500],
        lanes={k: [(a - start, b - start) for a, b in v[:100]] for k, v in intervals.items()},
    )
    return out
