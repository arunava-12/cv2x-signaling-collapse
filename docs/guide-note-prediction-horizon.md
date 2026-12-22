# Note for guide review: how far ahead should the model predict?

*Project B1127 · ML Framework for Mitigating Implicit Signaling Collapse in C-V2X · 22 Dec 2026*

*Replaces the 21 Dec version, which said the model gives about 1 s of warning. That was wrong: it counted flicker as
breakdowns and ignored that a window's features exist only after the window has ended.*

## Why we need a decision

The main ML task (research spec §5) predicts whether a road region will be **Degraded in any of the next H one-second
windows**, from the last 5 windows. The spec uses H = 3 s; H = 5 s was also proposed. H fixes the training labels for
federated learning (FL), so we want to settle it first.

## How we now score warnings

- **A breakdown must last:** 3 windows that are not Degraded, then 3 that are. This leaves 106 breakdowns in 30 runs; the
  earlier count of 322 included flicker around the threshold.
- **A warning must be usable:** features are ready 0.5 s after their window ends. An alarm that starts k windows ahead
  leaves k − 1.5 s, so one window ahead is no warning.
- **Same false-alarm budget:** each threshold is chosen on training runs only, for at most 10 % false alarms on windows
  that are not yet Degraded.

## Results

Whole runs held out, 6 folds, fixed model settings. Ranges show logistic regression and XGBoost.

| | H = 3 s | H = 5 s |
|---|---|---|
| F1, all windows: persistence ("stays as now") | 0.83 | 0.78 |
| F1, all windows: models | 0.85 | 0.82–0.83 |
| Not yet Degraded: recall | 38–39 % | 32–33 % |
| Not yet Degraded: precision | 53–55 % | 63–66 % |
| Not yet Degraded: false-alarm rate | 8–9 % | 8–9 % |
| Not yet Degraded: PR-AUC ÷ share of positives | 2.2–2.4 | 1.8 |
| Lasting breakdowns with any alarm before them | 25 % | 27–28 % |
| Lasting breakdowns with a **usable** warning | **15–18 %** | **20–22 %** |
| False alarm episodes per region per minute | 1.3–1.4 | 0.8–0.9 |

*Full results: `results/baseline_h3.json`, `results/baseline_h5.json`. Method: `docs/decisions.md`.*

- **Most breakdowns come without usable warning.** About 70 % start right at a sudden load increase, which nothing in the
  network announces.
- **The two horizons are close.** With only 106 breakdowns, a few percentage points are within noise.

- **These numbers will change.** 44 % of the Degraded windows are light-load seconds after an overload, and a later test
  (100 vehicles, two seeds) shows that delivery stays low there because of our fixed 20 ms reservation period. We propose to regenerate the dataset with matched
  reservations.

## Our recommendation

**Keep H = 3 s as the main target and report H = 5 s as a sensitivity test.** H = 3 is the value we fixed before training,
and it does better relative to chance. It is not clearly better at warning, so we would not argue it on that ground.

**Add scenarios where load rises gradually**, reported separately from the sudden ones. Only those can show whether
degradation can be predicted while it builds up.

## Questions for you

1. Is H = 3 s as the main target, with H = 5 s as a sensitivity test, acceptable?
2. May we lead with the early-warning results (usable warnings, precision, false alarms) instead of overall F1? Overall F1
   mostly reflects that a Degraded network stays Degraded.
3. Do you agree with adding gradual-load scenarios next to the sudden ones?
4. Is it acceptable to stay with 1 s windows? Shorter windows make delivery noisier.
