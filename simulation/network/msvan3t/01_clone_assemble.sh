#!/bin/bash
set -o pipefail
step(){ echo "=== STEP $1 $(date +%T)"; }
fail(){ echo "=== FAIL $1 $(date +%T)"; exit 1; }
cd ~
step clone;     rm -rf ~/ms-van3t && git clone --depth 1 https://github.com/ms-van3t-devs/ms-van3t.git || fail clone
step sandbox;   cd ~/ms-van3t && (echo | ./sandbox_builder.sh > ~/sandbox.log 2>&1) || fail sandbox
                [ -f ~/ms-van3t/ns-3-dev/ns3 ] || fail sandbox-no-ns3
step sumo;      python3 -m pip install --user -q eclipse-sumo==1.20.0 traci==1.20.0 sumolib==1.20.0 || fail sumo
echo "=== DONE $(date +%T)"
