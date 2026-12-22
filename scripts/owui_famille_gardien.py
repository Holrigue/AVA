#!/usr/bin/env python3
"""Installe le gardien de la famille « Ava – Famille » (scripts/fonctions/ava_famille.py).

- crée ou met à jour la fonction (pipe) dans Open WebUI et l'active ;
- lui donne une fiche de modèle CACHÉE, lisible par tout compte connecté (même un membre ajouté plus tard) : chacun
  peut lui demander SES propres informations ; le gardien vérifie côté serveur qui demande avant toute action, et un
  compte sans rôle familial n'obtient rien.
Rien d'autre n'est changé : la migration des réglages par personne se fait dans « Ma famille », par l'administrateur.
Usage : python scripts/owui_famille_gardien.py [--retirer]
"""
import sys
from pathlib import Path

import requests

BASE = "http://127.0.0.1:3000"
H = {"Authorization": "Bearer " + (Path.home() / ".ava" / "owui-api-key").read_text().strip()}
FID = "ava_famille"
SRC = Path(__file__).parent / "fonctions" / "ava_famille.py"


def main():
    if "--retirer" in sys.argv:
        f = requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=H).json()
        if f.get("is_active"):
            requests.post(f"{BASE}/api/v1/functions/id/{FID}/toggle", headers=H)
        print("gardien désactivé")
        return
    form = {"id": FID, "name": "Ava – Famille", "content": SRC.read_text(encoding="utf-8"),
            "meta": {"description": "Gardien de la famille : réglages par personne, co-parents, appareils, signal sans contenu."}}
    exists = requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=H).status_code == 200
    r = requests.post(f"{BASE}/api/v1/functions/" + (f"id/{FID}/update" if exists else "create"), headers=H, json=form)
    print("fonction", "mise à jour" if exists else "créée", r.status_code, "" if r.ok else r.text[:300])
    r.raise_for_status()
    if not requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=H).json().get("is_active"):
        requests.post(f"{BASE}/api/v1/functions/id/{FID}/toggle", headers=H)
    grants = [{"principal_type": "user", "principal_id": "*", "permission": "read"}]  # le gardien filtre lui-même
    body = {"id": FID, "base_model_id": None, "name": "Ava – Famille", "params": {},
            "meta": {"hidden": True, "description": "Gardien de « Ma famille » (caché)."}, "access_grants": grants}
    ok = requests.get(f"{BASE}/api/v1/models/model", headers=H, params={"id": FID}).ok
    r = requests.post(f"{BASE}/api/v1/models/" + ("model/update" if ok else "create"), headers=H, params={"id": FID} if ok else None, json=body)
    print("fiche", "mise à jour" if ok else "créée", r.status_code, "" if r.ok else r.text[:300])
    requests.get(f"{BASE}/api/models", headers=H, params={"refresh": "true"})


if __name__ == "__main__":
    main()
