"""Varied-training check: train on v3 plus five load shapes, score the sixth, for each shape (docs/decisions.md,
"Varied-training check: plan"). Exploratory: the shape runs were already seen in the load-shape test.

Usage:
  python -m experiments.centralized_ml.varied_test data/processed/dataset_v3.csv data/processed/dataset_shapes.csv --horizon 3 --out results/varied_test_h3.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from experiments.centralized_ml.shape_test import SHAPES, paired_diff_ci, shape_of, table
from experiments.centralized_ml.train_baseline import assign_folds, event_scores, fit_prob, scores, threshold_for_far
from preprocessing.labeling import RUN_KEYS, sustained_onsets, usable_margin_s, warning_windows

MODELS = ("logistic", "xgboost")


def shape_folds(scenarios) -> dict[str, int]:
    """v3 runs keep their usual folds; every load shape goes whole into one fold."""
    runs = sorted(set(scenarios))
    base = assign_folds(pd.Series([r for r in runs if shape_of(r) == "other"]))
    order = {s: i for i, s in enumerate(sorted({shape_of(r) for r in runs} - {"other"}))}
    return {r: base[r] if r in base else order[shape_of(r)] for r in runs}


def fit_and_limit(A: dict, X_test: np.ndarray, low_test: np.ndarray, folds: np.ndarray, far: float) -> dict:
    """{name: (score on test rows, alarm limit from out-of-fold training rows)}"""
    tr = A["scored"]
    seen = tr & ~A["now"]
    out = {"pdr_rule": (low_test, threshold_for_far(A["low"][seen], A["y"][seen], far))}
    for name in MODELS:
        oof = np.zeros(len(A["y"]))
        for k in np.unique(folds):
            val = seen & (folds == k)
            oof[val] = fit_prob(name, A["X"], A["y"], tr & (folds != k), val)
        X = np.vstack([A["X"][tr], X_test])
        is_tr = np.arange(len(X)) < tr.sum()
        y = np.concatenate([A["y"][tr], np.zeros(len(X_test), int)])
        out[name] = (fit_prob(name, X, y, is_tr, ~is_tr), threshold_for_far(oof[seen], A["y"][seen], far))
    return out


def run_varied(v3: pd.DataFrame, shapes: pd.DataFrame, lookback: int, horizon: int, far: float) -> dict:
    assert not set(v3["scenario"]) & set(shapes["scenario"]), "datasets share runs"
    B = table(shapes, lookback, horizon)
    row_shape = B["meta"]["scenario"].map(shape_of).to_numpy()
    names = ("pdr_rule", *MODELS)
    prob = {f"{n}_{s}": np.full(len(row_shape), np.nan) for s in ("v3", "varied") for n in names}
    pred = {k: np.zeros(len(row_shape), int) for k in prob}
    limits = {}

    def fill(kind, train, rows, label):
        A = table(train, lookback, horizon)
        folds = A["meta"]["scenario"].map(shape_folds(A["meta"]["scenario"])).to_numpy()
        for n, (p, lim) in fit_and_limit(A, B["X"][rows], B["low"][rows], folds, far).items():
            prob[f"{n}_{kind}"][rows], pred[f"{n}_{kind}"][rows] = p, p >= lim
            limits.setdefault(label, {})[n] = lim

    fill("v3", v3, np.ones(len(row_shape), bool), "v3_only")
    for s in SHAPES.values():
        train = pd.concat([v3, shapes[shapes["scenario"].map(shape_of) != s]], ignore_index=True)
        fill("varied", train, row_shape == s, f"held_out_{s}")

    pos = {key: i for i, key in enumerate(B["meta"].itertuples(index=False, name=None))}
    groups = [(g["health"].to_numpy(), np.array([pos.get((*k, w), -1) for w in g["window"]]), k[1])
              for k, g in B["df"].groupby(RUN_KEYS, sort=False)]
    res = {"lookback": lookback, "horizon": horizon, "far_budget": far, "limits": limits, "results": {}}
    for part in ["all", *SHAPES.values()]:
        sub = B["scored"] & ~B["now"] & ((row_shape == part) | (part == "all"))
        sel = [g for g in groups if part in ("all", shape_of(g[2]))]
        out, usable = {}, {}
        for n in prob:
            ev = [(h, np.where(i >= 0, pred[n][i], 0)) for h, i, _ in sel]
            out[n] = {"not_yet_degraded": scores(B["y"][sub], pred[n][sub], prob[n][sub]),
                      "onset_events": event_scores(ev, horizon, [r for *_, r in sel])}
            usable[n] = {}
            for (h, p), (*_, r) in zip(ev, sel):
                usable[n].setdefault(r, []).extend(usable_margin_s(warning_windows(p, t, h)) > 0 for t in sustained_onsets(h))
        if part == "all":
            for m in MODELS:
                out[f"{m}_varied"]["minus_v3_only_ci95"] = paired_diff_ci(usable[f"{m}_varied"], usable[f"{m}_v3"])
                out[f"{m}_varied"]["minus_rule_ci95"] = paired_diff_ci(usable[f"{m}_varied"], usable["pdr_rule_varied"])
        res["results"][part] = out
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("v3"); ap.add_argument("shapes")
    ap.add_argument("--labels", default="configs/labels.yaml")
    ap.add_argument("--horizon", type=int, required=True)
    ap.add_argument("--far", type=float, default=0.10)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    lookback = yaml.safe_load(Path(a.labels).read_text())["prediction"]["lookback"]
    res = run_varied(pd.read_csv(a.v3), pd.read_csv(a.shapes), lookback, a.horizon, a.far)
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    s = lambda v: "-" if v is None else f"{v:.3f}"
    for part, models in res["results"].items():
        for n, m in models.items():
            e, o = m["onset_events"], m["not_yet_degraded"]
            ci = {k: [round(x, 3) for x in v] for k, v in {**m, "ci": e.get("usable_share_ci95")}.items() if k.endswith(("ci", "ci95")) and v}
            print(f"{part:9}{n:16} onsets {e['onsets']:3d} usable {s(e.get('usable_share'))} prauc {s(o['pr_auc'])} "
                  f"FAR {s(o['false_alarm_rate'])} falseEp/min {s(e['false_episodes_per_min'])} {ci if part == 'all' else ''}")


if __name__ == "__main__":
    main()
