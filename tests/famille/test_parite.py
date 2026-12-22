"""Parité entre la politique familiale de référence (ui/famille/politique.js) et sa traduction Python dans le gardien
du serveur (scripts/fonctions/ava_famille.py) : mêmes décisions, mêmes messages, mêmes plans, sur des milliers de cas.

Usage : python -X utf8 tests/famille/test_parite.py [--familles N]
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ava_famille", ROOT / "scripts" / "fonctions" / "ava_famille.py")
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)

n = sys.argv[sys.argv.index("--familles") + 1] if "--familles" in sys.argv else "400"
out = subprocess.run(["node", str(ROOT / "tests" / "famille" / "parite.js"), "--familles", n], capture_output=True, text=True, encoding="utf-8", check=True).stdout
data = json.loads(out)
A = data["annee"]
ok = ko = 0
premiers = []


def norm(x):
    """JSON aller-retour : les deux côtés comparés sous la même forme (None/null, listes)."""
    return json.loads(json.dumps(x, ensure_ascii=False, sort_keys=True))


def egal(nom, js, py):
    global ok, ko
    if norm(js) == norm(py):
        ok += 1
    else:
        ko += 1
        if len(premiers) < 8:
            premiers.append(f"{nom}\n    JS : {json.dumps(js, ensure_ascii=False)[:400]}\n    PY : {json.dumps(py, ensure_ascii=False)[:400]}")


for i, c in enumerate(data["cas"]):
    f, o = c["f"], c["o"]
    for mid, e in c["effectifs"].items():
        egal(f"cas {i} effectifs {mid}", e, F.reglages_effectifs(f, mid, A))
    for p in c["peut"]:
        egal(f"cas {i} peutFaire {p['acteur']} {p['action']} {p['cible']}", p["r"], F.peut_faire(f, p["acteur"], p["action"], p["cible"], p["extra"]))
    x = c["ops"]["role"]
    egal(f"cas {i} changerRole", x["r"], F.changer_role(f, x["a"], x["b"], x["role"], A))
    x = c["ops"]["reglages"]
    egal(f"cas {i} modifierReglages", x["r"], F.modifier_reglages(f, x["a"], x["b"], x["ch"], A))
    x = c["ops"]["suspendre"]
    egal(f"cas {i} suspendre", x["r"], F.suspendre(f, x["a"], x["b"], x["oui"]))
    x = c["ops"]["ajouter"]
    egal(f"cas {i} ajouterMembre", x["r"], F.ajouter_membre(f, x["a"], x["nv"], A))
    x = c["ops"]["politique"]
    egal(f"cas {i} choisirPolitique", x["r"], F.choisir_politique(f, x["a"], {"alerteDanger": x["pol"]}))
    x = c["ops"]["appareil"]
    egal(f"cas {i} ajouterAppareil", x["r"], F.ajouter_appareil(f, x["a"], x["ap"]))
    x = c["ops"]["revoquer"]
    egal(f"cas {i} revoquerAppareil", x["r"], F.revoquer_appareil(f, x["a"], x["ap"]))
    for x in c["acces"]:
        egal(f"cas {i} accesAppareil {x['ap']} {x['id']}", x["r"], F.acces_appareil(f, x["ap"], x["id"]))
    egal(f"cas {i} nipRequis", c["nip"], [F.nip_requis(f, a) for a in f.get("appareils") or []])
    for x in c["alerte"]:
        egal(f"cas {i} alerteDanger {x['id']} {x['cat']}", x["r"], F.alerte_danger(f, x["id"], x["cat"]))
    egal(f"cas {i} valider", c["valider"], F.valider(f, A))
    egal(f"cas {i} etatVoulu", c["voulu"], F.etat_voulu(f, A))
    plan = F.plan_owui(f, o, A)
    egal(f"cas {i} planOWUI", c["plan"], plan)
    apres = F.appliquer_plan_simule(o, plan)
    egal(f"cas {i} appliquerPlanSimule", c["apres"], apres)
    egal(f"cas {i} permissionOWUI", c["permissions"], {f"{m}/{k}": F.permission_owui(apres, m, k) for m in [x["id"] for x in f["membres"]] for k in F.PERM_OWUI})
    egal(f"cas {i} plan stable", [], F.plan_owui(f, apres, A))

print("\n".join(premiers))
print(f"Parité JS ↔ Python : {ok} identiques, {ko} différences ({len(data['cas'])} familles)")
sys.exit(1 if ko else 0)
