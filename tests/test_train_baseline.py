import numpy as np
import pandas as pd
import pytest

from experiments.centralized_ml.train_baseline import assign_folds, event_scores, run_kind, share_ci, threshold_for_far
from preprocessing.labeling import sustained_onsets, usable_margin_s, warning_windows


def test_folds_hold_out_one_run_per_vehicle_count():
    runs = pd.Series(["ds001_n50", "ds006_n50", "ds002_n75", "ds007_n75", "ds001_n50"])
    assert assign_folds(runs) == {"ds001_n50": 0, "ds006_n50": 1, "ds002_n75": 0, "ds007_n75": 1}


def test_sustained_onsets_ignore_flicker():
    assert sustained_onsets(np.array([0, 0, 0, 2, 0, 1, 0, 2, 2, 2])) == [7]
    assert sustained_onsets(np.array([0, 0, 2, 2, 2])) == []       # only two good windows before
    assert sustained_onsets(np.array([0, 0, 0, 2, 2])) == []       # does not last


def test_one_window_ahead_is_not_usable():
    health = np.array([0, 0, 0, 0, 2, 2, 2])
    assert warning_windows(np.array([0, 0, 1, 1, 1, 1, 1]), 4, health) == 2
    assert warning_windows(np.array([1, 1, 1, 0, 1, 1, 1]), 4, health) == 0   # alarm stopped before the onset
    assert usable_margin_s(1) == -0.5
    assert usable_margin_s(3) == 1.5


def test_threshold_respects_false_alarm_budget():
    prob, y = np.array([0.9, 0.8, 0.8, 0.4, 0.3, 0.2]), np.array([1, 0, 0, 0, 0, 1])
    assert (prob[y == 0] >= threshold_for_far(prob, y, 0.25)).mean() <= 0.25
    assert (prob[y == 0] >= threshold_for_far(prob, y, 0.5)).mean() == 0.5


def test_event_scores_counts_false_episodes_and_misses():
    #            false episode (2 windows)      warned 2 windows ahead
    health = np.array([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 2, 2])
    pred = np.array([0, 1, 1, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1])
    e = event_scores([(health, pred), (health, np.zeros(13, int))], horizon=3)
    assert e["onsets"] == 2 and e["warned_share"] == 0.5 and e["usable_share"] == 0.5
    assert e["false_episodes_per_min"] == pytest.approx(60 * 1 / 20)


def test_sudden_and_gradual_runs_share_folds():
    runs = pd.Series(["v2_001_n50", "v2_006_n50", "v2_g031_n50", "v2_g036_n50"])
    assert assign_folds(runs) == {"v2_001_n50": 0, "v2_006_n50": 1, "v2_g031_n50": 0, "v2_g036_n50": 1}
    assert run_kind("v2_g031_n50") == "gradual" and run_kind("v2_001_n50") == run_kind("ds005_n150") == "sudden"


def test_interval_covers_share_and_handles_no_onsets():
    lo, hi = share_ci({"a": [True, False], "b": [True], "c": [False]})
    assert lo <= 0.5 <= hi
    assert share_ci({"a": []}) is None
    assert event_scores([(np.zeros(5, int), np.zeros(5, int))], horizon=3)["onsets"] == 0
