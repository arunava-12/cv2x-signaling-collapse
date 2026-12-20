# ms-van3t setup (OrbStack Ubuntu 22.04 arm64)

Reproduces the working build from 2026-12-19. Run inside the Ubuntu machine (`orb -m cv2x`).

1. Create the machine on the Mac: `orb create ubuntu:jammy cv2x`
2. Install build packages (note: **no** `libc6-dev-i386` — it does not exist on arm64, which breaks
   ms-van3t's own `sandbox_builder.sh install-dependencies`):
   ```bash
   sudo apt-get install -y g++ python3 python3-dev python3-pip cmake ninja-build git ccache pkg-config \
     sqlite3 libsqlite3-dev unzip gdb gsl-bin libgsl-dev libgslcblas0 libgsl27 libxml2 libxml2-dev libc6-dev \
     libboost-all-dev libssh-dev libssl-dev libopencv-dev build-essential autoconf libtool lsb-release qtbase5-dev
   ```
3. `./01_clone_assemble.sh` — clones ms-van3t, runs `sandbox_builder.sh` (fetches CTTC ns-3-dev + NR-V2X),
   installs SUMO 1.20 via pip (no arm64 build of the tested 1.18 exists).
4. `./02_grpc_and_build.sh` — builds gRPC 1.60 (bundles protobuf 25, matching the pre-generated
   `src/carla/proto/*.pb.*` files) into `/usr/local`, then configures and builds ns-3 (optimized, -j6).
   The `carla` module cannot be skipped: `automotive` (incl. `MetricSupervisor`) includes its headers.
   Ubuntu's own gRPC/protobuf packages are too old and lack CMake config files.

Run scripts with `setsid nohup ... &` so a dropped `orb` session does not kill the build. Total ≈ 15 min on 9 cores.

Smoke test (headless — `--sumo-gui=false` is required, there is no display):

```bash
export PATH=$HOME/.local/bin:$PATH; cd ~/ms-van3t/ns-3-dev
./ns3 run --no-build "v2v-emergencyVehicleAlert-ltev2x --sim-time=30 --sumo-gui=false --met-sup=true --csv-log-cumulative=$HOME/runs/lte_cum"
./ns3 run --no-build "v2v-emergencyVehicleAlert-nrv2x --simTime=30 --sumo-gui=false --met-sup=true --csv-log-cumulative=$HOME/runs/nr_cum"
```
(Note the different time flags: `--sim-time` for LTE, `--simTime` for NR.) Results: `results/msvan3t_smoke_test.csv`.

## Our patches and test program (2026-12-19)

Apply inside `~/ms-van3t/ns-3-dev` after building (then `./ns3 build`):

```bash
patch -p1 < patches/nr-ue-mac.patch               # reselection trace + sensing speed-up + SkipIdleResourceSelection
patch -p1 < patches/metric-supervisor.patch       # CBR bookkeeping fixes + per-packet log (CV2X_PKT_LOG)
cp cv2x-nr-checks.cc scratch/
```

`cv2x-nr-checks` options (besides the upstream `v2v-congestion-nrv2x` ones): `--resel-log`, `--cbr-log`,
`--txpower-change`, `--change-at`, `--skip-idle`, `--sumo-port` (distinct per parallel run), `--sumo-seed`.
Prints `PROGRESS sim_s=… wall_s=…` to stderr every simulated second.

Recommended sensing run:

```bash
./ns3 run --no-build "cv2x-nr-checks --sumo-gui=false --met-sup=true --enableSensing=true \
  --slProbResourceKeep=0.8 --skip-idle=true --simTime=30 --sumo-port=3410 \
  --resel-log=$HOME/runs/resel.csv --cbr-log=$HOME/runs/cbr.csv --csv-log-cumulative=$HOME/runs/cum"
```

Exactness self-check of the sensing speed-up: prefix with `CV2X_VERIFY_SENSING=600` (compares against the original
algorithm on every 50th candidate, prints `VERIFY-SENSING … mismatches=…`).

## Dense ring scenarios and sweep

```bash
python3 build_ring_msvan3t.py ~/scenarios 50 100 200 250      # from simulation/sumo/, run inside Ubuntu
./ns3 run --no-build "cv2x-nr-checks --sumo-gui=false --met-sup=true --enableSensing=true --slProbResourceKeep=0.8 \
  --skip-idle=true --simTime=20 --bandwidthBandSl=100 --sumo-port=3630 \
  --sumo-folder=$HOME/scenarios/ring_200/ --mob-trace=cars.rou.xml --sumo-config=$HOME/scenarios/ring_200/map.sumo.cfg \
  --resel-log=$HOME/runs/x_resel.csv --cbr-log=$HOME/runs/x_cbr.csv --csv-log-cumulative=$HOME/runs/x_cum"
python3 summarise_runs.py ~/runs x:200:10
```
`bandwidthBandSl` is in 100 kHz units (100 = 10 MHz). Keep vehicles ≤ 255 (8-bit SCI source ID limit).

## Stress runs (fixed CAM rate)

`patch -p1 < patches/ca-basic-service-fixed-rate.patch` adds `CV2X_CAM_INTERVAL_MS` (set by `--cam-interval=MS`) for
strictly periodic CAMs and a global CAM counter printed as `CAMS-SENT total=…`. Match the SPS period:
`--cam-interval=50 --ReservationPeriod=50`. Summarise with `python3 summarise_runs.py RUN_DIR name:vehicles:MHz --sim-time 20`.
Dense runs need ~1.5 GB each: run ≤ 5 at once on the 8 GB VM.

## Dataset runs (Option B)

`dataset_run.sh RUN_ID VEHICLES SCHEDULE PORT [SIMTIME]` (copy to `~/` in the Ubuntu machine) runs one ring scenario
at 10 MHz with a time-varying CAM schedule and writes `~/runs/dataset/RUN_ID/{pkt,resel,map,meta}.csv`.
Example schedule: `0:100,12:50,22:20,32:50,42:100,50:20` (seconds:CAM interval in ms).
New program options: `--cam-schedule`, `--pkt-log`, `--veh-map`, `--prr-timeout` (use 0.5).

Build the table on the Mac (OrbStack exposes the machine's files under `~/OrbStack/cv2x/`):

```bash
.venv/bin/python -m preprocessing.build_dataset ~/OrbStack/cv2x/home/$USER/runs/dataset --out data/processed/dataset.csv
```

### Full dataset generation

```bash
python3 make_dataset_jobs.py --out dataset_jobs.txt        # 30 randomised runs (committed: dataset_jobs.txt)
nohup ./dataset_queue.sh ~/runs/dataset_jobs.txt 5 > ~/runs/dataset_queue.log 2>&1 &   # inside Ubuntu, 5 at a time
```
Each run gets its own seed (SUMO `--sumo-seed` and ns-3 `RngRun`), recorded in `meta.csv`. The queue skips finished
runs, so it can simply be restarted after an interruption. It also reserves an estimated peak memory per run
(500 MB + 12 MB per vehicle) and keeps the total under `MEM_CAP_MB` (11000): OrbStack is set to 12 GB
(`orb config set memory_mib 12288`); at the default 8 GB, five 150-vehicle runs ran out of memory.
Keep the Mac awake: a sleeping Mac stalls the VM.
