#!/usr/bin/env bash
# Run the simulation and an episode render side by side safely. Every minute: if free RAM falls under
# a floor, ask the run to save and stop; once there is room again (floor + 1 GB), resume it in the
# background. Stops by itself when the run has reached its last day.
# Usage (from sim-studio): bash tools/ram_guard.sh runs/ep3 [min_free_gb=0.6] [days=100]
RUN=$1; MIN=${2:-0.6}; DAYS=${3:-100}
running() { powershell -NoProfile -c "@(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -match 'engine\.py' -and \$_.CommandLine -match '$(basename "$RUN")\b' }).Count" | tr -d '\r'; }
while true; do
  grep -q "saved at day $((DAYS + 1)) 00:00" "$RUN/engine.log" 2>/dev/null && { echo "run finished"; exit 0; }
  free=$(powershell -NoProfile -c "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB, 2)" | tr -d '\r')
  n=$(running)
  if [ "$n" -gt 0 ] && awk "BEGIN{exit !($free < $MIN)}"; then
    venv/Scripts/python -I sim/engine.py --save --out "$RUN" > /dev/null
    echo "$(date +%H:%M) free RAM ${free} GB < ${MIN} GB: paused $RUN"
  elif [ "$n" -eq 0 ] && awk "BEGIN{exit !($free > $MIN + 1.0)}"; then
    venv/Scripts/python -I sim/engine.py --resume --live --days "$DAYS" --out "$RUN" >> "$RUN/engine.log" 2>&1 &
    echo "$(date +%H:%M) free RAM ${free} GB: resumed $RUN"
    sleep 120                                       # let it load before judging memory again
  fi
  sleep 60
done
