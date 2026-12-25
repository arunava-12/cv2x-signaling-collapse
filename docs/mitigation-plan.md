# Mitigation plan (approved 2026-12-25)

The rules below were fixed before any mitigation result was seen. Section 11 fills in the pilot's details, also before any run.

## 1. What we want to find out

If a warning makes vehicles send less often for a short time, does that prevent breakdowns? And is acting on a **prediction** better than
simply **reacting** when delivery has already dropped?

## 2. A fair overload

So far the overload happened because we made *every* vehicle send more often. Telling them to send less would only undo our own test.
So the vehicles with radios are split:

| Group | Share of radios | What it does |
|---|---|---|
| **Outside our control** | about 30 % | Sends more and more (100 ms down to 20 ms). It stands for extra services or other makers' cars. Mitigation can never touch it. |
| **Controlled** | about 70 % | Sends at a steady rate that is fine before the surge. Only these vehicles can slow down. |

The surge is the cause; the controlled vehicles can only make room for it. Nothing guarantees that this is enough, and step 1 below
tests exactly that.

## 3. The action

- When a road section raises an alarm, its controlled vehicles go down to **one message every 100 ms (10 per second)**, which is the
  highest rate of the standard safety message (CAM). They never go lower.
- The slow-down lasts at least 5 seconds and ends when there has been no alarm for 5 seconds.
- The reservation period always follows the message interval, in every setup. That fix already removed the long after-effects, so
  it must not be counted as a gain from prediction.
- Delays are real: a one-second window is only known 0.5 s after it ends, because messages are scored 0.5 s after sending.

## 4. What is compared

Same traffic, same surge and same random seed for every setup:

| Setup | When vehicles slow down |
|---|---|
| 1. No action | Never |
| 2. Always slow | All the time (the simplest answer, and the likely upper limit of what slowing down can do) |
| 3. Reactive | Once the section is already Degraded (delivery below 80 %) |
| 4. Simple early rule | When delivery falls below the PDR rule's limit |
| 5. **Federated model** | When the shared logistic regression raises an alarm (3-second prediction) |

Setup 4 matters: in our tests the model was not reliably better than the simple rule, so it must be shown here too.

## 5. How it is judged

Sending less almost always improves the *share* delivered, so that alone proves little. Two things must hold together:

- **Breakdown time:** seconds a section spends Degraded. Lower is better.
- **Blackouts:** share of time in which a vehicle has heard nothing from a neighbour within 150 m for more than 0.5 s. This is what matters
  for safety, and it gets *worse* if vehicles slow down without a gain.

| Question | Counts as "yes" only if |
|---|---|
| **Main: is predicting better than reacting?** (5 against 3) | Breakdown time is lower with the whole 95 % interval below 0, and blackouts are not higher (whole interval below +0.5 percentage points) |
| Is the model better than the simple early rule? (5 against 4) | Same rule |
| Does mitigation help at all? (3, 4 and 5 against 1) | Same rule |

Also reported: how much of the time vehicles were slowed (the cost), how fresh neighbours' information is on average, delay, number of
alarms, and results per traffic level. If "always slow" is as good as the model with no more blackouts, that is reported as plainly.

## 6. Steps, with a stop after each

| Step | Runs | Rough time | Decision |
|---|---|---|---|
| **1. Pilot:** split the vehicles, log blackouts; "no action" against "always slow", four traffic levels (75 to 150) | 8 | 1 to 1.5 h | **Go on only if always slow cuts breakdown time by at least 30 %** and blackouts do not rise. Otherwise early warning cannot help with this action, and we choose another one. |
| **2. Training runs** with the new kind of surge, no action; train the federated model and set the limits | 24 | 3 to 3.5 h | Check that the surge gives enough breakdowns |
| **3. Live control:** the simulator pauses every second, Python computes the same inputs as before and returns the alarms | a few short tests | under 1 h | With all alarms off, the run must be identical to one without the controller |
| **4. Test:** 20 new scenarios x 5 setups | 100 | about 13 h, best split over two nights | Scored once |

