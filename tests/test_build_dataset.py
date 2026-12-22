import math

import numpy as np
import pandas as pd

from preprocessing.build_dataset import H_M, LAT0, LON0, W_M, load_run, ring_arc, schedule_at


def to_latlon(x, y):
    return LAT0 + y / 110_540, LON0 + x / (111_320 * math.cos(math.radians(LAT0)))


def test_ring_arc_follows_perimeter():
    pts = [(100, 0, 100), (W_M, 50, W_M + 50), (W_M - 100, H_M, W_M + H_M + 100), (0, 30, 2 * W_M + H_M + 70)]
    for x, y, expected in pts:
        lat, lon = to_latlon(x, y)
        assert abs(ring_arc(np.array([lat]), np.array([lon]))[0] - expected) < 1.0


def test_schedule_at():
    assert schedule_at("0:100,12:50,22:20", 5) == 100
    assert schedule_at("0:100,12:50,22:20", 12) == 50
    assert schedule_at("0:100,12:50,22:20", 30) == 20


def test_load_run_windows_and_pdr(tmp_path):
    lat, lon = to_latlon(100, 0)            # region 0 of 4
    pkt = []
    for w in range(0, 8):
        for k in range(10):
            pkt.append((w * 1000 + k * 100, 1, lat, lon, 4, 3 if w < 5 else 1, 10.0, 12.0))
    pd.DataFrame(pkt, columns=["tx_ms", "sender", "lat", "lon", "n_expected", "n_received",
                               "lat_mean_ms", "lat_max_ms"]).to_csv(tmp_path / "pkt.csv", index=False)
    pd.DataFrame([(3500, 7, 255, 1, 40, 40), (4500, 7, 255, 0, 0, 0)],
                 columns=["time_ms", "imsi", "dst", "event", "cand_after_sensing", "cand_after_filter"]
                 ).to_csv(tmp_path / "resel.csv", index=False)
    pd.DataFrame([("veh1", 1, 7)], columns=["vehicle", "node", "imsi"]).to_csv(tmp_path / "map.csv", index=False)
    pd.DataFrame([("t", 1, "0:100", 8, 10, 20)],
                 columns=["run_id", "vehicles", "schedule", "sim_time_s", "bandwidth_MHz", "rri_ms"]
                 ).to_csv(tmp_path / "meta.csv", index=False)
    df = load_run(tmp_path, 4)
    # warm-up windows 0-2 and the final partial window 7 are dropped
    assert list(df["window"]) == [3, 4, 5, 6]
    assert set(df["client"]) == {"region0"}
    assert np.allclose(df["pdr"], [0.75, 0.75, 0.25, 0.25])
    assert np.allclose(df["tx_per_sender"], 10)
    # one reselection in window 3, a keep in window 4; sensing value carried forward afterwards
    assert list(df["resel_events"]) == [1, 0, 0, 0]
    assert np.allclose(df["cand_mean"], 0.5)      # 40 of the fixed pool of 80, not of the run maximum
