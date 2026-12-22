"""Centralised baseline for Task B: predict "Degraded in any of the next H windows" (docs/research-spec.md §5).

Inputs are the FEATURES of windows t-L+1 .. t, flattened (no window after t is used).
Evaluation is grouped cross-validation by run: each fold holds out whole runs (one replicate per vehicle
count), so no run contributes to both training and testing. Hyperparameters are fixed, not tuned.

Models:
  persistence   predict 1 if window t is Degraded (the "just read the current state" reference)
  logistic      standardised logistic regression
  xgboost       gradient-boosted trees, fixed settings

Metrics are reported on all rows and on the "onset" subset (rows whose window t is not Degraded), where
persistence can only say 0 and a model has to anticipate. Lead time per degradation onset follows
preprocessing.labeling.lead_time.

Usage:
  python -m experiments.centralized_ml.train_baseline data/processed/dataset.csv --horizon 3 --out results/baseline_h3.json
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from preprocessing.build_dataset import FEATURES
from preprocessing.labeling import DEGRADED, RUN_KEYS, lead_time, make_windows, false_alarm_episodes

# features a node could estimate without reports from receivers (no PDR / latency)
NO_RX_FEATURES = [f for f in FEATURES if f != "pdr" and not f.startswith("latency")]
# a window is complete 1 s after it starts and packets are scored 0.5 s after sending
ALARM_DELAY_S = 1.5


def assign_folds(scenarios: pd.Series) -> dict[str, int]:
    """Fold k = the k-th run (sorted by id) of every vehicle count, e.g. ds005_n150 -> rep 0 of n150."""
    runs = sorted(set(scenarios))
    by_n: dict[str, list[str]] = {}
    for r in runs:
        m = re.search(r"_n(\d+)$", r)
        by_n.setdefault(m.group(1) if m else "?", []).append(r)
    return {r: i for group in by_n.values() for i, r in enumerate(sorted(group))}


def models(seed: int = 0):
    return {
        "logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
        "xgboost": XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8,
                                 colsample_bytree=0.8, eval_metric="logloss", random_state=seed, n_jobs=4),
    }


def scores(y: np.ndarray, pred: np.ndarray, prob: np.ndarray | None) -> dict:
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    return {
        "n": int(len(y)), "positive_rate": float(y.mean()) if len(y) else float("nan"),
        "precision": prec, "recall": rec,
        "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
        "pr_auc": float(average_precision_score(y, prob)) if prob is not None and 0 < y.sum() < len(y)
        else float("nan"),
        "false_alarm_rate": fp / (fp + tn) if fp + tn else float("nan"),
        "missed_rate": fn / (fn + tp) if fn + tp else float("nan"),
    }


def run_series(df: pd.DataFrame, meta: pd.DataFrame, pred: np.ndarray):
    """(predictions, health) as full-length arrays for every client-run."""
    p = meta.assign(pred=pred)
    for keys, run in df.sort_values("window").groupby(RUN_KEYS, sort=False):
        series = np.zeros(len(run), dtype=int)
        pos = dict(zip(run["window"], range(len(run))))
        sub = p[(p[RUN_KEYS] == pd.Series(keys, index=RUN_KEYS)).all(axis=1)]
        for w, v in zip(sub["window"], sub["pred"]):
            series[pos[w]] = v
        yield series, run["health"].to_numpy()


def onset_leads(df, meta, pred, min_degraded: int = 1, min_clear: int = 1) -> list[int]:
    return [v for series, health in run_series(df, meta, pred)
            for v in lead_time(series, health, min_degraded, min_clear)]


def pick_threshold(y: np.ndarray, prob: np.ndarray, far_budget: float) -> float:
    """Lowest threshold whose false-alarm rate on these rows is within the budget."""
    neg = np.sort(prob[y == 0])
    if not len(neg):
        return 0.5
    k = int(np.floor(far_budget * len(neg)))         # negatives allowed to alarm
    return float(np.nextafter(neg[len(neg) - k - 1], np.inf))


def cross_val(name, seed, X, y, folds) -> np.ndarray:
    prob = np.zeros(len(y))
    for k in np.unique(folds):
        tr, te = folds != k, folds == k
        m = models(seed)[name]
        m.fit(X[tr], y[tr])
        prob[te] = m.predict_proba(X[te])[:, 1]
    return prob


def evaluate(df: pd.DataFrame, lookback: int, horizon: int, seed: int = 0, features=FEATURES,
             far_budget: float | None = None, min_degraded: int = 3, min_clear: int = 3) -> dict:
    """far_budget: if set, each test fold's threshold is chosen on out-of-fold predictions of its TRAINING
    folds (rows not currently Degraded); otherwise 0.5."""
    X3, y, meta = make_windows(df, features, lookback=lookback, horizon=horizon)
    X = X3.reshape(len(X3), -1)
    current = df.set_index([*RUN_KEYS, "window"])["health"]
    cur_deg = (current.loc[list(meta.itertuples(index=False, name=None))].to_numpy() == DEGRADED)
    onset = ~cur_deg
    folds = meta["scenario"].map(assign_folds(meta["scenario"])).to_numpy()

    out = {"persistence": (cur_deg.astype(int), None)}
    for name in models():
        prob = cross_val(name, seed, X, y, folds)
        pred = (prob >= 0.5).astype(int)
        if far_budget is not None:
            for k in np.unique(folds):
                tr, te = folds != k, folds == k
                inner = cross_val(name, seed, X[tr], y[tr], folds[tr])
                thr = pick_threshold(y[tr][onset[tr]], inner[onset[tr]], far_budget)
                pred[te] = (prob[te] >= thr).astype(int)
        out[name] = (pred, prob)

    res = {"lookback": lookback, "horizon": horizon, "rows": int(len(y)), "runs": int(meta["scenario"].nunique()),
           "folds": int(len(np.unique(folds))), "positive_rate": float(y.mean()), "features": list(features),
           "far_budget": far_budget, "onset_definition": {"min_degraded": min_degraded, "min_clear": min_clear},
           "models": {}}
    for name, (pred, prob) in out.items():
        leads, false_eps, minutes = [], 0, 0.0
        for series, health in run_series(df, meta, pred):
            leads += lead_time(series, health, min_degraded, min_clear)
            false_eps += false_alarm_episodes(series, health, horizon)
            minutes += len(health) / 60          # client-minutes, 1 s windows
        warned = [v for v in leads if v > 0]
        res["models"][name] = {
            "all": scores(y, pred, prob),
            "onset_rows": scores(y[onset], pred[onset], None if prob is None else prob[onset]),
            "f1_per_fold": [scores(y[folds == k], pred[folds == k], None)["f1"] for k in np.unique(folds)],
            "onsets": len(leads),
            "onsets_warned": len(warned) / len(leads) if leads else float("nan"),
            "lead_windows_warned_median": float(np.median(warned)) if warned else float("nan"),
            "lead_windows_warned_quartiles": np.percentile(warned, [25, 75]).tolist() if warned else [],
            # share of ALL onsets whose alarm is actually available before the onset window starts
            "onsets_warned_in_time": float(np.mean([v > ALARM_DELAY_S for v in leads])) if leads else float("nan"),
            "false_alarm_episodes_per_min": false_eps / minutes,
        }
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--labels", default="configs/labels.yaml")
    ap.add_argument("--lookback", type=int)
    ap.add_argument("--horizon", type=int)
    ap.add_argument("--out", required=True)
    ap.add_argument("--features", choices=["all", "no_rx"], default="all")
    ap.add_argument("--far-budget", type=float)
    ap.add_argument("--prefix", default="ds", help="run-id prefix to use: ds = step runs, rp = ramp runs")
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.labels).read_text())["prediction"]
    L, H = a.lookback or cfg["lookback"], a.horizon or cfg["horizon"]
    df = pd.read_csv(a.dataset)
    df = df[df["scenario"].str.startswith(a.prefix)]
    res = evaluate(df, L, H, features=FEATURES if a.features == "all" else NO_RX_FEATURES,
                   far_budget=a.far_budget)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2))
    print(f"L={L} H={H} rows={res['rows']} runs={res['runs']} folds={res['folds']} "
          f"positive={res['positive_rate']:.3f}")
    print(f"{'model':12} {'F1':>6} | {'onset prec':>10} {'onset rec':>9} {'onset FAR':>9} {'PR-AUC':>6} | "
          f"{'onsets':>6} {'warned':>6} {'in time':>7} {'med lead':>8} {'FA/min':>6}")
    for n, m in res["models"].items():
        o = m["onset_rows"]
        print(f"{n:12} {m['all']['f1']:6.3f} | {o['precision']:10.3f} {o['recall']:9.3f} "
              f"{o['false_alarm_rate']:9.3f} {o['pr_auc']:6.3f} | {m['onsets']:6d} {m['onsets_warned']:6.2f} "
              f"{m['onsets_warned_in_time']:7.2f} {m['lead_windows_warned_median']:8.1f} "
              f"{m['false_alarm_episodes_per_min']:6.2f}")


if __name__ == "__main__":
    main()
