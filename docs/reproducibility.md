# Reproducibility and baseline record

Reference repository state: `37a2fddcde64362ab2e93e85dddf54628999faff` (25 December 2026).

This document records the inputs and commands needed to rerun the existing baselines. It also distinguishes what is reproducible from the committed repository alone and what still requires the original simulation outputs.

## 1. What is committed

The repository contains:
- source code for preprocessing, centralised ML, FedAvg and event-triggered FedAvg;
- frozen label configuration in `configs/labels.yaml`;
- simulation job manifests, including `simulation/network/msvan3t/dataset_v3_jobs.txt` and `confirm_jobs.txt`;
- JSON/CSV result artifacts under `results/`;
- tests under `tests/`.

The repository does **not** contain the full raw simulation run directories or processed dataset CSVs. The `data/raw/`, `data/processed/` and `data/clients/` locations are ignored by Git (only their `.gitkeep` files are tracked). A clean clone therefore cannot independently regenerate the reported numerical results without access to the original run outputs or rerunning the simulator.

Do not overwrite the checked-in reference results when reproducing them. Use a `.reproduced.json` suffix and compare the new files afterwards.

## 2. Fixed configuration

| Item | Current baseline |
|---|---|
| Radio/network | NR-V2X sidelink Mode 2 in ms-van3t/ns-3 |
| Road layout | One ring layout |
| Traffic levels | 50, 75, 100, 125 and 150 vehicles on the road |
| Radio-equipped share | Approximately 70% |
| Region count | 4 |
| Window size | 1 second |
| Lookback | 5 windows |
| Main prediction horizon | 3 seconds |
| Secondary horizon | 5 seconds |
| Label thresholds | Normal PDR ≥ 0.90; Warning 0.80–<0.90; Degraded <0.80 |
| False-alarm budget | 0.10 |
| Features | 12, listed in `preprocessing/build_dataset.py` |
| Split unit | Complete simulation runs/scenarios, not random rows |

The label thresholds are frozen in `configs/labels.yaml`. Do not tune them against model performance. p95 latency is measured but does not determine the current health label. The simulator's summed airtime/load field is not true per-vehicle CBR.

## 3. Rebuild processed tables from existing run folders

Each simulation run directory must contain:
- `pkt.csv`
- `resel.csv`
- `map.csv`
- `meta.csv`

The expected columns and processing logic are documented in `preprocessing/build_dataset.py`.

Build each batch separately so the train/test provenance remains visible:

```bash
python -m preprocessing.build_dataset /path/to/dataset_v3_runs \
  --labels configs/labels.yaml --out data/processed/dataset_v3.csv

python -m preprocessing.build_dataset /path/to/load_shape_runs \
  --labels configs/labels.yaml --out data/processed/dataset_shapes.csv

python -m preprocessing.build_dataset /path/to/confirmation_runs \
  --labels configs/labels.yaml --out data/processed/dataset_confirm.csv
```

The paths above are placeholders for the actual batch directories under the machine's `~/runs/` location. Preserve the original run folders and their `meta.csv` files.

### Simulation job manifests

- v3 training/evaluation dataset: `simulation/network/msvan3t/dataset_v3_jobs.txt` (60 runs; 5 vehicle levels, sudden and gradual load patterns).
- Load-shape training extension: `simulation/network/msvan3t/shape_jobs.txt` (used with v3 for the FL training pool).
- Confirmation set: `simulation/network/msvan3t/confirm_jobs.txt` (30 runs; separate confirmation patterns).

The job manifests document intended run IDs, traffic schedules, ports, durations and seeds. For a true simulator rerun, also record the exact ns-3/ms-van3t source revisions, applied patch state, compiler/toolchain versions, SUMO version, environment variables and run command. The setup notes in `simulation/network/msvan3t/README.md` describe a historical Ubuntu 22.04 arm64/OrbStack build; verify them against the machine actually used rather than assuming they are identical to the current Ubuntu installation.

## 4. Centralised ML reference baseline

The centralised script performs grouped cross-validation by run. It reports row metrics, not-yet-Degraded metrics, onset-based warning metrics and run-level bootstrap intervals. It evaluates persistence, a PDR rule, logistic regression and XGBoost.

Run the main horizon:

```bash
python -m experiments.centralized_ml.train_baseline data/processed/dataset_v3.csv \
  --labels configs/labels.yaml --lookback 5 --horizon 3 --far 0.10 \
  --out results/baseline_v3_h3.reproduced.json
```

Run the secondary horizon:

```bash
python -m experiments.centralized_ml.train_baseline data/processed/dataset_v3.csv \
  --labels configs/labels.yaml --lookback 5 --horizon 5 --far 0.10 \
  --out results/baseline_v3_h5.reproduced.json
```

### Committed reference metadata

