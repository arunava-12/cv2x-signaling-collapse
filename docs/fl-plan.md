# Federated learning plan (approved 2026-12-25)

The rules below were fixed before any federated result was seen. Section 10 fills in details, also before any result.

## 1. What we want to find out

Can several roadside units (RSUs) train one shared warning model **without sending their raw data anywhere**, and is that model

1. better than each RSU training alone, and
2. about as good as one central model that sees all the data?

## 2. Who the clients are

Five clients. Each is an RSU on a road with a different amount of traffic: the 50, 75, 100, 125 and 150 vehicle runs.

Why not the four road sections? They are nearly identical, so the test would be too easy:

| Dataset v3 | Degraded share, lowest to highest client | Vehicles sending per section |
|---|---|---|
| Split by road section (4 clients) | 14 % to 15 % | 16 to 19 |
| **Split by traffic level (5 clients)** | **4 % to 26 %** | **9 to 26** |

- Each run belongs to exactly one client, so no run is shared between clients.
- The road-section split is still run once, as the "easy case" for comparison.
- Vehicle counts are vehicles on the road; about 70 % of them carry a radio.

## 3. Data

| | Runs | Per client |
|---|---|---|
| Training: v3 + load-shape runs | 90 | 18 runs, 4,032 rows |
| Test: confirmation runs | 30 | 6 runs, 1,344 rows |

No new simulations. **The confirmation runs are not untouched:** we have already scored central models on them. They were never used
for training, and no federated model has been scored on them, but a final claim needs a fresh test set (section 8).

## 4. What is compared

| Setup | How it trains |
|---|---|
| PDR rule | No learning, only an alarm limit |
| Local only | Each client trains on its own data |
| **Federated (FedAvg)** | Clients train locally, send only model weights; the server averages them and sends the average back |
| Central | One model on all the data |

- **Model: logistic regression first.** Its weights can be averaged directly and it is easy to explain. All learning setups use the same
  model and the same 12 inputs over 5 seconds, so only the way of training differs. Central XGBoost is shown as a reference.
- **Second model: a small neural network**, only after the logistic results are reported.
- **Input scaling:** clients send only counts, sums and sums of squares, so the server can work out a common scale. This is included in
  the communication count.
- **Alarm limits:** every client sets its own limit on its own training runs, for at most 10 % false alarms. Same method for every setup,
  including the PDR rule. Numbers will therefore differ from the earlier tests, which used one limit for all.
- **Training settings** (step size, local passes, number of rounds) are chosen by cross-validation inside the training runs. Every
  client takes part in every round, and clients are weighted by number of rows.

## 5. How it is judged

H = 3 is the main result and H = 5 the check. Intervals are 95 %, resampling whole runs within each client.

**Main measure: PR-AUC on windows that are not yet Degraded, averaged over the five clients.** It needs no alarm limit and uses every
window. With about 80 breakdowns, usable warnings can only show differences of roughly 12 points or more, so they are reported next to
it but do not decide.

| Question | Counts as "yes" only if |
|---|---|
| Better than training alone? | Federated minus local: whole interval above 0 |
| About as good as central? | Federated minus central: whole interval above -0.03 |

Anything else is reported as "not shown". Also reported, not decisive:

- usable warnings, false alarms, and results per client (the 50-vehicle client has only 6 test breakdowns, so it is indicative)
- **newcomer test:** train on four clients, use the model at the fifth, for each client in turn. This is where sharing should help most.
- data sent per client, and rounds needed

**Expected size of the messages:** 61 numbers, about 250 bytes per client per round. 50 rounds is about 12 kB, against about 190 kB for
sending that client's raw table.

## 6. Stage 2: send only when it matters (event-triggered)

Same setup, but a client skips a round when its weights have changed little since it last sent them. The "little" limit is chosen inside
the training runs.

Counts as a success only if uploads fall by at least 30 % and event-triggered minus normal FedAvg has its whole interval above -0.03.

## 7. Order of work

1. Write the training code and tests. Check: with one client, FedAvg must match central training.
2. Choose settings on the training runs only.
3. Score once, record the result, report. **Stop and ask.**
4. Event-triggered version. Report. **Stop and ask.**
5. Small neural network, if still useful. Then mitigation.

Results go into new files; no earlier data or result is changed. No new downloads are needed: PyTorch and Flower are already installed.

## 8. What this will not show

- **All clients run in one program on one computer.** Bytes and rounds are counted, but no real network carries the messages.
- **One road layout.** Clients differ in traffic only. A second layout and a fresh test set are needed before a final claim.
- **Not a privacy proof.** Raw data stays local, but model weights can still leak some information.
- **Some inputs are easier in a simulator than on a road.** Delivery rate needs to know who should have received each message, which
  an RSU cannot see directly. Finding inputs a real RSU can measure is a separate task.
- **Load jumps in one step cannot be predicted** by any model so far, and federated learning will not change that.

## 9. Questions for the guide

1. Are five simulated RSUs with different traffic levels enough, or is a second road layout required?
2. Is logistic regression acceptable as the first federated model, with a small neural network second? This changes the order proposed in
   D-002 (`docs/decisions.md`).
3. Is the event-triggered version required, or optional?

## 10. Details fixed before any result (2026-12-25)

- **Training:** weighted FedAvg; each client runs mini-batch gradient descent (64 rows) from the current shared weights. Same loss and
  penalty as the central logistic regression (scikit-learn, C = 1). Local-only and central models are trained to convergence.
- **Settings to choose from:** step size 0.01, 0.03, 0.1 or 0.3; 1 or 5 local passes per round; 1 to 200 rounds. Chosen by 6-fold
  cross-validation on the training runs (each fold holds out whole runs, and a whole load shape at a time), using PR-AUC averaged over
  clients. Take the best step size and passes, then the fewest rounds within 0.002 of its best score. Done separately for H = 3 and 5.
- **Alarm limits:** from the same 6 folds, using only the client's own held-out training rows that are not yet Degraded.
- **Intervals:** 2,000 resamples of whole test runs within each traffic level, the same resample for every setup. If a client has no
  positive windows in a resample, it is left out of that resample's average for every setup.
- **Newcomer test:** compares the four-client federated model at the fifth client with (a) that client's own local model and (b) the
  average score of the other four clients' local models used there. PR-AUC only. Settings as chosen above.
- **Random seed:** 0 for the result. The federated model is also trained with seeds 1 to 4 to show how much it varies.

## 11. Stage 2 details, fixed before any event-triggered result (2026-12-25)

- **Rule:** every round each client trains as in stage 1. It sends its weights only if they differ from the ones it last sent by at least
  a share T of their size (length of the difference divided by length of the last sent weights). Otherwise the server keeps using the
  last weights it received from that client. Everyone sends in round 1. Clients still download the shared weights every round.
- **Same settings as stage 1** (step size, passes, rounds), so only the sending rule differs. With T = 0 it is exactly stage 1.
- **Choosing T:** from 0.01, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5, by the same 6 folds on the training runs: the fewest uploads whose PR-AUC is at
  most 0.005 below normal FedAvg in the same folds. If none qualifies, T = 0.01.
- **Success** (section 6): at H = 3, at least 30 % fewer uploads in the final training and the whole interval of event-triggered minus
  normal FedAvg above -0.03. H = 5 is the check.
- **Control:** normal FedAvg stopped early, with the same number of uploads (rounded up to whole rounds). If it scores as well, the saving
  comes from needing fewer uploads at all, not from the trigger, and this is reported. "The trigger itself helps" needs the whole interval
  of event-triggered minus this control above 0.
- A skipped round is counted as one number (4 bytes) sent, to tell the server.
