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

- **The persistence needs the RRI / CAM mismatch** (at 100 vehicles; dataset v2 later showed 4 dense matched runs that did not recover either, see the end). With matched periods delivery recovers fully, in both seeds. With the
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

**Dataset v2 job list** (run overnight 22–23 Dec, see next section): 60 runs of 60 s in
`simulation/network/msvan3t/dataset_v2_jobs.txt`, 30 abrupt (`v2_NNN`) and 30 gradual (`v2_gNNN`, 100 → 80 → 60 → 50 → 40 → 30 →
20 ms, some with a milder peak), new seeds, `RRISCHED=match`. The simulator now accepts every 10 ms reservation period up to
100 ms; a repeated light-load run gave a byte-identical packet log.

### Dataset v2 and retrained baselines (2026-12-23)

**Provisional: part of the data after overloads is wrong (receive-window fault, last section). Replaced by dataset v3, see the end of this file. Do not quote these model results.**

60 of 60 runs completed, 13,440 region-windows (`data/processed/dataset_v2.csv`, not in git): Normal 69 %, Warning 13 %,
Degraded 18 %, nearly the same mix in sudden and gradual runs. 152 sustained onsets: 83 sudden-run, 69 gradual-run. The window just
before the onset was labelled Warning in 64 of 69 gradual and 29 of 83 sudden onsets.

One model trained on both kinds, 6 folds, each holding out one run of each kind per vehicle count. New reference `pdr_rule`: alarm
when the current PDR is below a limit. All limits set on training runs only, budget 10 % false alarms on not-yet-Degraded windows.
Usable = warning still leaves time after the feature delay. Brackets: 95 % interval, resampling runs.

| Test runs | Model (H = 3) | Usable warnings | PR-AUC* | FAR* | False episodes / region-min |
|---|---|---|---|---|---|
| sudden | PDR rule | 20 % [10, 34] | 0.240 | 0.105 | 1.7 |
| sudden | logistic | 16 % [6, 26] | 0.229 | 0.099 | 1.5 |
| sudden | XGBoost | 19 % [9, 30] | 0.273 | 0.098 | 1.8 |
| gradual | PDR rule | 75 % [64, 86] | 0.567 | 0.096 | 1.7 |
| gradual | logistic | 86 % [75, 94] | 0.558 | 0.106 | 1.3 |
| gradual | XGBoost | 94 % [88, 100] | 0.685 | 0.095 | 1.2 |

\* on windows not yet Degraded. H = 5 gives the same picture (`results/baseline_v2_h5.json`). Median usable time over warned gradual
onsets (H = 3): 3.0 s XGBoost, 1.5 s PDR rule.

Checks on the gradual result:
- **Trained on sudden runs only, XGBoost gives 39 % [27, 51] on gradual runs, below the PDR rule (75 %).** The gain over the rule
  appears only when the model has seen ramps of this shape, and all 30 ramps use the same 100 → … → 20 ms order. It may partly be
  learning our schedule. Do not claim it generalises before testing on differently shaped load.
- Without load, sensing, reselection-count and latency inputs: 83 % [72, 92].
- Without PDR, latency and neighbour counts: 83 % [72, 94] on gradual runs at 1.1 false episodes / region-min.
- Sudden overloads: no model beats the PDR rule. A step in load has no precursor in these inputs.
- Metrics are not comparable with v1 (different labels, reservations and run mix).

**Problem found: slow recovery in dense runs.** Of 49 runs with at least 10 s after the last overload, 4 stay below PDR 0.80 at the
end (0.60–0.71): v2_g039 and v2_g059 (125 vehicles), v2_g045 and v2_g060 (150). All had a 20 ms peak and matched reservations; PDR
kept falling at normal load. `results/dataset_v2_recovery.csv`, script `simulation/network/msvan3t/recovery_check.py`.
- The CAM schedule switches every vehicle at the same instant, so after 20 ms → 100 ms all messages stay inside one 20 ms part of
  each 100 ms (checked in 3 runs: busiest 20 ms holds 27–29 % before, 100 % after). This is a simulation artefact.
- That it causes the slow recovery is **not shown**: other runs bunch just as much and recover. Density and peak also matter.
- Load increases do not bunch messages, but windows after an overload and second overloads may be affected. 13 of 152 sustained
  onsets start at normal load.
- Tested the same day: bunching is not the cause, see the next section.

### Message-phase test: bunching does not cause the slow recovery (2026-12-23)

New option `CV2X_CAM_REPHASE` (`caBasicService.cc`) changes only the first message gap after a slow-down. `spread`: even phases over the
new interval (the fix). `shuffle`: new phases inside the same 20 ms band (control, still bunched). Unset gives a byte-identical log
in a short 50-vehicle run. The 4 runs were repeated with the same seeds in both modes (`rephase_jobs.txt`,
`results/msvan3t_rephase_test.csv`); all 8 are identical to the originals up to the load drop.

