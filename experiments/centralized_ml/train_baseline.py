"""Centralised baseline for Task B: predict "Degraded in any of the next H windows" (docs/research-spec.md §5-6).

Inputs are the FEATURES of windows t-L+1 .. t, flattened (no window after t is used).
Evaluation is grouped cross-validation by run: each fold holds out whole runs (one replicate per vehicle
count), so no run contributes to both training and testing. Hyperparameters are fixed, not tuned.

Models: persistence (Degraded now -> Degraded next), pdr_rule (alarm when the current PDR is below a limit; no learning
beyond that limit), standardised logistic regression, XGBoost.

Results are given for all runs together and, if the dataset has both, for sudden (`*_NNN_n*`) and gradual (`*_gNNN_n*`)
overloads separately. One model is trained on both kinds; each fold holds out one run of each kind per vehicle count.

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


def run_kind(scenario: str) -> str:
    if re.search(r"^rp\d+_n\d+$", scenario):
        return "gradual"
    if re.search(r"_g\d+_n\d+$", scenario):
        return "gradual"
    return "sudden"


def assign_folds(scenarios: pd.Series) -> dict[str, int]:
    """Fold k = the k-th run (sorted by id) of every vehicle count and kind, e.g. ds005_n150 -> rep 0 of n150."""
    by_n: dict[tuple[str, str], list[str]] = {}
    for r in sorted(set(scenarios)):
        m = re.search(r"_n(\d+)$", r)
        by_n.setdefault((run_kind(r), m.group(1) if m else "?"), []).append(r)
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


def share_ci(per_run: dict[str, list[bool]], n_boot: int = 2000, seed: int = 0) -> list[float] | None:
    """95 % interval for the share of True, resampling whole runs (onsets within a run are not independent)."""
    hits = np.array([sum(v) for v in per_run.values()])
    n = np.array([len(v) for v in per_run.values()])
    if n.sum() == 0:
        return None
    pick = np.random.default_rng(seed).integers(0, len(n), (n_boot, len(n)))
    total = n[pick].sum(1)
    shares = hits[pick].sum(1)[total > 0] / total[total > 0]
    return [float(v) for v in np.percentile(shares, [2.5, 97.5])]


def event_scores(runs: list[tuple[np.ndarray, np.ndarray]], horizon: int, names: list[str] | None = None) -> dict:
    """runs = [(health, pred)] per region-run, one value per window. See the module docstring for definitions.
    names = run id of each entry, for the run-level interval of the usable share."""
    warn, false_eps, ok_windows = [], 0, 0
    per_run: dict[str, list[bool]] = {}
    for i, (health, pred) in enumerate(runs):
        bad = health == DEGRADED
        new = [warning_windows(pred, t, health) for t in sustained_onsets(health, ONSET_K)]
        warn += new
        per_run.setdefault(names[i] if names else str(i), []).extend(usable_margin_s(v) > 0 for v in new)
        ok_windows += int((~bad).sum())
        alarm = (pred == 1) & ~bad
        for t in np.flatnonzero(alarm):
            last = t + 1 == len(alarm) or not alarm[t + 1]
            if last and t + horizon < len(bad) and not bad[t + 1:t + 1 + horizon].any():
                false_eps += 1
    if not warn:
        return {"onsets": 0, "false_episodes_per_min": 60 * false_eps / ok_windows if ok_windows else None}
    w = np.array(warn)
    hit = w[w > 0]
    margin = np.array([usable_margin_s(v) for v in w])
    return {
        "onsets": len(w), "warned_share": float((w > 0).mean()), "missed_share": float((w == 0).mean()),
        "usable_share": float((margin > 0).mean()), "usable_share_ci95": share_ci(per_run),
        "warned_windows_counts": {str(k): v for k, v in sorted(Counter(hit.tolist()).items())},
        "median_windows_warned_only": float(np.median(hit)) if len(hit) else None,
        "median_usable_s_warned_only": float(np.median(margin[w > 0])) if len(hit) else None,
        "false_episodes_per_min": 60 * false_eps / ok_windows,
    }


def evaluate(df: pd.DataFrame, lookback: int, horizon: int, far: float = 0.10,
             features: list[str] = FEATURES, train_kind: str | None = None) -> dict:
    df = df.sort_values([*RUN_KEYS, "window"]).reset_index(drop=True)
    # horizon=0 gives inputs for every window with enough history, so onsets near the end of a run can be warned too;
    # rows whose horizon passes the end of the run are excluded from training and row metrics (`scored`).
    X3, _, meta = make_windows(df, features, lookback=lookback, horizon=0)
    _, y_s, meta_s = make_windows(df, features, lookback=lookback, horizon=horizon)
    X = X3.reshape(len(X3), -1)
    lab = meta.merge(meta_s.assign(y=y_s), on=[*RUN_KEYS, "window"], how="left")["y"]
    scored = lab.notna().to_numpy()
    y = lab.fillna(0).astype(int).to_numpy()
    now = meta.merge(df[[*RUN_KEYS, "window", "health"]], on=[*RUN_KEYS, "window"])["health"].to_numpy() == DEGRADED
    folds = meta["scenario"].map(assign_folds(meta["scenario"])).to_numpy()
    ids = np.unique(folds)
    row_kind = meta["scenario"].map(run_kind).to_numpy()
    kinds = sorted(set(row_kind), reverse=True)
    usable = scored & ((row_kind == train_kind) if train_kind else True)     # rows allowed for training / thresholds

    out = {"persistence": {"0.5": now.astype(int)}}
    probs, thresholds = {}, {}
    low = 1 - meta.merge(df[[*RUN_KEYS, "window", "pdr"]], on=[*RUN_KEYS, "window"])["pdr"].to_numpy()
    rule, thresholds["pdr_rule"] = np.zeros(len(y), int), []
    for k in ids:
        seen, te = (folds != k) & usable & ~now, folds == k
        th = threshold_for_far(low[seen], y[seen], far)
        thresholds["pdr_rule"].append(round(th, 3))
        rule[te] = low[te] >= th
    probs["pdr_rule"], out["pdr_rule"] = low, {"far_budget": rule}
    for name in ("logistic", "xgboost"):
        prob, budget = np.zeros(len(y)), np.zeros(len(y), int)
        thresholds[name] = []
        for k in ids:
            tr, te = (folds != k) & usable, folds == k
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
        groups.append((run["health"].to_numpy(), idx, keys[1]))

    def report(name: str, pred: np.ndarray, kind: str | None) -> dict:
        prob, keep = probs.get(name), scored & ((row_kind == kind) if kind else True)
        sub = keep & ~now
        sel = [(h, i, r) for h, i, r in groups if kind is None or run_kind(r) == kind]
        return {
            "all": scores(y[keep], pred[keep], None if prob is None else prob[keep]),
            "not_yet_degraded": scores(y[sub], pred[sub], None if prob is None else prob[sub]),
            "f1_per_fold": [scores(y[keep & (folds == k)], pred[keep & (folds == k)], None)["f1"] for k in ids],
            "onset_events": event_scores([(h, np.where(i >= 0, pred[i], 0)) for h, i, _ in sel], horizon,
                                         [r for *_, r in sel]),
        }

    res = {"lookback": lookback, "horizon": horizon, "far_budget": far, "features": list(features), "train_kind": train_kind or "all",
           "runs": int(meta["scenario"].nunique()), "folds": len(ids), "rows": int(scored.sum()),
           "onset_rule_windows": ONSET_K, "models": {}}
    for name, preds in out.items():
        res["models"][name] = {"thresholds_far_budget": thresholds.get(name)}
        for r_name, pred in preds.items():
            res["models"][name][r_name] = report(name, pred, None)
    if len(kinds) > 1:
        res["by_kind"] = {k: {n: {r_: report(n, p, k) for r_, p in preds.items()} for n, preds in out.items()}
                          for k in kinds}
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--labels", default="configs/labels.yaml")
    ap.add_argument("--lookback", type=int)
    ap.add_argument("--horizon", type=int)
    ap.add_argument("--far", type=float, default=0.10, help="false-alarm budget on not-yet-Degraded rows")
    ap.add_argument("--drop", default="", help="comma-separated features to leave out")
    ap.add_argument("--train-kind", choices=["sudden", "gradual"], help="train and set limits on this kind only")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.labels).read_text())["prediction"]
    drop = [c for c in a.drop.split(",") if c]
    if set(drop) - set(FEATURES):
        ap.error(f"unknown features: {sorted(set(drop) - set(FEATURES))}")
    res = evaluate(pd.read_csv(a.dataset), a.lookback or cfg["lookback"], a.horizon or cfg["horizon"], a.far,
                   [c for c in FEATURES if c not in drop], a.train_kind)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")

    def f(v, w=6):
        return f"{v:{w}.3f}" if v is not None else " " * (w - 1) + "-"

    print(f"H={res['horizon']} rows={res['rows']} runs={res['runs']} FAR budget={a.far}")
    for kind, models in [("all runs", res["models"]), *res.get("by_kind", {}).items()]:
        print(f"[{kind}]\nmodel       rule       |  F1 all | not yet: rec   prec  prauc    FAR | onsets warned usable "
              "(95% CI)        falseEp/min")
        for n, m in models.items():
            for rule in ("0.5", "far_budget"):
                if rule in m:
                    r = m[rule]; o = r["not_yet_degraded"]; e = r["onset_events"]
                    ci = e.get("usable_share_ci95")
                    print(f"{n:11} {rule:10} | {f(r['all']['f1'], 7)} | {f(o['recall'], 12)} {f(o['precision'])} "
                          f"{f(o['pr_auc'])} {f(o['false_alarm_rate'])} | {e['onsets']:6d} {f(e.get('warned_share'))} "
                          f"{f(e.get('usable_share'))} {'[%.2f, %.2f]' % tuple(ci) if ci else '-':14} "
                          f"{f(e['false_episodes_per_min'])}")


if __name__ == "__main__":
    main()
