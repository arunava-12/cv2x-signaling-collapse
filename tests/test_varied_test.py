from experiments.centralized_ml.varied_test import shape_folds


def test_a_shape_is_never_split_over_folds():
    v3 = [f"v3_g{i:03d}_n50" for i in range(6)]
    f = shape_folds(v3 + ["sh_g101_n50", "sh_g102_n100", "sh_g201_n50", "sh_g202_n100"])
    assert sorted(f[r] for r in v3) == list(range(6))
    assert f["sh_g101_n50"] == f["sh_g102_n100"] != f["sh_g201_n50"] == f["sh_g202_n100"]