PDR in the last 5 scored seconds (before the overload it was 0.92-0.97):

| Run | Original | Spread (fix) | Shuffle (control) |
|---|---|---|---|
| g039, 125 vehicles | 0.71 | 0.71 | 0.71 |
| g059, 125 vehicles | 0.69 | 0.68 | 0.68 |
| g045, 150 vehicles | 0.68 | 0.69 | 0.69 |
| g060, 150 vehicles | 0.60 | 0.60 | 0.61 |

- Spreading worked (busiest 5 ms: 1.6-1.9 x an even share instead of 5.7-8.8 x) but changes PDR by a few points for the first
  seconds at most. **Message bunching is ruled out as the main cause in these runs.**
- The decline repeats within about 0.03 in all three versions, so it follows something the versions share: vehicle movement, or
  state left by the overload. Mean neighbour counts before and after are similar, so plain density does not explain it.
- Not yet separated: overload versus elapsed time. The light-load runs lasted 40 s, and these declines run past that.
  Tested the same day, see the next section.
- `spread` is the more realistic setting for future runs.

### No-overload control: the overload triggers the slow recovery (2026-12-23)

**Explained by a simulator fault, see the next section. Not a network effect.**

The same 4 vehicle patterns and seeds, 60 s at a constant 100 ms (`noload_jobs.txt`, `results/msvan3t_noload_control.csv`). All 4
are identical to the originals until the originals start raising the load.

PDR at 54-59 s:

| Run | Vehicles | No overload | With overload |
|---|---|---|---|
| g039 | 125 | 0.97 | 0.71 |
| g059 | 125 | 0.97 | 0.69 |
| g045 | 150 | 0.92 | 0.68 |
| g060 | 150 | 0.94 | 0.60 |

- Without overload no second after 40 s falls below 0.91. Vehicle positions, neighbour counts and offered load at the end are the
  same in each pair, so **in these runs the earlier overload is what lowers PDR at normal load**, 14-20 s after it ended.
- With the message-phase test: matched reservations, no bunching, and still no recovery within the simulated time.
- **Limits.** (1) These 4 runs were chosen because they did not recover; other dense runs with a 20 ms peak did (e.g. g050, g054,
  g055). (2) How long it lasts is unknown: runs end 14-20 s after the load drop. (3) The mechanism is unknown. It may be real
  Mode 2 behaviour or state kept by the simulator (sensing history, grants, HARQ), including our run-time reservation change.
  Do not present it as signaling collapse until (3) is settled.
- Next: repeat one run (g059) with a longer tail and per-UE MAC logging, and a variant that clears each kind of state after the
  load drop, to see which one restores PDR.

### Mechanism found: receive-window fault in the simulator (2026-12-23)

**Fault.** ns-3's NR sidelink uses the LTE RLC UM receiver (`lte-rlc-um.cc`): 10-bit sequence numbers and a 512-number window. If a
receiver misses about 512-1023 PDUs of a sender (10-20 s at 20 ms), that sender's new PDUs look old and are discarded until the
numbers catch up (up to ~51 s at 100 ms). The radio had received them correctly.

**Test.** `CV2X_RLC_RESYNC_MS=1000` restarts the window after 1 s without any PDU from that sender; `CV2X_RLC_STATS` counts wrong
rejections. Patch `lte-rlc-um-window.patch`, jobs `rlc_jobs.txt`, results `results/msvan3t_rlc_window_test.csv`. Option off:
byte-identical log. Option on: same transmissions in all 4 pairs.

| Run | Peak overload, original / fixed | 2-7 s after, original / fixed | 54-59 s, original / fixed |
|---|---|---|---|
| g039 (125) | 0.480 / 0.481 | 0.84 / 0.97 | 0.71 / 0.97 |
| g059 (125) | 0.479 / 0.480 | 0.83 / 0.97 | 0.69 / 0.98 |
| g045 (150) | 0.364 / 0.365 | 0.80 / 0.94 | 0.68 / 0.94 |
| g060 (150) | 0.382 / 0.385 | 0.70 / 0.93 | 0.60 / 0.95 |

Without the fix, g059 run for 100 s: wrong rejections are 0 % of received PDUs on the ramp, 0.2 % at the peak, 33 % at 40-80 s and
0.3 % after 90 s; PDR falls to 0.63 and returns above 0.95 about 45 s after the load drop.

**Conclusions.**
- The slow recovery is a simulator fault. With matched reservations and the fix, all 4 runs recover within a few seconds.
- The loss during the overload is not caused by it in these 4 runs (at most 0.003 difference in PDR at the peak). Later found: this
  holds for first overloads, not for second overloads in the same run (dataset v3 section).
- A crude position-only estimate matched the loss size in some failing runs but wrongly predicted loss in runs that recovered; which
  runs are hit is therefore not explained in detail.
