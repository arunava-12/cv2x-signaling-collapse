"""Short calm-traffic test at 75 vehicles: is sending faster than every 100 ms worth having? (docs/mitigation-plan.md, section 12)

Usage: python -m mitigation.calm_check RUNS_DIR --out results/mitigation_calm.json      run ids: calm_i<interval>_s<seed>
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pandas as pd

from mitigation.pilot2_check import MAX_CALM_BLACKOUT, MIN_FRESH_COST

FIRST_S, LAST_S, SEEDS, INTERVALS = 5, 28, (595, 596, 597, 598), (100, 60, 50)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows, groups = [], {}
    for i in INTERVALS:
        for s in SEEDS:
            p = Path(a.runs).expanduser() / f"calm_i{i}_s{s}"
            log, meta = (p / "log.txt").read_text(), pd.read_csv(p / "meta.csv").iloc[0]
            assert "CAMS-SENT" in log and meta.schedule == f"0:{i}" and meta.seed == s and meta.vehicles == 75, p
            assert pd.read_csv(p / "rlc.csv").new_rejected.sum() == 0, p
            g = dict(re.findall(r"GROUP,veh(\d+),(\d)", log))
            assert groups.setdefault(s, g) == g, "groups differ within a seed"
            d = pd.read_csv(p / "pkt.csv")
            d = d[(d.tx_ms // 1000).between(FIRST_S, LAST_S)]
            rate = d[d.sender.astype(str).map(g) == "0"].groupby("sender").size().mean() / (LAST_S - FIRST_S + 1)
            assert abs(rate * i / 1000 - 1) < 0.03, (p, rate)
            x = pd.read_csv(p / "gap.csv")
            x = x[x["second"].between(FIRST_S, LAST_S)].sum()
            rows.append({"interval": i, "seed": s, "pdr": d.n_received.sum() / d.n_expected.sum(), "pairs": int(x.pairs_ctrl + x.pairs_other),
                         "fresh": int(x.fresh100_ctrl + x.fresh100_other), "blackout": int(x.blackout_ctrl + x.blackout_other)})
    d = pd.DataFrame(rows)
    d["fresh_share"], d["blackout_share"] = d.fresh / d.pairs, d.blackout / d.pairs
    t = d.groupby("interval")[["pairs", "fresh", "blackout"]].sum()
    f, b = t.fresh / t.pairs, t.blackout / t.pairs
    out = {"runs": d.to_dict("records"), "decision": {str(i): {
        "fresh_gain": f[i] - f[100], "blackout_extra": b[i] - b[100],
        "worth_having": bool(f[i] - f[100] >= MIN_FRESH_COST and b[i] - b[100] <= MAX_CALM_BLACKOUT)} for i in INTERVALS[1:]}}
    Path(a.out).write_text(json.dumps(out, indent=2) + "\n")
    print(d.round(4).to_string(index=False)); print(f.round(4).to_dict(), b.round(4).to_dict()); print(json.dumps(out["decision"], indent=1))


if __name__ == "__main__":
    main()
