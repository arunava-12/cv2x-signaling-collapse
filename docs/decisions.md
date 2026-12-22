# Decision log

Record each design decision once it's made: what was chosen, why, and what was rejected.

---

## D-001 — Network simulator (RECOMMENDED: ms-van3t; awaiting team/guide sign-off)

The PPT mentions both ns-3 (slide 5) and OMNeT++/Simu5G (slide 7). We need exactly one.

### Requirements

1. Sidelink C-V2X with UE-autonomous resource selection: LTE-V2X Mode 4 and/or NR-V2X Mode 2.
2. Sensing-based SPS with reservations, reselection counter and loggable reselection events.
3. Per-packet outcomes: PDR vs distance, latency, collision / half-duplex losses.
4. CBR measurement (needed for congestion control and as a feature).
5. SUMO coupling (TraCI).
6. Run-time parameter control from an external controller (RRI, Tx power, MCS, packet rate).
7. Runs on our machines (macOS arm64; Linux VM/container acceptable).

### Evaluation (desk research, 2026-12-18 — ✅ confirmed by source, ❓ must verify hands-on, ❌ fails)

| # | ms-van3t (ns-3) | ns-3 5G-LENA NR-V2X alone | OpenCV2X (OMNeT++) | Simu5G (OMNeT++) | WiLabV2Xsim (MATLAB) |
|---|---|---|---|---|---|
| 1 Autonomous sidelink | ✅ LTE-V2X Mode 4 (`src/cv2x`) + NR-V2X via CTTC module | ✅ NR Mode 2 | ✅ LTE Mode 4 (Rel-14) | ❌ sources describe **network-controlled** D2D only | ✅ LTE Mode 4 + NR Mode 2 |
| 2 SPS / reselection logs | ❓ model has SPS; logging likely needs code changes | ✅ sensing-based SPS | ✅ SB-SPS is its focus | — | ✅ core purpose |
| 3 PDR / latency / collisions | ✅ ETSI CAM/DENM apps + metrics | ❓ via own apps | ✅ | — | ✅ PRR vs distance built in |
| 4 CBR | ❓ | ❓ | ✅ | — | ✅ |
| 5 SUMO | ✅ native, one ns-3 node per SUMO vehicle | ❌ not built in | ✅ via Veins/Artery | ✅ via Veins | ❌ synthetic mobility or trace import |
| 6 Run-time control | ❓ C++ app logic; Python via ns3-ai / sockets | ❓ same | ❓ C++ | — | ✅ MATLAB, easy to modify |
| 7 Runs here | ❓ tested on Ubuntu 20.04/22.04 → needs Ubuntu VM/container on Mac | ❓ same | ❌ risky: last release 2021, needs OMNeT++ 5.x + INET 3.6.6 exactly | — | ✅ if MATLAB licence (check college licence) |
| Matches PPT | ✅ slide 5 (SUMO + ns-3) | partly | slide 7 (OMNeT++) | slide 7 | ❌ neither |

### Recommendation

**Primary: ms-van3t (ns-3 + SUMO), LTE-V2X Mode 4 first.** It is the only candidate that combines autonomous
sidelink, native SUMO coupling, ETSI safety-message applications and an actively maintained codebase, and it
matches slide 5. Start with LTE-V2X Mode 4 (simpler, better-studied SPS behaviour); NR-V2X Mode 2 is an extension.

