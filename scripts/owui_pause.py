#!/usr/bin/env python3
"""Installe le filtre global « Ava – Pause » (scripts/filtres/ava_pause.py) dans Open WebUI.

Le filtre ne fait rien tant que le guetteur (scripts/ava-pause-jeux.ps1) n'a pas mis sa doublure à la place d'Ollama.
Usage : python scripts/owui_pause.py [--retirer]
"""
import sys
from pathlib import Path

import requests

BASE = "http://127.0.0.1:3000"
FID = "ava_pause"
SRC = Path(__file__).parent / "filtres" / "ava_pause.py"


def main(retirer=False):
    h = {"Authorization": "Bearer " + (Path.home() / ".ava" / "owui-api-key").read_text().strip()}
    url = f"{BASE}/api/v1/functions/id/{FID}"
    if not retirer:
        form = {"id": FID, "name": "Ava – Pause", "content": SRC.read_text(encoding="utf-8"),
                "meta": {"description": "Met Ava en pause pendant que l'ordinateur sert à autre chose."}}
        existe = requests.get(url, headers=h, timeout=30).status_code == 200
        r = requests.post(f"{url}/update" if existe else f"{BASE}/api/v1/functions/create", headers=h, json=form, timeout=30)
        print("filtre", "mis à jour" if existe else "créé", r.status_code, "" if r.ok else r.text[:300])
        r.raise_for_status()
        requests.post(f"{url}/valves/update", headers=h, json={}, timeout=30).raise_for_status()  # valeurs par défaut
    f = requests.get(url, headers=h, timeout=30)
    if not f.ok:
        print("filtre absent")
        return
    f = f.json()
    for etat, chemin in (("is_active", "toggle"), ("is_global", "toggle/global")):
        if bool(f.get(etat)) == retirer:  # bascule seulement si l'état n'est pas celui voulu
            r = requests.post(f"{url}/{chemin}", headers=h, timeout=30)
            r.raise_for_status()
            print(f"  {etat} : {r.json().get(etat)}")
        else:
            print(f"  {etat} : déjà {f.get(etat)}")


if __name__ == "__main__":
    main("--retirer" in sys.argv)
