import pandas as pd
import pytest

from experiments.centralized_ml.shape_test import paired_diff_ci, run_test, shape_of


def test_shape_names():
    assert shape_of("sh_g105_n150") == "fast" and shape_of("sh_g401_n50") == "stop" and shape_of("v3_g031_n50") == "other"
    assert shape_of("cf_g101_n50") == "random" and shape_of("cf_g605_n150") == "near_miss"


def test_paired_difference():
    a = {"r1": [True, True], "r2": [True]}
    assert paired_diff_ci(a, a) == [0.0, 0.0]
    assert paired_diff_ci(a, {"r1": [False, False], "r2": [False]}) == [1.0, 1.0]


def test_shared_runs_are_refused():
    df = pd.DataFrame({"scenario": ["x_n50"]})
    with pytest.raises(AssertionError):
        run_test(df, df, 5, 3, 0.1)
