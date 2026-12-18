# Research specification (Phase 1 deliverable — draft)

## 1. Operational definition

**Implicit signaling collapse** (project-specific definition, not a standardised 3GPP term):

> A condition in distributed C-V2X sidelink communication where rising load, resource contention and
> coordination overhead cause sustained, self-reinforcing deterioration in network performance, such that
> safety messages can no longer be delivered reliably within their latency budget.

Why "implicit": in sidelink Mode 4 / Mode 2 there is no central scheduler. Vehicles coordinate *implicitly* —
each announces its reservations in sidelink control information (SCI) and others sense the channel and avoid
reserved resources. When this implicit coordination breaks down (sensing misses, simultaneous reselections,
half-duplex blindness, rising CBR), collisions rise, which triggers more reselections, which degrades
the sensing picture further. That feedback loop is the phenomenon we study.
_(Check this framing against the literature and with the guide before using it in the report.)_

## 2. Observation window

- Metrics are aggregated per **window** of length `W` per region/client (start: `W = 1 s`, i.e. 10 × 100 ms RRI).
- Every row in the dataset = one (client, scenario, seed, window).

## 3. Candidate features (keep only what the simulator actually outputs)

| Feature | Source | Status |
| --- | --- | --- |
| vehicle count / density | SUMO | measurable |
| mean speed, speed variance | SUMO | measurable |
| CBR (mean, max, p90) | network sim | verify |
| resource reselections per vehicle per window | network sim (SPS) | verify — key "signaling" indicator |
| SCI / control overhead | network sim | verify |
| collisions, half-duplex losses | network sim | verify |
| PDR (overall and at target distance) | network sim | measurable |
| latency (mean, p95) | network sim | measurable |
| SINR / RSRP | network sim | verify |
| CQI, RRC metrics | — | probably **not** available for sidelink; drop unless the simulator provides them |
| trends: Δ and slope over last k windows | derived | derived |

## 4. Health labels (Task A — current state)

Thresholds are set from **baseline (low-density) runs** and frozen before any model is trained.

| Label | Rule (initial proposal) |
| --- | --- |
| 0 Normal | PDR@d ≥ `pdr_ok` **and** p95 latency ≤ `lat_ok` |
| 1 Warning | not Normal and not Degraded |
| 2 Degraded | PDR@d < `pdr_bad` **or** p95 latency > `lat_bad` |

Starting values to calibrate: `pdr_ok = 0.95`, `pdr_bad = 0.90`, `lat_ok = 50 ms`, `lat_bad = 100 ms`, `d` = 150 m.
(Latency budget for cooperative awareness is commonly cited as ~100 ms — confirm with a citation.)

## 5. Future-risk label (Task B — main contribution)

`y_future(t) = 1` if the client is **Degraded in any window t+1 … t+H**, else 0.
Inputs = features from windows `t−L+1 … t` only. Start with `L = 5`, `H = 3`.

Leakage rules:
- No feature from window > t in the input.
- Rows whose horizon runs past the end of a run are dropped, not padded.
- Train/validation/test split by **scenario and seed**, never by shuffled rows.
- Hold out at least one entire road layout for the generalisation test.

## 6. Metrics

- ML: precision, recall, F1, PR-AUC, false-alarm rate, missed-detection rate, **lead time**
  (windows between first positive prediction and degradation onset).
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
