"""Load-shape test: train on one dataset, set alarm limits on it, score on another (docs/decisions.md, "Load-shape test: plan").

Same models, features, labels and metrics as train_baseline.py. The test set is used for nothing but scoring.
Limits come from out-of-fold predictions on the training set (its usual folds), as in train_baseline.

Usage:
  python -m experiments.centralized_ml.shape_test data/processed/dataset_v3.csv data/processed/dataset_shapes.csv --horizon 3 --out results/shape_test_h3.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from experiments.centralized_ml.train_baseline import assign_folds, event_scores, fit_prob, scores, threshold_for_far
from preprocessing.build_dataset import FEATURES
from preprocessing.labeling import DEGRADED, RUN_KEYS, make_windows, sustained_onsets, usable_margin_s, warning_windows

SHAPES = {"1": "fast", "2": "slow", "3": "wobble", "4": "stop", "5": "plateau", "6": "triangle"}
CONFIRM = {"1": "random", "2": "creep", "3": "double", "4": "bursts", "5": "edge", "6": "near_miss"}   # make_confirm_jobs.py


def shape_of(scenario: str) -> str:
    m = re.match(r"(sh|cf)_g(\d)\d\d_n\d+$", scenario)
    return (SHAPES if m.group(1) == "sh" else CONFIRM)[m.group(2)] if m else "other"


def table(df, lookback, horizon):
    """Inputs for every window with enough history; `scored` marks rows whose horizon lies inside the run."""
    df = df.sort_values([*RUN_KEYS, "window"]).reset_index(drop=True)
    X, _, meta = make_windows(df, FEATURES, lookback=lookback, horizon=0)
    _, y, meta_s = make_windows(df, FEATURES, lookback=lookback, horizon=horizon)
    lab = meta.merge(meta_s.assign(y=y), on=[*RUN_KEYS, "window"], how="left")["y"]
    cur = meta.merge(df[[*RUN_KEYS, "window", "health", "pdr"]], on=[*RUN_KEYS, "window"])
    return dict(df=df, X=X.reshape(len(X), -1), y=lab.fillna(0).astype(int).to_numpy(), scored=lab.notna().to_numpy(),
                now=cur["health"].to_numpy() == DEGRADED, low=1 - cur["pdr"].to_numpy(), meta=meta)


def paired_diff_ci(a: dict, b: dict, n_boot=2000, seed=0):
    """95 % interval for usable share a - b, resampling runs; a, b = {run: [usable per onset]} over the same onsets."""
    n = np.array([len(a[r]) for r in a]); d = np.array([sum(a[r]) - sum(b[r]) for r in a])
    pick = np.random.default_rng(seed).integers(0, len(n), (n_boot, len(n)))
    t = n[pick].sum(1)
    return [float(v) for v in np.percentile(d[pick].sum(1)[t > 0] / t[t > 0], [2.5, 97.5])]


def run_test(train: pd.DataFrame, test: pd.DataFrame, lookback: int, horizon: int, far: float) -> dict:
    assert not set(train["scenario"]) & set(test["scenario"]), "train and test share runs"
    A, B = table(train, lookback, horizon), table(test, lookback, horizon)
    folds = A["meta"]["scenario"].map(assign_folds(A["meta"]["scenario"])).to_numpy()
    tr, seen = A["scored"], A["scored"] & ~A["now"]
    prob, limit = {"pdr_rule": B["low"]}, {"pdr_rule": threshold_for_far(A["low"][seen], A["y"][seen], far)}
    for name in ("logistic", "xgboost"):
        oof = np.zeros(len(A["y"]))
        for k in np.unique(folds):
            val = seen & (folds == k)
            oof[val] = fit_prob(name, A["X"], A["y"], tr & (folds != k), val)
        limit[name] = threshold_for_far(oof[seen], A["y"][seen], far)
        X, y = np.vstack([A["X"], B["X"]]), np.concatenate([A["y"], B["y"]])
        tr2, te2 = np.concatenate([tr, np.zeros(len(B["y"]), bool)]), np.concatenate([np.zeros(len(tr), bool), np.ones(len(B["y"]), bool)])
        prob[name] = fit_prob(name, X, y, tr2, te2)

    pos = {key: i for i, key in enumerate(B["meta"].itertuples(index=False, name=None))}
    groups = [(g["health"].to_numpy(), np.array([pos.get((*k, w), -1) for w in g["window"]]), k[1])
              for k, g in B["df"].groupby(RUN_KEYS, sort=False)]
    row_shape = B["meta"]["scenario"].map(shape_of).to_numpy()
    res = {"lookback": lookback, "horizon": horizon, "far_budget": far, "train_runs": int(train["scenario"].nunique()),
           "test_runs": int(test["scenario"].nunique()), "limits": limit, "results": {}}
    for part in ["all", "all_but_stop", *sorted(set(row_shape))]:
        ok = lambda s: part == "all" or (s != "stop" if part == "all_but_stop" else s == part)
        keep = B["scored"] & np.array([ok(s) for s in row_shape])
        sub, sel = keep & ~B["now"], [g for g in groups if ok(shape_of(g[2]))]
        out, usable = {}, {}
        for name, p in prob.items():
            pred = (p >= limit[name]).astype(int)
            ev = [(h, np.where(i >= 0, pred[i], 0)) for h, i, _ in sel]
            out[name] = {"not_yet_degraded": scores(B["y"][sub], pred[sub], p[sub]),
                         "onset_events": event_scores(ev, horizon, [r for *_, r in sel])}
            usable[name] = {}
            for (h, pr), (*_, r) in zip(ev, sel):
                usable[name].setdefault(r, []).extend(usable_margin_s(warning_windows(pr, t, h)) > 0 for t in sustained_onsets(h))
        if out["pdr_rule"]["onset_events"]["onsets"]:
            for name in ("logistic", "xgboost"):
                out[name]["usable_minus_rule_ci95"] = paired_diff_ci(usable[name], usable["pdr_rule"])
        res["results"][part] = out
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("train"); ap.add_argument("test")
    ap.add_argument("--labels", default="configs/labels.yaml")
    ap.add_argument("--horizon", type=int, required=True)
    ap.add_argument("--far", type=float, default=0.10)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.labels).read_text())["prediction"]
    res = run_test(pd.read_csv(a.train), pd.read_csv(a.test), cfg["lookback"], a.horizon, a.far)
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    for part, models in res["results"].items():
        for n, m in models.items():
            e, o = m["onset_events"], m["not_yet_degraded"]; ci = e.get("usable_share_ci95"); d = m.get("usable_minus_rule_ci95")
            s = lambda v: "-" if v is None else f"{v:.3f}"
            print(f"{part:13}{n:9} onsets {e['onsets']:3d} usable {s(e.get('usable_share'))} {[round(x, 2) for x in ci] if ci else '-'}"
                  f" minus rule {[round(x, 2) for x in d] if d else '-'} prauc {s(o['pr_auc'])} FAR {s(o['false_alarm_rate'])}"
                  f" falseEp/min {s(e['false_episodes_per_min'])} median s {e.get('median_usable_s_warned_only')}")


if __name__ == "__main__":
    main()