Times use the pace of the last batches (30 runs in 4 hours). The Mac must be plugged in with the lid open. The steady rate per traffic
level is set from existing data before the pilot. If the pilot leads to any change, the new values are written here before step 2.

## 7. What must be built

1. Two groups of vehicles with their own sending schedules, chosen by random seed.
2. A blackout counter in the simulator (only counts, no effect on the traffic).
3. A live connection to the controller, for sending interval and reservation period together.
4. The controller itself, reusing the existing input and model code.

The simulator source files are backed up before they are changed, every new option is off by default, and one earlier run is repeated to
confirm identical results. New runs go into new folders; nothing earlier is changed or deleted. No downloads are needed.

## 8. Rough estimate: could it work?

100 vehicles means about 67 radios: 20 outside our control at 20 ms, 47 controlled at 40 ms, about 2,200 messages per second. Slowing the
controlled ones to 100 ms gives about 1,500. In our data those loads match roughly 77 % and 88 % delivery, which is just across the 80 %
line. At 150 vehicles it may not be enough. This assumes that only the total load matters, which the pilot will check.

## 9. What this will not show

- One road layout and one simulator; vehicles outside our control are a simple stand-in for real extra traffic.
- The model uses inputs that a real RSU cannot all measure directly, above all the delivery rate. The reactive and simple rules share
  this advantage.
- The model is trained on runs without any action. Once vehicles slow down, it sees situations it was not trained on.
- Sudden jumps cannot be predicted, so the surges are gradual. One in five is a sudden jump, to show the limit honestly.
- No comparison with the standard's own congestion control (DCC), because the simulator gives no true channel busy ratio.
- The event-triggered version of federated learning is not used here, since it brought no benefit.

## 10. Questions for the guide

1. Is lowering the message rate acceptable as the one mitigation action, with 10 messages per second as the floor?
2. Is "30 % of radios outside our control" a reasonable way to cause the overload?
3. Is a comparison without DCC acceptable, if we say why?

## 11. Pilot details, fixed before any run (2026-12-25)

- **Rates, from existing data.** Delivery follows the total load, so the expected delivery is read off the 120 earlier runs at the same load
  per radio. Steady rate: the fastest 10 ms step that still gives about 87 % or more before the surge. Surge peak: the mildest that
  brings the expected delivery down to about 77 % or less, but never faster than 20 ms.

| Vehicles | Controlled, steady | Surge peak | Expected before | Expected at the peak: no action, always slow |
|---|---|---|---|---|
| 75 | 30 ms | 20 ms | 91 % | 82 %, 93 % |
| 100 | 40 ms | 20 ms | 89 % | 77 %, 87 % |
| 125 | 50 ms | 20 ms | 87 % | 72 %, 82 % |
| 150 | 60 ms | 30 ms | 87 % | 77 %, 83 % |

- So this is a **moderate** overload by design. In a much stronger surge, slowing the controlled vehicles would not be enough, and the
  results will not say anything about that case.
- **Surge:** the radios outside our control go 100, 80, 60, 40, (30,) then the peak, one step every 3 s from second 12, stay at the peak for
  15 s, then return to 100 ms. One shape in the pilot.
- **Groups:** exactly 3 of every 10 radios, drawn at random by seed, are outside our control. "Always slow" sends every 100 ms from the start.
  Both setups of a pair use the same seed (501 to 504), so the same traffic, radios and groups.
- **Blackout measure:** every 0.1 s, for every pair of radios within 150 m, whether the receiver has got no message from the other one for
  more than 0.5 s (counted from the moment they came into range, if later).
- **Decision** over seconds 5 to 58 and all four pairs together: go on only if always slow has at least 30 % fewer Degraded section-seconds
  and its blackout share is at most 0.5 percentage points higher. With four pairs this is a check of size, not a statistical test.

## 12. After the first pilot: is there any traffic level where a warning can add something? (2026-12-25)

The first pilot passed its rule, but always slow was better on every measure (`docs/decisions.md`). A warning is only useful where **both** hold:

