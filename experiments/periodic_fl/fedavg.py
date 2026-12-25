"""FedAvg for logistic regression against local-only and central training (docs/fl-plan.md).

Clients = traffic levels (the vehicle count of a run) or, for the easy case, road sections. Everything runs in one process; messages
are counted, not sent. Two steps, so that the test runs are only opened after the settings are fixed:

  python -m experiments.periodic_fl.fedavg select --train A.csv B.csv --horizon 3 --out results/fl_settings_h3.json
  python -m experiments.periodic_fl.fedavg score  --train A.csv B.csv --test C.csv --settings results/fl_settings_h3.json --out results/fl_h3.json
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from experiments.centralized_ml.shape_test import table
from experiments.centralized_ml.train_baseline import fit_prob, scores, threshold_for_far
from experiments.centralized_ml.varied_test import shape_folds
from preprocessing.build_dataset import FEATURES
from preprocessing.labeling import RUN_KEYS, sustained_onsets, usable_margin_s, warning_windows

LRS, PASSES, MAX_ROUNDS, BATCH, TOL = (0.01, 0.03, 0.1, 0.3), (1, 5), 200, 64, 0.002
BYTES = 4                                                    # one float32 per number sent


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


def shared_scale(parts):
    """Mean and standard deviation from each client's count, sum and sum of squares only."""
    n = sum(len(X) for X, _ in parts)
    mean = sum(X.sum(0) for X, _ in parts) / n
    std = np.sqrt(np.maximum(sum((X ** 2).sum(0) for X, _ in parts) / n - mean ** 2, 0))
    return mean, np.where(std > 1e-9, std, 1.0)


def fedavg(parts, lr, passes, rounds, seed=0, batch=BATCH, trigger=0.0, sent=None):
    """parts = [(X, y)] per client. Returns (mean, std, weights after every round); the last weight is the intercept.
    trigger > 0: a client sends only if its weights moved by at least this share since it last sent; otherwise the server reuses its
    last ones. sent = optional list that receives, per round, which clients sent."""
    mean, std = shared_scale(parts)
    data = [(np.c_[(X - mean) / std, np.ones(len(X))], y.astype(float)) for X, y in parts]
    n = np.array([len(y) for _, y in data]); share = n / n.sum()
    decay = np.full(data[0][0].shape[1], 1 / n.sum()); decay[-1] = 0          # scikit-learn's C = 1, intercept not penalised
    rng, w, out, last = np.random.default_rng(seed), np.zeros(len(decay)), [], [None] * len(data)
    for _ in range(rounds):
        new, sends = np.zeros_like(w), []
        for c, ((X, y), s) in enumerate(zip(data, share)):
            v = w.copy()
            for _ in range(passes):
                order = rng.permutation(len(y))
                for i in range(0, len(y), batch or len(y)):
                    b = order[i:i + (batch or len(y))]
                    v -= lr * (X[b].T @ (sigmoid(X[b] @ v) - y[b]) / len(b) + decay * v)
            sends.append(last[c] is None or np.linalg.norm(v - last[c]) >= trigger * np.linalg.norm(last[c]))
            if sends[-1]:
                last[c] = v
            new += s * last[c]
        w = new
        if sent is not None:
            sent.append(sends)
        out.append(w)
    return mean, std, np.array(out)


def predict(model, X, rnd=-1):
    mean, std, W = model
    return sigmoid((X - mean) / std @ W[rnd][:-1] + W[rnd][-1])


def client_of(meta: pd.DataFrame, split: str) -> np.ndarray:
    if split == "traffic":
        return meta["scenario"].str.extract(r"_n(\d+)$")[0].astype(int).to_numpy()
    return meta["client"].to_numpy()


def macro_ap(y, p, client, w=None):
    """PR-AUC averaged over clients; a client without positive (or negative) windows is left out."""
    out = []
    for c in np.unique(client):
        m = client == c
        if w is not None:
            m = m & (w > 0)
        if 0 < y[m].sum() < m.sum():
            out.append(average_precision_score(y[m], p[m], sample_weight=None if w is None else w[m]))
    return float(np.mean(out)) if out else np.nan


