# B1127 — Review summary for the guide

**Project:** ML Framework for Mitigating Implicit Signaling Collapse in Cellular V2X Networks
**Status:** Phase 1 (literature + problem definition), week 1–2 · prepared 2026-12-18, §1 updated 2026-12-22 (other sections are the original plan)

## 1. Working definition — *updated 2026-12-22; please approve or amend*

> **Collapse (congestion-induced degradation):** the transition of a region of a distributed C-V2X sidelink network
> into the Degraded state, driven by rising offered load and contention for sidelink resources, so that safety messages
> are no longer delivered reliably.

The first version of this summary assumed a self-reinforcing loop (more collisions → more reselections → worse sensing →
more collisions). **Our simulations do not show that loop:** delivery falls from 0.88 to 0.21 with load while
reselections stay at 0.23 per vehicle per second. We therefore measure signaling and do not claim it as the cause.
Details: `docs/research-spec.md` §1 and `docs/decisions.md` D-005. This is our project-specific definition, not a 3GPP
term.

## 2. Research question

Can a federated ML model **predict** sidelink degradation early enough to trigger mitigation, while event-triggered
model synchronisation keeps FL communication overhead below periodic FL?

## 3. Decisions we propose

| Topic | Proposal | Reason |
|---|---|---|
| Network simulator | **ms-van3t** (ns-3 + SUMO), LTE-V2X Mode 4 first; WiLabV2Xsim (MATLAB) as fallback | Only option combining autonomous sidelink, SPS, SUMO coupling and active maintenance. Simu5G models network-controlled D2D, not autonomous Mode 4/Mode 2 |
| PPT fix | Slide 7 "OMNeT++/Simu5G" → "ns-3 (ms-van3t)" | Slides 5 and 7 currently disagree |
| Main ML task | Predict *future* degradation (look back 5 windows of 1 s, predict 3 ahead) | Detecting current degradation alone is reactive |
| Labels | Normal / Warning / Degraded from PDR and p95 latency; thresholds fixed from baseline runs **before** training | Avoids tuning labels for accuracy |
| Models | Random Forest / XGBoost baselines; small PyTorch MLP for FedAvg | Tree models can't be averaged in FedAvg |
| FL clients | 3–5 road regions with different traffic (urban / highway / mixed) | Natural non-IID data |
| Mitigation | **One** action: risk-aware congestion control (adapt message rate / Tx power by predicted risk) vs standard CBR-based control | One action done properly is better than three done partly |

## 4. Scope cuts — *please confirm*

Moved to future work: RRC/CQI features (sidelink simulators don't produce them; we won't fabricate them), deep RL, GNNs,
differential privacy / secure aggregation, multiple mitigation strategies, a second network simulator.

## 5. Research gap (first-pass literature review, 27 papers)

- SPS studies (Molina-Masegosa & Gozalvez et al.) explain *why* sidelink degrades but don't predict it.
- Congestion control reacts to measured CBR; the closest proactive ML work (Abdalla et al., VTC-Fall 2024) is centralised.
- Predictive QoS (Boban et al., 2021) predicts QoS but not federatively and not for sidelink congestion.
- Vehicular FL targets resource allocation, intrusion detection, interference maps — not degradation prediction.
- Event-triggered FL exists in theory (He et al., IEEE TSP 2023) but we found no use for network-degradation prediction.

**Gap:** no work found that federatively predicts sidelink degradation and uses that prediction, with event-triggered
synchronisation, to drive proactive mitigation. A targeted IEEE Xplore / Scholar search is next before we claim novelty.

## 6. Progress so far

- Repository, research spec, decision log, literature table.
- Leakage-safe labelling and lead-time code with tests.
- SUMO 1.29 highway (2 km, 3 lanes each way): low / medium / high / very-high / surge scenarios run and hit
  their target vehicle counts within ~8 %.

## 7. Questions for the guide

1. Is the definition in §1 acceptable?
2. ms-van3t with LTE-V2X Mode 4 — or does the department expect NR-V2X (5G) Mode 2?
3. Are the scope cuts in §4 acceptable?
4. Are 3–5 federated clients enough for evaluation?
5. Target venue for the paper (affects how much evaluation is needed)?

## 8. Next 2 weeks (Phase 2)

Set up an Ubuntu VM/container, build ms-van3t, run a Mode 4 example with our SUMO highway, and confirm we can log
resource reselections, CBR, PDR and latency. If that fails within ~1 week, switch to the fallback simulator.
