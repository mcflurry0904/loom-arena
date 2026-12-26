"""Shared numeric primitives and per-stroke descriptors."""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, TypeGuard

import numpy as np
from numpy.typing import NDArray
from scipy import signal, stats
from scipy.integrate import trapezoid
from scipy.interpolate import CubicSpline, PchipInterpolator

from ..models import LayerResult, Session, TouchStroke, UiEvent

Array = NDArray[np.float64]
EPS = 1e-9
# Keep the model input stable when adding diagnostic measurements.
SWIPE_VECTOR = (
    "ldlj",
    "tremor_psd_ratio",
    "residual_rms",
    "curvature_entropy",
    "sign_flip_rate",
    "velocity_peak_ratio",
    "velocity_skew",
    "swipe_duration_ms",
)
_LOWPASS_SOS = signal.butter(4, 18.0, btype="low", fs=60.0, output="sos")


@dataclass
class Sample:
    sessions: list[Session]
    strokes: list[TouchStroke]
    events: list[UiEvent]


@dataclass
class Features:
    result: LayerResult = field(default_factory=LayerResult)
    values: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    vectors: list[list[float]] = field(default_factory=list)
    chart: dict[str, Any] = field(default_factory=dict)


def number(value: Any) -> TypeGuard[float]:
    return isinstance(value, (int, float)) and math.isfinite(value) and abs(value) < 1e15


def cv(x: Any) -> float:
    return float(np.std(x) / max(abs(float(np.mean(x))), EPS)) if len(x) else 0.0


def skew(x: Any) -> float:
    return float(stats.skew(x)) if len(x) > 2 and np.std(x) > EPS * max(1, abs(np.mean(x))) else 0.0


def entropy(counts: Any, n: int) -> float:
    x = np.asarray(counts, dtype=float)
    if x.sum() <= 0 or n <= 1:
        return 0.0
    p = x[x > 0] / x.sum()
    return float(np.clip(-p @ np.log(p) / np.log(n), 0, 1))


def spearman(pairs: list[tuple[float, float]]) -> tuple[float, float] | None:
    if len(pairs) < 4:
        return None
    x, y = np.array(pairs).T
    if np.ptp(x) < EPS or np.ptp(y) < EPS:
        return None
    rho, p = stats.spearmanr(x, y)
    return (float(rho), float(p)) if np.isfinite([rho, p]).all() else None


def swipe_features(
    stroke: TouchStroke, width: int = 1080
) -> tuple[dict[str, float], Array, Array] | None:
    data = np.array([p[:3] for p in stroke.points])
    t, idx = np.unique(data[:, 2], return_index=True)
    t = (t - t[0]) / 1000
    duration = float(t[-1])
    if len(t) < 6 or not 0.08 <= duration <= 60:
        return None
    # Preserve duplicate sample times here, before interpolation erases jitter.
    raw_dt_cv = cv(np.diff(data[:, 2]))
    # Scale to a common viewport before comparing CSS pixels and virtual pixels.
    xy = data[idx, :2] * (1080 / width)
    grid = np.arange(0, duration + 1e-10, 1 / 60)
    raw = np.asarray(PchipInterpolator(t, xy, axis=0)(grid), dtype=float)
    u = grid / duration
    basis = np.vander(u, min(4, len(grid)))
    poly = basis @ np.linalg.lstsq(basis, raw, rcond=None)[0]
    rem = raw - poly
    if len(grid) > 15:
        rem = np.asarray(signal.sosfiltfilt(_LOWPASS_SOS, rem, axis=0), dtype=float)
    elif len(grid) >= 5:
        win = min(7, len(grid) if len(grid) % 2 == 1 else len(grid) - 1)
        rem = np.asarray(signal.savgol_filter(rem, win, 3, axis=0), dtype=float)
    path = poly + rem
    if len(grid) >= 7:
        vel = np.asarray(
            signal.savgol_filter(path, 7, 3, deriv=1, delta=1 / 60, axis=0), dtype=float
        )
        jrk = np.asarray(
            signal.savgol_filter(path, 7, 3, deriv=3, delta=1 / 60, axis=0), dtype=float
        )
    else:
        spline = CubicSpline(grid, path, axis=0)
        vel = np.asarray(spline(grid, 1), dtype=float)
        jrk = np.asarray(spline(grid, 3), dtype=float)
    v = np.linalg.norm(vel, axis=1)
    peak = float(np.max(v))
    if peak < 1e-3:
        return None
    jerk = np.sum(jrk**2, axis=1)
    ldlj = -math.log(duration**3 * trapezoid(jerk, grid) / peak**2 + EPS)
    # Signed normal residual from a cubic trend in cumulative arc length.
    dif = np.diff(path, axis=0)
    length = np.linalg.norm(dif, axis=1)
    arc = np.r_[0.0, np.cumsum(length)]
    if arc[-1] < EPS:
        return None
    design = np.vander(arc / arc[-1], 4)
    trend = design @ np.linalg.lstsq(design, path, rcond=None)[0]
    axis = path[-1] - path[0]
    if np.linalg.norm(axis) < EPS:
        axis = dif[length.argmax()]
    residual = (path - trend) @ np.array([-axis[1], axis[0]]) / np.linalg.norm(axis)
    freq, power = signal.welch(residual, fs=60, nperseg=min(128, len(grid)), nfft=256)

    def band(lo: int, hi: int) -> float:
        sel = (freq >= lo) & (freq <= hi)
        return float(trapezoid(power[sel], freq[sel]))

    ratio = band(6, 15) / (band(1, 20) + EPS)
    a, b = dif[:-1], dif[1:]
    angles = np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(axis=1))
    curvature = angles / ((length[:-1] + length[1:]) / 2 + EPS)
    hist = np.histogram(np.clip(curvature, -0.015, 0.015), bins=12, range=(-0.015, 0.015))[0]
    signs = np.sign(angles[abs(angles) > 1e-7])
    metrics = {
        "ldlj": ldlj,
        "tremor_psd_ratio": ratio,
        "residual_rms": float(np.sqrt(np.mean(residual**2)) / 1080),
        "curvature_entropy": entropy(hist, 12),
        "sign_flip_rate": float(np.mean(signs[1:] != signs[:-1])) if len(signs) > 1 else 0.0,
        "velocity_peak_ratio": float(grid[int(np.argmax(v))] / duration),
        "velocity_skew": skew(v),
        "swipe_duration_ms": duration * 1000,
        "raw_dt_cv": raw_dt_cv,
    }
    if not np.isfinite(list(metrics.values())).all():
        return None
    return (
        metrics,
        np.interp(np.arange(41) / 2, freq, power),
        np.interp(np.linspace(0, duration, 51), grid, v / peak),
    )
