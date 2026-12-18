"""Run every highway scenario headless via TraCI and check vehicle counts match the targets.

Usage:  python simulation/sumo/check_scenarios.py [--seed 1]
Writes: results/metrics/sumo_density_check.csv  (per-second vehicle count and mean speed)
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import traci
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCEN_DIR = ROOT / "simulation" / "scenarios" / "highway"
CFG = yaml.safe_load((ROOT / "configs" / "scenarios.yaml").read_text())


def run(name: str, seed: int) -> list[tuple[int, int, float]]:
    traci.start(["sumo", "-c", str(SCEN_DIR / f"{name}.sumocfg"), "--seed", str(seed), "--no-warnings", "true"])
    rows, steps_per_s = [], 10
    try:
        step = 0
        while traci.simulation.getTime() < CFG["duration_s"]:
            traci.simulationStep()
            step += 1
            if step % steps_per_s == 0:
                ids = traci.vehicle.getIDList()
                speed = sum(traci.vehicle.getSpeed(v) for v in ids) / len(ids) if ids else 0.0
                rows.append((int(traci.simulation.getTime()), len(ids), speed))
    finally:
        traci.close()
    return rows


def target_at(scen: dict, t: int) -> int:
    for ph in scen["phases"]:
        if t < ph["until_s"]:
            return ph["target_vehicles"]
    return scen["phases"][-1]["target_vehicles"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    seed = ap.parse_args().seed
    out = ROOT / "results" / "metrics" / "sumo_density_check.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "seed", "t_s", "vehicles", "target", "mean_speed_mps"])
        print(f"{'scenario':<10} {'target':>7} {'mean count (after warm-up)':>27} {'mean speed km/h':>16}")
        for name, scen in CFG["scenarios"].items():
            rows = run(name, seed)
            for t, n, v in rows:
                w.writerow([name, seed, t, n, target_at(scen, t), round(v, 2)])
            if len(scen["phases"]) == 1:
                steady = [(n, v) for t, n, v in rows if t >= CFG["warmup_s"]]
                mean_n = sum(n for n, _ in steady) / len(steady)
                mean_v = sum(v for _, v in steady) / len(steady) * 3.6
                print(f"{name:<10} {scen['phases'][0]['target_vehicles']:>7} {mean_n:>27.1f} {mean_v:>16.1f}")
            else:
                peak = max(n for _, n, _ in rows)
                print(f"{name:<10} {'20→150→20':>7} {'peak ' + str(peak):>27}")
    print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
