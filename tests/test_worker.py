"""The worker process (server + file work) starts on its own and stops with its parent."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_worker_serves_and_follows_parent(tmp_path):
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    env = dict(os.environ, STRATA_DATA=str(tmp_path))
    w = subprocess.Popen([sys.executable, str(ROOT / "strata_main.py"), "--server", "--parent", str(parent.pid)], env=env)
    try:
        info = None
        for _ in range(100):
            try:
                with urllib.request.urlopen("http://127.0.0.1:47830/api/info", timeout=1) as r:
                    info = json.loads(r.read())
                break
            except Exception:
                time.sleep(0.2)
        assert info and info["app"] == "STRATA"
        parent.kill()
        parent.wait()
        w.wait(timeout=15)
    finally:
        parent.kill()
        if w.poll() is None:
            w.kill()
