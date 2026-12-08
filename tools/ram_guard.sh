#!/usr/bin/env bash
# Run the simulation and an episode render side by side safely: every minute, if free RAM falls under
# a floor, ask the run to save and stop (continue it later with engine.py --resume). Exits after that.
# Usage (from sim-studio): bash tools/ram_guard.sh runs/ep3 [min_free_gb=0.6]
RUN=$1; MIN=${2:-0.6}
while true; do
  free=$(powershell -NoProfile -c "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB, 2)")
  if awk "BEGIN{exit !($free < $MIN)}"; then
    venv/Scripts/python -I sim/engine.py --save --out "$RUN"
    echo "free RAM ${free} GB < ${MIN} GB: asked $RUN to save and stop"
    exit 0
  fi
  sleep 60
done
