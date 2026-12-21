#!/usr/bin/env python3
"""Installe le mode « Mes sources » (scripts/fonctions/ava_sources.py) dans Open WebUI.

- crée ou met à jour la fonction (pipe) et l'active, après sauvegarde de l'ancienne version ;
- lui donne une fiche de modèle « Ava – Mes sources », visible pour les mêmes groupes que l'Ava de la famille ;
  recherche web, images et interpréteur de code coupés : ce mode ne sort jamais de la maison ;
- règle le modèle qui rédige (valve « modele ») sur l'Ava locale.
Usage : python scripts/owui_sources.py [--modele ava:latest] [--retirer]
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:3000"
H = {"Authorization": "Bearer " + (Path.home() / ".ava" / "owui-api-key").read_text().strip()}
FID = "ava_sources"
NOM = "Ava – Mes sources"
SRC = Path(__file__).parent / "fonctions" / "ava_sources.py"
FAMILLE = "ava-famille"  # les mêmes personnes que l'Ava de la famille y ont accès
DESCRIPTION = ("Répond seulement à partir de tes documents (tape « # » pour les choisir), avec une source pour chaque "
               "affirmation. Rien ne sort de la maison.")


def arg(nom, defaut):
    return sys.argv[sys.argv.index(nom) + 1] if nom in sys.argv else defaut


def main():
    url = f"{BASE}/api/v1/functions/id/{FID}"
    if "--retirer" in sys.argv:
        if requests.get(url, headers=H).json().get("is_active"):
            requests.post(f"{url}/toggle", headers=H)
        print("« Mes sources » désactivé")
        return
    avant = requests.get(url, headers=H)
    if avant.ok:
        bak = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Ava" / "backups" / f"sources-avant-{time.strftime('%Y%m%d-%H%M%S')}.json"
        bak.parent.mkdir(parents=True, exist_ok=True)
        bak.write_text(json.dumps(avant.json(), ensure_ascii=False), encoding="utf-8")
        print("sauvegarde :", bak)
    form = {"id": FID, "name": NOM, "content": SRC.read_text(encoding="utf-8"), "meta": {"description": DESCRIPTION}}
    r = requests.post(f"{BASE}/api/v1/functions/" + (f"id/{FID}/update" if avant.ok else "create"), headers=H, json=form)
    print("fonction", "mise à jour" if avant.ok else "créée", r.status_code, "" if r.ok else r.text[:300])
    r.raise_for_status()
    if not requests.get(url, headers=H).json().get("is_active"):
        requests.post(f"{url}/toggle", headers=H)
    valves = requests.get(f"{url}/valves", headers=H).json() or {}
    valves["modele"] = arg("--modele", valves.get("modele") or "ava:latest")
    r = requests.post(f"{url}/valves/update", headers=H, json=valves)
    print("réglages", r.status_code, {k: valves[k] for k in ("modele",)})

    fam = requests.get(f"{BASE}/api/v1/models/model", headers=H, params={"id": FAMILLE})
    grants = [{k: g[k] for k in ("principal_type", "principal_id", "permission")} for g in (fam.json().get("access_grants") or [])] if fam.ok else []
    meta = {"description": DESCRIPTION,
            "capabilities": {"file_upload": True, "citations": True, "web_search": False, "image_generation": False,
                             "code_interpreter": False, "vision": False, "usage": False, "file_context": False}}
    if fam.ok and (fam.json().get("meta") or {}).get("profile_image_url"):
        meta["profile_image_url"] = fam.json()["meta"]["profile_image_url"]
    body = {"id": FID, "base_model_id": None, "name": NOM, "params": {}, "meta": meta, "access_grants": grants}
    ok = requests.get(f"{BASE}/api/v1/models/model", headers=H, params={"id": FID}).ok
    r = requests.post(f"{BASE}/api/v1/models/" + ("model/update" if ok else "create"), headers=H,
                      params={"id": FID} if ok else None, json=body)
    print("fiche", "mise à jour" if ok else "créée", r.status_code, f"{len(grants)} groupe(s)", "" if r.ok else r.text[:300])
    requests.get(f"{BASE}/api/models", headers=H, params={"refresh": "true"})


if __name__ == "__main__":
    main()
