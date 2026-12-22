"""Turn ms-van3t dataset runs into the per-window table of docs/research-spec.md.

One row = (client = ring region, scenario = run id, seed, window). Every feature is computed from data inside
its own window only; labels are added afterwards (health now, future risk via labeling.make_windows).

Each run directory (written by simulation/network/msvan3t/dataset_run.sh) holds:
  pkt.csv    one line per scored CAM: tx_ms, sender, lat, lon, n_expected (neighbours within 150 m),
             n_received, lat_mean_ms, lat_max_ms (-1 if nobody received it)
  resel.csv  SPS keep / reselect decisions: time_ms, imsi, dst, event, cand_after_sensing, cand_after_filter
  map.csv    vehicle, node, imsi   (node id == MetricSupervisor sender id)
  meta.csv   run_id, vehicles, schedule, sim_time_s, bandwidth_MHz, rri_ms [, seed]

Usage:
  python -m preprocessing.build_dataset RUNS_DIR [RUNS_DIR ...] --out data/processed/dataset.csv
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from preprocessing.labeling import Thresholds, health_label

# Ring geometry: must match simulation/sumo/build_ring_msvan3t.py
LON0, LAT0 = 7.660, 45.060
W_M, H_M = 900.0, 100.0
PERIMETER = 2 * (W_M + H_M)

WARMUP_S = 3          # sidelink bearers start at 2 s; first full window after that
WINDOW_MS = 1000
CAND_POOL = 80        # candidate resources with nothing excluded (10 MHz, RRI 20 ms runs)

FEATURES = [
    "n_senders", "tx_per_sender", "neighbours_mean",            # load / density
    "occupancy", "cand_mean", "cand_min",                       # sensing view of the channel
    "resel_per_ue", "kept_frac", "resel_events",                # SPS (implicit) signaling
    "pdr", "latency_mean_ms", "latency_p95_ms",                 # current performance
]


def ring_arc(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Position along the ring perimeter in metres (0 .. PERIMETER), from the nearest rectangle side."""
    x = (lon - LON0) * 111_320 * math.cos(math.radians(LAT0))
    y = (lat - LAT0) * 110_540
    x = np.clip(x, 0, W_M)
    y = np.clip(y, 0, H_M)
    d = np.stack([y, W_M - x, H_M - y, x])          # distance to bottom, right, top, left side
    side = d.argmin(axis=0)
    arc = np.select([side == 0, side == 1, side == 2, side == 3],
                    [x, W_M + y, W_M + H_M + (W_M - x), 2 * W_M + H_M + (H_M - y)])
    return arc


