# Note for guide review: how should we define "signaling collapse"?

*Project B1127 · ML Framework for Mitigating Implicit Signaling Collapse in C-V2X · 19 Dec 2026*

## Why we need a decision

The project title assumes a feedback loop: collisions cause vehicles to reselect resources, the extra reselections
(announced implicitly through sidelink control information, SCI) make sensing less reliable, and that causes more
collisions. Our simulations show that this loop **does not occur in the simulator we chose**. Before we generate the
dataset, we need to agree what "collapse" means, because the labels and the mitigation depend on it.

## What we found (ms-van3t, NR-V2X Mode 2, sensing-based SPS)

| | Light load | Heavy load |
|---|---|---|
| Offered load (CAMs/s, 10 MHz pool) | 634 | 8 551 |
| Packet reception ratio (PRR) | 0.88 | **0.21** |
| Resource reselections per vehicle per second | 0.23 | 0.23 |
| Share of keep/reselect decisions that kept the resource | 77 % | 77 % |

*9 runs, 100–250 vehicles, CAM interval 100 / 50 / 20 ms; details in `docs/decisions.md`, data in
`results/msvan3t_stress_grid.csv`.*

- **Performance degrades strongly with load.** PRR falls smoothly; there is no cliff. All runs fall on one curve of PRR
  against offered load.
- **Signaling does not react to load.** In 5G-LENA, a vehicle changes resources only when its random reselection counter
  expires; a collision never triggers a reselection. This matches the basic 3GPP SPS procedure. The mechanisms that
  would react to contention, Rel-16 **re-evaluation** and **pre-emption**, are not implemented.
- **Some signaling is wasted.** With the default 20 ms reservation period and CAMs at ≤ 10 Hz, most announced
  reservations are never used. That "implicit signaling" inflates the occupancy other vehicles sense.

## Option A: build the feedback loop into the simulator

Implement Rel-16 re-evaluation (and possibly pre-emption) in 5G-LENA's NR MAC, so vehicles reselect when a chosen
resource turns out to be occupied.

- **For:** stays closest to the title; would be a genuine contribution (a feature that is missing in the open-source
  simulator).
- **Against:** about 1–2 weeks of C++ simulator work, plus validation. Even in the standard the loop is weak:
  re-evaluation only checks resources that have not yet been announced, and pre-emption only fires for higher-priority
  traffic, which homogeneous CAM traffic does not have. We might build it and still see little collapse.

## Option B: define collapse as load-driven degradation, with signaling waste as a secondary measure

Keep the simulator as it is. "Collapse" = the predicted transition into the Degraded state (PRR and latency thresholds
already in `docs/research-spec.md`), caused by rising offered load and resource contention. Signaling overhead is
measured, not assumed:
- reselection rate
- announced-but-unused reservations
- remaining candidate resources after sensing (we already log all three)

- **For:** works today; the degradation is strong, repeatable and predictable from features we log. Dataset generation,
  ML and federated learning can start now. The mitigation (e.g. adapting the reservation period, message rate or
  transmit power) acts directly on the measured cause.
- **Against:** "implicit signaling collapse" becomes a framing for contention-driven degradation rather than a
  demonstrated feedback loop; the report must state this limitation plainly.

## Our recommendation

**Option B as the main line, with a limited Option A as a stretch goal.** B keeps the 16-week plan on track and is
honest about what the simulator shows. If time allows after the ML and FL stages, we add re-evaluation only and
compare whether it changes the degradation curve. That comparison would be a result in its own right.

## Questions for you

1. Is Option B acceptable for the project's research claim, or must the reselection feedback loop be demonstrated?
2. If B: may we keep the title, or should it be adjusted (e.g. "…Mitigating Congestion-Induced Degradation…")?
3. Is matching the reservation period to the message interval the right default, or should we also study the wasteful
   mismatch (20 ms reservations, 100 ms messages) as a scenario?
4. Simulator limits we will state as scope: ≤ 255 vehicles per run, no true per-vehicle CBR (we will add our own). Are
   these acceptable?