1. **Slowing down helps in the surge** (the rule of section 11).
2. **Fast sending is worth having in calm traffic:** the share of links with information at most 100 ms old is at least 5 percentage points higher
   than when always slow, and the blackout share is at most 0.5 points higher. All senders within 150 m count.

**Calibration** (4 runs, seeds 591 to 594; controlled radios step from 100 to 20 ms, the others stay at 100 ms; links to controlled radios; 4 to 6 s
per step and one run per level, so only a guide). Each cell: information at most 100 ms old / blackout share.

| Vehicles | 100 ms | 60 ms | 50 ms | 40 ms |
|---|---|---|---|---|
| 50 | 82 % / 0.0 % | 95 % / 0.0 % | 99 % / 0.4 % | 99 % / 0.2 % |
| 75 | 72 % / 0.5 % | 87 % / 1.2 % | 91 % / 4.2 % | 92 % / 2.4 % |
| 100 | 80 % / 1.6 % | 81 % / 2.2 % | 85 % / 5.2 % | 82 % / 4.2 % |
| 125 | 72 % / 3.8 % | 74 % / 2.7 % | 83 % / 4.9 % | 71 % / 9.4 % |

- 100 and 125 vehicles: fast sending brings little or costs blackouts, so condition 2 is not met. 150 was already too loaded in the first pilot.
- 50 vehicles: condition 2 looks met, but the surge cannot cause a breakdown. Even with **all** radios at 20 ms only 24 % of the
  section-seconds in the earlier runs were Degraded.
- 75 vehicles is the only level left. So the planned second pilot over four levels is **not** run; this decides first:

**Short test, fixed before it is run:** 75 vehicles, 4 seeds (595 to 598), calm traffic only (others at 100 ms), controlled radios at 60, 50 or 100 ms,
30 s, scored over seconds 5 to 28, the 4 seeds together. If 60 or 50 ms meets condition 2, a surge is designed for that rate and the pilot is run at
75 vehicles. If neither does, no tested traffic level leaves room for a warning with this action, and we stop and choose another direction (section 6, step 1).

**Result of the short test (12 of 12 runs, 0 wrong rejections, scored once):**

| Controlled radios send every | Information at most 100 ms old | Blackout share | Condition 2 |
|---|---|---|---|
| 100 ms | 55.0 % | 0.83 % | |
| 60 ms | 74.6 % (+19.6 points) | 0.91 % (+0.08) | **met** |
| 50 ms | 82.0 % (+27.0 points) | 1.68 % (+0.85) | not met |

The pass at 60 ms depends on the 100 ms limit: at 200 ms it turns around (98.6 % when sending every 100 ms, 93.6 % at 60 ms). Mean age 112 and 99 ms.

**Surge for 60 ms, fixed before it is run:** the reservation period must be a multiple of 10 ms and may not be shorter than the 20 ms selection window
so 20 ms is the fastest peak possible here. That gives about 27 messages per second and radio, where the earlier runs at 75 vehicles had
almost no Degraded sections, so the expectation is that **no breakdown happens**. To check instead of assuming: 4 "no action" runs, 75 vehicles, seeds
511 to 514, 60 s, controlled radios at 60 ms, the surge of section 11 with its peak at 20 ms (seconds 24 to 39). If fewer than 5 % of the
section-seconds at the peak (seconds 25 to 38, 4 runs together) are Degraded, there is nothing to prevent, the pilot ends, and we choose another
direction. Otherwise the 4 matching "always slow" runs follow and both conditions are scored with `mitigation/pilot2_check.py`.

**Result of the surge check (4 of 4 runs valid):** 18 of 224 section-seconds at the peak were Degraded (8.0 %; 7, 4, 4 and 3 per run), mean PDR 0.87 to
0.89. The expectation above was wrong and the 5 % limit is passed, so the 4 "always slow" runs follow (same seeds, surge and folder) and both
conditions are scored once with `mitigation/pilot2_check.py`.
