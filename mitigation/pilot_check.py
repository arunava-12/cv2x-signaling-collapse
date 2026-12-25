"""Pilot of the mitigation study: does "always slow" help at all? (docs/mitigation-plan.md, sections 6 and 11)

Usage: python -m mitigation.pilot_check RUNS_DIR --out results/mitigation_pilot.json      run ids: mp_<setup>_n<vehicles>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
import yaml

from preprocessing.build_dataset import load_run
from preprocessing.labeling import DEGRADED, Thresholds, health_label

FIRST_S, LAST_S = 5, 58
MIN_CUT, MAX_BLACKOUT_RISE = 0.30, 0.005


def blackout(gap: pd.DataFrame, kind: str = "both") -> tuple[int, int]:
    """(pair samples in blackout, pair samples) over the scored seconds; kind = ctrl, other or both senders."""
    g = gap[gap["second"].between(FIRST_S, LAST_S)]
    ks = ["ctrl", "other"] if kind == "both" else [kind]
    return int(sum(g[f"blackout_{k}"].sum() for k in ks)), int(sum(g[f"pairs_{k}"].sum() for k in ks))


def measure(run: Path, th: Thresholds) -> dict:
    d, gap = load_run(run, 4), pd.read_csv(run / "gap.csv")
    d = d[d["window"].between(FIRST_S, LAST_S)]
    b, n = blackout(gap)
    g = gap[gap["second"].between(FIRST_S, LAST_S)]
    return {"degraded_s": int((health_label(d, th) == DEGRADED).sum()), "section_s": len(d), "pdr": float(d["pdr"].mean()),
            "blackout_pairs": b, "pairs": n, "blackout_share": b / n,
            **{f"blackout_share_{k}": blackout(gap, k)[0] / blackout(gap, k)[1] for k in ("ctrl", "other")},
            **{f"age_ms_{k}": float(1000 * g[f"age_sum_{k}_s"].sum() / g[f"pairs_{k}"].sum()) for k in ("ctrl", "other")}}


def decide(base: list[dict], slow: list[dict]) -> dict:
    s = lambda runs, k: sum(r[k] for r in runs)
    cut = 1 - s(slow, "degraded_s") / s(base, "degraded_s") if s(base, "degraded_s") else 0.0
    rise = s(slow, "blackout_pairs") / s(slow, "pairs") - s(base, "blackout_pairs") / s(base, "pairs")
    return {"breakdown_cut": cut, "blackout_rise": rise, "go_on": bool(cut >= MIN_CUT and rise <= MAX_BLACKOUT_RISE)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs"); ap.add_argument("--labels", default="configs/labels.yaml"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    th = Thresholds(**yaml.safe_load(open(a.labels))["thresholds"])
    res = {p.name: measure(p, th) for p in sorted(Path(a.runs).expanduser().glob("mp_*_n*"))}
    base = {k.rsplit("_n", 1)[1]: v for k, v in res.items() if k.startswith("mp_none_")}
    slow = {k.rsplit("_n", 1)[1]: v for k, v in res.items() if k.startswith("mp_slow_")}
    assert base.keys() == slow.keys() and len(base) == 4, "pilot incomplete"
    out = {"runs": res, "decision": decide(list(base.values()), list(slow.values()))}
    Path(a.out).write_text(json.dumps(out, indent=2) + "\n")
    print(pd.DataFrame(res).T.round(4).to_string()); print(out["decision"])


if __name__ == "__main__":
    main()