- To confirm: that NR RLC UM (TS 38.322, clause 6.2.2.3) puts no sequence number on unsegmented PDUs, so real radios would not do
  this. The clause text has not been checked.

**Extent.** A wrong rejection needs a sender that has already sent at least 512 PDUs. By that bound (an upper limit, not a count):

| | Rows possibly affected | Of these, after an overload | Degraded rows after an overload, possibly affected | Sustained onsets possibly affected |
|---|---|---|---|---|
| v1 (6,720 rows) | 48 % | 32 % of all rows | 1,031 of 2,490 | 28 of 106 |
| v2 (13,440 rows) | 47 % | 36 % of all rows | 571 of 2,480 | 37 of 152 |

- The 40 s light-load runs stay below 512 PDUs per sender, so the label limits (0.90 / 0.80) stand.
- The v1 / reservation-period result (fixed 20 ms period does not recover, matched does) must be repeated with the fix before it is
  used: long light-load tails after 20 ms phases are exactly where this fault acts.
- Done next: regenerated as dataset v3 with `CV2X_RLC_RESYNC_MS=1000` and `CV2X_CAM_REPHASE=spread`, see below.

### Dataset v3 and retrained baselines (2026-12-24)

**Current dataset; replaces v2.** Same 60 schedules and seeds as v2, plus the receive-window fix and `spread` message timing
(`dataset_v3_jobs.txt`). 60 of 60 runs completed, 13,440 rows (`data/processed/dataset_v3.csv`, not in git), 0 wrong rejections in
about 220 million received PDUs. v1 and v2 files are kept.

**v2 against v3** (both changes together; the earlier tests point to the receive-window fix as the one that restores recovery):
- 18 of 60 v2 runs had PDR at least 0.05 lower than v3 after an overload, at every vehicle count, not only the 4 dense runs first named.
- First overloads: PDR within 0.012 in all 60 runs. Second overloads (15 runs): 0.05 higher on average in v3, up to 0.18.
- Degraded windows at normal load: 573 in v2, 10 in v3. Lowest PDR after an overload in v3: 0.94 (from 2 s after the drop).

| | Normal | Warning | Degraded | Sustained onsets (sudden / gradual) | Onsets at normal load |
|---|---|---|---|---|---|
| v2 | 69 % | 13 % | 18 % | 83 / 69 | 13 |
| v3 | 75 % | 11 % | 14 % | 97 / 61 | 0 |

**Models**, same features, folds, scoring and settings as v2; H = 3, limits set for 10 % false alarms on training runs only:

| Test runs | Model | Usable warnings v2 | Usable warnings v3 | PR-AUC* v3 | FAR* v3 | False episodes / region-min v3 |
|---|---|---|---|---|---|---|
| sudden | PDR rule | 20 % | 9 % [3, 20] | 0.178 | 0.111 | 1.8 |
| sudden | logistic | 16 % | 10 % [4, 20] | 0.180 | 0.108 | 1.4 |
| sudden | XGBoost | 19 % | 15 % [7, 27] | 0.268 | 0.097 | 1.8 |
| gradual | PDR rule | 75 % | 80 % [69, 90] | 0.562 | 0.091 | 1.7 |
| gradual | logistic | 86 % | 90 % [80, 97] | 0.581 | 0.088 | 1.2 |
| gradual | XGBoost | 94 % | 97 % [92, 100] | 0.696 | 0.100 | 1.5 |

\* on windows not yet Degraded. Brackets: 95 % interval, resampling runs. H = 5 gives the same picture. Median usable time over warned
gradual onsets (H = 3): 3.0 s XGBoost, 1.5 s PDR rule. The onsets differ between v2 and v3, so small changes are not evidence.

**What it means.**
- Gradual overloads: the v2 result survives the fix.
  **It does not hold on other ramp shapes, see the load-shape test result below. Do not quote the 97 % alone.**
- **It still does not generalise, and looks worse than in v2.** Trained on sudden runs only, XGBoost warns usefully for 21 % [7, 37] of
  gradual onsets (39 % in v2) and logistic regression for 7 %, against 77 % for the PDR rule in the same setup.
- The gain over the PDR rule relies on the load and sensing inputs: without them XGBoost gives 87 % [76, 96], overlapping the rule's
  80 % [69, 90]. Without PDR, latency and neighbour counts it gives 95 % [88, 100]. All 30 ramps have the same 100 -> ... -> 20 ms order,
  so the model may be recognising our ramp.
- Sudden overloads: no model gives useful warning; all intervals overlap.
- Next: gradual runs with differently shaped ramps (other step orders, speeds, peaks, ramps that stop before overload), used for testing
  only. Then repeat the reservation-period test with the fix.

Files: `results/baseline_v3_{h3,h5,h3_train_sudden,h3_no_load,h3_no_perf}.json`, `results/dataset_v3_recovery.csv`.

### Load-shape test: plan, written before any result (2026-12-24)

