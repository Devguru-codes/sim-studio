"""One-time setup. Run with Python 3.11 from the sim-studio folder:

    python setup_env.py

Creates venv/, installs requirements.txt, checks ffmpeg and Blender, and downloads the two Kokoro
TTS files (~350 MB) into models/ if they are not there yet. Safe to run again.
"""
import os, shutil, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(ROOT, "venv")
VPY = os.path.join(VENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(VENV, "bin", "python")
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
BLENDER_WIN = r"C:\Program Files\Blender Foundation"

if sys.version_info[:2] != (3, 11):
    print(f"warning: tested with Python 3.11, this is {sys.version.split()[0]}")

if not os.path.exists(VPY):
    print("creating venv/ ...")
    subprocess.check_call([sys.executable, "-m", "venv", VENV])
subprocess.check_call([VPY, "-m", "pip", "install", "-r", os.path.join(ROOT, "requirements.txt")])

models = os.path.join(ROOT, "models")
os.makedirs(models, exist_ok=True)
for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
    p = os.path.join(models, f)
    if os.path.exists(p):
        continue
    print(f"downloading {f} ...")
    urllib.request.urlretrieve(KOKORO + f, p + ".part")   # .part so an interrupted download is retried next time
    os.replace(p + ".part", p)

ok = True
if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
    ok = False
    print("MISSING: ffmpeg/ffprobe not on PATH. Windows: winget install Gyan.FFmpeg ; macOS: brew install ffmpeg ; "
          "Linux: apt install ffmpeg")
blender = os.environ.get("BLENDER") or shutil.which("blender")
if not blender and os.path.isdir(BLENDER_WIN):
    found = sorted(d for d in os.listdir(BLENDER_WIN) if os.path.exists(os.path.join(BLENDER_WIN, d, "blender.exe")))
    blender = found and os.path.join(BLENDER_WIN, found[-1], "blender.exe")
if blender:
    print("blender:", blender, "" if shutil.which("blender") or os.environ.get("BLENDER")
          else f'\n  -> set it for make_episode.py: setx BLENDER "{blender}"  (or pass --blender)')
else:
    ok = False
    print("MISSING: Blender 5.x (https://www.blender.org/download/). Put it on PATH, set BLENDER=<path>, "
          "or pass --blender to make_episode.py")
print("setup done." if ok else "setup done, but install the MISSING tools above before rendering.")
print("activate the venv:", r"venv\Scripts\activate" if os.name == "nt" else "source venv/bin/activate")
