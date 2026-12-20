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
    if len(active) < max(8, 2 * n) or any(len(v) < 2 for v in intervals.values()):
        return out
    # Separate recording shifts cannot provide evidence of a physical mutex.
    windows = sorted((v[0][0], max(b for _, b in v)) for v in intervals.values())
    if all(a[1] <= b[0] for a, b in pairwise(windows)):
        out.result.status = "not_applicable"
        return out
    m = out.result.metrics
    out.result.status = "ok"
    m.update(mutex(intervals, cfg.permutation_trials, cfg.random_seed))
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
    m.update(
        switch_floor_ms=float(np.quantile(switches, 0.05)),
        sub100_rate=float(np.mean(np.array(switches) < 100)),
        travel_distance_corr=rho[0] if rho else None,
        travel_p=rho[1] if rho else None,
        travel_status="ok" if rho else "insufficient_data",
        travel_short_count=len(short),
        slot_order_entropy=float(sum(r.sum() * entropy(r, n - 1) for r in order) / order.sum()),
        macro_batch_size=len(labels) / sum(1 for _ in groupby(labels)),
    )
    start = active[0].start_ts_ms
    # Sparse time buckets avoid memory use proportional to the gaps between sessions.
    times = np.floor([(t.start_ts_ms - start) / 5000 for t in active])
    _, cols = np.unique(times, return_inverse=True)
    buckets = np.zeros((n, len(set(cols))))
    np.add.at(buckets, ([ids[k] for k in labels], cols), 1)
    cosine = []
    corr = []
    for x, y in combinations(buckets, 2):
        cosine.append(x @ y / (np.linalg.norm(x) * np.linalg.norm(y)))
        size = times.max() + 1
        var = (x @ x - x.sum() ** 2 / size) * (y @ y - y.sum() ** 2 / size)
        if var > EPS:
            corr.append((x @ y - x.sum() * y.sum() / size) / np.sqrt(var))
    m.update(
        cohort_cosine=float(np.mean(cosine)), cohort_corr=float(np.mean(corr)) if corr else None
    )
    out.chart.update(
        travel=travel[:500],
        lanes={k: [(a - start, b - start) for a, b in v[:100]] for k, v in intervals.items()},
    )
    return out
