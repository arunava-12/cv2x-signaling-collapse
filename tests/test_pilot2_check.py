import pandas as pd

from mitigation.pilot2_check import calm_counts, decide2, surge_span


def run(deg, black, fresh, calm_black):
    return {"degraded_s": deg, "blackout_pairs": black, "pairs": 1000, "calm_pairs": 1000, "calm_fresh": fresh, "calm_blackout": calm_black}


def test_both_sides_of_the_trade_are_needed():
    slow = [run(50, 20, 850, 5)]
    assert decide2([run(100, 50, 950, 8)], slow)["go_on"]
    assert not decide2([run(60, 50, 950, 8)], slow)["go_on"]      # too little help in the surge
    assert not decide2([run(100, 50, 890, 8)], slow)["go_on"]     # fast sending brings too little
    assert not decide2([run(100, 50, 950, 12)], slow)["go_on"]    # fast sending already causes blackouts


def test_calm_leaves_out_the_surge_and_the_settling_time():
    span = surge_span("0:100,12:80,15:20,39:100")
    assert span == (12, 39)
    g = pd.DataFrame({"second": [4, 5, 11, 12, 41, 42, 58, 59]})
    for c in ("pairs", "fresh100", "blackout"):
        g[f"{c}_ctrl"], g[f"{c}_other"] = 1, 2
    assert calm_counts(g, span) == {"calm_pairs": 12, "calm_fresh": 12, "calm_blackout": 12}