def parts_of(A, client, rows, ids):
    return [(A["X"][m], A["y"][m]) for m in (rows & (client == c) for c in ids)]


def load(paths, lookback, horizon):
    A = table(pd.concat([pd.read_csv(p) for p in paths], ignore_index=True), lookback, horizon)
    A["fold"] = A["meta"]["scenario"].map(shape_folds(A["meta"]["scenario"])).to_numpy()
    return A


# --- choosing the settings, training runs only ---------------------------------------------------------------------------------

def _cv_job(job):
    A, client, lr, passes, k = job
    with threadpool_limits(1):
        ids = np.unique(client)
        model = fedavg(parts_of(A, client, A["scored"] & (A["fold"] != k), ids), lr, passes, MAX_ROUNDS)
        val = A["scored"] & ~A["now"] & (A["fold"] == k)
        return lr, passes, k, np.array([predict(model, A["X"][val], r) for r in range(MAX_ROUNDS)], dtype=np.float32)


def select(A, split="traffic", workers=5):
    client = client_of(A["meta"], split)
    jobs = [(A, client, lr, e, k) for lr in LRS for e in PASSES for k in np.unique(A["fold"])]
    oof = {}
    with ProcessPoolExecutor(workers) as ex:
        for lr, e, k, P in ex.map(_cv_job, jobs):
            val = A["scored"] & ~A["now"] & (A["fold"] == k)
            oof.setdefault((lr, e), np.zeros((MAX_ROUNDS, len(val)), np.float32))[:, val] = P
    seen = A["scored"] & ~A["now"]
    curve = {s: [macro_ap(A["y"][seen], P[r][seen], client[seen]) for r in range(MAX_ROUNDS)] for s, P in oof.items()}
    lr, e = max(curve, key=lambda s: max(curve[s]))
    best = max(curve[lr, e])
    rounds = next(r for r, v in enumerate(curve[lr, e]) if v >= best - TOL) + 1
    return {"lr": lr, "passes": e, "rounds": rounds, "cv_pr_auc": curve[lr, e][rounds - 1], "cv_pr_auc_best": best,
            "grid_best": {f"lr{a}_passes{b}": [max(v), int(np.argmax(v)) + 1] for (a, b), v in curve.items()}}


# --- the setups ------------------------------------------------------------------------------------------------------------------

def fit_predict(setup, A, client, rows, X, X_client, s, seed=0):
    """Train on `rows` of A, predict X (rows of X belong to X_client)."""
    ids = np.unique(client)
    if setup == "federated":
        return predict(fedavg(parts_of(A, client, rows, ids), s["lr"], s["passes"], s["rounds"], seed), X)
    name = "xgboost" if setup == "central_xgboost" else "logistic"
    fit = lambda r, Z: fit_prob(name, np.vstack([A["X"][r], Z]), np.r_[A["y"][r], np.zeros(len(Z), int)],
                                np.arange(r.sum() + len(Z)) < r.sum(), np.arange(r.sum() + len(Z)) >= r.sum())
    if setup != "local":
        return fit(rows, X)
    out = np.zeros(len(X))
    for c in np.unique(X_client):
        out[X_client == c] = fit(rows & (client == c), X[X_client == c])
    return out


SETUPS = ("local", "federated", "central", "central_xgboost")


def _setup_job(job):
    setup, A, B, split, s, far = job
    with threadpool_limits(1):
        ca, cb, seen = client_of(A["meta"], split), client_of(B["meta"], split), A["scored"] & ~A["now"]
        if setup == "pdr_rule":
            oof, prob = A["low"], B["low"]
        else:
            oof = np.zeros(len(ca))
            for k in np.unique(A["fold"]):
                val = seen & (A["fold"] == k)
                oof[val] = fit_predict(setup, A, ca, A["scored"] & (A["fold"] != k), A["X"][val], ca[val], s)
            prob = fit_predict(setup, A, ca, A["scored"], B["X"], cb, s)
        limit = {c: threshold_for_far(oof[seen & (ca == c)], A["y"][seen & (ca == c)], far) for c in np.unique(ca)}
        return setup, prob, limit


