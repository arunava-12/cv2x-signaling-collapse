# Research specification (Phase 1 deliverable — draft)

## 1. Operational definition (Option B, adopted 2026-12-19 — see D-005)

**Implicit signaling collapse** (project-specific definition, not a standardised 3GPP term):

> The transition of a region of a distributed C-V2X sidelink network into the **Degraded** state (§4), driven by
> rising offered load and contention for sidelink resources, in which the implicit coordination of sensing-based
> semi-persistent scheduling can no longer keep safety messages reliable within their latency budget.

Why "implicit": in sidelink Mode 2 there is no central scheduler. Vehicles coordinate *implicitly* — each announces
its reservations in sidelink control information (SCI) and others sense the channel and avoid reserved resources.
As load rises, the sensed channel fills (fewer free candidates, down to the 20 % floor where the RSRP threshold is
raised), collisions and half-duplex losses grow and delivery falls.

**What we do not claim.** Our simulations (D-001, stress grid) show no self-reinforcing loop of
collisions → reselections in 5G-LENA: reselections are counter-driven and do not react to load, because Rel-16
re-evaluation / pre-emption are not implemented. Signaling is therefore **measured** (reselection rate, kept
fraction, sensed occupancy, wasted reservations) and used as features, not assumed to cause the collapse.
Adding re-evaluation is a stretch goal (D-005).

## 2. Observation window

- Metrics are aggregated per **window** of length `W` per region/client (start: `W = 1 s`, i.e. 10 × 100 ms RRI).
- Every row in the dataset = one (client, scenario, seed, window).

## 3. Features (implemented in `preprocessing/build_dataset.py`)

One row per (client = ring region, scenario = run, seed, window). Every feature uses data from its own window only.

| Feature | Meaning | Source |
| --- | --- | --- |
| `n_senders` | vehicles transmitting in the region | per-packet log |
| `tx_per_sender` | CAMs per vehicle per window (offered load) | per-packet log |
| `neighbours_mean` | vehicles within 150 m of a sender (density) | per-packet log |
| `occupancy`, `cand_mean`, `cand_min` | share of candidate resources excluded by sensing (**sensing occupancy**, not CBR: saturates near the 20 % candidate floor and can fall during post-overload degradation); mean / min remaining candidates, normalised | SPS reselection trace (last value carried forward) |
| `resel_per_ue`, `kept_frac`, `resel_events` | SPS (implicit) signaling activity | SPS reselection trace |
| `pdr`, `latency_mean_ms`, `latency_p95_ms` | current performance (`pdr` also sets the label) | per-packet log |

Not available from the simulator and therefore not used: true per-vehicle CBR (ms-van3t's metric is summed airtime),
CQI, RRC metrics, SINR per packet. `cam_interval_ms` and `vehicles` are kept in the table for analysis only, not as
model inputs.

## 4. Health labels (Task A — current state)

Thresholds are set from **baseline (low-density) runs** and frozen before any model is trained.

| Label | Rule (version 2, 2026-12-22) |
| --- | --- |
| 0 Normal | PDR@150 m ≥ 0.90 |
| 1 Warning | 0.80 ≤ PDR@150 m < 0.90 |
| 2 Degraded | PDR@150 m < 0.80 |

p95 latency is measured and reported but does not label. Derivation: `configs/labels.yaml` and `docs/decisions.md`.
Version 1 (dataset v1, fixed 20 ms reservations) used PDR 0.85 / 0.75 and p95 latency 50 / 100 ms: `configs/labels_v1.yaml`.

## 5. Future-risk label (Task B — main contribution)

`y_future(t) = 1` if the client is **Degraded in any window t+1 … t+H**, else 0.
Inputs = features from windows `t−L+1 … t` only. Start with `L = 5`, `H = 3`.

Leakage rules:
- No feature from window > t in the input.
- Rows whose horizon runs past the end of a run are dropped, not padded.
- Train/validation/test split by **scenario and seed**, never by shuffled rows.
- Hold out at least one entire road layout for the generalisation test.

## 6. Metrics

- ML (updated 2026-12-22): lead with recall, precision and PR-AUC on windows that are **not yet Degraded**, always next to
  the persistence baseline. Overall F1 is secondary because persistence already scores high.
- Onset = 3 non-Degraded windows followed by 3 Degraded ones (`labeling.sustained_onsets`), so flicker is not counted.
- **Usable warning** = (k − 1) × W − 0.5 s for an alarm starting k windows ahead: features exist only after their window
  ends, and packets are scored 0.5 s later. Report the distribution over warned onsets and the missed share separately.
- False alarms as episodes per region-minute. Thresholds are chosen on training runs for a common false-alarm budget.
- Report abrupt and gradual load scenarios separately.
- FL: rounds, bytes uploaded, convergence, per-client F1 under non-IID data.
- Network: PDR, p95 latency, collision rate, reselections (signaling overhead), recovery time, mitigation-action count.

## 7. Experiments

| ID | Configuration |
| --- | --- |
| A | Conventional (no prediction; standard/reactive congestion control) |
| B1 | Centralised ML (upper bound for learning) |
| B2 | Local-only ML per client |
| C | Periodic FedAvg |
| D | Event-triggered FedAvg + risk-aware mitigation (proposed) |
| Ablations | D without mitigation; D without event trigger; mitigation driven by detection instead of prediction |

Same scenarios, seeds and traffic for every configuration. ≥ 5 seeds per scenario; report mean ± 95 % CI.

## 8. Open questions for the guide

1. Is the operational definition in §1 acceptable?
2. LTE-V2X Mode 4 or NR-V2X Mode 2? (Depends on D-001.)
3. Are 3–5 FL clients sufficient for the evaluation?