**Fallback: WiLabV2Xsim** if ms-van3t fails the hands-on checks below. It is the strongest pure sidelink/SPS/CBR
model and easiest to modify, but has no SUMO coupling (we'd lose realistic mobility, or import SUMO traces) and
needs MATLAB.

**Rejected:** Simu5G (no evidence of autonomous Mode 4/Mode 2 — our core mechanism), OpenCV2X (stale toolchain,
high setup risk on Apple Silicon), 5G-LENA alone (ms-van3t already wraps it and adds SUMO).

**Action:** change slide 7 from "OMNeT++/Simu5G" to "ns-3 (ms-van3t)".

### Hands-on checks before final sign-off (Phase 2, week 3)

| # | Check | Status (2026-12-19) |
|---|---|---|
| 1 | Build ms-van3t on Ubuntu 22.04 arm64 | ✅ Built in OrbStack (`simulation/network/msvan3t/`). Needed gRPC 1.60 from source; ms-van3t's dependency step fails on arm64 |
| 2 | Run a sidelink example with SUMO, get PDR + latency | ✅ LTE-V2X Mode 4: PRR 0.987, 16.2 ms. NR-V2X Mode 2: PRR 0.983, 12.3 ms (30 s sim, ~10–13 s wall time). `results/msvan3t_smoke_test.csv` |
| 3 | Log each SPS reselection | ✅ NR: new trace source `SlResourceReselection` in `NrUeMac` (patch in `simulation/network/msvan3t/patches/`), logged by `cv2x-nr-checks.cc`. Records kept / reselected / no-resources / initial, plus candidate counts after sensing. LTE location known but not patched |
| 4 | CBR measured | ⚠️ Fixed two upstream bugs (missing `setNodeContainer`; `checkCBR` dropped idle nodes forever, so CBR was always empty when vehicles join late) — `patches/metric-supervisor.patch`. **Still not real CBR:** it sums *every other* vehicle's airtime regardless of distance, so values exceed 1 (mean 2 → 15 as traffic grows over 15 s). Usable as a network-load indicator only; a per-vehicle S-RSSI-based CBR is still needed |
| 5 | Change a parameter at run time | ✅ Tx power 23 → 0 dBm at t=15 s (sensing on, 30 s): PRR 0.975 → 0.935, latency 11.1 → 14.8 ms vs baseline |
| 6 | Sensing-based selection performance | ✅ **Fixed** (`patches/nr-ue-mac.patch`). (1) Exact speed-up of `GetNrSlTxOpportunities`: index predicted sensed transmissions by slot, skip candidate repetitions past the last sensed slot, replay matches in original order. (2) Opt-in attribute `NrUeMac::SkipIdleResourceSelection`: no keep/reselect for destinations with no buffered data (3GPP-consistent; changes random draws for idle UEs only). Speed with sensing: >240 s → **~1.7 s wall per simulated second** (30 s sim in 51 s, 106-vehicle map) |

**Exactness check of fix (1):** with `CV2X_VERIFY_SENSING=N` the MAC also runs the original algorithm on every 50th
candidate and compares. 30 s run: 600 checks, **0 mismatches**, 65 with slot matches, but **0 exclusions** — the
channel was never loaded enough to exclude a slot, so the exclusion path is not yet exercised. Re-run the check on a
denser scenario before relying on it.

### Dense scenario sweep (2026-12-19) — `results/msvan3t_density_sweep.csv`

2 km geo-referenced ring, 3 lanes each way, all vehicles present from t=0 (`simulation/sumo/build_ring_msvan3t.py`);
NR Mode 2, sensing on, `slProbResourceKeep=0.8`, skip-idle, 20 s, metrics after a 5 s warm-up.

| Vehicles | Band | PRR | Latency | Mean / min candidates left after sensing (of 80) | Reselections / UE / s | Kept |
|---|---|---|---|---|---|---|
| 50 | 40 MHz | 0.886 | 13.2 ms | 80 / 80 | 0.23 | 77 % |
| 100 | 40 MHz | 0.885 | 13.4 ms | 80 / 80 | 0.22 | 78 % |
| 200 | 40 MHz | 0.878 | 14.2 ms | 80 / 79 | 0.23 | 77 % |
| 250 | 40 MHz | 0.883 | 14.3 ms | 80 / 78 | 0.23 | 78 % |
| 100 | 10 MHz | 0.865 | 16.3 ms | 56 / 36 | 0.22 | 78 % |
| 200 | 10 MHz | **0.821** | **21.3 ms** | **39 / 17** | 0.23 | 77 % |

Findings:
1. **Degradation appears only with a realistic (10 MHz) pool.** At 40 MHz the channel never fills (≤ 2 slots excluded).
   At 10 MHz, 200 vehicles: PRR −6 points, latency +60 %, and sensing leaves as few as 17 of 80 candidates — just above
   the 20 % floor (16) where the standard starts raising the RSRP threshold. That threshold-raising regime is where
   "collapse" should start; we are at its edge.
2. **Exactness of the sensing speed-up is now fully verified:** 600 checks at 200 vehicles / 10 MHz, 0 mismatches,
   286 of them exercising the exclusion path.
3. **Reselection rate does not react to load** (0.22–0.23 per UE per second everywhere; ~77 % kept, consistent with
   `slProbResourceKeep=0.8`). In this model reselection is driven only by the counter, not by collisions — 5G-LENA
   does not appear to implement Rel-16 re-evaluation / pre-emption, the mechanisms that would make reselections grow
   with contention. **This matters for the research definition:** the "collisions → more reselections" feedback loop
   cannot emerge unless we implement re-evaluation (or define signaling overhead differently). Discuss with guide.
   The earlier ~10 reselections/UE/s on the upstream congestion map did not reproduce here — likely a property of
   that map/app; not investigated further.
4. **Hard limit: ≤ 255 vehicles per simulation.** 5G-LENA identifies senders by the 8-bit SCI 2-A source ID only
   (3GPP combines it with 16 MAC-header bits). Above 255, IDs alias; at 400 vehicles the receiver crashed
   (`NrSlBwpManagerUe::DoReceiveNrSlRlcPdu`). Fix candidate: carry the full 24-bit source ID in a packet tag.
   Until then, raise load via bandwidth / message rate, not vehicle count.
5. **ms-van3t's NR "load" metric ignores bandwidth** (identical at 10 and 40 MHz) — further confirmation it is
   summed airtime, not CBR.
6. **Cost:** with sensing, 200 vehicles ≈ 18 s wall per simulated second, 250 vehicles ≈ 28 s (one core each);
   9 runs fit in parallel. A 60 s run at 200 vehicles ≈ 18 min.
7. Only ~70 % of vehicles transmit (`active_ues`), presumably the default penetration rate — check `penetrationRate`.

### Stress grid (2026-12-19) — `results/msvan3t_stress_grid.csv`

Same ring and settings as the density sweep, 10 MHz, plus strictly periodic CAMs (`--cam-interval`, new patch
`patches/ca-basic-service-fixed-rate.patch`) with the SPS reservation period matched to the CAM interval. Offered load =
transmitting vehicles × CAMs per second (measured with the new CAM counter).

| Vehicles (transmitting) | CAM interval | Offered msgs/s | PRR | Latency |
|---|---|---|---|---|
| 100 (65) | 100 ms | 634 | 0.877 | 41.3 ms |
| 100 (65) | 50 ms | 1 262 | 0.812 | 30.1 ms |
| 200 (140) | 100 ms | 1 362 | 0.801 | 44.5 ms |
| 250 (177) | 100 ms | 1 721 | 0.751 | 45.1 ms |
| 200 (140) | 50 ms | 2 714 | 0.616 | 33.3 ms |
| 100 (65) | 20 ms | 3 148 | 0.563 | 28.0 ms |
| 250 (177) | 50 ms | 3 428 | 0.538 | 33.2 ms |
| 200 (140) | 20 ms | 6 769 | 0.267 | 25.6 ms |
| 250 (177) | 20 ms | 8 551 | 0.207 | 24.9 ms |

Findings:
1. **Strong degradation, but gradual — no cliff.** PRR falls monotonically from 0.88 to 0.21 as offered load grows
   ~13×. All 9 runs lie on one curve of PRR vs offered load (e.g. 100 veh @ 50 ms ≈ 200 veh @ 100 ms), so offered load is
   a strong predictor of degradation — good for the ML stage.
2. **Every run reaches the 20 % candidate floor** (min 16/80), i.e. the RSRP-threshold-raising regime is active in all of
   them; mean remaining candidates ~19–25.
3. **Signaling does not react to load:** reselections 0.23 / UE / s and ~77 % kept in every run. The reselection counter
   range scales with 100/RRI (3GPP), so reselections per second are constant by design. Degradation here is pure
   collision/half-duplex loss, not a reselection storm. This strengthens the earlier conclusion: the "collisions →
   reselections" loop needs Rel-16 re-evaluation/pre-emption, which 5G-LENA lacks.
4. Latency falls with shorter intervals only because the RRI (and hence the maximum wait for a reserved slot) shrinks.
5. **Memory:** a 250-vehicle run uses ≥ 1.3 GB; 9 parallel runs exceeded the 8 GB VM and the kernel killed two (re-run
   separately). Budget ~1.5 GB per dense run (≈ 5 in parallel on 8 GB), or give the VM more memory.
6. Upstream default RRI is 20 ms while dynamic CAMs come at ≤ 10 Hz, so most announced reservations go unused — a form
   of wasted "implicit signaling" worth noting in the report.

**Open findings from these runs:**
- The congestion map is too light for collapse (no candidate ever excluded) — addressed by the dense sweep above.
- With `slProbResourceKeep=0.8` only ~21 % of decisions were "kept" (666 kept vs 2 498 reselected) and reselections
  run ~10 per vehicle per second — far above the 3GPP counter range (25–75 transmissions at 20 ms RRI). Upstream
  behaviour, not caused by the fixes (same ratio with fix 1 only). Directly relevant to "excess signaling": investigate.
- `MetricSupervisor` scores each packet 3 s after sending, so runs < ~5 s report PRR 0 and per-window PDR labels need
  our own logging.
- `--sumo-port` must differ for parallel runs (upstream hard-codes 3400); `--sumo-seed` added for mobility seeds.
- One earlier 10 s run crashed with SIGSEGV at the very end; not reproduced in later 15 s / 30 s runs. Watch for it.


**Emerging recommendation:** use **NR-V2X Mode 2** as the main technology (CBR already measured, a
`v2v-congestion-nrv2x` example exists, it is the current 3GPP sidelink). Keep LTE Mode 4 as comparison only.
Confirm with the guide (see `guide-review-summary.md` Q2).

Sources: github.com/ms-van3t-devs/ms-van3t; ms-van3ts-documentation.readthedocs.io; 5g-lena.cttc.es/blog/16;
Ali et al., IEEE Access 2021 (doi 10.1109/ACCESS.2021.3090855); cs.ucc.ie/cv2x; McCarthy et al., arXiv:2103.13212;
github.com/V2Xgithub/WiLabV2Xsim; Simu5G/SimuLTE D2D papers (PMC6210015).

**Outcome:** recommended ms-van3t — owner: _TBD_ — sign-off: _TBD_

---

## D-002 — Model family for FL (PROPOSED)

- Baselines (centralised / local): Random Forest, XGBoost.
- FL model: small PyTorch MLP (or 1-D CNN/GRU over the input window). FedAvg needs averageable parameters; tree models don't average.
- Revisit federated XGBoost only if the MLP is far behind the tree baselines.

## D-003 — FL clients (PROPOSED)

Clients = road regions / RSUs with different traffic regimes (urban, highway, mixed) → naturally non-IID.
Minimum 3 clients; target 5–10 for meaningful FedAvg results.

## D-004 — Primary mitigation action (OPEN, depends on D-001)

Pick **one** action that the chosen simulator lets us change at run time. Ranked preference:
1. Risk-aware congestion control (adapt RRI / Tx power / MCS by predicted risk, compared with reactive CBR-based DCC).
2. Risk-aware resource reselection (adjust reselection probability / resource exclusion).
Safety constraint: never drop safety-message generation below the application minimum.

## D-005 — Definition of "signaling collapse" (DECIDED 2026-12-19: Option B; guide to confirm)

Options in `docs/guide-note-collapse-definition.md`. Adopted **Option B**: collapse = load-driven transition into
the Degraded state; signaling indicators are measured as features, not assumed causes. Option A (implement Rel-16
re-evaluation in 5G-LENA) kept as a stretch goal after the ML/FL stages. Research spec §1 and §3 updated.

Dataset instrumentation added for B (patches in `simulation/network/msvan3t/patches/`):
- per-packet delivery log in `MetricSupervisor` (`CV2X_PKT_LOG`): sender, position, neighbours within 150 m,
  receivers, latency — gives per-window, per-region PDR and latency (the upstream metric is one run-wide average);
- time-varying CAM schedule (`--cam-schedule t0:ms,t1:ms,...`) so each run passes through several load phases;
- vehicle → node → IMSI map, so SPS reselection events can be assigned to regions;
- `--prr-timeout 0.5`: packets are scored 0.5 s after sending instead of 3 s (later receptions are far beyond the
  100 ms budget anyway), so only the last 0.5 s of a run is lost.

### Pilot dataset runs: degradation persists after overload (2026-12-20)

> **Superseded in part (2026-12-22):** the persistence comes from the fixed 20 ms reservation period. See
> "Reservation-period test" below. It is not evidence of collapse in general.

60 s runs on the ring, 10 MHz, RRI 20 ms, CAM schedule 100 → 50 → 20 → 50 → 100 → 20 ms
(`0:100,12:50,22:20,32:50,42:100,50:20`). Mean PDR@150 m per phase:

| Phase | 100 veh | 100 veh, keep = 0 | 200 veh |
|---|---|---|---|
| 1 · 100 ms | 0.895 | 0.900 | 0.736 |
| 2 · 50 ms | 0.761 | 0.796 | 0.599 |
| 3 · 20 ms | 0.592 | 0.615 | 0.280 |
| 4 · 50 ms | 0.702 | 0.723 | 0.363 |
| 5 · **back to 100 ms** | **0.663** | **0.702** | **0.322** |

Controls (100 vehicles):
- constant 100 ms for 60 s: PDR 0.88–0.93 throughout → no drift over time;
- `slProbResourceKeep = 0` (5× more reselections): recovery barely better → not caused by keeping resources;
- `SkipIdleResourceSelection` off vs on, schedule 100 → 20 → 100 ms: post-overload PDR 0.717 vs 0.718 → **not caused
  by our patch**; it is upstream ms-van3t / 5G-LENA behaviour;
- losses are partial (each packet reaches ~66 % of neighbours instead of ~90 %; almost no packet is lost to all
  receivers) → receiver-side collisions, not a transmit backlog;
- vehicle density and speed constant (SUMO) → not mobility.

**Interpretation.** After an overload, the network stays degraded at a load it handled before — a self-sustaining
degradation (hysteresis). Sensing reports a *quieter* channel than at baseline (occupancy 0.29–0.40 vs 0.54) while
collisions are higher, i.e. the implicit SCI-based coordination no longer reflects real usage. Mechanism not yet
identified. Leading hypothesis: with the 20 ms reservation period and CAMs every 100 ms a vehicle transmits (and
announces) on only ~1 in 5 of its reserved occasions, so grants chosen during the overload overlap in ways the
sparse SCIs do not reveal. To test: (1) longer recovery phase — does it ever recover? (2) RRI matched to the CAM
interval, changed at run time.

**Consequences:**
- This is the strongest "collapse" evidence so far and fits Option B's definition directly (a transition into
  Degraded that outlasts its cause). Candidate mitigation (D-004): when risk is predicted, force fresh selection /
  adapt the reservation period to the message interval.
