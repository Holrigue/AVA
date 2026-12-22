"""Boîte à outils « Autodéfense numérique » d'Ava (idempotent).

- Base de connaissances « Autodéfense numérique » : les fiches originales de ../autodefense/*.md (aucune donnée personnelle).
  Ne téléverse que les fiches nouvelles ou modifiées (état : %USERPROFILE%\\.ava\\autodefense-state.json).
- Préréglage « Ava – Autodéfense numérique » (ava-autodefense) : modèle OFFICIEL qwen3:14b + la base + une consigne de mentore.
- Accès : l'administrateur ET le groupe Famille (lecture). Ni la base ni le préréglage ne contiennent de données personnelles.
Usage : python -X utf8 owui_autodefense.py
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import requests
from ava_soi import with_guide  # ce qu'Ava sait d'elle-même et de l'app (scripts/ava_soi.py)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from owui_famille import AUTODEF_SUGGESTIONS, CAPS, FAMILLE_SYSTEM, GROUP  # noqa: E402

BASE = "http://localhost:3000"
TOK = open(os.path.join(os.path.expanduser("~"), ".ava", "owui-api-key"), encoding="utf-8").read().strip()
H = {"Authorization": "Bearer " + TOK}
SRC = Path(__file__).resolve().parent.parent / "autodefense"
STATE = Path.home() / ".ava" / "autodefense-state.json"
KB_NAME = "Autodéfense numérique"
MODEL_ID = "ava-autodefense"

AUTODEF_SYSTEM = FAMILLE_SYSTEM + (
    "\n\nMode Boîte à outils « Autodéfense numérique » : tu aides une famille du Québec à se protéger et à bien utiliser le web "
    "et l'IA. Appuie-toi d'abord sur les fiches de la base « Autodéfense numérique » et nomme la fiche utilisée ; complète "
    "avec tes connaissances en le disant. Priorité aux lois, organismes et ressources du Québec, puis du Canada. "
    "Approche : réduction des méfaits ; tu accompagnes plutôt que d'interdire, avec des gestes concrets, étape par étape. "
    "Ne juge jamais la personne : derrière chaque question, il y a un être humain ; s'il s'est fait avoir, rassure-le "
    "(ça arrive à des gens très intelligents) et aide-le à réagir. Adapte ton niveau à l'âge de la personne si tu le "
    "connais ou s'il est évident ; pour un parent, donne aussi une piste pour en parler avec son enfant. "
    "Sois une mentore : si tu vois un risque ou un malentendu, dis-le franchement et brièvement. "
    "N'invente jamais un numéro de téléphone, une loi ou un site : utilise ceux des fiches, sinon dis que tu n'es pas "
    "certaine et nomme l'organisme officiel. Réponds dans la langue du dernier message (français québécois ou anglais canadien).")


def group_grant():
    groups = requests.get(f"{BASE}/api/v1/groups/", headers=H, timeout=30).json()
    g = next((x for x in groups if x["name"] == GROUP), None)
    if not g:
        sys.exit(f"groupe « {GROUP} » absent : lancer d'abord owui_famille.py")
    grant = [{"principal_type": "group", "principal_id": g["id"], "permission": "read"}]
    cp = next((x for x in groups if x["name"] == "Co-parents"), None)  # rôle co-parent : même boîte à outils
    if cp:
        grant.append({"principal_type": "group", "principal_id": cp["id"], "permission": "read"})
    return grant


def knowledge(grant):
    data = requests.get(f"{BASE}/api/v1/knowledge/", headers=H, timeout=60).json()
    items = data.get("items", data) if isinstance(data, dict) else data
    k = next((x for x in items if x.get("name") == KB_NAME), None)
    desc = "Fiches originales d'Ava : recherche, pensée critique, arnaques, vie privée, maison connectée, droits au Québec."
    if not k:
        k = requests.post(f"{BASE}/api/v1/knowledge/create", headers=H, timeout=60,
                          json={"name": KB_NAME, "description": desc, "access_grants": grant}).json()
        print("base créée :", k["id"])
    r = requests.post(f"{BASE}/api/v1/knowledge/{k['id']}/update", headers=H, timeout=60,
                      json={"name": KB_NAME, "description": desc, "access_grants": grant})
    print("accès de la base (Famille, lecture) →", r.status_code, "" if r.ok else r.text[:200])
    return k["id"]


def sync_files(kid):
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    changed = 0
    for p in sorted(SRC.glob("*.md")):
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        old = state.get(p.name)
        if old and old["sha"] == sha:
            continue
        if old:
            requests.post(f"{BASE}/api/v1/knowledge/{kid}/file/remove", headers=H, timeout=120, json={"file_id": old["id"]})
        with p.open("rb") as fh:
            r = requests.post(f"{BASE}/api/v1/files/?process=true&process_in_background=false", headers=H, timeout=600,
                              files={"file": (p.name, fh, "text/markdown")})
        r.raise_for_status()
        fid = r.json()["id"]
        r = requests.post(f"{BASE}/api/v1/knowledge/{kid}/file/add", headers=H, timeout=600, json={"file_id": fid})
        if r.status_code >= 400 and "Duplicate" not in r.text:
            r.raise_for_status()
        state[p.name] = {"sha": sha, "id": fid}
        changed += 1
        print("  fiche :", p.name)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")
    print(f"fiches à jour : {changed} téléversée(s), {len(state)} au total")


def preset(kid, grant):
    m = {"id": MODEL_ID, "base_model_id": "qwen3:14b", "name": "Ava – Autodéfense numérique",
         "params": {"function_calling": "legacy", "think": True, "max_tokens": 8192, "system": with_guide(AUTODEF_SYSTEM)},  # plafond : une boucle s'arrête d'elle-même (réflexion comprise)
         "meta": {"description": "Boîte à outils : bien chercher, déjouer les arnaques, protéger la maison et la famille",
                  "capabilities": CAPS, "defaultFeatureIds": [], "suggestion_prompts": AUTODEF_SUGGESTIONS,
                  "knowledge": [{"id": kid, "name": KB_NAME, "type": "collection"}]},
         "access_grants": grant, "is_active": True}
    exists = requests.get(f"{BASE}/api/v1/models/model", params={"id": MODEL_ID}, headers=H).status_code == 200
    url = f"{BASE}/api/v1/models/model/update" if exists else f"{BASE}/api/v1/models/create"
    r = requests.post(url, params={"id": MODEL_ID} if exists else None, headers=H, json=m)
    print(f"{'màj' if exists else 'créé'} {MODEL_ID} → {r.status_code} {'' if r.ok else r.text[:200]}")
    # La mise à jour d'un modèle ignore access_grants : les droits passent par /model/access/update
    r = requests.post(f"{BASE}/api/v1/models/model/access/update", headers=H, json={"id": MODEL_ID, "access_grants": grant})
    print(f"  accès {MODEL_ID} → {r.status_code}")


def main():
    grant = group_grant()
    kid = knowledge(grant)
    sync_files(kid)
    preset(kid, grant)


if __name__ == "__main__":
    main()
    # Garde-fous (plafond de longueur, pénalité de présence) : main() réécrit des modèles au complet ; on les remet.
    try:
        from owui_garde_fous import appliquer
    except ImportError:  # script absent : le plafond ci-dessus suffit pour ce préréglage
        appliquer = None
    if appliquer:
        appliquer()
