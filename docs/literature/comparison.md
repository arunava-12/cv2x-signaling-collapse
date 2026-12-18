# Literature comparison (Phase 1 — first pass, 2026-12-18)

**Status:** built from abstracts and search snippets. Before citing any entry in the report, open the full paper and
confirm authors, venue, year, method and results. Columns marked ❓ were not visible in what was read.

Legend for the last five columns — does the paper do this?
**Pred** = predicts *future* network degradation · **SL** = C-V2X sidelink Mode 4/Mode 2 · **FL** = federated learning ·
**ET** = event-triggered updates · **Mit** = acts on the network (mitigation/control)

## A. Sidelink SPS behaviour — the mechanism behind "implicit signaling collapse"

| # | Paper | What it shows | Pred | SL | FL | ET | Mit |
|---|---|---|---|---|---|---|---|
| A1 | Molina-Masegosa & Gozalvez, LTE-V2X Mode 4 under realistic mobility (VTC-Spring 2017; also IEEE VT Magazine 2017) | Reliability depends heavily on sensing-based SPS; packet collisions are the main problem; proposes a scheduling modification | – | ✅ | – | – | ✅ |
| A2 | Molina-Masegosa, Gozalvez, Sepulcre — configuration of C-V2X Mode 4 (MSN 2018) | Which Mode 4 parameters matter under different load/traffic | – | ✅ | – | – | ❓ |
| A3 | Gonzalez-Martín, Sepulcre, Molina-Masegosa, Gozalvez — analytical models of Mode 4 (arXiv:1807.06508) | PDR vs distance split into half-duplex, sensing, propagation and **collision** errors → candidate features/labels | – | ✅ | – | – | – |
| A4 | Nabil et al., performance analysis of sensing-based SPS (arXiv:1804.10788) | Reservation interval strongly affects performance; reselection probability matters little in dense highway | – | ✅ | – | – | – |
| A5 | Gu et al., access collision probability in C-V2X Mode 4 (VTC 2021) | Analytical collision model for SPS | – | ✅ | – | – | – |
| A6 | Jeon, Kuk, Kim (arXiv:1811.03924) | Announce planned reselections in advance to reduce collisions | – | ✅ | – | – | ✅ |
| A7 | McCarthy et al., OpenCV2X & aperiodic traffic (arXiv:2103.13212) | SPS breaks down with aperiodic traffic | – | ✅ | – | – | – |
| A8 | Ali, Lagén, Giuppone, Rouil — NR V2X Mode 2 simulator (IEEE Access 2021, doi 10.1109/ACCESS.2021.3090855) | Standard-compliant NR Mode 2 system-level model in ns-3 5G-LENA | – | ✅ | – | – | – |
| A9 | Resource allocation in C-V2X: a review (arXiv:2401.15756) | Survey; good source for related work | – | ✅ | – | – | – |

## B. Congestion control (the reactive baseline we compare against)

| # | Paper | What it shows | Pred | SL | FL | ET | Mit |
|---|---|---|---|---|---|---|---|
| B1 | Congestion control in IEEE 802.11p and sidelink C-V2X (arXiv:2001.08495) | CBR is the basis of decentralised congestion control (DCC) → our experiment-A baseline | – | ✅ | – | – | ✅ reactive |
| B2 | Bhadauria et al., DRL congestion control for C-V2X (2021) | **Centralised** DRL congestion control | – | ❓ | – | – | ✅ |
| B3 | Abdalla et al., proactive congestion management with LSTM (arXiv:2410.09656, VTC-Fall 2024) | **Closest to our prediction idea**: predicts congestion with LSTM, then prioritises safety packets | ✅ | ❓ | – | – | ✅ |

## C. ML inside sidelink scheduling

| # | Paper | What it shows | Pred | SL | FL | ET | Mit |
|---|---|---|---|---|---|---|---|
| C1 | Lusvarghi & Merani, ML for CAM timing in LTE-V2X Mode 4 (IEEE TVT 2022) | Forecast message timing → better reservations, fewer collisions; fully decentralised | ✅ traffic | ✅ | – | – | ✅ |
| C2 | McCarthy & O'Driscoll, GRU predicts inter-packet arrival (arXiv:2311.08227) | Deep learning to fix SPS with aperiodic traffic in NR-V2X | ✅ traffic | ✅ | – | – | ✅ |
| C3 | Rokoni et al., ML for sidelink MCS selection + drive-test dataset (arXiv:2309.17086) | Real sidelink dataset; possible validation data | – | ✅ | – | – | ✅ |