**Question.** Does the 97 % on gradual runs hold on ramps the model has not seen? All 30 v3 ramps use the same step order.

**Runs.** 30 runs of 60 s, `simulation/network/msvan3t/shape_jobs.txt` (from `make_shape_jobs.py`), new seeds, same fixes as v3. Six
shapes, one run per vehicle count: fast, slow, wobble (load falls back between steps), stop (moderate load meant to stay below
overload), plateau (long holds, late rise), triangle (also falls in steps).

**Scoring, fixed in advance.**
- Train on all 60 v3 runs; set alarm limits from v3 only; no refitting, tuning or limit changes on the new runs.
- Same models, features and metrics as v3, H = 3 (main) and H = 5. Compare usable warnings with the PDR rule, with run-resampled
  intervals, over all shapes together and then per shape (5 runs each, so per-shape numbers are only indicative).
- The stop runs mainly test false alarms. If some of them do degrade, they stay in and are reported.
- If XGBoost does not beat the PDR rule here, the v3 advantage is reported as specific to our ramp.
- Added before any model result was seen: usable warnings of each model minus the PDR rule on the same onsets, with a run-resampled
  95 % interval (`experiments/centralized_ml/shape_test.py`), and the same scores without the stop runs.

### Load-shape test: result (2026-12-24)

**XGBoost does not beat the PDR rule on new ramp shapes.** By the rule set in advance, its v3 advantage is specific to our ramp.

30 of 30 runs completed, 0 wrong rejections, 6,720 rows (`data/processed/dataset_shapes.csv`, not in git): Normal 73 %, Warning
14 %, Degraded 13 %. 71 sustained onsets. Trained and limits set on v3 only, scored once.

| H = 3, all shapes | Usable warnings v3 (gradual) | Usable warnings, new shapes | Minus PDR rule | PR-AUC* | FAR* | False episodes / region-min |
|---|---|---|---|---|---|---|
| PDR rule | 80 % | 51 % [37, 65] | | 0.385 | 0.128 | 2.0 |
| logistic | 90 % | 66 % [49, 83] | +15 points [2, 29] | 0.400 | 0.115 | 1.4 |
| XGBoost | 97 % | 55 % [37, 72] | +4 points [-10, 18] | 0.463 | 0.137 | 1.9 |

\* on windows not yet Degraded. Brackets: 95 % interval, resampling runs. The false-alarm budget was 0.10; all three exceed it here.

| Usable warnings, H = 3 | Onsets | PDR rule | logistic | XGBoost |
|---|---|---|---|---|
| slow | 13 | 54 % | 100 % | 100 % |
| plateau | 13 | 85 % | 85 % | 69 % |
| triangle | 12 | 67 % | 67 % | 50 % |
| wobble | 17 | 29 % | 41 % | 47 % |
| fast | 15 | 27 % | 47 % | 13 % |
| stop | 1 | 1 of 1 | 1 of 1 | 1 of 1 |

- Per shape there are only 5 runs, so these rows are indicative. Both models do best on the slow ramp, the shape closest to v3 (same
  order of steps, only finer).
- Logistic regression is ahead of the rule at H = 3, but at H = 5 the interval touches zero: +13 points [-1, 27]. Weak evidence.
- One stop run (sh_g401, 50 vehicles) had one onset, 4 Degraded windows. It stays in, as planned. Without stop runs the picture is the same.
- Limits: one road layout, 30 runs, the same simulator settings. These runs have now been seen, so they are no longer an untouched
  test set: anything tuned on them needs new runs to confirm it.
- Next, exploratory: train on v3 plus five shapes, test on the sixth, to see whether varied training ramps help.

Files: `results/shape_test_{h3,h5}.json`, `experiments/centralized_ml/shape_test.py`.

### Varied-training check: plan, written before any result (2026-12-24)

**Question.** Does training on several ramp shapes help on a shape the model has not seen? Exploratory: the shape runs were already
seen in the load-shape test, so this can suggest, not confirm.

- Six rounds. Each trains on the 60 v3 runs plus five shapes (25 runs) and scores the sixth (5 runs). Results are pooled over rounds.
- Same models, features, settings and metrics. No tuning. H = 3 is the main result, H = 5 the sensitivity check.
- Alarm limits come from the training runs of that round only, in 6 folds: fold k holds out v3 repetition k and, for five of the
  folds, one whole shape. So limits are set on shapes the model did not train on. The PDR rule's limit is set on the same rows.
- Compared on the same onsets, with run-resampled 95 % intervals: varied training minus v3-only training, and varied training minus
  the PDR rule. Both the limits and the training data change, so false-alarm rate and PR-AUC (needs no limit) are reported alongside.
- "Helps" needs the interval against v3-only to lie above zero without a higher false-alarm rate. "Beats the rule" needs the interval
  against the PDR rule (limit from the same round) to lie above zero. Anything else is reported as not shown.
- Known confound: 85 training runs instead of 60, so a gain could come from more data as well as more variety.

