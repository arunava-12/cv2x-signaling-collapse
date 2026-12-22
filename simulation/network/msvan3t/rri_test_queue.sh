#!/bin/bash
# Why does delivery stay low after an overload? 100 vehicles, CAM 100 -> 20 (at 10 s) -> 100 ms (at 20 s), RRI 20 ms unless stated.
#   base   fixed 20 ms reservation period, long recovery
#   keep0  as base, always reselect when the counter expires
#   match  reservation period follows the CAM interval (100 -> 20 -> 100 ms), fresh selection at each step
#   fresh  fresh selection when load drops, period stays 20 ms (separates "reselect" from "match")
export BATCH=rri_test
S=0:100,10:20,20:100
printf '%s\n' "base_s1 90 1 0.8 - 5010" "match_s1 60 1 0.8 0:100,10:20,20:100 5020" "fresh_s1 60 1 0.8 20:20 5030" \
  "keep0_s1 60 1 0 - 5040" "match_s2 60 2 0.8 0:100,10:20,20:100 5050" "base_s2 60 2 0.8 - 5060" |
xargs -P 4 -L 1 bash -c 'echo "$(date +%T) start $0"; r=$4; [ "$r" = - ] && r=; SEED=$2 KEEP=$3 RRISCHED=$r ~/dataset_run.sh "$0" 100 '"$S"' "$5" "$1"; grep -q CAMS-SENT ~/runs/rri_test/$0/log.txt && echo "$(date +%T) done $0" || echo "$(date +%T) FAILED $0"'
echo "$(date +%T) queue finished"
