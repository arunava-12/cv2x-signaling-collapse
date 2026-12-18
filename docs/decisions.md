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

1. Build ms-van3t in an Ubuntu 22.04 arm64 VM/container (needs Docker Desktop/OrbStack or UTM; none installed yet).
2. Run a sample C-V2X Mode 4 application with SUMO and get PDR + latency out.
3. Find where SPS reselection happens in `src/cv2x` and add a log line per reselection.
4. Confirm CBR is measured (or add it).
5. Change one parameter (e.g. CAM rate or Tx power) mid-run from application code.
If 1–3 fail after ~1 week of effort, switch to the fallback.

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
