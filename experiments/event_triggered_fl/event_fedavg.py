"""Event-triggered FedAvg: a client sends its weights only when they moved enough (docs/fl-plan.md, sections 6 and 11).

Compared with normal FedAvg (same settings) and with normal FedAvg stopped early at the same number of uploads.

  python -m experiments.event_triggered_fl.event_fedavg select --train A.csv B.csv --settings results/fl_settings_h3.json --out results/fl_event_settings_h3.json
  python -m experiments.event_triggered_fl.event_fedavg score  --train A.csv B.csv --test C.csv --settings results/fl_event_settings_h3.json --out results/fl_event_h3.json
"""
from __future__ import annotations

import argparse
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from threadpoolctl import threadpool_limits

from experiments.centralized_ml.shape_test import table
from experiments.centralized_ml.train_baseline import threshold_for_far
from experiments.periodic_fl.fedavg import BYTES, client_of, evaluate, fedavg, load, macro_ap, parts_of, predict

TRIGGERS, SLACK = (0.0, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5), 0.005


def train(A, rows, s, trigger=0.0, rounds=None, seed=0):
    ca, sent = client_of(A["meta"], "traffic"), []
    model = fedavg(parts_of(A, ca, rows, np.unique(ca)), s["lr"], s["passes"], rounds or s["rounds"], seed, trigger=trigger, sent=sent)
    return model, np.array(sent)


def _fold_job(job):
    """Held-out training predictions of one fold for one variant (trigger, rounds)."""
    A, s, trigger, rounds, k = job
    with threadpool_limits(1):
        model, sent = train(A, A["scored"] & (A["fold"] != k), s, trigger, rounds)
        val = A["scored"] & ~A["now"] & (A["fold"] == k)
        return trigger, rounds, k, predict(model, A["X"][val]), int(sent.sum())


def out_of_fold(A, s, variants, workers=5):
    oof, ups = {v: np.zeros(len(A["y"])) for v in variants}, dict.fromkeys(variants, 0)
    with ProcessPoolExecutor(workers) as ex:
        for t, r, k, p, n in ex.map(_fold_job, [(A, s, *v, k) for v in variants for k in np.unique(A["fold"])]):
            oof[t, r][A["scored"] & ~A["now"] & (A["fold"] == k)] = p
            ups[t, r] += n
    return oof, ups


def select(A, s):
    ca, seen = client_of(A["meta"], "traffic"), A["scored"] & ~A["now"]
    oof, ups = out_of_fold(A, s, [(t, s["rounds"]) for t in TRIGGERS])
    grid = {t: {"cv_pr_auc": macro_ap(A["y"][seen], oof[t, r][seen], ca[seen]), "uploads_share": ups[t, r] / ups[0.0, r]} for t, r in oof}
    ok = [t for t in TRIGGERS[1:] if grid[t]["cv_pr_auc"] >= grid[0.0]["cv_pr_auc"] - SLACK]
    best = min(ok, key=lambda t: grid[t]["uploads_share"]) if ok else TRIGGERS[1]
    return {**s, "trigger": best, "any_qualified": bool(ok), "grid": {str(t): g for t, g in grid.items()}}


def score(A, B, s, far):
    assert not set(A["meta"]["scenario"]) & set(B["meta"]["scenario"]), "train and test share runs"
    ca, seen = client_of(A["meta"], "traffic"), A["scored"] & ~A["now"]
    clients, n = np.unique(ca), s["rounds"]
    event, sent = train(A, A["scored"], s, s["trigger"])
    early = math.ceil(sent.sum() / len(clients))
    models = {"federated": ((0.0, n), train(A, A["scored"], s)[0]), "event_triggered": ((s["trigger"], n), event),
              "same_uploads": ((0.0, early), train(A, A["scored"], s, rounds=early)[0])}
    oof, _ = out_of_fold(A, s, list(dict.fromkeys(v for v, _ in models.values())))
    done = [(name, predict(m, B["X"]), {c: threshold_for_far(oof[v][seen & (ca == c)], A["y"][seen & (ca == c)], far) for c in clients})
            for name, (v, m) in models.items()]
    d, up = A["X"].shape[1] + 1, sent.sum(0)
    total = lambda sends, rounds: int((2 * d - 1 + sends * d + (rounds - sends)) * BYTES)
    seeds = []
    cb, sub = client_of(B["meta"], "traffic"), B["scored"] & ~B["now"]
    for seed in range(5):
        a, b = train(A, A["scored"], s, s["trigger"], seed=seed), train(A, A["scored"], s, seed=seed)
        f = lambda m: macro_ap(B["y"][sub], predict(m, B["X"][sub]), cb[sub])
        seeds.append({"event_triggered": f(a[0]), "federated": f(b[0]), "uploads_saved": 1 - a[1].mean()})
    return {"settings": s, **evaluate(B, "traffic", done, [("event_triggered", "federated"), ("event_triggered", "same_uploads"), ("same_uploads", "federated")]),
            "uploads": {"federated": n * len(clients), "event_triggered": int(sent.sum()), "same_uploads_rounds": early, "saved": 1 - float(sent.mean()),
                        "per_client": {str(c): int(u) for c, u in zip(clients, up)}, "per_round": sent.sum(1).tolist(),
                        "bytes_up_per_client": {"federated": total(n, n), "event_triggered_mean": float(np.mean([total(int(u), n) for u in up]))}},
            "seeds_0_to_4": seeds}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["select", "score"])
    ap.add_argument("--train", nargs="+", required=True); ap.add_argument("--test")
    ap.add_argument("--settings", required=True); ap.add_argument("--far", type=float, default=0.10)
    ap.add_argument("--labels", default="configs/labels.yaml"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    s = json.loads(Path(a.settings).read_text()); h = s["horizon"]
    assert s.get("split", "traffic") == "traffic"
    lookback = yaml.safe_load(Path(a.labels).read_text())["prediction"]["lookback"]
    A = load(a.train, lookback, h)
    if a.step == "select":
        res = {"horizon": h, **select(A, {k: s[k] for k in ("lr", "passes", "rounds")})}
        print(json.dumps(res, indent=1))
    else:
        res = {"horizon": h, **score(A, table(pd.read_csv(a.test), lookback, h), {k: s[k] for k in ("lr", "passes", "rounds", "trigger")}, a.far)}
        for n, r in res["results"].items():
            print(f"{n:16} PR-AUC {r['pr_auc_mean']:.3f} {np.round(r['pr_auc_ci95'], 3)} usable {r['usable_share']:.3f} FAR {r['false_alarm_rate']:.3f}")
        for n, d in res["differences"].items():
            print(f"{n:36} PR-AUC {d['pr_auc']:+.4f} {np.round(d['pr_auc_ci95'], 4)} usable {d['usable']:+.3f} {np.round(d['usable_ci95'], 2)}")
        print(json.dumps(res["uploads"])); print(json.dumps(res["seeds_0_to_4"]))
    Path(a.out).write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
