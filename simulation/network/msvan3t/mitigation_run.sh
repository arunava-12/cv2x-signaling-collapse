#!/bin/bash
# One mitigation run: like dataset_run.sh, but 3 of every 10 radios follow their own schedule and message gaps are logged.
# Usage: mitigation_run.sh RUN_ID VEHICLES SCHEDULE_CONTROLLED SCHEDULE_OTHER PORT SIMTIME SEED     (folder ~/runs/$BATCH/RUN_ID)
# The reservation period of each group follows its message schedule. SCHEDULE_OTHER=none: one group (then identical to dataset_run.sh).
export PATH=$HOME/.local/bin:$PATH
id=$1; n=$2; a=$3; b=$4; port=$5; T=$6; seed=$7; [ "$b" = none ] && b=
R=$HOME/runs/${BATCH:?}/$id; mkdir -p "$R"
printf "run_id,vehicles,schedule,schedule_other,sim_time_s,bandwidth_MHz,rri_ms,keep,skip_idle,seed,cam_rephase,rlc_resync_ms\n%s,%s,\"%s\",\"%s\",%s,10,20,0.8,true,%s,spread,1000\n" "$id" "$n" "$a" "$b" "$T" "$seed" > "$R/meta.csv"
export CV2X_RLC_STATS=$R/rlc.csv CV2X_RLC_RESYNC_MS=1000 CV2X_CAM_REPHASE=spread
cd ~/ms-van3t/ns-3-dev
NS_GLOBAL_VALUE="RngRun=$seed" ./ns3 run --no-build "cv2x-nr-checks --sumo-gui=false --met-sup=true --enableSensing=true --slProbResourceKeep=0.8 --skip-idle=true --simTime=$T --bandwidthBandSl=100 --cam-schedule=$a --rri-schedule=$a ${b:+--cam-schedule-b=$b --rri-schedule-b=$b} --gap-log=$R/gap.csv --prr-timeout=0.5 --sumo-port=$port --sumo-seed=$seed --sumo-folder=$HOME/scenarios/ring_$n/ --mob-trace=cars.rou.xml --sumo-config=$HOME/scenarios/ring_$n/map.sumo.cfg --resel-log=$R/resel.csv --pkt-log=$R/pkt.csv --veh-map=$R/map.csv --csv-log-cumulative=$R/cum" > "$R/log.txt" 2>&1
echo EXIT=$? >> "$R/log.txt"
