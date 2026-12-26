"""Compute per-session features without bridging the gaps between accounts."""

import itertools
from collections import Counter, defaultdict
from typing import Any

import numpy as np
from scipy import stats
from scipy.spatial.distance import jensenshannon

from ..config import Analysis
from ..models import UiEvent
from .features import EPS, Array, Features, Sample, cv, entropy, number, spearman


def timing(intervals: list[float]) -> dict[str, Any]:
    if len(intervals) < 8:
        return {"status": "insufficient_data"}
    x = np.asarray(intervals)
    n = len(x)
    avg, sd = x.mean(), x.std()
    z = x - avg
    periodic = bool(sd < EPS)
    lags = min(10, max(5, n // 5))
    acf = [
        float(z[:-lag] @ z[lag:] / (z @ z)) if not periodic else 0.0 for lag in range(1, lags + 1)
    ]
    q = n * (n + 2) * sum(r * r / (n - i) for i, r in enumerate(acf, 1))
    # A constant clock is deterministic. Report the degeneracy alongside the limiting alarm.
    buckets = np.floor(np.cumsum([0.0, *intervals]) / 5)
    counts = np.unique(buckets, return_counts=True)[1]
    fano = max(0, float(counts @ counts / counts.sum() - counts.sum() / (buckets[-1] + 1)))
    return {
        "status": "ok",
        "acf": acf,
        "max_abs_acf": max(map(abs, acf)),
        "ljung_box_q": None if periodic else q,
        "ljung_box_p": 0.0 if periodic else float(stats.chi2.sf(q, lags)),
        "ljung_box_lags": lags,
        "constant_iai": periodic,
        "iai_cv": cv(x),
        "burstiness": float((sd - avg) / max(EPS, sd + avg)),
        "fano_5s": fano,
    }


def runs(labels: list[str]) -> dict[str, Any]:
    n = len(labels)
    a = labels.count("like")
    b = n - a
    if n < 4:
        return {"status": "insufficient_data"}
    count = 1 + sum(x != y for x, y in itertools.pairwise(labels))
    expected = 1 + 2 * a * b / n
    var = 2 * a * b * (2 * a * b - n) / (n * n * (n - 1))
    z = (count - expected) / np.sqrt(var) if var > 0 else None
    grams = Counter(tuple(labels[i : i + 3]) for i in range(n - 2))
    return {
        "status": "ok" if z is not None else "insufficient_data",
        "runs_z": float(z) if z is not None else None,
        "runs_p": float(2 * stats.norm.sf(abs(z))) if z is not None else None,
        "trigram_entropy": entropy(list(grams.values()), 8),
    }


DECISION_EVENTS = {"swipe.decision", "chat.msg_sent", "card.photo_switch", "card.detail_toggle"}
LIKE, NOPE = 3, 4
STATES = {
    "card.shown": 0,
    "card.photo_switch": 1,
    "card.detail_toggle": 2,
    "chat.msg_received": 5,
    "chat.key_press": 6,
    "chat.msg_sent": 7,
    "interference.dismissed": 8,
    "chat.input_focus": 9,
    "swipe.rebound": 10,
    "chat.scroll": 11,
}
N_STATES = 1 + max(*STATES.values(), LIKE, NOPE)


def markov(sequences: list[list[int]], reference: Array | None = None) -> dict[str, Any]:
    counts = np.zeros((N_STATES, N_STATES))
    for seq in sequences:
        for a, b in itertools.pairwise(seq):
            counts[a, b] += 1
    weights = counts.sum(axis=1) / max(1, counts.sum())
    p = counts + 0.05
    p /= p.sum(axis=1, keepdims=True)
    rate = sum(w * entropy(row, N_STATES) for w, row in zip(weights, p))
    jsd = None
    if reference is not None and counts.sum():
        jsd = float(weights @ np.square(jensenshannon(p, reference, base=2, axis=1)))
    return {"transition_matrix": p.tolist(), "transition_entropy": float(rate), "markov_jsd": jsd}


def session_features(sample: Sample, cfg: Analysis, reference: Array | None = None) -> Features:
    out = Features()
    m = out.result.metrics
    starts: dict[str, list[float]] = defaultdict(list)
    events: dict[str, list[UiEvent]] = defaultdict(list)
    for stroke in sample.strokes:
        starts[stroke.session_id].append(stroke.start_ts_ms)
    for event in sample.events:
        events[event.session_id].append(event)
    summaries = []
    states = []
    content = []
    likes = decisions = 0
    for sid in sorted(starts.keys() | events.keys()):
        seq = []
        choices = []
        pairs = []
        reads = []
        incoming = None
        ordered = sorted(events[sid], key=lambda e: e.ts_ms)
        times = [e.ts_ms for e in ordered if e.event_type in DECISION_EVENTS]
        raw = sorted(starts[sid])
        out.values["iai_sec"].extend((np.diff(raw) / 1000).tolist())
        intervals = (np.diff(times or raw) / 1000).tolist()
        out.values["decision_iai_sec"].extend(intervals)
        row = timing(intervals)
        row["iai_source"] = "decision" if times else "touch"
        row["decision_iai_median_sec"] = float(np.median(intervals)) if intervals else None
        for event in ordered:
            k, d = event.event_type, event.payload
            if k in STATES:
                seq.append(STATES[k])
            if k == "swipe.decision":
                label = d.get("decision")
                if label in ("like", "nope"):
                    choices.append(label)
                seq.append(NOPE if label == "nope" else LIKE)
                if number(d.get("card_complexity")) and number(d.get("dwell_before_decision_ms")):
                    pairs.append((d["card_complexity"], d["dwell_before_decision_ms"]))
                    out.values["content_dwell_ms"].append(d["dwell_before_decision_ms"])
            elif k == "chat.msg_received":
                incoming = d.get("char_count")
            elif k == "chat.input_focus" and number(incoming) and number(d.get("read_latency_ms")):
                reads.append((float(incoming), d["read_latency_ms"]))
                out.values["read_latency_ms"].append(d["read_latency_ms"])
                incoming = None
            elif k == "interference.dismissed" and number(d.get("reaction_ms")):
                out.values["reaction_ms"].append(d["reaction_ms"])
        content.extend(pairs)
        states.append(seq)
        decision = runs(choices)
        likes += choices.count("like")
        decisions += len(choices)
        row["like_ratio"] = choices.count("like") / len(choices) if choices else None
        row.update({k: v for k, v in decision.items() if k != "status"})
        row["runs_status"] = decision["status"]
        for key, points in (("content_dwell_corr", pairs), ("read_corr", reads)):
            rho = spearman(points)
            row[key] = rho[0] if rho else None
        row["actions"] = max(len(raw), len(times))
        summaries.append(row)
    for key in (
        "max_abs_acf",
        "ljung_box_p",
        "ljung_box_q",
        "iai_cv",
        "burstiness",
        "fano_5s",
        "runs_z",
        "runs_p",
        "trigram_entropy",
        "content_dwell_corr",
        "read_corr",
    ):
        vals = [r[key] for r in summaries if r.get(key) is not None]
        m[key] = float(np.median(vals)) if vals else None
    m["sessions"] = summaries
    m["decision_count"] = decisions
    m["like_ratio"] = likes / decisions if decisions else None
    decision_iai = out.values["decision_iai_sec"]
    m["decision_iai_median_sec"] = float(np.median(decision_iai)) if decision_iai else None
    m.update(markov(states, reference))
    popup = out.values["reaction_ms"]
    if popup:
        m.update(
            reaction_median_ms=float(np.median(popup)),
            reaction_cv=cv(popup),
            fast_reaction=bool(np.median(popup) < 280 or (len(popup) > 1 and cv(popup) < 0.12)),
        )
    m["popup_status"] = "ok" if popup else "not_applicable"
    # Keep the fixed five-lag SVG axis even when sessions use different test orders.
    acfs = [r["acf"][:5] for r in summaries if "acf" in r]
    out.chart.update(
        acf=np.mean(acfs, axis=0).tolist() if acfs else [],
        content=content[:500],
        iai=decision_iai[:500],
    )
    if any(r["actions"] >= cfg.min_actions_for_l2 for r in summaries):
        out.result.status = "ok"
    return out