- Dataset design: start every run with a long light-load phase, vary vehicle counts mainly in 50–150 (at 200 vehicles
  even light load is Degraded under the calibrated thresholds: 209 of 224 pilot windows Degraded, 0 Normal), and use
  randomised schedules so onsets occur at different times.

### Dataset v1 and first centralised baseline (2026-12-21)

> **Superseded in part (2026-12-22):** onset counts, warning times and the H = 3 / 5 comparison below use the old
> definitions; see "Stricter warning metrics" at the end.

**Dataset** (`data/processed/dataset.csv`, not in git; rebuild with `preprocessing/build_dataset.py` from the 30
`ds*` runs listed in `simulation/network/msvan3t/dataset_jobs.txt`; pilot/control runs excluded): 6,720 rows =
30 runs × 4 regions × ~56 one-second windows. Labels: Normal 36 %, Warning 27 %, Degraded 37 %. Degraded share rises
with vehicle count (5 % at 50 → 62 % at 150) and CAM rate (25 % at 100 ms → 77 % at 20 ms).

Observations:
- Onsets are immediate: in 23 of 30 runs the road-wide PDR is below 0.75 in the first second of the first stress
  phase; there is no slow drift to predict before a load step.
- Hysteresis holds across the dataset: light-load PDR after the last stress phase is 0.38–0.93 vs 0.82–0.98 before
  (e.g. ds014_n125 0.87 → 0.44).
