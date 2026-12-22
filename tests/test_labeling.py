import numpy as np
import pandas as pd

from preprocessing.labeling import DEGRADED, NORMAL, WARNING, Thresholds, health_label, lead_time, make_windows


def _run(pdr, client="A", seed=0):
    n = len(pdr)
    return pd.DataFrame({
        "client": client, "scenario": "s1", "seed": seed, "window": range(n),
        "pdr": pdr, "latency_p95_ms": [20.0] * n, "cbr": np.linspace(0.1, 0.9, n),
    })


def test_health_label():
    df = _run([0.99, 0.92, 0.80])
    assert health_label(df).tolist() == [NORMAL, WARNING, DEGRADED]


def test_health_label_can_ignore_latency():
    df = _run([0.95, 0.85, 0.70]).assign(latency_p95_ms=500.0)
    th = Thresholds(pdr_ok=0.90, pdr_bad=0.80, lat_ok_ms=None, lat_bad_ms=None)
    assert health_label(df, th).tolist() == [NORMAL, WARNING, DEGRADED]


def test_windows_do_not_leak_or_cross_runs():
    df = pd.concat([_run([0.99] * 6 + [0.5] * 2), _run([0.99] * 8, client="B")])
    df["health"] = health_label(df)
    X, y, meta = make_windows(df, ["cbr"], lookback=3, horizon=2)
    # 8 windows, lookback 3, horizon 2 -> t in 2..5 -> 4 samples per run
    assert len(y) == 8
    a = meta["client"] == "A"
    assert y[a.to_numpy()].tolist() == [0, 0, 1, 1]
    assert y[~a.to_numpy()].sum() == 0
    # last input window of each sample is t itself, never later
    assert (meta.groupby("client")["window"].max() == 5).all()


def test_lead_time():
    health = np.array([0, 0, 1, 1, 2, 2])
    pred = np.array([0, 1, 1, 1, 1, 1])
    assert lead_time(pred, health) == [3]
    assert lead_time(np.zeros(6, int), health) == [0]
