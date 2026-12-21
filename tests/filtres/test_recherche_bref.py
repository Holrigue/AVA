"""Tests hors ligne du relais de la page Recherche (scripts/fonctions/ava_recherche.py) : encadré « En bref » tiré du
savoir local, secours hors ligne, sujet exact seulement. Sans Open WebUI ni réseau.

Usage : python -X utf8 tests/filtres/test_recherche_bref.py
"""
import asyncio
import importlib.util
import json
import sys
import tempfile
import types
from pathlib import Path

fake = types.ModuleType("aiohttp")


class Panne(Exception):
    pass


class Session:
    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def get(self, *a, **k):
        raise Panne("hors ligne")


fake.ClientSession = Session
fake.ClientTimeout = lambda **k: None
fake.DummyCookieJar = lambda: None
sys.modules["aiohttp"] = fake
SRC = Path(__file__).resolve().parents[2] / "scripts" / "fonctions" / "ava_recherche.py"
spec = importlib.util.spec_from_file_location("ava_recherche", SRC)
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
TMP = Path(tempfile.mkdtemp(prefix="ava-bref-"))
r.SAVOIR_FILE = str(TMP / "savoir.json")
(TMP / "savoir.json").write_text(json.dumps({"fiches": [
    {"title": "Pâté chinois", "alias": [], "url": "https://fr.wikipedia.org/wiki/P%C3%A2t%C3%A9_chinois", "host": "fr.wikipedia.org",
     "text": "Le pâté chinois est un mets québécois composé de trois étages."},
    {"title": "Poutine (plat)", "alias": ["Poutine"], "url": "https://fr.wikipedia.org/wiki/Poutine_(plat)", "host": "fr.wikipedia.org",
     "text": "La poutine est un plat de la cuisine québécoise."}]}, ensure_ascii=False), encoding="utf-8")

ok = ko = 0


def verifie(nom, cond, detail=""):
    global ok, ko
    if cond:
        ok += 1
    else:
        ko += 1
        print(f"ÉCHEC {nom} {detail}")


for q, titre, attendu in [("pâté chinois", "Pâté chinois", True), ("recette pâté chinois", "Pâté chinois", True),
                          ("poutine", "Poutine (plat)", True), ("Vladimir Poutine", "Poutine (plat)", False),
                          ("meilleurs restaurants Québec", "Québec (ville)", False), ("Canberra", "Canberra", True),
                          ("capitale de l'Australie", "Canberra", False)]:
    verifie("même sujet", r._meme_sujet(q, titre) == attendu, f"{q!r} / {titre!r}")

p = r.Pipe()


def cherche(q, cat="general"):
    body = {"messages": [{"role": "user", "content": json.dumps({"q": q, "cat": cat})}]}
    return json.loads(asyncio.run(p.pipe(body, {"role": "admin"})))


d = cherche("pâté chinois")
verifie("hors ligne : savoir local", d.get("hors_ligne") and d["results"] and d["results"][0]["title"] == "Pâté chinois", d)
verifie("hors ligne : encadré", (d.get("infobox") or {}).get("title") == "Pâté chinois" and "trois étages" in d["infobox"]["content"], d)
d = cherche("Vladimir Poutine")
verifie("hors ligne, rien de local : message d'erreur", d.get("error") and not d.get("results"), d)
d = cherche("pâté chinois", "images")
verifie("images : pas de savoir local", d.get("error"), d)

# Banc du 2026-12-21 : réseaux sociaux retirés pour les enfants ; fiches de commerces retirées des recherches liées des jeunes
mod = r  # module chargé plus haut
for h_, attendu in [("www.reddit.com", True), ("m.facebook.com", True), ("fr.reddit.com", True), ("x.com", True),
                    ("box.com", False), ("www.alloprof.qc.ca", False), ("nationalgeographic.fr", False)]:
    verifie("social enfant", mod._social(h_) == attendu, h_)
for s_, attendu in [("Capt'n Vape Joliette 4,5 (46) Magasin ⋅ 373 Rue Notre Dame Ouvert · Ferme à 22 h 00", True),
                    ("SAQ Berthierville, QC dim. : 11 h 00–17 h 00", False), ("argentinosaurus", False),
                    ("vapoteuse dangers poumons", False), ("Popavape Rawdon | Vape Shop 4,8 (41)", True)]:
    verifie("fiche de commerce", bool(mod.FICHE_COMMERCE.search(s_)) == attendu, s_)

print(f"{ok} réussis, {ko} échecs")
sys.exit(1 if ko else 0)