### Varied-training check: result (2026-12-24)

**Varied training did not help.** XGBoost got no better on unseen shapes and logistic regression did not change.

| 71 onsets | Usable, v3-only training | Usable, varied training | Varied minus v3-only | Varied minus PDR rule | FAR* v3-only -> varied | PR-AUC* v3-only -> varied |
|---|---|---|---|---|---|---|
| PDR rule, H = 3 (limit only) | 51 % | 48 % | | | 0.128 -> 0.117 | 0.385 |
| logistic, H = 3 | 66 % | 66 % | 0 points [-6, 5] | +18 points [7, 31] | 0.115 -> 0.114 | 0.400 -> 0.419 |
| XGBoost, H = 3 | 55 % | 49 % | -6 points [-18, 3] | +1 point [-14, 18] | 0.137 -> 0.119 | 0.463 -> 0.413 |
| logistic, H = 5 | 63 % | 63 % | 0 points [-7, 7] | +15 points [4, 27] | 0.107 -> 0.112 | 0.514 -> 0.502 |
| XGBoost, H = 5 | 59 % | 52 % | -7 points [-18, 2] | +4 points [-12, 21] | 0.160 -> 0.125 | 0.544 -> 0.498 |

\* on windows not yet Degraded. The v3-only columns reproduce the load-shape test.

- XGBoost: part of the drop is fewer alarms (lower FAR), but PR-AUC, which needs no limit, also fell. A drop is not shown either:
  the intervals include zero.
- Logistic regression meets the "beats the rule" criterion at both horizons, at about the same false-alarm rate. Its own score did not
  change; the lead grew because the rule's limit became stricter. These are the same 71 onsets as before, so this is not
  independent support for the load-shape test and needs new runs to confirm.
- All methods still exceed the 0.10 false-alarm budget (0.11 to 0.13).
- Only 5 extra shapes with 5 runs each were added, on one road layout; much more varied data could still behave differently.
- Consequence: logistic regression is the model to carry forward for now, with the PDR rule as the baseline to beat.

Files: `results/varied_test_{h3,h5}.json`, `experiments/centralized_ml/varied_test.py`.

### Confirmation test: plan, written before any run (2026-12-24)

**Question.** Does logistic regression really give more usable warnings than the PDR rule on load shapes nobody has looked at?

**Runs.** 30 runs of 60 s, `simulation/network/msvan3t/confirm_jobs.txt` (from `make_confirm_jobs.py`), seeds 401-430, same simulator
settings as v3 and the shape runs. Six new shapes, one run per vehicle count: random, creep, double, bursts, edge, near_miss
(meant to stay below overload). No run id, seed or schedule is shared with an earlier job list.

**Scoring, fixed in advance.** Same as the load-shape test, `shape_test.py`, unchanged apart from the new shape names.
- Train on the 60 v3 runs and set limits from them only, for the PDR rule too. No tuning, no refitting, scored once.
- **Main comparison (one only):** logistic minus PDR rule, usable warnings, all 30 runs, H = 3, run-resampled 95 % interval.
- **Confirmed** if that interval lies above zero and the false-alarm rate of logistic is not higher than the rule's. If the interval is
  above zero but the false-alarm rate is higher, or the interval includes zero, it is reported as not confirmed.
- Secondary, reported but not decisive: H = 5, XGBoost, per shape (5 runs each), and training on v3 plus the 30 shape runs.
- All runs count, including near_miss runs that do degrade. Earlier shape runs are not pooled into the main comparison.
- What it cannot show: one road layout, one simulator. The comparison is with this PDR rule at a 10 % false-alarm budget on v3.

### Confirmation test: result (2026-12-25)

**Not confirmed, narrowly.** Logistic regression gave 41 % usable warnings against 30 % for the PDR rule: +11 points, 95 % interval
[-1, 23]. The interval includes zero, so by the rule set in advance the lead is not confirmed. Its false-alarm rate was lower.

30 of 30 runs completed, settings as planned, 0 wrong rejections in 111 million PDUs, 6,720 rows
(`data/processed/dataset_confirm.csv`, not in git): Normal 76 %, Warning 13 %, Degraded 11 %. 82 sustained onsets, none in the
near_miss runs. Trained and limits set on v3 only, scored once.

| All 30 runs | Usable, H = 3 | Minus PDR rule, H = 3 | FAR*, H = 3 | False episodes / region-min | Usable, H = 5 | Minus PDR rule, H = 5 | FAR*, H = 5 |
|---|---|---|---|---|---|---|---|
| PDR rule | 30 % [17, 45] | | 0.119 | 2.3 | 33 % | | 0.123 |
| **logistic (main comparison: H = 3)** | 41 % [27, 57] | **+11 points [-1, 23]** | 0.105 | 1.6 | 49 % | +16 points [2, 30] | 0.114 |
| XGBoost | 50 % [32, 67] | +20 points [9, 30] | 0.129 | 1.9 | 56 % | +23 points [11, 36] | 0.178 |

