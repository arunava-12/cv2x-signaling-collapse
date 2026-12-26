# NR-V2X Congestion-Degradation Prediction Framework

Major project B1127. A simulation-based framework using SUMO, ms-van3t/ns-3, NR-V2X sidelink Mode 2, machine learning and simulated federated learning to study **congestion-induced communication degradation**.

The current operational definition is load-driven degradation (PDR below 80%); the simulator does **not** establish a self-reinforcing signaling-collapse feedback loop. See `docs/research-spec.md` and `docs/decisions.md` for the adopted scope and decisions.

## Current research question

> How reliably can local, centralised and federated ML models predict upcoming congestion-induced degradation in NR-V2X Mode 2 under gradual, abrupt and unfamiliar traffic-load patterns, and what are the limits of using those predictions for mitigation?

## Implemented pipeline

```
SUMO traffic and mobility
        |
        v
ms-van3t / ns-3 NR-V2X Mode 2 simulation
        |
        +---- packet, reselection and run-metadata logs
        |
        v
preprocessing/build_dataset.py
        |
        v
per-region, per-window feature and health-label tables
        |
        +-----------------------+
        |                       |
        v                       v
centralised ML            simulated FedAvg
        |                       |
        +-----------+-----------+
                    |
                    v
          evaluation and results
                    |
                    v
       mitigation pilot analysis scripts
```

**Important scope notes**
- The current simulator metrics include PDR, latency, packet activity and SPS reselection/sensing information. The summed airtime metric is not true per-vehicle CBR; do not describe it as CBR.
- Federated clients are simulated in one process. Communication is counted, not sent over a real network.
- The current mitigation work consists of offline pilot experiments and analysis. There is no live ML-prediction-driven mitigation controller yet.
- The current FL clients represent five traffic levels on one ring layout, not five geographically independent RSUs.

## Repository structure

| Path | Purpose |
| --- | --- |
| `configs/` | Frozen label thresholds and scenario configuration |
| `simulation/sumo/` | SUMO scenario builders and checks |
| `simulation/network/msvan3t/` | ns-3 scenario source, patches, run scripts and job manifests |
| `preprocessing/` | Packet/reselection log processing, features and labels |
| `experiments/centralized_ml/` | Centralised baselines, shape and varied-pattern tests |
| `experiments/periodic_fl/` | Local, central and FedAvg comparisons |
| `experiments/event_triggered_fl/` | Event-triggered FedAvg extension |
| `mitigation/` | Offline mitigation-pilot analysis and checks |
| `results/` | Committed JSON/CSV experiment outputs and result summaries |
| `docs/` | Research specification, decisions, FL/mitigation plans and reports |
| `tests/` | Unit tests for preprocessing, evaluation and analysis utilities |
| `tools/` | Progress and dashboard utilities |

The `models/`, `federated/`, `event_trigger/` and some experiment subdirectories are currently package placeholders; the implemented training workflows live under `experiments/`. They are not separate deployed services.

## Environment setup (Ubuntu)

Python 3.12 is the project target. From the repository root:

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt
pytest -q
```

If `uv` is not installed, create the environment with `python3.12 -m venv .venv` and install using `python -m pip install -r requirements.txt`.

The Python dependencies are listed in `requirements.txt`. The ns-3/ms-van3t build is a separate native toolchain; follow `simulation/network/msvan3t/README.md` and record the actual simulator revisions and build environment when reproducing network runs. Do not assume that a fresh clone of upstream simulator repositories gives the same build.

## Rebuilding the processed dataset

The raw run directories are intentionally not committed. After making the run folders available locally, build a table from a batch directory:

```bash
python -m preprocessing.build_dataset /path/to/dataset_v3_runs --out data/processed/dataset_v3.csv
```

Each run folder must contain the packet, reselection, vehicle-map and metadata CSVs described in the docstring of `preprocessing/build_dataset.py`. The v3 job manifest is `simulation/network/msvan3t/dataset_v3_jobs.txt`; the confirmation manifest is `simulation/network/msvan3t/confirm_jobs.txt`.

## Reproducing the centralised baselines

With `data/processed/dataset_v3.csv` available:

```bash
python -m experiments.centralized_ml.train_baseline data/processed/dataset_v3.csv \
  --labels configs/labels.yaml --lookback 5 --horizon 3 --far 0.10 \
  --out results/baseline_v3_h3.reproduced.json

python -m experiments.centralized_ml.train_baseline data/processed/dataset_v3.csv \
  --labels configs/labels.yaml --lookback 5 --horizon 5 --far 0.10 \
  --out results/baseline_v3_h5.reproduced.json
```

The checked-in reference outputs are `results/baseline_v3_h3.json` and `results/baseline_v3_h5.json`. Exact dataset/run inputs and environment must match before comparing regenerated numbers.

## Reproducing the federated baselines

The FL experiment uses five traffic-level clients. Its training table combines the v3 and load-shape training runs; the confirmation runs are used only for scoring, not training. Build those processed tables first, then:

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

Repeat with horizon 5 and a separate settings/output filename for the secondary-horizon result. See `docs/fl-plan.md` and `docs/reproducibility.md` for the split definition and caveats.

## Tests and progress dashboard

```bash
pytest -q
python3 tools/dashboard/server.py
```

The dashboard is available at `http://127.0.0.1:8765` while the server is running.

## Reproducibility rules

- Keep run IDs, simulator seeds, schedules and run metadata with every simulation output.
- Split training and evaluation by complete runs/scenarios, never randomly by rows.
- Keep `configs/labels.yaml` frozen for the current v3 baseline unless a separately versioned experiment is intentionally created.
- Treat region-window rows as clustered within simulation runs; confidence intervals should resample at run level.
- Do not treat the confirmation set as an untouched final test set: it has already been used for earlier centralised confirmation analyses.
- Do not claim true CBR, standards-compliant DCC, real multi-machine FL, privacy guarantees or live predictive mitigation unless those capabilities are separately implemented and measured.

For the complete baseline inventory, commands, input requirements and current reproducibility gaps, see **[`docs/reproducibility.md`](docs/reproducibility.md)**.