- At 150 vehicles even pre-stress light load is 0.77–0.84 (Warning).

**Baseline** (`experiments/centralized_ml/train_baseline.py`; `results/baseline_h3.json`, `results/baseline_h5.json`).
Target: Degraded in any of the next H windows (spec §5), L = 5 windows of the 12 features. Grouped 6-fold CV by run
(each fold = one replicate per vehicle count). Fixed hyperparameters, threshold 0.5. "Onset rows" = rows whose
current window is not Degraded, where reading the current state cannot help.

| H | Model | F1 | PR-AUC | False alarms | Missed | Onset-row F1 | Onset-row recall | Onset-row FAR | Onsets warned | Mean lead (windows) |
|---|---|---|---|---|---|---|---|---|---|---|
| 3 | persistence | 0.829 | – | 0.048 | 0.258 | – | 0 | 0 | 0 % | 0 |
| 3 | logistic | 0.849 | 0.936 | 0.113 | 0.177 | 0.420 | 0.343 | 0.076 | 46 % | 0.82 |
| 3 | XGBoost | 0.851 | 0.939 | 0.099 | 0.184 | 0.416 | 0.324 | 0.062 | 42 % | 0.68 |
| 5 | persistence | 0.780 | – | 0.038 | 0.342 | – | 0 | 0 | 0 % | 0 |
| 5 | logistic | 0.826 | 0.926 | 0.180 | 0.197 | 0.497 | 0.441 | 0.151 | 58 % | 1.43 |
| 5 | XGBoost | 0.829 | 0.932 | 0.184 | 0.190 | 0.503 | 0.453 | 0.157 | 57 % | 1.48 |

