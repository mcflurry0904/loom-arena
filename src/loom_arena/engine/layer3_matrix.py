"""多台手机是否像在等同一只机械臂？把各自时间轴独立转一圈，比较同时触屏的时长。"""

from collections import defaultdict
from collections.abc import Callable
from itertools import combinations, groupby, pairwise
from math import dist

import numpy as np

from ..config import Analysis
from .features import EPS, Array, Features, Sample, entropy, spearman


def overlap(starts: Array, ends: Array, window: float) -> float:
    # 跨过窗口末端的区间在零时刻已经活跃。即使三台同时触屏，这段时间也只算一遍。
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
        # 占满全程的区间首尾会重合，要单独还原。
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


def travel_floor(
    travel: list[tuple[float, float]], cfg: Analysis, counts: dict[str, int] | None = None
) -> tuple[float, float] | None:
    # 这里保留长停顿，只看三秒内的换机可能漏掉远距离移动。
    if not travel:
        return None
    distances, gaps = np.asarray(sorted(travel), dtype=float).T
    # 按距离分成尽量等大的两组，相同距离不能拆开。
    cuts = np.flatnonzero(np.diff(distances) > EPS) + 1
    if not cuts.size:
        return None
    cut = int(cuts[np.argmin(abs(cuts * 2 - len(gaps)))])
    if counts is not None:
        counts.update(near=cut, far=len(gaps) - cut)
    if min(cut, len(gaps) - cut) < 10 or np.ptp(gaps) <= EPS:
        return None

    def gap(values: Array) -> float:
        return float(np.quantile(values[cut:], 0.1) - np.quantile(values[:cut], 0.1))

    observed = gap(gaps)
    rng = np.random.default_rng(cfg.random_seed)
    # 打乱耗时做对照，防止一次长停顿就被当作距离的影响。
    exceed = sum(
        gap(gaps[rng.permutation(len(gaps))]) >= observed - EPS
        for _ in range(cfg.permutation_trials)
    )
    return observed, (1 + exceed) / (1 + cfg.permutation_trials)


def cohort_corr(buckets: Array, size: float) -> float | None:
    # 省略的全空时间段仍计入均值的分母。
    corr = []
    for x, y in combinations(buckets, 2):
        var = (x @ x - x.sum() ** 2 / size) * (y @ y - y.sum() ** 2 / size)
        if var > EPS:
            corr.append((x @ y - x.sum() * y.sum() / size) / np.sqrt(var))
    return float(np.mean(corr)) if corr else None


def matrix(
    sample: Sample, cfg: Analysis, *, progress: Callable[[str], None] | None = None
) -> Features:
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
    # 分别录的两台手机当然不会同时触屏。确认大家在同一场考试中，才能判断是否轮班。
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
    if progress:
        progress(f"正在检查多机互斥（{cfg.permutation_trials} 次置换检验）")
    m.update(mutex(intervals, cfg.permutation_trials, cfg.random_seed))
    expanded = {slot: [(a - 500, b + 1500) for a, b in spans] for slot, spans in intervals.items()}
    # 把阅读前后也算作活跃时间，每台手机先合并交叠的区间再做同样的平移。
    if progress:
        progress(f"正在复核多机活跃时段（{cfg.permutation_trials} 次置换检验）")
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
    # 两台同时触屏无法解释为一只压头的移动，估计最短行程时跳过。
    counts_by_distance = {"near": 0, "far": 0}
    floor = travel_floor([pair for pair in travel if pair[1] >= 0], cfg, counts_by_distance)
    # 只换过一次手机，无法判断顺序是否固定。换过 k 次最多能看到 k 个去处。
    rows = [(row, int(row.sum())) for row in order if row.sum() >= 2]
    departures = sum(k for _, k in rows)
    m.update(
        switch_floor_ms=float(np.quantile(switches, 0.05)),
        sub100_rate=float(np.mean(np.array(switches) < 100)),
        travel_distance_corr=rho[0] if rho else None,
        travel_p=rho[1] if rho else None,
        travel_floor_gap_ms=floor[0] if floor else None,
        travel_floor_p=floor[1] if floor else None,
        travel_floor_counts=counts_by_distance,
        travel_status="ok" if rho or floor else "insufficient_data",
        travel_short_count=len(short),
        slot_order_entropy=sum(k * entropy(row, min(n - 1, k)) for row, k in rows) / departures
        if departures and n > 2
        else None,
        macro_batch_size=len(labels) / sum(1 for _ in groupby(labels)),
    )
    start = active[0].start_ts_ms
    # 每五秒一格，只存有动作的格子，避免长空档耗尽内存。
    times = np.floor([(t.start_ts_ms - start) / 5000 for t in active])
    occupied, cols = np.unique(times, return_inverse=True)
    buckets = np.zeros((n, len(occupied)))
    np.add.at(buckets, ([ids[k] for k in labels], cols), 1)
    unit = buckets / np.linalg.norm(buckets, axis=1, keepdims=True)
    counts = np.count_nonzero(buckets, axis=0)
    by_slot = np.count_nonzero(buckets, axis=1).astype(float)
    size = float(times.max() + 1)
    # 动作稀疏时，即使每格仅一台活跃，独立操作的预期重叠也很少。
    expected_pairs = (by_slot.sum() ** 2 - by_slot @ by_slot) / (2 * size)
    observed_pairs = (counts * (counts - 1)).sum() / 2
    m.update(
        concurrent_active_slots_5s_max=int(counts.max()),
        multi_slot_window_rate=float(np.mean(counts >= 2)),
        # 用预期次数的平方根衡量少了多少对同时操作的手机。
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
