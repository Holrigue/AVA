"""Prépare une installation d'essai NEUVE de la trousse, à côté de l'installation habituelle (autre dossier, port, projet Docker).

Extrait le kit, exécute les blocs « copie » et « config » de son installateur avec les choix donnés (sans rien télécharger :
les modèles doivent déjà être dans Ollama), change le port et le nom des conteneurs, puis démarre le projet Docker « ava-essai ».
Ensuite : tests/kit/essai_trousse.py. Pour tout enlever : python -X utf8 tests/kit/preparer_essai.py --retirer

Usage : python -X utf8 tests/kit/preparer_essai.py --zip <ava-kit.zip> [--dossier D] [--port 3100]
          [--modele qwen3:14b --ctx 32768] [--sans-web] [--modele-web gpt-oss:20b] [--vision qwen3-vl:8b-instruct]
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

PROJET = "ava-essai"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip")
    ap.add_argument("--dossier", default=str(Path.home() / "AppData" / "Local" / "Ava" / "essai-trousse"))
    ap.add_argument("--port", type=int, default=3100)
    ap.add_argument("--modele", default="qwen3:14b")
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--sans-web", action="store_true")
    ap.add_argument("--modele-web", default="", help="gros modèle du mode Web (ex. gpt-oss:20b) ; vide : le modèle choisi")
    ap.add_argument("--vision", default="", help="modèle de vision (ex. qwen3-vl:8b-instruct) ; vide : sans vision")
    ap.add_argument("--dictee", default="large-v3-turbo", help="modèle Whisper de la dictée (1,6 Go) ; vide : modèle de base")
    ap.add_argument("--pause-jeux", action="store_true", help="activer l'option de pause pendant les jeux (le guetteur lui-même n'est pas installé)")
    ap.add_argument("--retirer", action="store_true")
    a = ap.parse_args()
    racine = Path(a.dossier)
    dest = racine / "Ava"
    if a.retirer or dest.exists():
        if (dest / "docker-compose.yml").exists():
            subprocess.run(["docker", "compose", "-p", PROJET, "--profile", "web", "down", "-v"], cwd=dest, check=False)
        for x in ("Ava", "kit", "admin-essai.json", "navigateur-essai.json"):
            p = racine / x
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        if a.retirer:
            print("installation d'essai retirée")
            return
    if not a.zip:
        sys.exit("--zip requis")
    kit_dir = racine / "kit"
    with zipfile.ZipFile(a.zip) as z:
        z.extractall(kit_dir)
    kit = next(kit_dir.glob("*/installer-ava.ps1")).parent
    ps1 = (kit / "installer-ava.ps1").read_text(encoding="utf-8-sig")
    copie = re.search(r"# copie:debut[^\n]*\n(.*?)\n# copie:fin", ps1, re.S).group(1)
    config = re.search(r"# config:debut[^\n]*\n(.*?)\n# config:fin", ps1, re.S).group(1)
    web = not a.sans_web
    gros = bool(a.modele_web) and web
    nom = "Qwen3 " + a.modele.split(":")[1].upper()
    ps = lambda v: "$null" if v is None else ("$true" if v is True else "$false" if v is False else (str(v) if isinstance(v, int) else "'" + str(v) + "'"))
    tete = ("$ErrorActionPreference = 'Stop'\nfunction Say { }\n" +
            "".join(f"${k} = {ps(v)}\n" for k, v in {
                "kit": str(kit), "dest": str(dest), "model": a.modele, "ctx": a.ctx, "prenom": "Essai", "modelNom": nom, "taches": "qwen3:1.7b",
                "webModel": a.modele_web if gros else a.modele, "webCtx": 32768 if gros else a.ctx, "webThink": None if gros else False,
                "webTemp": 1 if gros else None, "vision": a.vision, "dictee": a.dictee, "web": web, "pauseJeux": a.pause_jeux}.items()))
    script = racine / "preparer.ps1"
    script.write_text(tete + copie + "\n" + config + "\n", encoding="utf-8-sig")
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], capture_output=True, text=True)
    script.unlink()
    if r.returncode:
        sys.exit("blocs de l'installateur : échec\n" + (r.stderr or r.stdout)[-800:])
    compose = dest / "docker-compose.yml"
    c = compose.read_text(encoding="utf-8")
    c = c.replace("container_name: ava-webui", f"container_name: {PROJET}-webui").replace("container_name: ava-searxng", f"container_name: {PROJET}-searxng")
    c = c.replace('"127.0.0.1:3000:8080"', f'"127.0.0.1:{a.port}:8080"')
    compose.write_text(c, encoding="utf-8")
    subprocess.run(["docker", "compose", "-p", PROJET, "up", "-d"], cwd=dest, check=True)
    for _ in range(60):
        try:
            if urllib.request.urlopen(f"http://127.0.0.1:{a.port}/health", timeout=5).status == 200:
                break
        except Exception:
            time.sleep(5)
    if a.dictee:  # même commande que l'installateur (l'interface est hors ligne)
        r = subprocess.run(["docker", "compose", "-p", PROJET, "exec", "-T", "-e", "HF_HUB_OFFLINE=0", "open-webui", "python", "-c",
                            f"from faster_whisper.utils import download_model; download_model('{a.dictee}', cache_dir='/app/backend/data/cache/whisper/models')"],
                           cwd=dest, capture_output=True, text=True)
        print("dictée :", "téléchargée" if r.returncode == 0 else "échec " + (r.stderr or "")[-300:])
    print(json.dumps(json.loads((dest / "ui" / "kit" / "machine.json").read_text(encoding="utf-8-sig")), ensure_ascii=False))
    print(f"installation d'essai prête : http://127.0.0.1:{a.port} (projet Docker {PROJET}, dossier {dest})")


if __name__ == "__main__":
    main()