def newcomer(A, B, s):
    ca, cb, sub = client_of(A["meta"], "traffic"), client_of(B["meta"], "traffic"), B["scored"] & ~B["now"]
    out = {}
    for c in np.unique(ca):
        m = sub & (cb == c); X, y = B["X"][m], B["y"][m]
        own = lambda k: average_precision_score(y, fit_predict("local", A, ca, A["scored"], X, np.full(len(X), k), s))
        others = [own(k) for k in np.unique(ca) if k != c]
        rest = [k for k in np.unique(ca) if k != c]
        fed = predict(fedavg(parts_of(A, ca, A["scored"], rest), s["lr"], s["passes"], s["rounds"]), X)
        out[str(c)] = {"federated_without_it": float(average_precision_score(y, fed)), "its_own_local": float(own(c)),
                       "others_local_mean": float(np.mean(others)), "others_local": [float(v) for v in others]}
    return out


def score(A, B, s, split, far, n_boot=2000, workers=5):
    assert not set(A["meta"]["scenario"]) & set(B["meta"]["scenario"]), "train and test share runs"
    with ProcessPoolExecutor(workers) as ex:
        done = list(ex.map(_setup_job, [(m, A, B, split, s, far) for m in ("pdr_rule", *SETUPS)]))
    out = {"split": split, "train_runs": int(A["meta"]["scenario"].nunique()), "far_budget": far, "settings": s,
           **evaluate(B, split, done, [("federated", "local"), ("federated", "central"), ("federated", "pdr_rule"), ("local", "central")], n_boot)}
    d, ca, client, sub, y = A["X"].shape[1], client_of(A["meta"], split), client_of(B["meta"], split), B["scored"] & ~B["now"], B["y"]
    out["bytes_up_per_client"] = {"scaling": (2 * d + 1) * BYTES, "per_round": (d + 1) * BYTES, "total": (2 * d + 1 + s["rounds"] * (d + 1)) * BYTES,
                                  "raw_table": len(A["df"]) // len(np.unique(ca)) * len(FEATURES) * BYTES}
    out["federated_seeds_0_to_4"] = [macro_ap(y[sub], fit_predict("federated", A, ca, A["scored"], B["X"][sub], None, s, seed), client[sub]) for seed in range(5)]
    if split == "traffic":
        out["newcomer"] = newcomer(A, B, s)
    return out


def evaluate(B, split, done, pairs, n_boot=2000):
    """done = [(name, score per row, {client: alarm limit})]; pairs = differences to report."""
    client, sub, y = client_of(B["meta"], split), B["scored"] & ~B["now"], B["y"]
    pos = {key: i for i, key in enumerate(B["meta"].itertuples(index=False, name=None))}
    groups = [(g["health"].to_numpy(), np.array([pos.get((*k, w), -1) for w in g["window"]]), k[1])
              for k, g in B["df"].groupby(RUN_KEYS, sort=False)]
    runs = np.array(sorted(set(B["meta"]["scenario"]))); idx = {r: i for i, r in enumerate(runs)}
    level = np.array([int(r.rsplit("_n", 1)[1]) for r in runs])
    row_run = B["meta"]["scenario"].map(idx).to_numpy()
    prob, res, hit = {}, {}, {}
    n_on = np.zeros(len(runs))
    for h, _, r in groups:
        n_on[idx[r]] += len(sustained_onsets(h))
    for name, p, limit in done:
        lim = np.array([limit[c] for c in client]); pred = (p >= lim).astype(int)
        prob[name], hit[name] = p, np.zeros(len(runs))
        for h, i, r in groups:
            a = np.where(i >= 0, pred[i], 0)
            hit[name][idx[r]] += sum(usable_margin_s(warning_windows(a, t, h)) > 0 for t in sustained_onsets(h))
        res[name] = {"pr_auc_mean": macro_ap(y[sub], p[sub], client[sub]), "usable_share": float(hit[name].sum() / n_on.sum()),
                     "false_alarm_rate": scores(y[sub], pred[sub], None)["false_alarm_rate"], "limits": {str(k): v for k, v in limit.items()},
                     "per_client": {str(c): scores(y[m], pred[m], p[m]) for c in np.unique(client) for m in [sub & (client == c)]}}
        if split == "traffic":
            for c in np.unique(client):
                res[name]["per_client"][str(c)] |= {"onsets": int(n_on[level == c].sum()), "usable": int(hit[name][level == c].sum())}
    rng = np.random.default_rng(0)
    boot = {n: [] for n in prob}; ub = {n: [] for n in prob}
    for _ in range(n_boot):
        w = np.zeros(len(runs))
        for lv in np.unique(level):
            np.add.at(w, rng.choice(np.flatnonzero(level == lv), (level == lv).sum()), 1)
        for n in prob:
            boot[n].append(macro_ap(y[sub], prob[n][sub], client[sub], w[row_run[sub]]))
            ub[n].append((hit[n] * w).sum() / (n_on * w).sum())
    ci = lambda v: [float(x) for x in np.nanpercentile(v, [2.5, 97.5])]
    for n in prob:
        res[n] |= {"pr_auc_ci95": ci(boot[n]), "usable_ci95": ci(ub[n])}
    diff = {}
    for a, b in pairs:
        diff[f"{a}_minus_{b}"] = {"pr_auc": res[a]["pr_auc_mean"] - res[b]["pr_auc_mean"], "pr_auc_ci95": ci(np.subtract(boot[a], boot[b])),
                                  "usable": res[a]["usable_share"] - res[b]["usable_share"], "usable_ci95": ci(np.subtract(ub[a], ub[b]))}
    return {"clients": [str(c) for c in np.unique(client)], "test_runs": len(runs), "onsets": int(n_on.sum()), "results": res, "differences": diff}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["select", "score"])
    ap.add_argument("--train", nargs="+", required=True); ap.add_argument("--test")
    ap.add_argument("--horizon", type=int, required=True)
    ap.add_argument("--split", choices=["traffic", "road"], default="traffic")
    ap.add_argument("--settings"); ap.add_argument("--far", type=float, default=0.10)
    ap.add_argument("--labels", default="configs/labels.yaml"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    lookback = yaml.safe_load(Path(a.labels).read_text())["prediction"]["lookback"]
    A = load(a.train, lookback, a.horizon)
    if a.step == "select":
        res = {"horizon": a.horizon, "split": a.split, **select(A, a.split)}
        print(json.dumps(res, indent=1))
    else:
        s = json.loads(Path(a.settings).read_text())
        assert s["horizon"] == a.horizon and s["split"] == a.split, "settings belong to another horizon or split"
        B = table(pd.read_csv(a.test), lookback, a.horizon)
        res = {"horizon": a.horizon, **score(A, B, {k: s[k] for k in ("lr", "passes", "rounds")}, a.split, a.far)}
        for n, r in res["results"].items():
            print(f"{n:16} PR-AUC {r['pr_auc_mean']:.3f} {np.round(r['pr_auc_ci95'], 3)} usable {r['usable_share']:.3f} "
                  f"{np.round(r['usable_ci95'], 2)} FAR {r['false_alarm_rate']:.3f}")
        for n, d in res["differences"].items():
            print(f"{n:26} PR-AUC {d['pr_auc']:+.3f} {np.round(d['pr_auc_ci95'], 3)} usable {d['usable']:+.3f} {np.round(d['usable_ci95'], 2)}")
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
