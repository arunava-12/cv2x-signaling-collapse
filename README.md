# ML Framework for Mitigating Implicit Signaling Collapse in Cellular V2X Networks

Major project (B1127). Simulation-based research into **detecting, predicting and mitigating
signaling degradation** in distributed C-V2X networks using ML, Federated Learning (FL),
event-triggered model synchronisation and adaptive mitigation.

## Research question

> Can a Federated ML framework detect and predict signaling degradation in C-V2X networks,
> and use adaptive mitigation to improve communication reliability while reducing
> unnecessary model-update communication?

Sub-questions:

1. Can ML identify Normal / Warning / Degraded network states accurately?
2. Can ML predict degradation *before* it happens, and with how much lead time?
3. Does FL improve performance across heterogeneous (non-IID) traffic environments vs local-only ML?
4. Does event-triggered FL reduce model-update overhead vs periodic FL without hurting accuracy?
5. Does adaptive mitigation improve PDR / latency / overhead after degradation is predicted?

## Architecture

```
SUMO mobility ──► C-V2X network sim ──► per-window metrics (CBR, PDR, latency, reselections…)
                                              │
                                   preprocessing/ (features, labels, no leakage)
                                              │
              ┌───────────────────────────────┼───────────────────────────────┐
         client A (urban)              client B (highway)              client C (mixed)
         local model ◄──── FedAvg global model (federated/) ────► local model
              │           sync when event_trigger/ fires                       │
              └──────────► risk score ──► mitigation/ controller ──► simulator ┘
                                              │
                                     results/ (experiments A–D)
```

FL is the *training mechanism* for the detection/prediction model, not a separate pipeline stage.
Local inference continues between FL rounds.

## Repository layout

| Path | Purpose |
| --- | --- |
| `simulation/` | SUMO networks/routes, network-simulator config, scenario definitions |
| `data/raw` → `data/processed` → `data/clients` | Simulator output → feature tables → per-client FL splits (not committed) |
| `preprocessing/` | Feature extraction, health labels, future-horizon labels |
| `models/` | Detection (current state) and prediction (future risk) models, evaluation |
| `federated/` | Flower client/server, FedAvg |
| `event_trigger/` | When a client requests synchronisation |
| `mitigation/` | Risk-aware controller that changes simulator behaviour |
| `experiments/` | One folder per configuration (centralised, local, periodic FL, event-triggered FL) |
| `results/` | Metrics CSVs and figures |
| `docs/` | Research spec, decision log, literature notes |

## Phase status

| # | Phase | Status |
| --- | --- | --- |
| 1 | Literature review & problem definition | **in progress** — spec, lit table (`docs/literature/`), guide summary |
| 2 | Simulation setup | SUMO scenarios working; ms-van3t built and LTE + NR examples run (see `simulation/network/msvan3t/`); checks 3–5 pending |
| 3 | Dataset generation | not started |
| 4 | ML models | labelling utilities started (`preprocessing/labeling.py`) |
| 5 | Federated Learning | not started |
| 6 | Event triggers & mitigation | not started |
| 7 | Evaluation | not started |
| 8 | Documentation | ongoing |

## Setup

Python **3.12** is required (ML/FL libraries lag behind the newest Python releases).

```bash
brew install uv
uv venv --python 3.12
source .venv/bin/activate
uv pip install -r requirements.txt
pytest
```

SUMO 1.29 comes from `requirements.txt` (PyPI `eclipse-sumo`); `sumo` and `netconvert` are on PATH once the venv is active.

Starter highway (2 km, 3 lanes each way, scenarios low / medium / high / very_high / surge):

```bash
python simulation/sumo/build_highway.py
python simulation/sumo/check_scenarios.py
```

Network simulator: ms-van3t recommended (D-001), runs in an Ubuntu VM/container — not set up yet.

## Ground rules

- Every number in the report comes from a simulator run with a recorded config + seed.
- Never fabricate a metric the simulator does not produce (RRC, CQI, etc.). If it isn't measured, it isn't a feature.
- Label thresholds are fixed in `docs/research-spec.md` **before** model training.
- Prediction inputs use only data available at prediction time; train/test split by scenario/seed, never by random rows.

## Progress dashboard

```bash
python3 tools/dashboard/server.py          # then open http://127.0.0.1:8765 (refreshes every 5 s)
```

Shows long-running work live, discovered automatically:
- **Simulation batches**: every `runs/<name>_jobs.txt` + `runs/<name>_queue.log` in the Ubuntu machine (the layout of
  `simulation/network/msvan3t/dataset_queue.sh`): per-run state, progress, delivery ratio per second against the load
  schedule and label thresholds, time left, overall ETA, and the machine's memory (with the queue's reservations) and CPU.
- **Other simulation runs** that print `PROGRESS` lines under `runs/`.
- **Any other task** (dataset building, model training, ...) that reports through `tools/progress.py`:
  ```python
  from tools.progress import report
  report("train-mlp", "Train MLP (FedAvg)", done=round_no, total=50, unit="rounds", message=f"val F1 {f1:.3f}")
  ```
