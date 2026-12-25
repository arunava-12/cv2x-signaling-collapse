"""Second mitigation pilot: does slowing down help in the surge, and does it cost something in calm traffic?
(docs/mitigation-plan.md, section 12)

Usage: python -m mitigation.pilot2_check RUNS_DIR --out results/mitigation_pilot2.json      run ids: mp2_<setup>_n<vehicles>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
import yaml

from mitigation.pilot_check import FIRST_S, LAST_S, decide, measure
from preprocessing.labeling import Thresholds

SETTLE_S = 3                                  # seconds left out after the surge ends
MIN_FRESH_COST, MAX_CALM_BLACKOUT = 0.05, 0.005


def surge_span(schedule_other: str) -> tuple[int, int]:
    """(first second above the calm rate, second in which the calm rate returns)"""
    t = [int(x.split(":")[0]) for x in schedule_other.split(",")]
    return t[1], t[-1]


def calm_counts(gap: pd.DataFrame, span: tuple[int, int]) -> dict:
    """Pair samples in calm traffic: all, newest information at most 100 ms old, in blackout (all senders)."""
    s = gap["second"]
    g = gap[s.between(FIRST_S, span[0] - 1) | s.between(span[1] + SETTLE_S, LAST_S)]
    return {f"calm_{n}": int(g[f"{c}_ctrl"].sum() + g[f"{c}_other"].sum()) for n, c in
            (("pairs", "pairs"), ("fresh", "fresh100"), ("blackout", "blackout"))}


def decide2(base: list[dict], slow: list[dict]) -> dict:
    """Condition 1 = the first pilot's rule. Condition 2: in calm traffic fast sending must be worth having."""
    share = lambda runs, k: sum(r[k] for r in runs) / sum(r["calm_pairs"] for r in runs)
    out = decide(base, slow)
    out["helps_in_surge"] = out.pop("go_on")
    out["calm_fresh_cost"] = share(base, "calm_fresh") - share(slow, "calm_fresh")
    out["calm_blackout_extra"] = share(base, "calm_blackout") - share(slow, "calm_blackout")
    out["fast_worth_having"] = bool(out["calm_fresh_cost"] >= MIN_FRESH_COST and out["calm_blackout_extra"] <= MAX_CALM_BLACKOUT)
    out["go_on"] = out["helps_in_surge"] and out["fast_worth_having"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs"); ap.add_argument("--labels", default="configs/labels.yaml"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    th = Thresholds(**yaml.safe_load(open(a.labels))["thresholds"])
    res = {}
    for p in sorted(Path(a.runs).expanduser().glob("mp2_*_n*")):
        span = surge_span(pd.read_csv(p / "meta.csv")["schedule_other"][0])
        res[p.name] = {**measure(p, th), **calm_counts(pd.read_csv(p / "gap.csv"), span)}
    base = {k.rsplit("_n", 1)[1]: v for k, v in res.items() if k.startswith("mp2_none_")}
    slow = {k.rsplit("_n", 1)[1]: v for k, v in res.items() if k.startswith("mp2_slow_")}
    assert base.keys() == slow.keys() and len(base) == 4, "pilot incomplete"
    out = {"runs": res, "decision": decide2(list(base.values()), list(slow.values()))}
    Path(a.out).write_text(json.dumps(out, indent=2) + "\n")
    print(pd.DataFrame(res).T.round(4).to_string()); print(json.dumps(out["decision"], indent=1))


if __name__ == "__main__":
    main()
