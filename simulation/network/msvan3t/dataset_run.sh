#!/bin/bash
# Usage: dataset_run.sh RUN_ID VEHICLES SCHEDULE PORT [SIMTIME]
# Env: SEED, KEEP, SKIP, BATCH (folder under ~/runs), CV2X_CAM_REPHASE (spread | shuffle, see caBasicService.cc),
# CV2X_RLC_RESYNC_MS (receive-window restart, see lte-rlc-um.cc), RRISCHED ("t0:ms,..." run-time reservation period, or "match" = follow the CAM schedule).
# One dataset run: ring scenario, 10 MHz, sensing on, time-varying CAM schedule, per-packet logs.
export PATH=$HOME/.local/bin:$PATH
id=$1; n=$2; sched=$3; port=$4; T=${5:-60}
[ "${RRISCHED:-}" = match ] && RRISCHED=$sched
R=$HOME/runs/${BATCH:-dataset}/$id; mkdir -p "$R"
printf "run_id,vehicles,schedule,sim_time_s,bandwidth_MHz,rri_ms,keep,skip_idle,seed,rri_schedule,cam_rephase,rlc_resync_ms\n%s,%s,\"%s\",%s,10,20,${KEEP:-0.8},${SKIP:-true},${SEED:-1},\"${RRISCHED:-}\",${CV2X_CAM_REPHASE:-none},${CV2X_RLC_RESYNC_MS:-0}\n" "$id" "$n" "$sched" "$T" > "$R/meta.csv"
export CV2X_RLC_STATS=$R/rlc.csv   # counts only, no effect on the simulation
cd ~/ms-van3t/ns-3-dev
NS_GLOBAL_VALUE="RngRun=${SEED:-1}" ./ns3 run --no-build "cv2x-nr-checks --sumo-gui=false --met-sup=true --enableSensing=true --slProbResourceKeep=${KEEP:-0.8} --skip-idle=${SKIP:-true} --simTime=$T --bandwidthBandSl=100 --cam-schedule=$sched ${RRISCHED:+--rri-schedule=$RRISCHED} --prr-timeout=0.5 --sumo-port=$port --sumo-seed=${SEED:-1} --sumo-folder=$HOME/scenarios/ring_$n/ --mob-trace=cars.rou.xml --sumo-config=$HOME/scenarios/ring_$n/map.sumo.cfg --resel-log=$R/resel.csv --pkt-log=$R/pkt.csv --veh-map=$R/map.csv --csv-log-cumulative=$R/cum" > "$R/log.txt" 2>&1
echo EXIT=$? >> "$R/log.txt"
