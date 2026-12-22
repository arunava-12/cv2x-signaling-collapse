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
    lat_ok_ms: float = 50.0
    lat_bad_ms: float = 100.0


def health_label(df: pd.DataFrame, th: Thresholds = Thresholds(),
                 pdr_col: str = "pdr", lat_col: str = "latency_p95_ms") -> pd.Series:
    """Label each window Normal / Warning / Degraded from PDR and p95 latency."""
    degraded = (df[pdr_col] < th.pdr_bad) | (df[lat_col] > th.lat_bad_ms)
    normal = (df[pdr_col] >= th.pdr_ok) & (df[lat_col] <= th.lat_ok_ms)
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


def onsets(health: np.ndarray, min_degraded: int = 1, min_clear: int = 1) -> list[int]:
    """Indices where a degradation episode starts: at least `min_clear` non-Degraded windows followed by at
    least `min_degraded` Degraded ones. Values above 1 ignore flicker around the threshold."""
    deg = np.asarray(health) == DEGRADED
    return [i for i in range(min_clear, len(deg) - min_degraded + 1)
            if not deg[i - min_clear:i].any() and deg[i:i + min_degraded].all()]


def lead_time(y_pred: np.ndarray, health: np.ndarray, min_degraded: int = 1, min_clear: int = 1) -> list[int]:
    """Per onset in one run: length (windows) of the unbroken alarm streak on non-Degraded windows that ends
    just before the onset. 0 = missed."""
    leads = []
    for onset in onsets(health, min_degraded, min_clear):
        t = onset - 1
        while t >= 0 and y_pred[t] == 1 and health[t] != DEGRADED:
            t -= 1
        leads.append(int(onset - 1 - t))
    return leads


def false_alarm_episodes(y_pred: np.ndarray, health: np.ndarray, horizon: int) -> int:
    """Unbroken alarm streaks with no Degraded window from their start up to `horizon` windows after their end."""
    edges = np.diff(np.r_[0, np.asarray(y_pred, int), 0])
    return sum(not (health[a:b + horizon] == DEGRADED).any()
               for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))
