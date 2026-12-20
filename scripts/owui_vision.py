"""Donne des « yeux » à Ava : installe le filtre global « Les yeux d'Ava » (scripts/filtres/ava_vision.py) dans Open WebUI
et active la capacité « vision » des préréglages d'Ava, pour que l'interface accepte les images jointes.

Une image jointe est décrite par le modèle de vision local (qwen3-vl:8b-instruct, via Ollama) ; Ava reçoit la description en texte.
Prérequis : ollama pull qwen3-vl:8b-instruct  (la variante « thinking », qwen3-vl:8b, réfléchit sans fin et ne décrit rien)

Usage :
  python owui_vision.py              installe ou met à jour le filtre, l'active pour tous, active la vision des préréglages
  python owui_vision.py --retirer    désactive le filtre et remet la vision à « non » (sauvegarde faite avant)
"""
import json
import os
import sys
import time

import requests

from ava_soi import ADMIN_IDS, FAMILLE_IDS

BASE = "http://localhost:3000"
FID = "ava_vision"
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filtres", "ava_vision.py")


def main(retirer=False):
    tok = open(os.path.join(os.path.expanduser("~"), ".ava", "owui-api-key"), encoding="utf-8").read().strip()
    h = {"Authorization": f"Bearer {tok}"}
    # 1. Filtre
    if not retirer:
        content = open(SRC, encoding="utf-8").read()
        form = {"id": FID, "name": "Les yeux d'Ava", "content": content,
                "meta": {"description": "Décrit les images jointes avec un modèle de vision local, pour qu'Ava puisse en parler"}}
        exists = requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=h).status_code == 200
        r = requests.post(f"{BASE}/api/v1/functions/" + (f"id/{FID}/update" if exists else "create"), headers=h, json=form)
        print(f"filtre {'mis à jour' if exists else 'créé'} → {r.status_code} {'' if r.ok else r.text[:300]}")
    f = requests.get(f"{BASE}/api/v1/functions/id/{FID}", headers=h)
    if f.ok:
        f = f.json()
        for flag, path in (("is_active", "toggle"), ("is_global", "toggle/global")):
            if bool(f.get(flag)) == retirer:  # bascule seulement si l'état n'est pas celui voulu
                r = requests.post(f"{BASE}/api/v1/functions/id/{FID}/{path}", headers=h)
                print(f"  {flag} → {r.json().get(flag) if r.ok else r.status_code}")
            else:
                print(f"  {flag} : déjà {f.get(flag)}")
    # 2. Capacité « vision » des préréglages (accès et bases conservés)
    avant = {}
    for mid in FAMILLE_IDS + ADMIN_IDS:
        r = requests.get(f"{BASE}/api/v1/models/model", params={"id": mid}, headers=h)
        if r.ok:
            avant[mid] = r.json()
    bk = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Ava", "backups")
    os.makedirs(bk, exist_ok=True)
    fichier = os.path.join(bk, f"prereglages-avant-vision-{time.strftime('%Y%m%d-%H%M%S')}.json")
    json.dump(avant, open(fichier, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("sauvegarde :", fichier)
    cle = lambda g: sorted((x["principal_type"], x["principal_id"], x["permission"]) for x in (g or []))
    for mid, m in avant.items():
        meta = dict(m["meta"] or {})
        meta["capabilities"] = dict(meta.get("capabilities") or {}, vision=not retirer)
        grants = [{"principal_type": g["principal_type"], "principal_id": g["principal_id"], "permission": g["permission"]}
                  for g in (m.get("access_grants") or [])]
        body = {"id": mid, "base_model_id": m.get("base_model_id"), "name": m["name"], "meta": meta,
                "params": m["params"], "access_grants": grants, "is_active": m.get("is_active", True)}
        r = requests.post(f"{BASE}/api/v1/models/model/update", params={"id": mid}, headers=h, json=body)
        apres = requests.get(f"{BASE}/api/v1/models/model", params={"id": mid}, headers=h).json()
        ok = cle(apres.get("access_grants")) == cle(m.get("access_grants"))
        print(f"  {mid:24} vision={apres['meta'].get('capabilities', {}).get('vision')} → {r.status_code} ; "
              f"accès {'inchangés' if ok else 'CHANGÉS !'}")


if __name__ == "__main__":
    main(retirer="--retirer" in sys.argv)
