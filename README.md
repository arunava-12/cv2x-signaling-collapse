# Congestion-Induced Degradation Prediction in NR-V2X Networks

**Major Project B1127** — a simulation-driven study of congestion-induced communication degradation in autonomous NR-V2X sidelink networks, using machine learning and simulated federated learning.

The project combines **SUMO**, **ms-van3t / ns-3 with 5G-LENA NR-V2X Mode 2**, packet- and resource-selection-level instrumentation, a reproducible dataset pipeline, centralised and federated prediction experiments, and an exploratory mitigation study.

> **Scope and terminology:** “Implicit signaling collapse” is the original project framing. The adopted operational definition treats collapse as a **load-driven transition into communication degradation**. The current simulator does not demonstrate a self-reinforcing collision-to-reselection feedback loop. Signaling-related measurements are analysed as features and indicators; they are not assumed to cause the degradation. See [the research specification](docs/research-spec.md) and [decision log](docs/decisions.md).

---

## Research objective

The central question is:

> How reliably can local, centralised, and federated machine-learning models predict upcoming congestion-induced degradation in NR-V2X Mode 2 under gradual, abrupt, and unfamiliar traffic-load patterns, and what are the limitations of using those predictions for mitigation?

The work studies how increasing offered CAM (Cooperative Awareness Message) load affects packet delivery and latency, whether degradation can be predicted from recent network observations, and how centralised and federated approaches compare across heterogeneous traffic-level clients.

### Current operational definition

A region is labelled **Degraded** when its packet delivery ratio (PDR) falls below **0.80**. The current health classes are:

| State | PDR at 150 m |
| --- | ---: |
| Normal | ≥ 0.90 |
| Warning | 0.80 to < 0.90 |
| Degraded | < 0.80 |

The thresholds are versioned in [`configs/labels.yaml`](configs/labels.yaml). The earlier v1 thresholds are retained in [`configs/labels_v1.yaml`](configs/labels_v1.yaml).

## System overview

```text
SUMO mobility scenarios
        |
        v
ms-van3t / ns-3 + 5G-LENA
NR-V2X sidelink Mode 2
        |
        +---- packet delivery, latency and vehicle-map logs
        +---- SPS sensing / reselection traces
        +---- run metadata, seeds and traffic schedules
        |
        v
preprocessing/build_dataset.py
        |
        v
Per-region, per-window feature and health-label tables
        |
        +----------------------+-----------------------+
        |                      |                       |
        v                      v                       v
Centralised ML          Local-only ML          Simulated FedAvg
        |                      |                       |
        +----------------------+-----------------------+
                               |
                               v
                 Held-out run/scenario evaluation
                               |
                               v
                Offline mitigation pilot analysis
```

## Technology stack

| Layer | Tools / technologies |
| --- | --- |
| Mobility simulation | SUMO 1.29.0, TraCI, sumolib |
| Network simulation | ms-van3t, ns-3, CTTC 5G-LENA NR-V2X |
| Sidelink mode | NR-V2X Mode 2 (autonomous resource selection) |
| Dataset processing | Python 3.12, NumPy, pandas, PyYAML |
| Machine learning | scikit-learn, XGBoost, PyTorch |
| Federated learning | FedAvg-style federated logistic regression simulation |
| Testing | pytest |
| Experiment outputs | CSV and JSON under `results/` |

Exact native simulator source revisions and build details matter for reproducing network results. Follow [the simulator setup guide](simulation/network/msvan3t/README.md); do not assume that cloning an arbitrary upstream revision will recreate the committed outputs.

## Implemented components

### 1. Simulation and instrumentation

- SUMO ring/highway scenario builders and scenario checks.
- NR-V2X Mode 2 simulation through ms-van3t / ns-3.
- Per-packet delivery records with sender position, nearby-vehicle counts, received-packet counts, and latency.
- SPS reselection traces, including keep/reselect events and candidate-resource observations after sensing.
- Run metadata including run identifiers, vehicle count, traffic schedule, simulation duration, bandwidth, reservation interval, and seed.
- Job manifests and queue/run scripts for repeatable batches.

### 2. Dataset pipeline

`preprocessing/build_dataset.py` converts raw simulation run folders into per-region, per-window tables. The current feature groups include:

| Feature group | Examples |
| --- | --- |
| Offered load / density | transmitting senders, transmissions per sender, nearby vehicles |
| Sensing observations | candidate-resource availability and derived sensing occupancy |
| SPS activity | reselection events, reselections per UE, kept fraction |
| Communication health | PDR, mean latency, 95th-percentile latency |

