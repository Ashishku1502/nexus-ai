"""Start the API and the web app together:  python start.py"""
import os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API, WEB = ROOT / "apps" / "api", ROOT / "apps" / "web"
PY = API / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
NPM = shutil.which("npm") or sys.exit("Install Node.js first: https://nodejs.org")

if not PY.exists():
    subprocess.check_call([sys.executable, "-m", "venv", str(API / ".venv")])
subprocess.check_call([str(PY), "-m", "pip", "install", "-q", "-r", "requirements.txt"], cwd=API)
if not (API / ".env").exists():
    shutil.copy(ROOT / ".env.example", API / ".env")
if not (WEB / "node_modules").exists():
    subprocess.check_call([NPM, "install"], cwd=WEB)

api = subprocess.Popen([str(PY), "-m", "uvicorn", "app.main:app", "--port", "8000"], cwd=API)
web = None
try:
    for _ in range(120):
        if api.poll() is not None:
            sys.exit("The API stopped. Read the error above (is port 8000 already in use?).")
        try:
            urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=1)
            break
        except OSError:
            time.sleep(0.5)
    else:
        sys.exit("The API did not answer on port 8000.")
    web = subprocess.Popen([NPM, "run", "dev"], cwd=WEB)
    while api.poll() is None and web.poll() is None:
        time.sleep(1)
except KeyboardInterrupt:
    pass
finally:
    for p in (web, api):
        if p and p.poll() is None:
            p.terminate()
