from collections import defaultdict
from typing import Any

import numpy as np
from scipy import stats

from ..config import Analysis
from .features import (
    EPS,
    SWIPE_VECTOR,
    Features,
    Sample,
    cv,
    number,
    skew,
    spearman,
    swipe_features,
)

MAX_ACTIVE_FLIGHT_MS = 2000.0


def boundary(points: list[tuple[float, float, float]]) -> dict[str, Any]:
    if len(points) < 6:
        return {"status": "insufficient_data"}
    x, y, edge = np.array(points).T
    radii = np.hypot(x, y)
    q50, q80, q95 = np.quantile(radii, [0.5, 0.8, 0.95])
    # 离按钮最远的点突然堆成一圈时，先查网关是否把落点夹在同一条边上。
    cliff = float((q95 - q80) / (q80 - q50 + EPS))
    at_cutoff = (np.abs(radii - q95) <= 2) & (cliff < 0.35)
    eig = np.maximum(0, np.linalg.eigvalsh(np.cov([x, y])))
    sigma = max(EPS, np.sqrt(np.mean(radii**2) / 2))
    return {
        "status": "ok",
        "n": len(points),
        "radius_median": float(q50),
        "eigenvalues": eig[::-1].tolist(),
        "anisotropy": float(eig[1] / (eig[0] + EPS)),
        "boundary_cliff_index": cliff,
        "p_edge": float(np.mean(at_cutoff | (edge <= 2))),
        "rayleigh_ks": float(stats.kstest(radii, "rayleigh", args=(0, sigma)).statistic),
    }


def keystrokes(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) < 8:
        return {"status": "insufficient_data"}
    pairs = []
    flights = []
    total_flights = 0
    long_pauses = 0
    rollovers = 0
    for row in rows:
        flight, distance = row.get("flight_ms"), row.get("prev_key_dist_px")
        if not number(flight) or flight < -300:
            continue
        total_flights += 1
        if flight <= 0:
            rollovers += 1
            continue
        if flight > MAX_ACTIVE_FLIGHT_MS:
            long_pauses += 1
            continue
        flights.append(flight)
        box = row.get("target_bbox_px")
        width = row.get("key_width_px", 100)
        if isinstance(box, (list, tuple)) and len(box) == 4 and all(map(number, box)):
            width = box[2] - box[0]
        if number(distance) and distance >= 0 and number(width) and width > 0:
            pairs.append((float(np.log2(1 + distance / width)), flight))
    result: dict[str, Any] = {
        "status": "ok",
        "backspace_rate": sum(bool(r.get("is_backspace")) for r in rows) / len(rows),
        "active_flight_count": len(flights),
        "fitts_pair_count": len(pairs),
        "rollover_rate": rollovers / total_flights if total_flights else 0.0,
        "long_pause_rate": long_pauses / total_flights if total_flights else 0.0,
    }
    # 费茨定律只检验难度和用时的排名。双指交叠和长停顿另算，不混入跨键时间。
    corr = spearman(pairs)
    result["fitts_corr"] = corr[0] if corr else None
    result["fitts_status"] = "ok" if corr else "insufficient_data"
    if flights:
        logs = np.log(flights)
        result.update(
            flight_median_ms=float(np.median(flights)),
            flight_cv=cv(flights),
            lognormal_ks_p=float(
                stats.kstest((logs - logs.mean()) / logs.std(), stats.norm.cdf).pvalue
            )
            if logs.std() > EPS
            else None,
        )
    return result


def micro(sample: Sample, cfg: Analysis) -> Features:
    out = Features()
    m = out.result.metrics
    values = out.values
    widths = {s.session_id: s.screen_w for s in sample.sessions}
    targets: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    areas = []
    envelopes = []
    powers = []
    profiles = []
    for t in sample.strokes:
        w = widths.get(t.session_id, 1080)
        area = [
            a * b for _, _, _, a, b, _ in t.points if number(a) and number(b) and a > 0 and b > 0
        ]
        areas.extend(area)
        if len(area) > 1:
            envelopes.append(float(np.ptp(area) / max(EPS, np.mean(area))))
        if t.kind == "swipe":
            features = swipe_features(t, w)
            if features:
                row, power, profile = features
                powers.append(power)
                profiles.append(profile)
                out.vectors.append([row[key] for key in SWIPE_VECTOR])
                for key, val in row.items():
                    values[key].append(val)
            continue
        values["tap_dwell_ms"].append(t.duration_ms)
        # 整张卡片可以切图，也可以展开资料。只对中心明确的按钮统计落点半径。
        if t.target_id and t.target_id not in {"card", "input"} and t.target_bbox_px:
            a, b, c, d = t.target_bbox_px
            x, y = t.points[0][:2]
            scale = 1080 / w
            dx, dy = (x - (a + c) / 2) * scale, (y - (b + d) / 2) * scale
            edge = min(abs(x - a), abs(x - c), abs(y - b), abs(y - d)) * scale
            targets[t.target_id].append((dx, dy, edge))
            values["tap_radius"].append(float(np.hypot(dx, dy)))
    m["native_ellipse"] = (
        {
            "status": "ok",
            "area_cv": cv(areas),
            "envelope_change": float(np.mean(envelopes)) if envelopes else None,
        }
        if len(areas) > 1
        else {"status": "insufficient_data" if areas else "not_applicable"}
    )
    m["target_stats"] = {k: boundary(v) for k, v in targets.items()}
    m["swipes"] = len(powers)
    m["swipe_status"] = "ok" if len(powers) >= cfg.min_swipes_for_l1 else "insufficient_data"
    if powers:
        m.update(
            ldlj_mean=float(np.mean(values["ldlj"])),
            ldlj_iqr=float(stats.iqr(values["ldlj"])),
            peak_std=float(np.std(values["velocity_peak_ratio"])),
            raw_dt_cv=float(np.median(values["raw_dt_cv"])),
        )
        out.chart.update(
            psd=np.mean(powers, axis=0).tolist(),
            velocity=np.mean(profiles, axis=0).tolist(),
            velocity_std=np.std(profiles, axis=0).tolist(),
        )
    if targets:
        main = next(
            (k for k in ("btn_like", "btn_nope", "btn_send") if len(targets.get(k, [])) >= 6),
            max(targets, key=lambda k: len(targets[k])),
        )
        out.chart.update(target=main, points=[p[:2] for p in targets[main][:400]])
    dwell = values["tap_dwell_ms"]
    m["tap_status"] = "ok" if len(dwell) >= cfg.min_taps_for_l1 else "insufficient_data"
    if dwell:
        m.update(tap_median_ms=float(np.median(dwell)), tap_cv=cv(dwell), tap_skew=skew(dwell))
    by_session: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for event in sample.events:
        if event.event_type == "chat.key_press":
            by_session[event.session_id].append(event.payload)
    keys = [row for group in by_session.values() if len(group) >= 8 for row in group]
    m["keyboard"] = keystrokes(keys)
    values["flight_ms"] = [
        float(row["flight_ms"])
        for row in keys
        if number(row.get("flight_ms")) and 0 < row["flight_ms"] <= MAX_ACTIVE_FLIGHT_MS
    ]
    if keys or "ok" in (m["swipe_status"], m["tap_status"]):
        out.result.status = "ok"
    return out
