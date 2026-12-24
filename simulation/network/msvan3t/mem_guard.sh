#!/bin/bash
# Pause (never kill) the newest simulation when memory runs low; resume it once another run has ended.
# Usage: mem_guard.sh QUEUE_LOG
QLOG=${1:?queue log}; LOW_MB=500
sims() { ps -eo pid=,etimes=,stat=,comm= --sort=etimes | awk '$4 ~ /^ns3-dev-cv2x-nr/ {print $1, $3}'; }
paused=; others=
echo "$(date +%T) guard started (pause below ${LOW_MB} MB available)"
until grep -q "queue finished" "$QLOG"; do
  avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
  if [ -n "$paused" ]; then
    for p in $others; do
      if ! kill -0 "$p" 2>/dev/null; then
        kill -CONT "$paused"; echo "$(date +%T) resumed $paused (run $p ended, ${avail} MB available)"; paused=; break
      fi
    done
  elif [ "$avail" -lt "$LOW_MB" ] && [ "$(sims | wc -l)" -ge 2 ]; then
    paused=$(sims | awk 'NR==1 {print $1}'); others=$(sims | awk 'NR>1 {print $1}')
    kill -STOP "$paused"; echo "$(date +%T) paused $paused (${avail} MB available)"
  fi
  sleep 15
done
[ -n "$paused" ] && kill -CONT "$paused" 2>/dev/null
echo "$(date +%T) guard ended"
