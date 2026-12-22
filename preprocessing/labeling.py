"""Health labels (Task A) and leakage-safe future-risk windows (Task B).

Input: a per-window metrics table with one row per (client, scenario, seed, window),
as defined in docs/research-spec.md. This module is simulator-independent.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

NORMAL, WARNING, DEGRADED = 0, 1, 2
RUN_KEYS = ["client", "scenario", "seed"]


@dataclass(frozen=True)
class Thresholds:
    """Frozen before training; calibrate from low-density baseline runs."""

    pdr_ok: float = 0.95
    pdr_bad: float = 0.90
    lat_ok_ms: float | None = 50.0    # None = delay does not affect the label
    lat_bad_ms: float | None = 100.0


def health_label(df: pd.DataFrame, th: Thresholds = Thresholds(),
                 pdr_col: str = "pdr", lat_col: str = "latency_p95_ms") -> pd.Series:
    """Label each window Normal / Warning / Degraded from PDR and, unless its limits are None, p95 latency."""
    lat_bad = df[lat_col] > th.lat_bad_ms if th.lat_bad_ms is not None else False
    lat_ok = df[lat_col] <= th.lat_ok_ms if th.lat_ok_ms is not None else True
    degraded = (df[pdr_col] < th.pdr_bad) | lat_bad
    normal = (df[pdr_col] >= th.pdr_ok) & lat_ok
    label = np.where(degraded, DEGRADED, np.where(normal, NORMAL, WARNING))
    return pd.Series(label, index=df.index, name="health")


def make_windows(df: pd.DataFrame, feature_cols: list[str], lookback: int = 5,
                 horizon: int = 3, label_col: str = "health"):
    """Build (X, y, meta) for future-degradation prediction.

    X[i] holds features of windows t-lookback+1 .. t (shape: lookback x n_features).
    y[i] = 1 if any window in t+1 .. t+horizon is DEGRADED.
    Windows are never built across run boundaries, and rows whose horizon runs
    past the end of a run are dropped (not padded), so no future data leaks into X.
    """
    xs, ys, metas = [], [], []
    for keys, run in df.sort_values("window").groupby(RUN_KEYS, sort=False):
        feats = run[feature_cols].to_numpy(dtype=float)
        lab = run[label_col].to_numpy()
        win = run["window"].to_numpy()
        if not np.all(np.diff(win) == 1):
            raise ValueError(f"non-contiguous windows in run {keys}")
        for t in range(lookback - 1, len(run) - horizon):
            xs.append(feats[t - lookback + 1: t + 1])
            ys.append(int((lab[t + 1: t + 1 + horizon] == DEGRADED).any()))
            metas.append((*keys, int(win[t])))
    X = np.stack(xs) if xs else np.empty((0, lookback, len(feature_cols)))
    meta = pd.DataFrame(metas, columns=[*RUN_KEYS, "window"])
    return X, np.asarray(ys, dtype=int), meta


def lead_time(y_pred: np.ndarray, health: np.ndarray) -> list[int]:
    """Per degradation onset in one run: windows between the first positive
    prediction in the contiguous alarm streak before onset and the onset itself.
    Onsets with no preceding alarm count as lead time 0 (missed)."""
    leads = []
    for onset in np.flatnonzero((health == DEGRADED) & (np.roll(health, 1) != DEGRADED)):
        if onset == 0:
            continue
        t = onset - 1
        while t >= 0 and y_pred[t] == 1 and health[t] != DEGRADED:
            t -= 1
        leads.append(int(onset - 1 - t))
    return leads


def sustained_onsets(health: np.ndarray, k: int = 3) -> list[int]:
    """Indices t where k non-Degraded windows are followed by k Degraded ones (t = first Degraded window).

    Filters out flicker around the PDR threshold. The k windows after t are used only to define the event being
    scored; they are never model inputs.
    """
    bad = np.asarray(health) == DEGRADED
    return [t for t in range(k, len(bad) - k + 1) if not bad[t - k:t].any() and bad[t:t + k].all()]


def warning_windows(y_pred: np.ndarray, onset: int, health: np.ndarray) -> int:
    """Length of the unbroken alarm streak on non-Degraded windows that ends right before `onset` (0 = missed)."""
    t = onset - 1
    while t >= 0 and y_pred[t] == 1 and health[t] != DEGRADED:
        t -= 1
    return int(onset - 1 - t)


def usable_margin_s(warn_windows: int, window_s: float = 1.0, scoring_delay_s: float = 0.5) -> float:
    """Seconds between an alarm being available and the start of the onset window.

    Features of a window exist only when it ends, plus the delay after which packets are scored, so a warning that
    starts k windows ahead leaves (k - 1) windows minus that delay. One window ahead is no usable warning.
    """
    return (warn_windows - 1) * window_s - scoring_delay_s