\* on windows not yet Degraded.

| Usable warnings, H = 3 | Onsets | PDR rule | logistic | XGBoost |
|---|---|---|---|---|
| random | 23 | 43 % | 39 % | 61 % |
| bursts | 18 | 0 % | 0 % | 0 % |
| creep | 15 | 53 % | 87 % | 87 % |
| double | 13 | 31 % | 54 % | 38 % |
| edge | 13 | 23 % | 38 % | 69 % |

Secondary, not decisive:
- Trained on v3 plus the 30 shape runs, H = 3: PDR rule 28 %, logistic 44 % (+16 points [6, 27], FAR 0.097 against 0.109), XGBoost
  43 % (+15 points [5, 25], FAR 0.095). H = 5: logistic +18 points [6, 31], XGBoost +17 points [5, 30]. These intervals are above
  zero, but this was a secondary analysis and cannot replace the main one.
- XGBoost was ahead here with v3-only training, but with more false alarms than the rule, and it was not ahead in the load-shape test
  (+4 points [-10, 18]). The ranking of the two models changed between test sets, so neither is shown to be the better one. This
  withdraws "logistic regression is the model to carry forward" as a performance claim; it can still be chosen for simplicity.
- Nobody warns usefully in the bursts runs: the load jumps to overload in one step, like the sudden runs in v3.
- Usable warnings depend strongly on how the load rises: the rule gives 80 % on v3 ramps, 51 % on the shape runs, 30 % here.
- These runs are now seen too. Limits: one road layout, one simulator.

Files: `results/confirm_test_{h3,h5}.json`, `results/confirm_test_{h3,h5}_train_v3_shapes.json`.

### Note: vehicle counts mean vehicles on the road, not radios (2026-12-25)

`cv2x-nr-checks.cc` has a default `penetrationRate = 0.7`, which our run scripts never set. So about 70 % of the vehicles carry a radio:
"150 vehicles" is roughly 90-110 transmitting vehicles and "50" roughly 30-40 in the runs sampled, varying
with the seed. This settles the open item from the 2026-12-19 sweep ("check `penetrationRate`"). This is the same in v3, the shape runs and the
confirmation runs, so comparisons between them hold. `n_senders` counts real transmitters, so the model inputs are right. Any text
that gives a vehicle count must say this. Found while verifying the confirmation runs.

### Federated learning, stage 1: result (2026-12-25)

Plan and rules: `docs/fl-plan.md`. Five clients (traffic levels), logistic regression, trained on 90 runs (v3 + load-shape), scored once
on the 30 confirmation runs (82 onsets; already used for central models, so not an untouched test set).

- **Better than each client training alone? Not shown.** PR-AUC +0.004 [-0.019, 0.025] at H = 3, +0.017 [-0.013, 0.039] at H = 5.
- **About as good as central training? Yes**, by the margin set in advance (-0.03): -0.001 [-0.011, 0.011] at H = 3, -0.001
  [-0.006, 0.005] at H = 5.

| Mean of 5 clients | PR-AUC*, H = 3 | Usable, H = 3 | FAR*, H = 3 | PR-AUC*, H = 5 | Usable, H = 5 | FAR*, H = 5 |
|---|---|---|---|---|---|---|
| PDR rule | 0.292 | 28 % | 0.100 | 0.341 | 30 % | 0.107 |
| local only | 0.378 | 45 % | 0.096 | 0.400 | 48 % | 0.110 |
| **federated** | 0.382 | 37 % | 0.090 | 0.416 | 52 % | 0.120 |
| central | 0.383 | 41 % | 0.092 | 0.417 | 48 % | 0.101 |
| central XGBoost (reference) | 0.373 | 43 % | 0.088 | 0.429 | 48 % | 0.095 |

\* on windows not yet Degraded. PR-AUC is averaged over clients; usable warnings and FAR are over all clients together.

- **Read the "as good as central" result with care:** at H = 3 local-only training passes the same margin (-0.005 [-0.029, 0.019]). With
  18 runs each, every client already has enough data for this simple model, so there is little for sharing to add.
- **Usable warnings point both ways:** federated minus local is -9 points [-16, -1] at H = 3 and +5 points [-2, 13] at H = 5. At H = 3
  federated training gave fewer usable warnings than training alone, with slightly fewer false alarms.
- Federated minus PDR rule: PR-AUC +0.090 [0.040, 0.146] at H = 3 and +0.075 [0.027, 0.129] at H = 5.
- **Newcomer test** (a client that took no part in training), mean PR-AUC: shared model 0.369, the other clients' local models 0.306,
  its own local model 0.378 (H = 3); 0.412, 0.345 and 0.400 (H = 5). The shared model beat the average borrowed model for all five clients at
  both horizons. No interval was planned, so this is indicative: sharing looks most useful for an RSU without data of its own.
