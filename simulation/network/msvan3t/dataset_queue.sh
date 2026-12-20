#!/bin/bash
# Run every job in JOBS_FILE (lines: RUN_ID VEHICLES SCHEDULE PORT SIM_TIME SEED), at most PARALLEL at once.
# Finished runs (log contains CAMS-SENT) are skipped, so the queue can be restarted after an interruption.
# Usage (inside the Ubuntu machine): nohup ./dataset_queue.sh jobs.txt 5 > queue.log 2>&1 &
JOBS=${1:?jobs file}; PARALLEL=${2:-5}
one() {
  local id=$1 n=$2 sched=$3 port=$4 T=$5 seed=$6
  if grep -q "CAMS-SENT" "$HOME/runs/dataset/$id/log.txt" 2>/dev/null; then echo "$(date +%T) skip $id"; return; fi
  echo "$(date +%T) start $id"
  SEED=$seed "$HOME/dataset_run.sh" "$id" "$n" "$sched" "$port" "$T"
  if grep -q "CAMS-SENT" "$HOME/runs/dataset/$id/log.txt"; then echo "$(date +%T) done $id"; else echo "$(date +%T) FAILED $id"; fi
}
export -f one
xargs -P "$PARALLEL" -L 1 bash -c 'one "$@"' _ < "$JOBS"
echo "$(date +%T) queue finished"