(322 region-level onsets; per-fold F1 range 0.66–0.90, lowest on fold 0 = the moderate-only runs.)

Reading: most of the headline F1 comes from persistence (degradation, once present, lasts). The models' real
contribution is on onset rows: they catch 32–45 % of upcoming transitions about 1–1.5 s ahead, at 6–16 % false
alarms. Linear and tree models perform the same, so the signal is simple; better gains are more likely from
features/target design than from model choice. Spec default is H = 3 (`configs/labels.yaml`); H = 5 was run as
well because it was proposed in discussion — **choice of H to be confirmed with the guide before FL work**.

### Reservation-period test: why delivery stays low after overload (2026-12-22)

100 vehicles, CAM 100 → 20 (at 10 s) → 100 ms (at 20 s), `rri_test_queue.sh`, data in `results/msvan3t_rri_test.csv`.
New option `--rri-schedule` changes the reservation period (RRI) at run time; each UE switches within 1 s, drops its grant
and selects afresh.

| Run | PDR 3–10 s | 11–20 s (overload) | 30–40 s | 50–59 s | 75–89 s |
|---|---|---|---|---|---|
| RRI fixed 20 ms, seed 1 | 0.916 | 0.587 | 0.665 | 0.659 | 0.712 |
| RRI fixed 20 ms, seed 2 | 0.895 | 0.574 | 0.576 | 0.573 | – |
| fixed, always reselect (keep = 0) | 0.904 | 0.596 | 0.716 | 0.724 | – |
| fixed, one fresh selection at 20 s | 0.864 | 0.590 | 0.649 | 0.693 | – |
| **RRI follows CAM interval, seed 1** | 0.965 | 0.617 | **0.977** | **0.967** | – |
| **RRI follows CAM interval, seed 2** | 0.946 | 0.563 | **0.975** | **0.968** | – |

