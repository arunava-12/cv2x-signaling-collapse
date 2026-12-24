#!/bin/bash
# Run every job in JOBS_FILE (lines: RUN_ID VEHICLES SCHEDULE PORT SIM_TIME SEED [CAM_REPHASE|none [RLC_RESYNC_MS]]), at most PARALLEL at once,
# and only while the estimated peak memory of all running jobs fits under MEM_CAP_MB (default 11000).
# Finished runs (log contains CAMS-SENT) are skipped, so the queue can be restarted after an interruption.
# Usage (inside the Ubuntu machine): nohup ./dataset_queue.sh jobs.txt 5 > queue.log 2>&1 &
JOBS=${1:?jobs file}; PARALLEL=${2:-5}
export BATCH=${BATCH:-dataset}   # folder under ~/runs; RRISCHED, KEEP and SKIP are passed on to dataset_run.sh
export MEM_CAP_MB=${MEM_CAP_MB:-11000}
export LOCKDIR=$HOME/runs/.queue; mkdir -p "$LOCKDIR"; rm -f "$LOCKDIR"/*.mem
one() {
  local id=$1 n=$2 sched=$3 port=$4 T=$5 seed=$6 rephase=${7:-} resync=${8:-0} need
  if grep -q "CAMS-SENT" "$HOME/runs/$BATCH/$id/log.txt" 2>/dev/null; then echo "$(date +%T) skip $id"; return; fi
  need=$(( 750 + 18 * n ))   # memory grows during a run; 500 + 12n was ~1.5x too low (150 vehicles peaked above 3 GB)
  while true; do
    exec 9>"$LOCKDIR/lock"; flock 9
    used=$(cat "$LOCKDIR"/*.mem 2>/dev/null | awk '{s+=$1} END {print s+0}')
    if [ $(( used + need )) -le "$MEM_CAP_MB" ]; then echo "$need" > "$LOCKDIR/$id.mem"; flock -u 9; break; fi
    flock -u 9; sleep 30
  done
  echo "$(date +%T) start $id (reserved ${need} MB)"
  [ "$rephase" = none ] && rephase=
  CV2X_RLC_RESYNC_MS=$resync CV2X_CAM_REPHASE=${rephase:-${CV2X_CAM_REPHASE:-}} SEED=$seed "$HOME/dataset_run.sh" "$id" "$n" "$sched" "$port" "$T"
  rm -f "$LOCKDIR/$id.mem"
  if grep -q "CAMS-SENT" "$HOME/runs/$BATCH/$id/log.txt"; then echo "$(date +%T) done $id"; else echo "$(date +%T) FAILED $id"; fi
}
export -f one
xargs -P "$PARALLEL" -L 1 bash -c 'one "$@"' _ < "$JOBS"
echo "$(date +%T) queue finished"
