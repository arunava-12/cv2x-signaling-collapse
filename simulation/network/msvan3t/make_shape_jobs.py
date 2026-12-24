"""Job list for the load-shape test set: 30 gradual runs whose ramps differ from the dataset v2/v3 ramps.

Test only: never train or set alarm limits on these runs. Run id = sh_g<shape><nn>_n<vehicles>.
  1 fast      few large steps, 1-2 s each
  2 slow      every 10 ms step, 3-4 s each
  3 wobble    load rises overall but falls back between steps
  4 stop      rises to a moderate load, stays there, returns (meant to stay below overload: tests false alarms)
  5 plateau   long holds, then a late rise to the peak
  6 triangle  rises and also falls in steps

Usage: python simulation/network/msvan3t/make_shape_jobs.py > simulation/network/msvan3t/shape_jobs.txt
"""
import random

VEHICLES = [50, 75, 100, 125, 150]
PEAK = {50: 20, 75: 20, 100: 20, 125: 30, 150: 30}      # one step milder for the dense runs, where 30 ms already overloads
STOP = {50: 40, 75: 50, 100: 60, 125: 70, 150: 70}      # milder than the mildest v3 peak that caused losses


def steps(rng, start, values, lo, hi):
    out, t = [(0, 100)], start
    for v in values:
        out.append((t, v)); t += rng.randint(lo, hi)
    return out, t


def shape(kind, n, rng):
    p = PEAK[n]
    if kind == 1:
        s, t = steps(rng, rng.randint(14, 24), [60, 30] if p == 20 else [70, 40], 1, 2)
        s.append((t, p)); return s + [(t + rng.randint(7, 10), 100)]
    if kind == 2:
        s, t = steps(rng, rng.randint(8, 10), list(range(90, p, -10)), 3, 4)
        s.append((t, p)); return s + [(t + rng.randint(6, 8), 100)]
    if kind == 3:
        s, t = steps(rng, rng.randint(9, 13), [60, 80, 50, 70, 40, 60] + ([30] if p == 20 else []), 2, 4)
        s.append((t, p)); return s + [(t + rng.randint(6, 9), 100)]
    if kind == 4:
        s, t = steps(rng, rng.randint(10, 16), [v for v in (90, 80, 70, 60, 50) if v > STOP[n]], 2, 4)
        s.append((t, STOP[n])); return s + [(t + rng.randint(15, 20), 100)]
    if kind == 5:
        s, t = steps(rng, rng.randint(8, 11), [70, 50], 9, 11)
        s += [(t, 40)]; t += 2
        if p == 20: s.append((t, 30)); t += 2
        s.append((t, p)); return s + [(t + rng.randint(7, 10), 100)]
    s, t = steps(rng, rng.randint(9, 13), [70, 50] + ([30] if p == 20 else [40]) + [p], 4, 5)
    for v in ([30] if p == 20 else [40]) + [50, 70]:
        s.append((t, v)); t += rng.randint(3, 4)
    return s + [(t, 100)]


jobs = []
for kind in range(1, 7):
    for i, n in enumerate(VEHICLES, 1):
        k = (kind - 1) * 5 + i
        s = shape(kind, n, random.Random(1000 + k))
        assert all(b[0] > a[0] for a, b in zip(s, s[1:])) and s[-1][0] <= 54, (kind, n, s)
        jobs.append((n, f"sh_g{kind}{i:02d}_n{n} {n} {','.join(f'{t}:{v}' for t, v in s)} {4600 + 10 * k} 60 {300 + k} spread 1000"))
for _, j in sorted(jobs, key=lambda x: -x[0]):   # largest first, so no long run is left for the end
    print(j)