- Per client the picture is mixed: at H = 3 the quietest client (50 vehicles, 6 onsets) did better alone (0.244 against 0.199), the busiest
  did better with sharing (0.417 against 0.371).
- Easy case (four road sections as clients), H = 3: federated minus local +0.006 [-0.022, 0.027], minus central -0.002 [-0.012, 0.007].
- **Data sent per client:** 73 rounds, 18 kB up (and about as much down), against 194 kB for its raw table, about 11 times less.
- Settings from the training runs: step size 0.3, 1 local pass, 73 rounds (H = 3) and 77 (H = 5). The step size is the largest one
  offered, so a larger one might need fewer rounds. Seeds 0 to 4 give PR-AUC 0.377 to 0.385 at H = 3.
- Limits: one road layout, one program on one computer, simple model, test runs seen before.

Files: `experiments/periodic_fl/fedavg.py`, `results/fl_{h3,h5,road_h3}.json`, `results/fl_settings_{h3,h5,road_h3}.json`.

### Federated learning, stage 2 (event-triggered): result (2026-12-25)

Rules: `docs/fl-plan.md`, sections 6 and 11. Same data, clients and settings as stage 1; only the sending rule differs. Scored once.

**Not a success by the rules set in advance.** At H = 3 (the main case) it saved almost no uploads. At H = 5 it saved 41 % with no
measurable loss, but simply stopping normal FedAvg earlier did just as well, so the trigger itself is not shown to help.

| | Trigger T | Uploads | Saved | PR-AUC | Minus normal FedAvg | Minus same-uploads control |
|---|---|---|---|---|---|---|
| H = 3 normal FedAvg | | 365 | | 0.382 | | |
| H = 3 event-triggered | 0.02 | 363 | **0.5 %** (needed 30 %) | 0.382 | -0.000 [-0.002, 0.000] | -0.000 [-0.002, 0.000] |
| H = 5 normal FedAvg | | 385 | | 0.416 | | |
| H = 5 event-triggered | 0.05 | 227 | 41 % | 0.418 | +0.002 [-0.006, 0.006] | -0.001 [-0.008, 0.004] |
| H = 5 normal FedAvg, 46 rounds (control) | | 230 | 40 % | 0.419 | +0.003 [-0.007, 0.011] | |

- **Near miss in choosing T:** at H = 3, T = 0.05 would have cut uploads by about half in cross-validation, but its score there missed the
  cut-off by 0.00001 (0.40089 against 0.40090). The rule was kept; T = 0.05 was not scored on the test runs.
- At H = 5 usable warnings and false alarms were 52 % and 0.123, against 52 % and 0.120 for normal FedAvg. The control gave 45 %
  and 0.095; the difference in usable warnings, +7 points [-2, 18], is not shown.
- Larger triggers save far more in cross-validation (T = 0.1: 86 % at H = 3, 42 % at H = 5) but lose about 0.007 to 0.013 PR-AUC there.
- Clients take one pass of small random batches with a large step, so their weights keep moving a little every round; a small trigger
  therefore rarely stops them.
- The training runs never change here, so there is no real "event". A trigger may be worth more when traffic changes over time and
  clients keep learning; this setup cannot test that.
- Messages are small in any case: about 18 kB per client for the whole training.

Files: `experiments/event_triggered_fl/event_fedavg.py`, `results/fl_event_{h3,h5}.json`, `results/fl_event_settings_{h3,h5}.json`.

### Mitigation pilot: result (2026-12-25)

Plan and rule: `docs/mitigation-plan.md`, sections 6 and 11. 8 of 8 runs completed; settings, groups (same radios and groups within each
pair), sending rates and completeness checked; 0 wrong rejections. Scored once.

**Passed: sending less can prevent breakdowns here.** Always slow cut breakdown time by 61 % (needed 30 %), and blackouts fell by 2.9
percentage points (allowed: a rise of at most 0.5).

| Vehicles | Degraded section-seconds (of 216): no action, always slow | Mean PDR | Blackout share |
|---|---|---|---|
| 75 | 45, 0 | 0.85, 0.96 | 4.0 %, 1.0 % |
| 100 | 73, 19 | 0.82, 0.92 | 6.7 %, 2.7 % |
| 125 | 76, 37 | 0.82, 0.90 | 6.1 %, 4.0 % |
| 150 | 107, 60 | 0.80, 0.87 | 6.9 %, 4.0 % |
| All | 301, 116 | | 6.4 %, 3.5 % |

**But in this setup always slow is better on every measure, so an early warning has nothing left to add.** It has fewer breakdowns, fewer
blackouts and, on average, fresher information about controlled vehicles in all four pairs (for example 157 ms against 191 ms at 100 vehicles).
Always slow never needs a warning; the best a model could do is to come close to it. The final test as planned would most likely only show that.