- **The persistence needs the RRI / CAM mismatch.** With matched periods delivery recovers fully, in both seeds. With the
  fixed period it does not recover within 70 s, and fresh selection alone does not help.
- Overload itself still degrades delivery to ~0.6 in every variant.
- **Matching costs delay:** after the overload, p95 latency is ~96 ms against ~40 ms. Under the frozen thresholds 97 % of
  matched post-overload windows are therefore Warning (latency > 50 ms), and 4 of 116 per seed Degraded by latency alone.
- Scope: 100 vehicles, two seeds, one overload shape. Why the fixed period stays bad after an overload but not before it is
  still not explained at slot level.

**Consequences.** (1) Do not present the persistence as general evidence of collapse. (2) 1,105 of 2,490 Degraded labels
in dataset v1 (44 %) are light-load windows after an overload, so v1 and its baselines partly reflect this setting.
(3) PROPOSED: dataset v2 with RRI matched to the CAM interval, abrupt and gradual overloads, thresholds recalibrated from a
matched light-load baseline before training. (4) Matching the RRI is a strong non-ML baseline for D-004; any predictive
mitigation has to beat it.

### Stricter warning metrics (2026-12-22, dataset v1)

Definitions in `docs/research-spec.md` §6. 322 onsets → **106 sustained** ones; 74 of them start at a load increase.
Thresholds from inner cross-validation on training runs, ≤ 10 % false alarms on not-yet-Degraded windows.

