"""La copie du module famille intégrée à l'habillage (ui/ava-ui.js) doit être identique à ui/famille/politique.js.

Usage : python -X utf8 tests/famille/test_copie_integree.py
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
r = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "sync_famille.py"), "--verifier"], capture_output=True, text=True, encoding="utf-8")
print(r.stdout.strip() or r.stderr.strip())
sys.exit(r.returncode)
