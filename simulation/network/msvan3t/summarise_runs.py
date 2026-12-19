"""Summarise cv2x-nr-checks runs (pure stdlib; run where the logs are).

Usage: python3 summarise_runs.py RUN_DIR NAME[:vehicles[:bandwidth_MHz]] ... [--out summary.csv]
Each NAME expects RUN_DIR/NAME_cum.csv, NAME_resel.csv, NAME_cbr.csv (any may be missing).

Reselection events (from the SlResourceReselection trace): 0 kept, 1 reselected, 2 reselection found no
resources, 3 initial selection. "Load" is ms-van3t's NR busy-time metric (sum of others' airtime per window,
can exceed 1 — NOT a true CBR).
"""
from __future__ import annotations

import argparse
import csv
import os
from collections import defaultdict
from statistics import mean

WARMUP_MS = 5000  # ignore start-up (vehicles accelerating, first selections)


def read_cum(path):
    try:
        with open(path) as f:
            row = list(csv.DictReader(f))[-1]
        return float(row["avg_PRR"]), float(row["avg_latency_ms"])
    except (FileNotFoundError, IndexError, KeyError):
        return None, None


def read_resel(path):
    ev = defaultdict(int)
    cand = []
    ues = set()
    t_max = 0
    try:
        with open(path) as f:
            for r in csv.DictReader(f):
                t = int(r["time_ms"])
                t_max = max(t_max, t)
                if t < WARMUP_MS:
                    continue
                e = int(r["event"])
                ev[e] += 1
                ues.add(r["imsi"])
                if e in (1, 2):
                    cand.append(int(r["cand_after_sensing"]))
    except FileNotFoundError:
        return None
    dur_s = max((t_max - WARMUP_MS) / 1000.0, 1e-9)
    decisions = ev[0] + ev[1] + ev[2]
    return {
        "active_ues": len(ues),
        "resel_per_ue_s": (ev[1] + ev[2]) / max(len(ues), 1) / dur_s,
        "kept_frac": ev[0] / decisions if decisions else float("nan"),
        "no_resource_events": ev[2],
        "mean_cand_after_sensing": mean(cand) if cand else float("nan"),
        "min_cand_after_sensing": min(cand) if cand else float("nan"),
    }


def read_cams(path):
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("CAMS-SENT total="):
                    return int(line.split("total=")[1].split()[0])
    except FileNotFoundError:
        pass
    return None


def read_load(path):
    vals = []
    try:
        with open(path) as f:
            for r in csv.DictReader(f):
                if float(r["timestamp_ms"]) >= WARMUP_MS:
                    vals.append(float(r["CBR"]))
    except FileNotFoundError:
        return None
    return mean(vals) if vals else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("names", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--sim-time", type=float, default=20.0)
    a = ap.parse_args()
    rows = []
    for spec in a.names:
        parts = spec.split(":")
        name = parts[0]
        base = os.path.join(a.run_dir, name)
        prr, lat = read_cum(base + "_cum.csv")
        rs = read_resel(base + "_resel.csv") or {}
        load = read_load(base + "_cbr.csv")
        cams = read_cams(base + ".log")
        sim_s = a.sim_time
        rs["cams_per_ue_s"] = (cams / rs["active_ues"] / sim_s) if cams and rs.get("active_ues") else None
        rows.append({"run": name, "vehicles": parts[1] if len(parts) > 1 else "",
                     "bandwidth_MHz": parts[2] if len(parts) > 2 else "",
                     "PRR": prr, "latency_ms": lat, "load_metric": load, **rs})
    cols = ["run", "vehicles", "bandwidth_MHz", "PRR", "latency_ms", "load_metric", "active_ues", "cams_per_ue_s",
            "resel_per_ue_s", "kept_frac", "mean_cand_after_sensing", "min_cand_after_sensing", "no_resource_events"]

    def fmt(v):
        return f"{v:.3f}" if isinstance(v, float) else ("-" if v is None else str(v))

    print(" | ".join(cols))
    for r in rows:
        print(" | ".join(fmt(r.get(c)) for c in cols))
    if a.out:
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