| Reference file | Runs | Folds | Scored rows | Lookback | Horizon |
|---|---:|---:|---:|---:|---:|
| `results/baseline_v3_h3.json` | 60 | 6 | 11,760 | 5 | 3 s |
| `results/baseline_v3_h5.json` | 60 | 6 | 11,280 | 5 | 5 s |

The six folds hold out complete runs, with sudden and gradual run types represented within the fold assignment. Region-window rows from the same run are not independent samples; use run-level uncertainty estimates.

## 5. Federated baseline reference

The FL comparison uses five traffic-level clients (50, 75, 100, 125 and 150 vehicles). The training pool consists of 90 runs (v3 plus load-shape runs); the confirmation pool consists of 30 runs. The confirmation runs were not used to train the FL model or choose its settings, but they have already been scored in earlier centralised confirmation analyses. They are therefore **not an untouched final test set**.

Choose settings on the training pool only:

```bash
python -m experiments.periodic_fl.fedavg select \
  --train data/processed/dataset_v3.csv data/processed/dataset_shapes.csv \
  --horizon 3 --split traffic --out results/fl_settings_h3.reproduced.json

python -m experiments.periodic_fl.fedavg select \
  --train data/processed/dataset_v3.csv data/processed/dataset_shapes.csv \
  --horizon 5 --split traffic --out results/fl_settings_h5.reproduced.json
```

Score the confirmation pool:

```bash
python -m experiments.periodic_fl.fedavg score \
  --train data/processed/dataset_v3.csv data/processed/dataset_shapes.csv \
  --test data/processed/dataset_confirm.csv \
  --settings results/fl_settings_h3.reproduced.json \
  --horizon 3 --split traffic --out results/fl_h3.reproduced.json

python -m experiments.periodic_fl.fedavg score \
  --train data/processed/dataset_v3.csv data/processed/dataset_shapes.csv \
  --test data/processed/dataset_confirm.csv \
  --settings results/fl_settings_h5.reproduced.json \
  --horizon 5 --split traffic --out results/fl_h5.reproduced.json
```

### Committed FL result snapshot

| Horizon | Local PR-AUC | Federated PR-AUC | Central PR-AUC | FL usable-warning share |
|---|---:|---:|---:|---:|
| 3 s | 0.3784 | 0.3820 | 0.3830 | 36.6% |
| 5 s | 0.3997 | 0.4162 | 0.4173 | 52.4% |

These are the committed outputs in `results/fl_h3.json` and `results/fl_h5.json`, not guaranteed values for a different software environment or a regenerated simulator dataset. The H=3 settings recorded in `results/fl_settings_h3.json` are learning rate 0.3, one local pass and 73 rounds; H=5 uses its own separately selected settings. The FL implementation runs clients in one process and counts communication; it does not perform real network communication.

## 6. Environment and input fingerprint

Before running an experiment, capture the current commit, working-tree state, Python/platform details, key package versions and SHA-256 hashes of the input files:

```bash
python tools/capture_environment.py \
  --input data/processed/dataset_v3.csv \
  --input configs/labels.yaml \
  --input requirements.txt \
  --input experiments/centralized_ml/train_baseline.py \
  --out results/reproducibility/baseline_h3_environment.json
```

For the FL experiment, include both training CSVs, the confirmation CSV, the selected settings JSON and the FL source files as additional `--input` arguments. The output directory is ignored by Git because the manifest is machine- and dataset-specific.

Also record the native simulator details separately:

```bash
sumo --version
git -C ~/ms-van3t rev-parse HEAD
git -C ~/ms-van3t/ns-3-dev rev-parse HEAD
git -C ~/ms-van3t/ns-3-dev status --short
```

If the simulator source checkout paths differ, adjust those commands. Keep the patch files and patch-application order with the run record.

## 7. Validation checklist

- [ ] Activate the intended Python 3.12 environment.
- [ ] Run `pytest -q` and retain the output.
- [ ] Confirm the dataset file hashes and row/run counts.
- [ ] Confirm the exact label configuration and prediction horizons.
- [ ] Confirm that train and test run IDs do not overlap.
- [ ] Capture the environment manifest before training.
- [ ] Write regenerated outputs to new filenames.
- [ ] Compare regenerated JSON against the committed reference JSON.
- [ ] Record any difference in package versions, simulator revision, seeds or source files.

## 8. Known reproducibility gaps

1. Raw run folders and processed CSV datasets are not tracked in Git, so the checked-in results cannot be fully regenerated from a clone alone.
2. The repository does not include a single automated script that creates the three processed data tables and their FL split from raw runs. The run IDs and split provenance must be preserved explicitly.
3. The simulator setup instructions describe a historical OrbStack/Ubuntu 22.04 arm64 environment. The exact simulator source revisions and complete build environment must be captured for future reruns.
4. The FL confirmation set has already been used in centralised confirmation analyses. A genuinely untouched test set is needed for a final independent evaluation.
5. The current FL experiment is a single-process simulation; communication byte counts are estimates, not measured network traffic.

These limitations are intentional disclosures, not reasons to discard the existing baselines.
