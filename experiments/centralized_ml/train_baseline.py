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
from preprocessing.labeling import DEGRADED, RUN_KEYS, lead_time, make_windows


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


def onset_leads(df: pd.DataFrame, meta: pd.DataFrame, pred: np.ndarray) -> list[int]:
    """Lead time (windows) for every degradation onset, using full-length per-run prediction series."""
    p = meta.assign(pred=pred)
    leads = []
    for keys, run in df.sort_values("window").groupby(RUN_KEYS, sort=False):
        series = np.zeros(len(run), dtype=int)
        pos = dict(zip(run["window"], range(len(run))))
        sub = p[(p[RUN_KEYS] == pd.Series(keys, index=RUN_KEYS)).all(axis=1)]
        for w, v in zip(sub["window"], sub["pred"]):
            series[pos[w]] = v
        leads += lead_time(series, run["health"].to_numpy())
    return leads


def evaluate(df: pd.DataFrame, lookback: int, horizon: int, seed: int = 0) -> dict:
    X3, y, meta = make_windows(df, FEATURES, lookback=lookback, horizon=horizon)
    X = X3.reshape(len(X3), -1)
    current = df.set_index([*RUN_KEYS, "window"])["health"]
    cur_deg = (current.loc[list(meta.itertuples(index=False, name=None))].to_numpy() == DEGRADED)
    folds = meta["scenario"].map(assign_folds(meta["scenario"])).to_numpy()

    out = {"persistence": (cur_deg.astype(int), cur_deg.astype(float), 0.0)}
    for name in models():
        pred, prob, fit_s = np.zeros(len(y), int), np.zeros(len(y)), 0.0
        for k in np.unique(folds):
            tr, te = folds != k, folds == k
            m = models(seed)[name]
            t0 = time.perf_counter(); m.fit(X[tr], y[tr]); fit_s += time.perf_counter() - t0
            prob[te] = m.predict_proba(X[te])[:, 1]
        pred = (prob >= 0.5).astype(int)
        out[name] = (pred, prob, fit_s)

    res = {"lookback": lookback, "horizon": horizon, "rows": int(len(y)), "runs": int(meta["scenario"].nunique()),
           "folds": int(len(np.unique(folds))), "positive_rate": float(y.mean()), "models": {}}
    onset = ~cur_deg
    for name, (pred, prob, fit_s) in out.items():
        per_fold = [scores(y[folds == k], pred[folds == k], prob[folds == k])["f1"] for k in np.unique(folds)]
        leads = onset_leads(df, meta, pred)
        res["models"][name] = {
            "all": scores(y, pred, None if name == "persistence" else prob),
            "onset_rows": scores(y[onset], pred[onset], None if name == "persistence" else prob[onset]),
            "f1_per_fold": per_fold,
            "onsets": len(leads),
            "onsets_warned": float(np.mean([v > 0 for v in leads])) if leads else float("nan"),
            "mean_lead_windows": float(np.mean(leads)) if leads else float("nan"),
            "fit_s_total": round(fit_s, 2),
        }
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--labels", default="configs/labels.yaml")
    ap.add_argument("--lookback", type=int)
    ap.add_argument("--horizon", type=int)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.labels).read_text())["prediction"]
    L, H = a.lookback or cfg["lookback"], a.horizon or cfg["horizon"]
    res = evaluate(pd.read_csv(a.dataset), L, H)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2))
    print(f"L={L} H={H} rows={res['rows']} runs={res['runs']} folds={res['folds']} "
          f"positive={res['positive_rate']:.3f}")
    print(f"{'model':12} {'F1':>6} {'PR-AUC':>7} {'FAR':>6} {'miss':>6} | {'onset F1':>8} {'onset rec':>9} "
          f"{'onset FAR':>9} | {'warned':>6} {'lead':>5}")
    for n, m in res["models"].items():
        a_, o = m["all"], m["onset_rows"]
        print(f"{n:12} {a_['f1']:6.3f} {a_['pr_auc']:7.3f} {a_['false_alarm_rate']:6.3f} {a_['missed_rate']:6.3f} | "
              f"{o['f1']:8.3f} {o['recall']:9.3f} {o['false_alarm_rate']:9.3f} | "
              f"{m['onsets_warned']:6.2f} {m['mean_lead_windows']:5.2f}")


if __name__ == "__main__":
    main()
