"""Démo en ligne d'Ava (docs/essai) : injecte les vraies fiches de la Boîte à outils et la version d'Ava, et copie la police.

Usage : python scripts/build_essai.py
La démo reste un seul fichier HTML autonome (aucune requête réseau), qui s'ouvre aussi en double-cliquant.
"""
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "essai"


def main():
    fiches = json.loads((ROOT / "ui" / "kit" / "autodefense.json").read_text(encoding="utf-8"))
    data = json.dumps(fiches, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = DEMO / "index.html"
    html = page.read_text(encoding="utf-8")
    html, n = re.subn(r"/\*FICHES\*/.*?/\*FIN-FICHES\*/", lambda m: "/*FICHES*/" + data + "/*FIN-FICHES*/", html, flags=re.S)
    if n != 1:
        raise SystemExit("Marqueurs /*FICHES*/ introuvables dans docs/essai/index.html")
    ui = next(f for f in (ROOT / "ui" / "ava-ui.js", ROOT / "ui" / "ava-ui.js") if f.exists())
    version = re.search(r"AVA_VERSION = '([^']+)'", ui.read_text(encoding="utf-8")).group(1)
    html, n = re.subn(r"(minaire · v)\d+\.\d+\.\d+", lambda m: m.group(1) + version, html)
    if n != 1:
        raise SystemExit("Version introuvable dans docs/essai/index.html")
    page.write_text(html, encoding="utf-8", newline="")
    (DEMO / "fonts").mkdir(exist_ok=True)
    for f in ("Manrope-latin.woff2", "Manrope-latin-ext.woff2"):
        shutil.copyfile(ROOT / "ui" / "fonts" / f, DEMO / "fonts" / f)
    print(f"Démo prête : {page} (v{version}, {len(fiches['fiches'])} fiches, {page.stat().st_size // 1024} Ko)")


if __name__ == "__main__":
    main()
