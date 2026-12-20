"""Randomised job list for dataset generation (stdlib only).

Every run starts with a light-load phase (CAM every 100 ms, 15-25 s), then one or two load episodes
(CAM every 50 or 20 ms, 6-15 s each) separated by light-load recovery phases of at least 8 s.
One run per vehicle count has only a moderate (50 ms) episode, so not every run reaches overload.

Output: one line per job: RUN_ID VEHICLES SCHEDULE PORT SIM_TIME SEED   (for dataset_queue.sh)
Usage:  python3 make_dataset_jobs.py --out jobs.txt [--seed 2026] [--per-count 6]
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--per-count", type=int, default=6)
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    jobs = []
    k = 0
    for rep in range(a.per_count):
        for n in VEHICLES:
            k += 1
            sched = schedule(rnd, moderate_only=(rep == 0))
            jobs.append(f"ds{k:03d}_n{n} {n} {sched} {4000 + 10 * k} {SIM_TIME} {k}")
    # heaviest first so the long runs start early and the queue drains evenly
    jobs.sort(key=lambda j: -int(j.split()[1]))
    with open(a.out, "w") as f:
        f.write("\n".join(jobs) + "\n")
    print(f"{len(jobs)} jobs -> {a.out}")


if __name__ == "__main__":
    main()
