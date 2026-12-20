#!/usr/bin/env python3
"""Installe le relais « Ava – Recherche » (scripts/fonctions/ava_recherche.py) pour la page Recherche d'Ava.

- crée ou met à jour la fonction (pipe) dans Open WebUI et l'active ;
- lui donne une fiche de modèle CACHÉE, en lecture pour les groupes famille (sinon « Model not found » pour eux).
Aucun modèle d'IA ; la fonction ne fait qu'interroger SearXNG (filtre selon l'âge) et renvoyer les résultats.
Usage : python scripts/owui_recherche.py [--retirer]
"""
import sys
from pathlib import Path

import requests

BASE = "http://127.0.0.1:3000"
H = {"Authorization": "Bearer " + (Path.home() / ".ava" / "owui-api-key").read_text().strip()}
FID = "ava_recherche"
SRC = Path(__file__).parent / "fonctions" / "ava_recherche.py"
GROUPES = ["Famille", "Co-parents", "Ados", "Enfants"]


def main():
    if "--retirer" in sys.argv:
        f = requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=H).json()
        if f.get("is_active"):
            requests.post(f"{BASE}/api/v1/functions/id/{FID}/toggle", headers=H)
        print("relais désactivé")
        return
    form = {"id": FID, "name": "Ava – Recherche", "content": SRC.read_text(encoding="utf-8"),
            "meta": {"description": "Relais privé vers SearXNG pour la page Recherche d'Ava (filtre selon l'âge)."}}
    exists = requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=H).status_code == 200
    r = requests.post(f"{BASE}/api/v1/functions/" + (f"id/{FID}/update" if exists else "create"), headers=H, json=form)
    print("fonction", "mise à jour" if exists else "créée", r.status_code, "" if r.ok else r.text[:300])
    r.raise_for_status()
    if not requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=H).json().get("is_active"):
        requests.post(f"{BASE}/api/v1/functions/id/{FID}/toggle", headers=H)
    groups = {g["name"]: g["id"] for g in requests.get(f"{BASE}/api/v1/groups/", headers=H).json()}
    grants = [{"principal_type": "group", "principal_id": groups[n], "permission": "read"} for n in GROUPES if n in groups]
    body = {"id": FID, "base_model_id": None, "name": "Ava – Recherche", "params": {},
            "meta": {"hidden": True, "description": "Relais de la page Recherche (caché)."}, "access_grants": grants}
    ok = requests.get(f"{BASE}/api/v1/models/model", headers=H, params={"id": FID}).ok
    r = requests.post(f"{BASE}/api/v1/models/" + ("model/update" if ok else "create"), headers=H, params={"id": FID} if ok else None, json=body)
    print("fiche", "mise à jour" if ok else "créée", r.status_code, "" if r.ok else r.text[:300])
    requests.get(f"{BASE}/api/models", headers=H, params={"refresh": "true"})


if __name__ == "__main__":
    main()
