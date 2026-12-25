import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from experiments.periodic_fl.fedavg import fedavg, macro_ap, predict, shared_scale


def data(n=400, d=4, seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, d)) * [1, 5, 0.1, 2] + [0, 3, 1, -2]
    return X, (rng.random(n) < 1 / (1 + np.exp(-(X[:, 0] + 0.3 * X[:, 1] - 1)))).astype(int)


def central(X, y):
    sc = StandardScaler().fit(X)
    return LogisticRegression(max_iter=2000, tol=1e-10).fit(sc.transform(X), y).predict_proba(sc.transform(X))[:, 1]


def test_shared_scale_equals_pooled_scale():
    X, y = data()
    mean, std = shared_scale([(X[:50], y[:50]), (X[50:], y[50:])])
    assert np.allclose(mean, X.mean(0)) and np.allclose(std, X.std(0))


def test_one_client_matches_central_training():
    X, y = data()
    assert np.allclose(predict(fedavg([(X, y)], 0.5, 1, 3000, batch=None), X), central(X, y), atol=1e-4)


def test_unequal_clients_with_one_full_step_match_central_training():
    # one full-batch step per round, weighted by rows, is exactly central gradient descent
    X, y = data()
    parts = [(X[:50], y[:50]), (X[50:], y[50:])]
    assert np.allclose(predict(fedavg(parts, 0.5, 1, 3000, batch=None), X), central(X, y), atol=1e-4)


def test_macro_ap_averages_clients_and_skips_clients_without_positives():
    y = np.array([0, 1, 0, 1, 0, 0]); p = np.array([.1, .9, .9, .1, .5, .5]); c = np.array([1, 1, 2, 2, 3, 3])
    assert macro_ap(y, p, c) == (1.0 + 0.5) / 2
    assert macro_ap(y, p, c, np.array([1, 1, 0, 0, 1, 1])) == 1.0


def test_trigger_zero_is_normal_fedavg_and_a_huge_trigger_sends_once():
    X, y = data()
    parts, a, b = [(X[:50], y[:50]), (X[50:], y[50:])], [], []
    plain = fedavg(parts, 0.1, 1, 10)[2]
    assert np.array_equal(plain, fedavg(parts, 0.1, 1, 10, trigger=0.0, sent=a)[2]) and np.all(a) and len(a) == 10
    w = fedavg(parts, 0.1, 1, 10, trigger=1e9, sent=b)[2]
    assert np.sum(b) == 2 and np.allclose(w, w[0])


def test_a_trigger_saves_uploads():
    X, y = data()
    sent = []
    fedavg([(X[:200], y[:200]), (X[200:], y[200:])], 0.1, 1, 50, trigger=0.1, sent=sent)
    assert 2 < np.sum(sent) < 100