| H | Model | Recall* | Precision* | PR-AUC* | FAR* | Onsets warned | Usable warning | False episodes / region-min |
|---|---|---|---|---|---|---|---|---|
| 3 | logistic | 0.391 | 0.529 | 0.466 | 0.092 | 25 % | 18 % | 1.3 |
| 3 | XGBoost | 0.377 | 0.552 | 0.495 | 0.081 | 25 % | 15 % | 1.4 |
| 5 | logistic | 0.328 | 0.625 | 0.545 | 0.089 | 27 % | 22 % | 0.8 |
| 5 | XGBoost | 0.319 | 0.657 | 0.563 | 0.075 | 28 % | 20 % | 0.9 |

\* on windows that are not yet Degraded. At an equal false-alarm budget the horizons are close; H = 3 stays the main target
because it was fixed beforehand. The earlier "about 1 s of warning" claim is withdrawn. Other checks: latency alone caused 4 of
2,490 Degraded labels; `cand_ref` replaced by the fixed pool size (80) with no change to the data; without PDR, latency
and neighbour counts XGBoost F1 (H = 3) falls from 0.851 to 0.765, below persistence (0.829).

### Label limits version 2 (DECIDED 2026-12-22)

Normal: PDR ≥ 0.90. Warning: 0.80–0.90. Degraded: PDR < 0.80. **Delay no longer labels**; it is still measured, reported and
used as an input. File: `configs/labels.yaml`; version 1 is kept in `configs/labels_v1.yaml` and still reproduces dataset v1.

Calibration: 10 light-load runs (CAM 100 ms, matched reservations, 40 s, 50–150 vehicles, 2 seeds;
`results/msvan3t_light_load.csv`, 1,440 region-windows).

| Vehicles | Mean PDR | p10 | Lowest window | Normal under v2 |
|---|---|---|---|---|
| 50 | 0.995 | 0.992 | 0.856 | 99 % |
| 75 | 0.978 | 0.938 | 0.832 | 96 % |
| 100 | 0.973 | 0.938 | 0.889 | 99 % |
| 125 | 0.961 | 0.933 | 0.865 | 98 % |
| 150 | 0.934 | 0.908 | 0.821 | 92 % |

- Limits come from the densest case, so a quiet network is not labelled Warning just for being dense.
- p95 delay settles at 89–95 ms at every vehicle count without overload. Likely cause (not verified at slot level): a message
  waits for the next reserved slot, up to one 100 ms period. A delay limit would label that, not congestion.
- Known effect: abrupt overloads jump from Normal to Degraded, so Warning may be rare outside the gradual runs.

**Dataset v2 is prepared but not started** (waiting for the go-ahead; guide question B1): 60 runs of 60 s in
`simulation/network/msvan3t/dataset_v2_jobs.txt`, 30 abrupt (`v2_NNN`) and 30 gradual (`v2_gNNN`, 100 → 80 → 60 → 50 → 40 → 30 →
20 ms, some with a milder peak), new seeds, `RRISCHED=match`. The simulator now accepts every 10 ms reservation period up to
100 ms; a repeated light-load run gave a byte-identical packet log.
