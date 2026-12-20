"""Encadrement selon l'âge : installe le filtre global « Encadrement selon l'âge » (scripts/filtres/ava_age.py) dans Open WebUI.

Membres du groupe « Enfants » ou « Ados » : consignes adaptées à l'âge dans tous les modes (Ava, Web, Code) ; pour les
enfants, la recherche Web passe par SearXNG avec le filtre strict (safesearch=2). Adultes et administrateur : aucun effet.

Usage :
  python owui_age.py              installe ou met à jour le filtre et l'active pour tous (global)
  python owui_age.py --retirer    désactive le filtre (le code reste dans Open WebUI, inactif)
"""
import os
import sys

import requests

BASE = "http://localhost:3000"
FID = "ava_age"
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filtres", "ava_age.py")


def main(retirer=False):
    tok = open(os.path.join(os.path.expanduser("~"), ".ava", "owui-api-key"), encoding="utf-8").read().strip()
    h = {"Authorization": f"Bearer {tok}"}
    if not retirer:
        form = {"id": FID, "name": "Encadrement selon l'âge", "content": open(SRC, encoding="utf-8").read(),
                "meta": {"description": "Consignes adaptées à l'âge pour les groupes Enfants et Ados ; recherche Web stricte pour les enfants"}}
        exists = requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=h).status_code == 200
        r = requests.post(f"{BASE}/api/v1/functions/" + (f"id/{FID}/update" if exists else "create"), headers=h, json=form)
        print(f"filtre {'mis à jour' if exists else 'créé'} → {r.status_code} {'' if r.ok else r.text[:300]}")
    f = requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=h)
    if not f.ok:
        print("filtre absent"); return
    f = f.json()
    for flag, path in (("is_active", "toggle"), ("is_global", "toggle/global")):
        if bool(f.get(flag)) == retirer:
            r = requests.post(f"{BASE}/api/v1/functions/id/{FID}/{path}", headers=h)
            print(f"  {flag} → {r.json().get(flag) if r.ok else r.status_code}")
        else:
            print(f"  {flag} : déjà {f.get(flag)}")


if __name__ == "__main__":
    main(retirer="--retirer" in sys.argv)
