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
| 4 | CBR measured | ⚠️ Fixed two upstream bugs (missing `setNodeContainer`; `checkCBR` dropped idle nodes forever, so CBR was always empty when vehicles join late) — `patches/metric-supervisor-cbr.patch`. **Still not real CBR:** it sums *every other* vehicle's airtime regardless of distance, so values exceed 1 (mean 2 → 15 as traffic grows over 15 s). Usable as a network-load indicator only; a per-vehicle S-RSSI-based CBR is still needed |
| 5 | Change a parameter at run time | ✅ Tx power 23 → 0 dBm at t=15 s (sensing on, 30 s): PRR 0.975 → 0.935, latency 11.1 → 14.8 ms vs baseline |
| 6 | Sensing-based selection performance | ✅ **Fixed** (`patches/nr-ue-mac.patch`). (1) Exact speed-up of `GetNrSlTxOpportunities`: index predicted sensed transmissions by slot, skip candidate repetitions past the last sensed slot, replay matches in original order. (2) Opt-in attribute `NrUeMac::SkipIdleResourceSelection`: no keep/reselect for destinations with no buffered data (3GPP-consistent; changes random draws for idle UEs only). Speed with sensing: >240 s → **~1.7 s wall per simulated second** (30 s sim in 51 s, 106-vehicle map) |

**Exactness check of fix (1):** with `CV2X_VERIFY_SENSING=N` the MAC also runs the original algorithm on every 50th
candidate and compares. 30 s run: 600 checks, **0 mismatches**, 65 with slot matches, but **0 exclusions** — the
channel was never loaded enough to exclude a slot, so the exclusion path is not yet exercised. Re-run the check on a
denser scenario before relying on it.

**Open findings from these runs:**
- The congestion map is too light for collapse: no candidate was ever excluded by sensing, and the A/B reselection
  logs are identical despite the Tx power change (selection is effectively random when nothing is excluded). We need
  a much denser scenario (our SUMO highway at 150+ vehicles, smaller resource pool, or higher message rate).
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