## D. Predictive QoS (PQoS)

| # | Paper | What it shows | Pred | SL | FL | ET | Mit |
|---|---|---|---|---|---|---|---|
| D1 | Boban, Giordani, Zorzi — Predictive QoS (IEEE Network 2021, arXiv:2109.09376) | Defines PQoS: give applications advance notice of QoS changes. **Standard reference for our "predict before degradation" framing** | ✅ | – | – | – | – |
| D2 | NR-V2X QoS prediction with nested cross-validation (arXiv:2404.06286) | ML QoS prediction for NR-V2X; summarises earlier C-V2X PQoS work | ✅ | ❓ | – | – | – |
| D3 | Hernangómez et al., Berlin V2X dataset (arXiv:2212.10343) | Real multi-vehicle LTE-sidelink dataset for QoS prediction | ✅ | ✅ | – | – | – |
| D4 | Survey: AI/ML in 6G-V2X (arXiv:2506.09512) | Recent survey incl. FL and QoS prediction | ❓ | ❓ | ✅ | – | – |

## E. Federated learning in vehicular networks

| # | Paper | What it shows | Pred | SL | FL | ET | Mit |
|---|---|---|---|---|---|---|---|
| E1 | Samarakoon et al., FL for URLLC V2V (arXiv:1805.09253 / 1807.08127) | FL to learn queue-tail distribution for V2V power/resource allocation | ✅ | – | ✅ | – | ✅ |
| E2 | Survey: FL in vehicular networks (arXiv:2006.01412) | Feasibility and challenges | – | – | ✅ | – | – |
| E3 | Survey: FL in ITS (arXiv:2403.07444) | Groups comm-efficiency methods: compression, client selection, **fewer rounds** (where ET fits) | – | – | ✅ | – | – |
| E4 | FL for interference maps in vehicular spectrum access (arXiv:2210.00826) | Federated radio-environment maps per platoon; closest to "FL on channel-load data" | ✅ | ❓ | ✅ | – | ✅ |
| E5 | Federated IDS for V2X under non-IID splits (MDPI Electronics 2026) | FedAvg under strong non-IID data; method template for our non-IID evaluation | – | – | ✅ | – | – |

## F. Event-triggered / communication-efficient FL

| # | Paper | What it shows | Pred | SL | FL | ET | Mit |
|---|---|---|---|---|---|---|---|
| F1 | He et al., event-triggered FL analysis (IEEE TSP 2023; par.nsf.gov/10548501) | Devices upload only when an event condition is met; convergence analysis. **Theory reference for our trigger** | – | – | ✅ | ✅ | – |
| F2 | FedQoS — event-driven FL for in-cabin monitoring (arXiv:2609.20123) | Event-driven FL in vehicles, but in-cabin, not network | – | – | ✅ | ✅ | – |
| F3 | TT-Prune — time-triggered FL with pruning for V2X (arXiv:2511.04653) | RSU-server FL; time- not event-triggered | – | – | ✅ | – | – |

## What this first pass suggests about the gap

No paper found so far covers all five columns. Specifically:

1. **SPS papers (A)** explain *why* collisions and reselections degrade sidelink, but analyse or fix the mechanism — they don't *predict* degradation ahead of time.
2. **Congestion control (B)** is mostly reactive to measured CBR; the one proactive ML approach found (B3) is centralised and not federated.
3. **PQoS (D)** predicts QoS but not with FL, and mostly for Uu/cellular links rather than sidelink congestion.
4. **Vehicular FL (E)** targets resource allocation, intrusion detection or interference maps — not sidelink degradation prediction.
5. **Event-triggered FL (F)** exists in theory and in other vehicular uses, but we found no use for network-degradation prediction.

**Draft gap statement (to check with the guide):** prior work either models sidelink SPS degradation analytically,
reacts to measured congestion, or applies FL to other vehicular tasks; we found no work that *federatively predicts*
sidelink degradation and uses that prediction, with event-triggered model synchronisation, to drive proactive mitigation.

This is a first pass from ~10 searches. Before claiming novelty, do a targeted search on IEEE Xplore / Google Scholar
for: "sidelink congestion prediction federated", "proactive DCC machine learning", "CBR forecasting LSTM",
"event-triggered federated learning V2X", and check everything citing B3, C1 and D1.

## Reading order for the team

1. D1 (PQoS framing) → 2. A1 + A3 (the mechanism) → 3. B1 (baseline) → 4. B3 (closest competitor) →
5. E1 + E5 (FL in V2X, non-IID) → 6. F1 (event-triggered FL).
