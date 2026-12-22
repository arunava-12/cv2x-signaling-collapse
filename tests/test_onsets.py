import numpy as np

from experiments.centralized_ml.train_baseline import pick_threshold
from preprocessing.labeling import false_alarm_episodes, lead_time, onsets


def test_flicker_is_not_an_onset():
    health = np.array([0, 0, 0, 2, 0, 0, 0, 2, 2, 2])
    assert onsets(health) == [3, 7]
    assert onsets(health, 3, 3) == [7]
    assert lead_time(np.array([0, 0, 0, 0, 0, 1, 1, 0, 0, 0]), health, 3, 3) == [2]


def test_false_alarm_episodes():
    health = np.array([0, 0, 0, 0, 0, 0, 2, 2])
    assert false_alarm_episodes(np.array([1, 1, 0, 0, 1, 0, 0, 0]), health, horizon=2) == 1


def test_threshold_respects_budget():
    y = np.array([0] * 10 + [1])
    prob = np.r_[np.arange(10) / 10, 0.99]
    assert (prob[y == 0] >= pick_threshold(y, prob, 0.2)).mean() == 0.2
