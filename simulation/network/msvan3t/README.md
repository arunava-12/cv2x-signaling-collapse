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

## NR checks (2026-12-19)

- `patches/nr-ue-mac-reselection-trace.patch` — adds trace source `SlResourceReselection` to `src/nr/model/nr-ue-mac.{h,cc}`.
  Apply inside `~/ms-van3t/ns-3-dev`: `patch -p1 < nr-ue-mac-reselection-trace.patch`.
- `cv2x-nr-checks.cc` — copy to `~/ms-van3t/ns-3-dev/scratch/`. Based on `v2v-congestion-nrv2x.cc`, adds
  `--resel-log`, `--cbr-log`, `--txpower-change`, `--change-at`, a once-per-second progress line on stderr,
  and the missing `setNodeContainer` call that CBR needs.
- ⚠️ `--enableSensing=true` is currently impractically slow (see `docs/decisions.md`, check 6).
