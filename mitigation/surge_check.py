"""Can the strongest possible surge cause breakdowns at 75 vehicles with a 60 ms calm rate? (docs/mitigation-plan.md, section 12)

Usage: python -m mitigation.surge_check RUNS_DIR --out results/mitigation_surge75.json      run ids: mp2_none_n75_s<seed>
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pandas as pd
import yaml

from preprocessing.build_dataset import load_run
from preprocessing.labeling import DEGRADED, Thresholds, health_label

PEAK, SEEDS, MIN_SHARE = (25, 38), (511, 512, 513, 514), 0.05


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs"); ap.add_argument("--labels", default="configs/labels.yaml"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    th = Thresholds(**yaml.safe_load(open(a.labels))["thresholds"])
    rows = []
    for s in SEEDS:
        p = Path(a.runs).expanduser() / f"mp2_none_n75_s{s}"
        log, meta = (p / "log.txt").read_text(), pd.read_csv(p / "meta.csv").iloc[0]
        assert "CAMS-SENT" in log and meta.schedule == "0:60" and meta.seed == s and meta.vehicles == 75, p
        assert pd.read_csv(p / "rlc.csv").new_rejected.sum() == 0, p
        g = dict(re.findall(r"GROUP,veh(\d+),(\d)", log))
        k = pd.read_csv(p / "pkt.csv")
        k = k[(k.tx_ms // 1000).between(*PEAK)]
        n = k.groupby("sender").size() / (PEAK[1] - PEAK[0] + 1)
        rate = n.groupby(n.index.astype(str).map(g)).mean()
        assert abs(rate["0"] / (1000 / 60) - 1) < 0.03 and abs(rate["1"] / 50 - 1) < 0.03, (p, rate)
        d = load_run(p, 4)
        d = d[d["window"].between(*PEAK)]
        rows.append({"seed": s, "radios": len(g), "peak_section_s": len(d), "degraded_s": int((health_label(d, th) == DEGRADED).sum()),
                     "pdr_mean": float(d.pdr.mean()), "pdr_min": float(d.pdr.min())})
    d = pd.DataFrame(rows)
    share = float(d.degraded_s.sum() / d.peak_section_s.sum())
    out = {"runs": rows, "decision": {"degraded_share_at_peak": share, "breakdowns_to_prevent": share >= MIN_SHARE}}
    Path(a.out).write_text(json.dumps(out, indent=2) + "\n")
    print(d.round(3).to_string(index=False)); print(out["decision"])


if __name__ == "__main__":
    main()
