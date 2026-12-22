"""Randomised job list for dataset generation (stdlib only).

Every run starts with a light-load phase (CAM every 100 ms, 15-25 s), then one or two load episodes
(CAM every 50 or 20 ms, 6-15 s each) separated by light-load recovery phases of at least 8 s.
One run per vehicle count has only a moderate (50 ms) episode, so not every run reaches overload.

Output: one line per job: RUN_ID VEHICLES SCHEDULE PORT SIM_TIME SEED   (for dataset_queue.sh)
Usage:  python3 make_dataset_jobs.py --out jobs.txt [--seed 2026] [--per-count 6]
Dataset v2 (dataset_v2_jobs.txt): --seed 2027 --per-count 6 --gradual 6 --prefix v2_ --first-seed 201
"""
from __future__ import annotations

import argparse
import random

VEHICLES = [50, 75, 100, 125, 150]
SIM_TIME = 60


def schedule(rnd: random.Random, moderate_only: bool) -> str:
    t = rnd.randint(15, 25)
    parts = ["0:100"]
    episodes = 1 if moderate_only else rnd.choice([1, 2, 2])
    for _ in range(episodes):
        if t > SIM_TIME - 10:
            break
        iv = 50 if moderate_only else rnd.choice([50, 20, 20])
        dur = rnd.randint(6, 15)
        parts.append(f"{t}:{iv}")
        t += dur
        if t >= SIM_TIME:
            break
        parts.append(f"{t}:100")
        t += rnd.randint(8, 15)
    return ",".join(parts)


RAMP = [100, 80, 60, 50, 40, 30, 20]   # each value is a reservation period the simulator supports


def gradual_schedule(rnd: random.Random, moderate_only: bool) -> str:
    """One slow rise in load: 2-4 s per step, hold at the peak, then back to 100 ms."""
    t = rnd.randint(12, 18)
    parts = ["0:100"]
    peak = 50 if moderate_only else rnd.choice([30, 20, 20])
    for iv in RAMP[1:RAMP.index(peak) + 1]:
        parts.append(f"{t}:{iv}")
        t += rnd.randint(2, 4)
    t += rnd.randint(3, 6)
    if t < SIM_TIME - 5:
        parts.append(f"{t}:100")
    return ",".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--per-count", type=int, default=6)
    ap.add_argument("--gradual", type=int, default=0, help="extra runs per vehicle count with a gradual load rise")
    ap.add_argument("--prefix", default="ds")
    ap.add_argument("--first-seed", type=int, default=1, help="use seeds not used by earlier batches")
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    jobs = []
    k = 0
    for rep in range(a.per_count):
        for n in VEHICLES:
            k += 1
            sched = schedule(rnd, moderate_only=(rep == 0))
            jobs.append(f"{a.prefix}{k:03d}_n{n} {n} {sched} {4000 + 10 * k} {SIM_TIME} {k + a.first_seed - 1}")
    for rep in range(a.gradual):
        for n in VEHICLES:
            k += 1
            sched = gradual_schedule(rnd, moderate_only=(rep == 0))
            jobs.append(f"{a.prefix}g{k:03d}_n{n} {n} {sched} {4000 + 10 * k} {SIM_TIME} {k + a.first_seed - 1}")
    # heaviest first so the long runs start early and the queue drains evenly
    jobs.sort(key=lambda j: -int(j.split()[1]))
    with open(a.out, "w") as f:
        f.write("\n".join(jobs) + "\n")
    print(f"{len(jobs)} jobs -> {a.out}")


if __name__ == "__main__":
    main()
