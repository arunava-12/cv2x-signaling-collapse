# Decision log

Record each design decision once it's made: what was chosen, why, and what was rejected.

---

## D-001 — Network simulator (OPEN, blocks Phase 2)

The PPT mentions both ns-3 (slide 5) and OMNeT++/Simu5G (slide 7). We need exactly one.

**Must-haves** — check each candidate against these before choosing:

1. Sidelink C-V2X: LTE-V2X Mode 4 and/or NR-V2X Mode 2 (distributed, UE-autonomous resource selection).
2. Sensing-based Semi-Persistent Scheduling (SPS) with reservation, reselection counter and reselection events we can log.
3. Per-packet outcomes: PDR vs distance, latency, collision / half-duplex losses.
4. CBR (and ideally CR) measurement, so congestion control is possible.
5. SUMO coupling (TraCI) for mobility.
6. A hook where an external controller (Python) can change parameters at run time: RRI, Tx power, MCS, reselection probability, packet rate.
7. Builds and runs on our machines (macOS arm64; a Linux VM/Docker is acceptable).

**Candidates to evaluate** (verify each claim against the current docs/repo; do not trust this list blindly):

| Candidate | Base | Notes to verify |
| --- | --- | --- |
| ms-van3t | ns-3 + SUMO | Vehicular framework with LTE-V2X / NR-V2X sidelink models and SUMO integration. Check supported OS (likely Ubuntu → needs VM/Docker on Mac). |
| ns-3 5G-LENA (NR-V2X branch) | ns-3 | NR sidelink Mode 2; check SPS/reselection logging and SUMO support. |
| OpenCV2X | OMNeT++ + SimuLTE | LTE Mode 4 with SPS; check maintenance status and OMNeT++ version. |
| Simu5G (+ Veins/Artery) | OMNeT++ | Check whether it implements *Mode 4/Mode 2 autonomous* sidelink, not only network-scheduled D2D. |
| WiLabV2Xsim | MATLAB | Strong LTE-V2X/NR-V2X sidelink + SPS + CBR model; no native SUMO (trace import possible). MATLAB licence required. |

**Recommendation pending evaluation:** prefer an ns-3-based option (ms-van3t first) because it matches slide 5 and the
SUMO+ns-3 pipeline; fall back to OpenCV2X/OMNeT++ only if the ns-3 option fails a must-have. Update slide 7 to match.

**Outcome:** _TBD_ — owner: _TBD_ — date: _TBD_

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