- **Why:** the steady rates are too fast for a calm road. Before the surge, 3 to 6 % of the links to controlled vehicles are already in
  blackout without action, against 1 to 4 % when always slow, and at 150 vehicles 10 of 28 section-seconds are already Degraded.
- **Fast sending does have a benefit, but it is hidden.** For receivers without any blackout in that second, information was fresher
  with fast sending, for example 37 ms against 68 ms at 75 vehicles before the surge. The long gaps outweigh this in the average.
- **Limit of the action:** at the surge peak, always slow leaves 0 of 56 (75 vehicles), 19 (100), 35 (125) and 52 (150) section-seconds
  Degraded. At 150 vehicles slowing down hardly helps during the peak itself.
- The expected delivery values in section 11 were a few points too high (for example 0.73 and 0.82 at 100 vehicles against 0.77 and 0.87).
- Four pairs, one surge shape, one road layout: a check of size, not a statistical test. The phase and freshness breakdowns were made after
  seeing the result and are descriptive.
- **PROPOSED before step 2:** change the design so that fast sending is really worth having in calm traffic (lighter calm load), and count
  its benefit (share of links with information newer than a fixed age). Then always slow has a price, and a warning can be worth
  something. Write the change into the plan and repeat the 8-run pilot before any training runs.

Files: `mitigation/pilot_check.py`, `results/mitigation_pilot.json`, `simulation/network/msvan3t/mitigation_{run,queue}.sh`,
`mitigation_pilot_jobs.txt`, `patches/mitigation-groups-and-gaps.patch`.

### Second mitigation pilot: passed, but only in a narrow spot (2026-12-25)

Rules, calibration and the short tests: `docs/mitigation-plan.md`, section 12. The four-level pilot proposed above was replaced after the calibration
showed that only 75 vehicles could meet both conditions. Final pilot: 75 vehicles, 4 seeds, controlled radios every 60 ms against always 100 ms, surge
of the other radios to 20 ms. 8 of 8 runs valid (settings, groups, rates, 0 wrong rejections). Scored once.

| Condition | Result | Limit | Met |
|---|---|---|---|
| Breakdown time, always slow against no action | 6 s against 19 s (68 % less) | at least 30 % less | yes |
| Blackout share over the run | 0.7 points lower | at most 0.5 higher | yes |
| Calm traffic: information at most 100 ms old, 60 ms against 100 ms | 18.8 points more | at least 5 more | yes |
| Calm traffic: blackout share, 60 ms against 100 ms | 0.39 points more | at most 0.5 more | yes, just |

**Both conditions hold, so there is a place where a well-timed warning could beat always slow. It is small:**

- **Few breakdowns:** 19 of 864 section-seconds, and only 2 sustained ones (3 Degraded seconds in a row after 3 without) in 4 runs. The planned test
  of 20 scenarios would give about 10. The confirmation test had 82 and still left an interval of about 24 points. Reaching a similar number would
  take roughly 160 scenarios x 5 setups = 800 runs, on the order of 40 hours or more.
- **One traffic level:** at 50 vehicles there is hardly anything to prevent; from 100 vehicles up, the calibration and the first pilot suggest that
  sending every 100 ms all the time is the better choice anyway. The calibration had one short run per level.
- **It depends on the freshness limit:** with 200 ms instead of 100 ms, always slow is also fresher in calm traffic, and no trade-off is left.
- The rate (60 ms) and the traffic level were chosen from calibration runs because they looked best, so this is the most favourable case, not a typical one.
- My expectation that this surge causes no breakdown was wrong (8 % at the peak).

**PROPOSED:** do not run steps 2 to 4 as planned. Report the result as a map of where a warning can matter: too little traffic, nothing to prevent; too
much, always slow wins; in between, a narrow range. That statement holds for this road layout, simulator setup, surge type and action only.

Files: `mitigation/{calm_check,surge_check,pilot2_check}.py`, `results/mitigation_{calm,surge75,pilot2}.json`, `patches/mitigation-freshness.patch`,
`mitigation_{calib,calm,surge75,surge75_slow}_jobs.txt`.

### Mitigation closed for now; options kept open (DECIDED 2026-12-25)

The team chose to stop the mitigation part at the finding above and to bring the guide's report up to date first (option A). Steps 2 to 4 of
`docs/mitigation-plan.md` are not run. Kept for later, times are rough guesses because nothing is designed yet:

| Option | What | When it makes sense | Rough size |
|---|---|---|---|
| B | A different action, e.g. lower transmit power or smaller messages | If the guide wants a stronger mitigation part | About half a day for build and pilot |
| C | The big test at 75 vehicles, predicting against reacting | Only if the guide asks for it | 40+ hours of runs plus the live control |
| D | A second road layout, to see whether the main findings hold | Strengthens every result; before a paper | About a day, some 30 runs |

Suggested order after the report: a proper literature search, then D, then B if wanted. Report: `docs/reports/progress-report-2026-12-25.pdf`.