def load_run(run_dir: Path, n_regions: int) -> pd.DataFrame:
    meta = pd.read_csv(run_dir / "meta.csv").iloc[0]
    sim_time_s = float(meta["sim_time_s"])
    pkt = pd.read_csv(run_dir / "pkt.csv")
    resel = pd.read_csv(run_dir / "resel.csv")
    vmap = pd.read_csv(run_dir / "map.csv")

    pkt["window"] = pkt["tx_ms"] // WINDOW_MS
    pkt["region"] = (ring_arc(pkt["lat"].to_numpy(), pkt["lon"].to_numpy()) // (PERIMETER / n_regions)).astype(int)
    pkt["region"] = pkt["region"].clip(0, n_regions - 1)
    # packets sent in the last 0.5 s are never scored: drop the final, partial window
    last_full = int(sim_time_s) - 2
    pkt = pkt[(pkt["window"] >= WARMUP_S) & (pkt["window"] <= last_full)]

    lat_ok = pkt["lat_mean_ms"] >= 0
    g = pkt.groupby(["region", "window"])
    out = pd.DataFrame({
        "n_tx": g.size(),
        "n_senders": g["sender"].nunique(),
        "neighbours_mean": g["n_expected"].mean(),
        "pdr": g["n_received"].sum() / g["n_expected"].sum(),
    })
    out["tx_per_sender"] = out["n_tx"] / out["n_senders"]
    lat = pkt[lat_ok].groupby(["region", "window"])["lat_mean_ms"]
    out["latency_mean_ms"] = lat.mean()
    out["latency_p95_ms"] = lat.quantile(0.95)

    # region of each UE in each window = where most of its packets were sent from
    ue_region = (pkt.groupby(["sender", "window"])["region"].agg(lambda r: r.mode().iloc[0])
                 .rename("region").reset_index())
    resel = resel.merge(vmap[["node", "imsi"]], on="imsi", how="left").rename(columns={"node": "sender"})
    resel["window"] = resel["time_ms"] // WINDOW_MS
    resel = resel.merge(ue_region, on=["sender", "window"], how="inner")
    cand_ref = int(meta.get("cand_pool", CAND_POOL))     # fixed, so no look-ahead over the run
    if resel["cand_after_sensing"].max() > cand_ref:
        raise ValueError(f"{run_dir}: more candidates than the pool size {cand_ref}; set cand_pool in meta.csv")
    dec = resel[resel["event"].isin([0, 1, 2])]
    rg = dec.groupby(["region", "window"])
    out["resel_events"] = rg["event"].apply(lambda e: int(e.isin([1, 2]).sum()))
    out["kept_frac"] = rg["event"].apply(lambda e: float((e == 0).mean()))
    sel = resel[resel["event"].isin([1, 2, 3])].groupby(["region", "window"])["cand_after_sensing"]
    out["cand_mean"] = sel.mean() / cand_ref
    out["cand_min"] = sel.min() / cand_ref
    out["occupancy"] = 1 - out["cand_mean"]
    out = out.reset_index()
    n_ue = ue_region.groupby(["region", "window"]).size().rename("n_ue").reset_index()
    out = out.merge(n_ue, on=["region", "window"], how="left")
    out["resel_per_ue"] = out["resel_events"].fillna(0) / out["n_ue"]
    out["resel_events"] = out["resel_events"].fillna(0)
    out = out.drop(columns="n_ue")
    # Sensing is only observed when a UE (re)selects. Carry the last observation forward within each region
    # (causal: uses past windows only); before the first observation assume an empty channel.
    out = out.sort_values(["region", "window"])
    out[["cand_mean", "cand_min"]] = out.groupby("region")[["cand_mean", "cand_min"]].ffill().fillna(1.0)
    out["occupancy"] = 1 - out["cand_mean"]
    out["kept_frac"] = out["kept_frac"].fillna(1.0)

    out.insert(0, "client", "region" + out["region"].astype(str))
    out.insert(1, "scenario", str(meta["run_id"]))
    out.insert(2, "seed", int(meta.get("seed", 1)) if "seed" in meta else 1)
    out["vehicles"] = int(meta["vehicles"])
    out["cam_interval_ms"] = [schedule_at(str(meta["schedule"]), w) for w in out["window"]]
    return out.drop(columns="region")


def schedule_at(schedule: str, t: float) -> int:
    """CAM interval in force at time t (for analysis only; NOT a model feature: the app knows it, the network may not)."""
    val = None
    for item in schedule.split(","):
        start, ms = item.split(":")
        if t >= float(start):
            val = int(ms)
    return val


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="run directories, or parents of run directories")
    ap.add_argument("--out", required=True)
    ap.add_argument("--regions", type=int, default=4)
    ap.add_argument("--labels", default="configs/labels.yaml")
    a = ap.parse_args()

    dirs = []
    for r in map(Path, a.runs):
        dirs += [r] if (r / "pkt.csv").exists() else sorted(p.parent for p in r.glob("*/pkt.csv"))
    df = pd.concat([load_run(d, a.regions) for d in dirs], ignore_index=True)
    th = yaml.safe_load(open(a.labels))["thresholds"]
    df["health"] = health_label(df, Thresholds(**th))
    df = df.sort_values(["scenario", "client", "window"]).reset_index(drop=True)
    lat_only = (df["latency_p95_ms"] > th["lat_bad_ms"]) & (df["pdr"] >= th["pdr_bad"])
    print(f"Degraded because of latency alone: {int(lat_only.sum())} of {int((df['health'] == 2).sum())}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out, index=False)
    print(f"{len(dirs)} runs -> {len(df)} rows -> {a.out}")
    print(df.groupby("scenario")["health"].value_counts().unstack(fill_value=0))


if __name__ == "__main__":
    main()
