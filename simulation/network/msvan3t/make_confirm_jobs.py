"""Job list for the confirmation set: 30 gradual runs with load shapes used neither in v3 nor in the load-shape test.

Test only: never train or set alarm limits on these runs. Run id = cf_g<shape><nn>_n<vehicles>.
  1 random     random moves of 10-30 ms up or down, drifting to the peak
  2 creep      one big jump, a hold, then small slow steps to the peak
  3 double     a moderate hump, back to normal, then a second rise to the peak
  4 bursts     short bursts, each heavier, with normal load between them
  5 edge       long hold at a moderate load, then a short climb to the peak
  6 near_miss  two moderate humps (meant to stay below overload: tests false alarms)

Usage: python simulation/network/msvan3t/make_confirm_jobs.py > simulation/network/msvan3t/confirm_jobs.txt
"""
import random

VEHICLES = [50, 75, 100, 125, 150]
PEAK = {50: 20, 75: 20, 100: 20, 125: 30, 150: 30}      # as in make_shape_jobs.py
MODERATE = {50: 40, 75: 50, 100: 60, 125: 70, 150: 70}


def shape(kind, n, rng):
    p, m, r = PEAK[n], MODERATE[n], rng.randint
    if kind == 1:
        plan, v = [], 100
        while v > p and len(plan) < 12:
            v = max(p, min(90, v + rng.choice([-30, -20, -20, -10, 10, 20])))
            if not plan or v != plan[-1][0]:
                plan.append((v, r(2, 4)))
        if plan[-1][0] != p:
            plan.append((p, 0))
        plan[-1] = (p, r(6, 9))
    elif kind == 2:
        plan = [(m, r(5, 7))] + [(v, r(3, 4)) for v in range(m - 10, p, -10)] + [(p, r(6, 8))]
    elif kind == 3:
        plan = [(m + 10, 3), (m, r(4, 6)), (100, r(6, 8)), (m, 3), (p + 10, r(2, 3)), (p, r(6, 8))]
    elif kind == 4:
        plan = [(m, 3), (100, r(3, 4)), (m - 10, 3), (100, r(3, 4)), (p + 10, 4), (100, r(4, 5)), (p, r(5, 7))]
    elif kind == 5:
        plan = [(m, r(15, 18)), (p + 10, r(2, 3)), (p, r(7, 9))]
    else:
        plan = [(m + 10, 3), (m, r(8, 10)), (100, r(5, 7)), (m + 10, 3), (m, r(8, 10))]
    t, out = r(9, 13), [(0, 100)]
    for v, hold in plan:
        if v != out[-1][1]:
            out.append((t, v))
        t += hold
    return out + [(t, 100)]


jobs = []
for kind in range(1, 7):
    for i, n in enumerate(VEHICLES, 1):
        k = (kind - 1) * 5 + i
        s = shape(kind, n, random.Random(2000 + k))
        assert all(b[0] > a[0] and b[1] != a[1] for a, b in zip(s, s[1:])) and s[-1][0] <= 54, (kind, n, s)
        jobs.append((n, f"cf_g{kind}{i:02d}_n{n} {n} {','.join(f'{t}:{v}' for t, v in s)} {5200 + 10 * k} 60 {400 + k} spread 1000"))
for _, j in sorted(jobs, key=lambda x: -x[0]):
    print(j)
