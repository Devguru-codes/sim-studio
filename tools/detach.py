"""Start a long job (a 100-day run, an episode render) so it keeps going after this terminal or the Claude session
closes. Its output goes to a log file; check it with tail / Get-Content -Wait. From sim-studio:

    python tools/detach.py runs/ep1/render.log  venv/Scripts/python -I make_episode.py --run runs/ep1
    python tools/detach.py runs/ep1/engine.log  venv/Scripts/python -I sim/engine.py --resume --days 100 --out runs/ep1

Prints the job's process id. Stop a sim cleanly with `sim/engine.py --save --out runs/ep1`; stop a render by ending
that process (and its blender.exe): make_episode.py resumes where it stopped.
"""
import os, subprocess, sys

if len(sys.argv) < 3:
    sys.exit(__doc__)
log, cmd = sys.argv[1], sys.argv[2:]
os.makedirs(os.path.dirname(os.path.abspath(log)), exist_ok=True)
out = open(log, "a")
if os.name == "nt":       # its own process group and no console: closing ours doesn't take it down
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:                  # and out of the launcher's job object (Claude, an IDE), which kills its members on exit
        p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB)
    except OSError:       # that job forbids breaking away: still detached from this console
        p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags)
else:
    p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
print(f"started pid {p.pid}; log: {log}")
