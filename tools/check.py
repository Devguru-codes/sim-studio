"""Run the test suites in one go. From sim-studio, with the venv's Python:

    python -I tools/check.py            fast: narration, sounds, camera, furniture, Shorts (a few seconds)
    python -I tools/check.py --replay   + a fresh run replays exactly (about 2 minutes)
    python -I tools/check.py --all      + rules, resume and supplies (about 20 minutes; one heavy job, run it alone)

Run the fast level after every change, --replay after any change in sim/, --all before a long run.
Exit code 0 only if every suite passed.
"""
import os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAST = [["sim/test_director.py"], ["render/test_render.py"]]
REPLAY = [["sim/test_replay.py"]]
ALL = [["sim/test_rules.py"], ["sim/test_replay.py", "--resume"], ["sim/test_replay.py", "--supplies"]]

level = sys.argv[1] if len(sys.argv) > 1 else ""
suites = FAST + (REPLAY if level in ("--replay", "--all") else []) + (ALL if level == "--all" else [])
failed = []
for s in suites:
    t = time.time()
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, s[0]), *s[1:]], cwd=ROOT, capture_output=True, text=True)
    ok = r.returncode == 0
    print(f"{'ok  ' if ok else 'FAIL'} {' '.join(s):32s} {time.time() - t:6.1f} s  {(r.stdout.strip().splitlines() or [''])[-1][:90]}")
    if not ok:
        failed.append(s)
        print((r.stdout + r.stderr)[-2000:])
print("all passed" if not failed else f"{len(failed)} failed: {', '.join(' '.join(s) for s in failed)}")
sys.exit(1 if failed else 0)
