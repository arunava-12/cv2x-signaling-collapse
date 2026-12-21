import numpy as np
import pandas as pd

from experiments.centralized_ml.train_baseline import assign_folds, onset_leads
from preprocessing.labeling import DEGRADED, NORMAL


def test_folds_hold_out_one_run_per_vehicle_count():
    runs = pd.Series(["ds001_n50", "ds006_n50", "ds002_n75", "ds007_n75", "ds001_n50"])
    f = assign_folds(runs)
    assert f == {"ds001_n50": 0, "ds006_n50": 1, "ds002_n75": 0, "ds007_n75": 1}


def test_onset_leads_align_predictions_to_windows():
    # windows start at 3 (warm-up dropped); onset at window 8; alarms at windows 6 and 7 -> lead 2
    health = [NORMAL] * 5 + [DEGRADED] * 3
    df = pd.DataFrame({"client": 0, "scenario": "ds001_n50", "seed": 1, "window": range(3, 11), "health": health})
    meta = pd.DataFrame({"client": 0, "scenario": "ds001_n50", "seed": 1, "window": [5, 6, 7]})
    assert onset_leads(df, meta, np.array([0, 1, 1])) == [2]
    assert onset_leads(df, meta, np.array([1, 0, 0])) == [0]
