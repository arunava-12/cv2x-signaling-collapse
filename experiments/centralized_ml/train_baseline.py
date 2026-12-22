"""Centralised baseline for Task B: predict "Degraded in any of the next H windows" (docs/research-spec.md §5-6).

Inputs are the FEATURES of windows t-L+1 .. t, flattened (no window after t is used).
Evaluation is grouped cross-validation by run: each fold holds out whole runs (one replicate per vehicle
count), so no run contributes to both training and testing. Hyperparameters are fixed, not tuned.

Models: persistence (Degraded now -> Degraded next), standardised logistic regression, XGBoost.

Alarm thresholds: a fixed 0.5, and one chosen per fold so that at most `--far` of the not-yet-Degraded rows raise a
false alarm. That threshold comes from inner cross-validation on the training runs only, never from test runs.

Metrics:
  all / not_yet_degraded   row metrics; in the second subset the current window is not Degraded
  onsets                   sustained onsets (3 non-Degraded windows, then 3 Degraded): share warned, warning length over
                           warned onsets, and usable warning after the feature delay (labeling.usable_margin_s)
  false_episodes_per_min   alarm episodes on non-Degraded windows with no Degraded window within H, per
                           region-minute of non-Degraded time

Usage:
  python -m experiments.centralized_ml.train_baseline data/processed/dataset.csv --horizon 3 --out results/baseline_h3.json
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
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
from preprocessing.labeling import (DEGRADED, RUN_KEYS, make_windows, sustained_onsets, usable_margin_s,
                                    warning_windows)

ONSET_K = 3


def assign_folds(scenarios: pd.Series) -> dict[str, int]:
    """Fold k = the k-th run (sorted by id) of every vehicle count, e.g. ds005_n150 -> rep 0 of n150."""
    by_n: dict[str, list[str]] = {}
    for r in sorted(set(scenarios)):
        m = re.search(r"_n(\d+)$", r)
        by_n.setdefault(m.group(1) if m else "?", []).append(r)
    return {r: i for group in by_n.values() for i, r in enumerate(group)}


def make_model(name: str, seed: int = 0):
    if name == "logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
    return XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                         eval_metric="logloss", random_state=seed, n_jobs=4)


def fit_prob(name, X, y, tr, te):
    return make_model(name).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]


def threshold_for_far(prob: np.ndarray, y: np.ndarray, far: float) -> float:
    """Lowest threshold (alarm if prob >= threshold) whose false-alarm rate on the given rows is <= far."""
    neg = np.sort(prob[y == 0])[::-1]
    allowed = int(np.floor(far * len(neg)))
    return float(np.nextafter(neg[allowed], np.inf)) if allowed < len(neg) else 0.0


def scores(y: np.ndarray, pred: np.ndarray, prob: np.ndarray | None) -> dict:
    tn, fp, fn, tp = (int(v) for v in confusion_matrix(y, pred, labels=[0, 1]).ravel())
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    return {
        "n": len(y), "positive_rate": float(np.mean(y)), "precision": prec, "recall": rec,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
        "pr_auc": float(average_precision_score(y, prob)) if prob is not None and 0 < y.sum() < len(y) else None,
        "false_alarm_rate": fp / (fp + tn) if fp + tn else None,
        "missed_rate": 1 - rec if rec is not None else None,
    }


def event_scores(runs: list[tuple[np.ndarray, np.ndarray]], horizon: int) -> dict:
    """runs = [(health, pred)] per region-run, one value per window. See the module docstring for definitions."""
    warn, false_eps, ok_windows = [], 0, 0
    for health, pred in runs:
        bad = health == DEGRADED
        warn += [warning_windows(pred, t, health) for t in sustained_onsets(health, ONSET_K)]
        ok_windows += int((~bad).sum())
        alarm = (pred == 1) & ~bad
        for t in np.flatnonzero(alarm):
            last = t + 1 == len(alarm) or not alarm[t + 1]
            if last and t + horizon < len(bad) and not bad[t + 1:t + 1 + horizon].any():
                false_eps += 1
    w = np.array(warn)
    hit = w[w > 0]
    margin = np.array([usable_margin_s(v) for v in w])
    return {
        "onsets": len(w), "warned_share": float((w > 0).mean()), "missed_share": float((w == 0).mean()),
        "usable_share": float((margin > 0).mean()),
        "warned_windows_counts": {str(k): v for k, v in sorted(Counter(hit.tolist()).items())},
        "median_windows_warned_only": float(np.median(hit)) if len(hit) else None,
        "median_usable_s_warned_only": float(np.median(margin[w > 0])) if len(hit) else None,
        "false_episodes_per_min": 60 * false_eps / ok_windows,
    }


def evaluate(df: pd.DataFrame, lookback: int, horizon: int, far: float = 0.10) -> dict:
    df = df.sort_values([*RUN_KEYS, "window"]).reset_index(drop=True)
    # horizon=0 gives inputs for every window with enough history, so onsets near the end of a run can be warned too;
    # rows whose horizon passes the end of the run are excluded from training and row metrics (`scored`).
    X3, _, meta = make_windows(df, FEATURES, lookback=lookback, horizon=0)
    _, y_s, meta_s = make_windows(df, FEATURES, lookback=lookback, horizon=horizon)
    X = X3.reshape(len(X3), -1)
    lab = meta.merge(meta_s.assign(y=y_s), on=[*RUN_KEYS, "window"], how="left")["y"]
    scored = lab.notna().to_numpy()
    y = lab.fillna(0).astype(int).to_numpy()
    now = meta.merge(df[[*RUN_KEYS, "window", "health"]], on=[*RUN_KEYS, "window"])["health"].to_numpy() == DEGRADED
    folds = meta["scenario"].map(assign_folds(meta["scenario"])).to_numpy()
    ids = np.unique(folds)

    out = {"persistence": {"0.5": now.astype(int)}}
    probs, thresholds = {}, {}
    for name in ("logistic", "xgboost"):
        prob, budget = np.zeros(len(y)), np.zeros(len(y), int)
        thresholds[name] = []
        for k in ids:
            tr, te = (folds != k) & scored, folds == k
            prob[te] = fit_prob(name, X, y, tr, te)
            inner, seen = np.zeros(len(y)), tr & ~now
            for j in ids[ids != k]:
                val = seen & (folds == j)
                inner[val] = fit_prob(name, X, y, tr & (folds != j), val)
            th = threshold_for_far(inner[seen], y[seen], far)
            thresholds[name].append(round(th, 3))
            budget[te] = prob[te] >= th
        probs[name] = prob
        out[name] = {"0.5": (prob >= 0.5).astype(int), "far_budget": budget}

    pos = {key: i for i, key in enumerate(meta.itertuples(index=False, name=None))}
    groups = []
    for keys, run in df.groupby(RUN_KEYS, sort=False):
        idx = np.array([pos.get((*keys, w), -1) for w in run["window"]])
        groups.append((run["health"].to_numpy(), idx))

    res = {"lookback": lookback, "horizon": horizon, "far_budget": far, "runs": int(meta["scenario"].nunique()),
           "folds": len(ids), "rows": int(scored.sum()), "onset_rule_windows": ONSET_K, "models": {}}
    sub = scored & ~now
    for name, preds in out.items():
        prob = probs.get(name)
        res["models"][name] = {"thresholds_far_budget": thresholds.get(name)}
        for rule, pred in preds.items():
            runs = [(h, np.where(i >= 0, pred[i], 0)) for h, i in groups]
            res["models"][name][rule] = {
                "all": scores(y[scored], pred[scored], None if prob is None else prob[scored]),
                "not_yet_degraded": scores(y[sub], pred[sub], None if prob is None else prob[sub]),
                "f1_per_fold": [scores(y[scored & (folds == k)], pred[scored & (folds == k)], None)["f1"] for k in ids],
                "onset_events": event_scores(runs, horizon),
            }
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--labels", default="configs/labels.yaml")
    ap.add_argument("--lookback", type=int)
    ap.add_argument("--horizon", type=int)
    ap.add_argument("--far", type=float, default=0.10, help="false-alarm budget on not-yet-Degraded rows")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.labels).read_text())["prediction"]
    res = evaluate(pd.read_csv(a.dataset), a.lookback or cfg["lookback"], a.horizon or cfg["horizon"], a.far)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")

    def f(v, w=6):
        return f"{v:{w}.3f}" if v is not None else " " * (w - 1) + "-"

    print(f"H={res['horizon']} rows={res['rows']} runs={res['runs']} FAR budget={a.far}")
    print("model       rule       |  F1 all | not yet: rec   prec  prauc    FAR | onsets warned usable  median falseEp/min")
    for n, m in res["models"].items():
        for rule in ("0.5", "far_budget"):
            if rule in m:
                r = m[rule]; o = r["not_yet_degraded"]; e = r["onset_events"]
                print(f"{n:11} {rule:10} | {f(r['all']['f1'], 7)} | {f(o['recall'], 12)} {f(o['precision'])} "
                      f"{f(o['pr_auc'])} {f(o['false_alarm_rate'])} | {e['onsets']:6d} {f(e['warned_share'])} "
                      f"{f(e['usable_share'])} {f(e['median_windows_warned_only'])} {f(e['false_episodes_per_min'])}")


if __name__ == "__main__":
    main()
