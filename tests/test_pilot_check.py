import pandas as pd

from mitigation.pilot_check import blackout, decide


def run(deg, black, pairs=1000):
    return {"degraded_s": deg, "blackout_pairs": black, "pairs": pairs}


def test_both_conditions_are_needed():
    assert decide([run(100, 10)], [run(70, 10)])["go_on"]
    assert not decide([run(100, 10)], [run(71, 10)])["go_on"]
    assert not decide([run(100, 10)], [run(10, 16)])["go_on"]


def test_no_breakdown_without_action_is_not_a_success():
    assert not decide([run(0, 0)], [run(0, 0)])["go_on"]


def test_blackout_uses_scored_seconds_only():
    g = pd.DataFrame({"second": [4, 5, 58, 59], "pairs_ctrl": 10, "blackout_ctrl": [9, 1, 2, 9], "pairs_other": 5, "blackout_other": [5, 0, 1, 5]})
    assert blackout(g) == (4, 30) and blackout(g, "ctrl") == (3, 20)
