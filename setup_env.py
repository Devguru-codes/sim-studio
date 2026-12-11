"""One-time setup. Run with Python 3.11 from the sim-studio folder:

    python setup_env.py

Creates venv/, installs requirements.txt, checks ffmpeg and Blender, and downloads the two Kokoro
TTS files (~350 MB) into models/ if they are not there yet. Safe to run again.
"""
import hashlib, os, shutil, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(ROOT, "venv")
VPY = os.path.join(VENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(VENV, "bin", "python")
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
SHA256 = {"kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
          "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"}
BLENDER_WIN = r"C:\Program Files\Blender Foundation"

if sys.version_info[:2] != (3, 11):
    print(f"warning: tested with Python 3.11, this is {sys.version.split()[0]}")

if not os.path.exists(VPY):
    print("creating venv/ ...")
    subprocess.check_call([sys.executable, "-m", "venv", VENV])
subprocess.check_call([VPY, "-m", "pip", "install", "-r", os.path.join(ROOT, "requirements.txt")])

models = os.path.join(ROOT, "models")
os.makedirs(models, exist_ok=True)
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
for f, want in SHA256.items():
    p = os.path.join(models, f)
    if os.path.exists(p) and sha(p) == want:
        continue
    print(f"downloading {f} ...")
    urllib.request.urlretrieve(KOKORO + f, p + ".part")   # .part so an interrupted download is retried next time
    if sha(p + ".part") != want:                          # the same voice on every machine, or nothing
        sys.exit(f"{f}: checksum mismatch after download; delete models/{f}.part and run setup again")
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
    ver = subprocess.run([blender, "--version"], capture_output=True, text=True).stdout.split("\n")[0]
    if not ver.startswith("Blender 5."):
        print(f"warning: made with Blender 5.3, this is {ver or 'unknown'}; scenes may look different")
    print("blender:", blender, "" if shutil.which("blender") or os.environ.get("BLENDER")
          else f'\n  -> set it for make_episode.py: setx BLENDER "{blender}"  (or pass --blender)')
else:
    ok = False
    print("MISSING: Blender 5.x (https://www.blender.org/download/). Put it on PATH, set BLENDER=<path>, "
          "or pass --blender to make_episode.py")
print("setup done." if ok else "setup done, but install the MISSING tools above before rendering.")
print("activate the venv:", r"venv\Scripts\activate" if os.name == "nt" else "source venv/bin/activate")
print("then check it all works: python -I tools/check.py --replay   (and once, with Blender: python -I tools/smoke.py)")
