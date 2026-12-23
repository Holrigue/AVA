"""Savoir local de la trousse (kit/ui/kit/ava-savoir-local.json) : chaque fiche est retrouvée par son nom et dit ce qu'est la chose.

Pourquoi (2026-12-22) : « Soupe aux gourganes » n'était jamais retrouvée (mot « aux »), et la fiche « Tire d'érable » tenait en
une ligne sans la décrire ; Ava inventait alors un gâteau. Sans réseau ni Open WebUI.
Usage : python -X utf8 tests/filtres/test_savoir_local.py
"""
import asyncio
import importlib.util
import json
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for nom in ("aiohttp", "requests"):
    try:
        __import__(nom)
    except ImportError:
        m = types.ModuleType(nom)
        m.ClientTimeout = lambda **k: None
        m.DummyCookieJar = lambda: None
        sys.modules[nom] = m


def charger(chemin):
    spec = importlib.util.spec_from_file_location(chemin.stem, chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


f, s = charger(ROOT / "scripts" / "filtres" / "ava_verif.py"), charger(ROOT / "scripts" / "savoir_local.py")
f.SAVOIR_FILE = str(ROOT / "kit" / "ui" / "kit" / "ava-savoir-local.json")
FICHES = json.loads(Path(f.SAVOIR_FILE).read_text(encoding="utf-8"))["fiches"]
x = f.Filter()
HOMONYMIE = r"(peut (aussi )?(désigner|faire référence)|mot anglais pour désigner)[^.\n]{0,20}:"
bons = mauvais = 0


def ok(nom, cond, detail=""):
    global bons, mauvais
    bons += bool(cond)
    mauvais += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:600]})" if detail and not cond else ""))


def trouve(question):
    return [n["title"] for n in x._local(f.requetes(question, "fait", ())[0], noms_seulement=True)]


rates, seconds, n = [], [], 0
for z in (z for z in FICHES if z.get("theme") != "recettes"):
    noms = [z["title"].split(" (")[0]] + [a.split(" (")[0] for a in z.get("alias") or []]
    for nom in noms:
        n += 1
        r = trouve(f"C'est quoi {nom} ?")
        if z["title"] not in r and len(nom) < 60:
            rates.append((nom, r))
        elif r and r[0] != z["title"] and z["host"] != "savoir local":
            seconds.append((nom, r))
ok(f"les {n} noms des {len(FICHES)} fiches sont retrouvés", not rates, rates)
ok("la fiche du nom exact passe en premier", not seconds, seconds)
for q, t in (("C'est quoi de la soupe aux gourganes ?", "Soupe aux gourganes"), ("C'est quoi un siffleux ?", "Marmota monax"), ("C'est quoi des bines ?", "Fèves au lard"),
             ("C'est quoi la tire sur la neige ?", "Tire d'érable"), ("C'est quoi un pouding chômeur ?", "Pouding chômeur (dessert)"), ("C'est quoi une tourtière ?", "Tourtière")):
    ok(f"{q} → {t}", trouve(q)[:1] == [t], trouve(q))
for q in ("Qui est Vladimir Poutine ?", "C'est quoi une tarte ?", "C'est quoi le temps ?", "C'est quoi un pays ?", "C'est quoi une soupe ?", "C'est quoi la guerre ?", "C'est quoi un pneu ?"):
    ok(f"{q} → aucune fiche", not trouve(q), trouve(q))
q = f.requetes("Comment on fait un pouding chômeur ?", "recette", ())[0]
r = x._local(q, noms_seulement=True, recette=True)
ok("comment faire : la fiche recette d'abord, au complet", "Recette de pouding" in r[0]["title"] and "1 1/3 tasse de sucre" in r[0]["text"] and r[0]["text"].endswith("la sauce."), r[:1])
ok("c'est quoi : jamais les quantités", not [n for n in x._local(q, noms_seulement=True) if "Recette" in n["title"]])


def donne(question):
    """Ce que le filtre ajoute à la consigne d'Ava (aucun réseau : toute sortie est interdite ici)."""
    async def interdit(*a, **k):
        appels.append(question)
        return [], "interdit"
    appels.clear()
    x._en_ligne = interdit
    b = {"model": "ava-famille", "messages": [{"role": "system", "content": "C"}, {"role": "user", "content": question}], "features": {}}
    return asyncio.run(x.inlet(b, {"id": "1", "role": "admin", "name": "Zoé"}, None, None, None))["messages"][0]["content"]


appels = []
for q in ("Comment on fait un pouding chômeur ?", "Comment faire un pouding chômeur ?", "Recette de pouding chômeur", "comment tu fais du pouding chômeur"):
    ok(f"{q} → la recette, sans Internet", "1 1/3 tasse de sucre" in donne(q) and not appels, donne(q)[-200:])
for q in ("Comment on fait une division ?", "Comment on fait des bébés ?", "Comment on fait une motoneige ?"):
    ok(f"{q} → pas une recette, aucune requête", donne(q) == "C" and not appels, donne(q)[:200])
ok("« recette » n'est pas ajouté à une recherche qui n'en est pas une", f.requetes("Comment faire un CV ?", "recette", ())[1] == "Comment faire un CV")
ok("aucune fiche d'une ligne", all(len(z["text"]) >= 150 for z in FICHES), [(z["title"], len(z["text"])) for z in FICHES if len(z["text"]) < 150])
ok("aucune page d'homonymie", not [z for z in FICHES if re.search(HOMONYMIE, z["text"][:300])],
   [z["title"] for z in FICHES if re.search(HOMONYMIE, z["text"][:300])])
ok("chaque fiche a une source", all(z.get("url", "").startswith("https://") for z in FICHES))
t = s.assembler("X", "Intro.", "Intro.\n\n\n== Histoire ==\nVieille histoire de la chose, assez longue pour compter.\n\n== Description ==\nC'est un plat (ex. : au four) fait de choses et d'autres. Il est bon.\n\n== Notes ==\nNote longue sans aucun intérêt pour la réponse à donner.")
ok("texte complété par la description, sans histoire ni notes", t == "Intro.\nC'est un plat (ex. : au four) fait de choses et d'autres. Il est bon.", t)
t = s.assembler("X", "Intro.", "Intro.\n\n== Biographie ==\nElle commence sa carrière très tôt dans les cabarets.\n\n== Liens ==\nLien sans intérêt pour la réponse, mais assez long.")
ok("sans description : la biographie", t.endswith("dans les cabarets."), t)
long = "Phrase utile numéro un du texte. " * 60
t = s.assembler("X", "Intro.", "Intro.\n\n== Description ==\n" + long)
ok("coupe sur une fin de phrase, sous la limite", len(t) <= s.VISE and t.endswith("."), (len(t), t[-40:]))
print(f"\n{bons} réussis, {mauvais} échecs")
sys.exit(1 if mauvais else 0)