The default observation window is **1 second**. The dataset contains run/scenario and seed identifiers so that evaluation can split by complete runs rather than randomly splitting correlated rows.

### 3. Prediction experiments

The repository contains centralised baselines, load-shape and varied-pattern evaluation, and federated-learning experiments. The prediction target is future degradation within a configured horizon; input features come only from the configured historical lookback.

The periodic FL workflow compares local-only, federated, and centralised approaches. It includes a separate settings-selection step and scoring step so that hyperparameters are selected before the designated scoring data is opened. See [the FL plan](docs/fl-plan.md) and [reproducibility guide](docs/reproducibility.md).

### 4. Mitigation study

The `mitigation/` directory contains offline pilot-analysis and validation scripts for evaluating rate-adaptation scenarios, delivery degradation, neighbour-information freshness, and blackout behaviour. The current work is an experimental evaluation workflow; it should not be described as a fully deployed, live ML-driven mitigation controller.

### 5. Tests and dashboard

Unit tests cover dataset construction, labelling, baseline training, FedAvg and experiment-analysis utilities. A local progress dashboard is also included under `tools/dashboard/`.

## Repository structure

| Path | Description |
| --- | --- |
| `configs/` | Label thresholds and scenario configuration |
| `data/raw/` | Placeholder for locally generated raw run data |
| `data/processed/` | Placeholder for locally generated processed datasets |
| `docs/` | Research specification, decision log, plans, literature notes and progress reports |
| `experiments/centralized_ml/` | Centralised baselines and load-shape / varied-pattern tests |
| `experiments/periodic_fl/` | Local, centralised and FedAvg experiments |
| `experiments/event_triggered_fl/` | Event-triggered FL extension and related experiments |
| `mitigation/` | Offline mitigation pilot checks and analysis |
| `preprocessing/` | Raw-log processing, feature construction and labelling |
| `results/` | Committed experiment summaries and selected CSV/JSON outputs |
| `simulation/sumo/` | SUMO scenario generation and validation |
| `simulation/network/msvan3t/` | Simulator setup, patches, source, run scripts and job manifests |
| `tests/` | Unit tests |
| `tools/` | Environment capture, progress utilities and local dashboard |

Raw simulation folders and full processed datasets are intentionally not tracked in Git. The `.gitkeep` files preserve the expected directory layout.

## Getting started

### Requirements

- Ubuntu/Linux environment for the native ms-van3t / ns-3 network simulator toolchain.
- Python **3.12** for the project’s Python environment.
- `uv` (recommended) or Python's built-in `venv`.
- SUMO and the matching TraCI/sumolib Python packages for simulation and mobility workflows.
- Sufficient disk space and memory for raw simulation output. Dense network runs can be resource-intensive.

### Set up the Python environment

From the repository root:

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt
```

Alternative using standard Python tooling:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Run the test suite:

```bash
pytest -q
```

The Python environment is separate from the native ns-3/ms-van3t build. For the tested simulator environment, dependencies, patches, smoke tests and run commands, follow [`simulation/network/msvan3t/README.md`](simulation/network/msvan3t/README.md).

## Reproducing the workflow

The following commands assume that the relevant raw run folders have already been generated and copied to the machine running the Python pipeline.

### 1. Generate or obtain raw simulation runs

Use the scenario builders and job manifests in `simulation/`. The ms-van3t guide documents the tested build, patches, dataset-run script, queue, job generation and expected run-folder contents.

A dataset run folder contains the packet, reselection, vehicle-map and metadata CSV files expected by the preprocessing code. Preserve the run IDs and seeds: they are required to reproduce the train/test split and to trace results back to their simulator inputs.

### 2. Build the processed dataset

For one or more run directories, or a parent directory containing run subdirectories:

```bash
python -m preprocessing.build_dataset /path/to/dataset_runs \
  --out data/processed/dataset_v3.csv
```

The builder reads each run's `pkt.csv`, `resel.csv`, `map.csv`, and `meta.csv`. It creates per-region/per-window observations and applies the thresholds in `configs/labels.yaml`.

### 3. Train and evaluate centralised baselines

Example commands for the checked-in v3 dataset workflow:

```bash
python -m experiments.centralized_ml.train_baseline data/processed/dataset_v3.csv \
  --labels configs/labels.yaml --lookback 5 --horizon 3 --far 0.10 \
  --out results/baseline_v3_h3.reproduced.json

