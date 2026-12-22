#!/bin/bash
# Does post-overload degradation persist when the reservation period matches the light-load CAM interval?
# 100 vehicles, 100 ms -> 20 ms (15-30 s) -> 100 ms for a long recovery; 3 seeds, RRI 20 vs 100 ms.
for seed in 1 2 3; do
  for rri in 20 100; do
    OUT=$HOME/runs/control SEED=$seed RRI=$rri "$HOME/dataset_run.sh" rri${rri}_s$seed 100 0:100,15:20,30:100 $((6000 + rri + seed)) 120
  done
done