python -m experiments.centralized_ml.train_baseline data/processed/dataset_v3.csv \
  --labels configs/labels.yaml --lookback 5 --horizon 5 --far 0.10 \
  --out results/baseline_v3_h5.reproduced.json
```

The committed reference outputs include `results/baseline_v3_h3.json` and `results/baseline_v3_h5.json`. Reproduced values are comparable only when the dataset inputs, run identities, labels, code revision and environment are equivalent.

### 4. Select and score the federated model

The FL workflow is deliberately split into model/settings selection on training data and scoring on a separate set of runs:

```bash
python -m experiments.periodic_fl.fedavg select \
  --train data/processed/dataset_v3.csv data/processed/dataset_shapes.csv \
  --horizon 3 --split traffic --out results/fl_settings_h3.reproduced.json

python -m experiments.periodic_fl.fedavg score \
  --train data/processed/dataset_v3.csv data/processed/dataset_shapes.csv \
  --test data/processed/dataset_confirm.csv \
  --settings results/fl_settings_h3.reproduced.json \
  --horizon 3 --split traffic --out results/fl_h3.reproduced.json
```

Repeat with horizon 5 and separate settings/output filenames for the secondary-horizon experiment. The exact split definition and caveats are documented in [`docs/fl-plan.md`](docs/fl-plan.md) and [`docs/reproducibility.md`](docs/reproducibility.md).

### 5. Run tests and the local dashboard

```bash
pytest -q
python3 tools/dashboard/server.py
```

The dashboard is served locally at [http://127.0.0.1:8765](http://127.0.0.1:8765) while the server is running.

## Reproducibility and interpretation

For defensible comparisons:

1. Preserve simulator revisions, patches, run IDs, random seeds, traffic schedules and run metadata.
2. Split training, validation and evaluation by complete simulation runs/scenarios, not randomly by rows.
3. Keep `configs/labels.yaml` fixed for comparisons against the current v3 baseline. Create a separately versioned configuration for any threshold change.
4. Treat region-window observations from the same simulation run as clustered; use run-level resampling for confidence intervals.
5. Report gradual and abrupt load patterns separately and compare prediction performance with persistence and simple-rule baselines.
6. Do not treat the existing confirmation set as a pristine final test set: it has already been used in earlier confirmation analyses.
7. Reproduce the native simulator environment and verify the run manifests before interpreting regenerated numbers as a replication.

See [`docs/reproducibility.md`](docs/reproducibility.md) for the baseline inventory, commands, required inputs and known gaps.

## Important limitations

These limitations are part of the current implementation and should accompany interpretation of the results:

- **No demonstrated positive-feedback collapse loop:** the current simulator does not model the load-driven collision-to-reselection feedback mechanism as a self-reinforcing loop. Reselection behaviour is measured, not assumed to increase with load.
- **Not true CBR:** the simulator's available summed-airtime/load metric is not a standards-equivalent per-vehicle channel busy ratio. Do not call it CBR or claim standards-compliant DCC evaluation.
- **Simulated FL:** clients execute in one process. Communication volume is estimated/counted by the experiment code; updates are not exchanged over a real network. This does not establish real multi-machine deployment or privacy guarantees.
- **Mitigation is not a deployed controller:** the repository contains offline pilot scenarios and analysis. Do not imply that a live ML model currently controls vehicles during simulation.
- **Client interpretation:** the current FL traffic-level split represents different vehicle-count/load levels on the same ring layout, not geographically independent RSUs.
- **Vehicle limit:** the current NR-V2X source-ID implementation has a documented limit of 255 transmitting devices in a simulation. Do not exceed it without addressing the identifier limitation.
- **Dataset availability:** raw simulation run folders and full processed datasets are not committed. A fresh clone alone is not enough to regenerate the experiment outputs.
- **Evaluation contamination:** the existing confirmation runs have already informed earlier centralised confirmation analyses; a new untouched test set is needed for a final independent evaluation.

## Project documentation

- [Research specification](docs/research-spec.md)
- [Decision log](docs/decisions.md)
- [Reproducibility guide](docs/reproducibility.md)
- [Federated-learning plan](docs/fl-plan.md)
- [Mitigation plan](docs/mitigation-plan.md)
- [Simulator setup and run guide](simulation/network/msvan3t/README.md)
- [Literature comparison](docs/literature/comparison.md)
- [Progress reports](docs/reports/)

---

This repository is an ongoing academic research project. Results and implementation status should be interpreted alongside the documented assumptions, limitations and reproducibility notes.
