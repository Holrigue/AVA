#!/usr/bin/env python3
"""Tests hors ligne du mode « Mes sources » (scripts/fonctions/ava_sources.py), sans Open WebUI ni modèle.

Vérifie : choix des collections, refus sans source, garde de vie privée (service hors de la maison → refus),
droits d'accès, refus sans modèle quand rien n'est pertinent, marqueur HORS_SOURCES, avertissement sans
citation, consigne stricte, et que le module ne contient aucune adresse Internet.
Usage : python -X utf8 tests/filtres/test_ava_sources.py
"""
import asyncio
import importlib.util
import re
import sys
import types
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
SRC = RACINE / "scripts" / "fonctions" / "ava_sources.py"
if "aiohttp" not in sys.modules:
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        sys.modules["aiohttp"] = types.ModuleType("aiohttp")
spec = importlib.util.spec_from_file_location("ava_sources", SRC)
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

ok = ko = 0


def verifie(nom, cond, detail=""):
    global ok, ko
    if cond:
        ok += 1
    else:
        ko += 1
        print("ÉCHEC", nom, detail)


def run(c):
    return asyncio.run(c)


async def tout(gen):
    return "".join([m async for m in gen])


# 1. Collections
noms, et = S.collections([{"type": "collection", "id": "kb1", "name": "Cours 101"},
                          {"type": "file", "id": "f9", "file": {"filename": "plan.pdf"}},
                          {"type": "collection", "id": "kb1", "name": "Cours 101"},
                          {"type": "image", "url": "x"}],
                         {"model": {"info": {"meta": {"knowledge": [{"type": "collection", "id": "kb2", "name": "Lectures"}]}}}})
verifie("collections : ordre et doublons", noms == ["kb1", "file-f9", "kb2"], noms)
verifie("collections : étiquettes", et == {"kb1": "Cours 101", "file-f9": "plan.pdf", "kb2": "Lectures"}, et)
verifie("collections : rien", S.collections(None, None) == ([], {}))

# 2. Question et suite courte
q, r = S.question([{"role": "user", "content": "Que dit l'auteur sur la mémoire de travail ?"},
                   {"role": "assistant", "content": "…"}, {"role": "user", "content": "Et au chapitre 3 ?"}])
verifie("suite courte : garde la question d'avant", q == "Et au chapitre 3 ?" and "mémoire de travail" in r, r)
q, r = S.question([{"role": "user", "content": [{"type": "text", "text": "Résume la section sur Piaget, s'il te plaît, en détail"}]}])
verifie("question longue : telle quelle", q == r)

# 3. Passages : seuil, lieu, page, doublons
res = {"documents": [["Texte A", "Texte B", "Texte C", ""]],
       "metadatas": [[{"name": "cours.pdf", "page": 3}, {"name": "cours.pdf", "page": 3}, {"source": "/data/notes.md"}, {}]],
       "distances": [[0.86, 0.80, 0.60, 0.9]]}
p = S.passages(res, 0.70, {})
verifie("passages : seuil et vides", [x["texte"] for x in p] == ["Texte A", "Texte B"], p)
verifie("passages : page humaine et doublon", p[0]["lieu"] == "cours.pdf, p. 4" and p[1]["lieu"] == "cours.pdf, p. 4 (2)", p)
verifie("passages : nom de fichier seul", S.passages(res, 0.5, {})[2]["lieu"] == "notes.md")

# 3b. Élargissement aux morceaux voisins
DOC = [("Titre", {"start_index": "0"}), ("Définition", {"start_index": "10"}), ("Signes : lien bizarre, urgence", {"start_index": "30"}),
       ("Que faire", {"start_index": "60"}), ("Autre section", {"start_index": "90"})]
src = [{"texte": "Définition", "brut": "Définition", "lieu": "a.md", "file_id": "f1", "debut": "10"},
       {"texte": "Signes : lien bizarre, urgence", "brut": "Signes : lien bizarre, urgence", "lieu": "a.md (2)", "file_id": "f1", "debut": "30"},
       {"texte": "Autre section", "brut": "Autre section", "lieu": "a.md (3)", "file_id": "f1", "debut": "90"},
       {"texte": "Sans document", "brut": "Sans document", "lieu": "b.md"}]
e = S.elargir(src, lambda fid: list(reversed(DOC)))
verifie("élargir : voisins dans l'ordre", e[0]["texte"] == "Titre\nDéfinition\nSignes : lien bizarre, urgence", e[0])
verifie("élargir : passage déjà couvert retiré", [x["lieu"] for x in e] == ["a.md", "a.md (3)", "b.md"], [x["lieu"] for x in e])
verifie("élargir : fin de document", e[1]["texte"] == "Que faire\nAutre section", e[1])
verifie("élargir : introuvable = inchangé", S.elargir(src[:1], lambda fid: [])[0]["texte"] == "Définition")
long = [("x" * 3000, {"start_index": "0"}), ("CIBLE " + "y" * 100, {"start_index": "3000"}), ("z" * 3000, {"start_index": "3200"})]
e = S.elargir([{"texte": "CIBLE " + "y" * 100, "brut": "CIBLE " + "y" * 100, "lieu": "c", "file_id": "f2"}], lambda fid: long, 2400)
verifie("élargir : coupé autour du passage", "CIBLE" in e[0]["texte"] and len(e[0]["texte"]) <= 2402, len(e[0]["texte"]))

# 4. Citations
verifie("citations : aucune", S.verifier_citations("Une réponse.", 3) == S.SANS_CITATION)
verifie("citations : hors plage", S.verifier_citations("A [1]. B [7].", 3) == S.MAUVAISE_CITATION)
verifie("citations : correctes", S.verifier_citations("A [1][2]. B [3].", 3) == "")

# 5. Consigne envoyée au modèle
corps = {"messages": [{"role": "system", "content": "Profil : enfant.<context>vieux contexte</context>"},
                      {"role": "user", "content": "Bonjour"}, {"role": "assistant", "content": "Salut !"},
                      {"role": "user", "content": "C'est quoi la photosynthèse ?"}]}
m = S.messages_modele(corps, "C'est quoi la photosynthèse ?", [{"texte": "La plante…", "lieu": "bio.pdf, p. 2"}], "Profil : enfant.")
verifie("consigne : stricte", "UNIQUEMENT" in m[0]["content"] and "HORS_SOURCES" in m[0]["content"])
verifie("consigne : profil gardé", "Profil : enfant." in m[0]["content"])
verifie("consigne : sources numérotées", "[1] (bio.pdf, p. 2)" in m[-1]["content"] and m[-1]["content"].endswith("photosynthèse ?"))
verifie("consigne : historique sans la question", [x["content"] for x in m[1:-1]] == ["Bonjour", "Salut !"], m)

# 6. Hôtes : maison ou non
verifie("hôte : localhost", S._hote_local("http://localhost:11434")[0])
verifie("hôte : 127.0.0.1", S._hote_local("http://127.0.0.1:11434")[0])
verifie("hôte : réseau maison", S._hote_local("http://192.168.1.20:11434")[0])
verifie("hôte : IP publique refusée", not S._hote_local("https://8.8.8.8/v1")[0])
verifie("hôte : permis par l'adulte", S._hote_local("https://8.8.8.8/v1", {"8.8.8.8"})[0])
verifie("hôte : vide refusé", not S._hote_local("")[0])


# 7. Parcours complet avec faux Open WebUI et faux modèle
class FauxConfig:
    valeurs = {}

    @classmethod
    async def get(cls, cle):
        return cls.valeurs.get(cle)


S.Config = FauxConfig


class FauxUsers:
    @staticmethod
    async def get_user_by_id(i):
        return {"id": i}


S.Users = FauxUsers
INTERDITES = set()


async def faux_filtre(noms, um):
    return {n for n in noms if n not in INTERDITES}


S.filter_accessible_collections = faux_filtre
RES = {}
APPELS = []


def pipe(reponse=None):
    x = S.Pipe()
    x.valves.ollama_url = "http://127.0.0.1:11434"

    async def chercher(request, noms, recherche, um):
        APPELS.append(("chercher", tuple(noms), recherche))
        return RES

    async def flux(msgs):
        APPELS.append(("modele", msgs))
        for i in range(0, len(reponse or ""), 7):
            yield reponse[i:i + 7]

    x._chercher = chercher
    x._flux_ollama = flux
    return x


def demande(q, files=None, stream=True, task=None, emit=None):
    x = pipe(demande.reponse)
    out = run(x.pipe({"messages": [{"role": "user", "content": q}], "stream": stream}, {"id": "u1"}, None,
                     files if files is not None else [{"type": "collection", "id": "kb1", "name": "Cours 101"}],
                     {}, emit, task))
    return out if isinstance(out, str) else run(tout(out))


BON = {"documents": [["La mémoire de travail retient peu d'éléments à la fois.", "Elle se fatigue vite."]],
       "metadatas": [[{"name": "cours.pdf", "page": 0}, {"name": "cours.pdf", "page": 1}]], "distances": [[0.86, 0.82]]}

# 7a. Sans source : aucune recherche, aucun modèle
APPELS.clear(); demande.reponse = "x"
t = demande("Que dit le cours ?", files=[])
verifie("sans source : explication", t == S.SANS_SOURCE and not APPELS, t)

# 7b. Rien de pertinent : refus sans modèle
APPELS.clear(); RES = {"documents": [["bruit"]], "metadatas": [[{"name": "a.pdf"}]], "distances": [[0.55]]}
t = demande("Quelle est la capitale de l'Australie ?")
verifie("hors sources : refus", t.startswith("Je ne trouve pas ça dans tes sources (Cours 101)"), t)
verifie("hors sources : modèle jamais consulté", [a[0] for a in APPELS] == ["chercher"], APPELS)

# 7c. Réponse citée : relayée telle quelle
APPELS.clear(); RES = BON
demande.reponse = "La mémoire de travail retient peu d'éléments à la fois [1]. Elle se fatigue vite [2]."
evts = []


async def emit(e):
    evts.append(e)


t = demande("Que dit le cours sur la mémoire de travail ?", emit=emit)
verifie("réponse citée : intacte", t == demande.reponse, t)
cit = [e for e in evts if e["type"] == "citation"]
verifie("réponse citée : 2 sources montrées", [c["data"]["source"]["name"] for c in cit] == ["[1] cours.pdf, p. 1", "[2] cours.pdf, p. 2"], cit)
verifie("réponse citée : statut", any(e["type"] == "status" for e in evts))

# 7d. Marqueur en tête : refus
APPELS.clear(); demande.reponse = "HORS_SOURCES"
t = demande("Qui a gagné la Coupe Stanley en 1993 ?")
verifie("marqueur : refus", t.startswith("Je ne trouve pas ça"), t)
demande.reponse = "<think>hmm, rien</think>\nHORS_SOURCES\n"
t = demande("Qui a gagné la Coupe Stanley en 1993 ?")
verifie("marqueur après réflexion : refus", t.startswith("Je ne trouve pas ça"), t)

# 7e. Marqueur au milieu : retiré
demande.reponse = "Le cours dit qu'elle retient peu d'éléments [1]. HORS_SOURCES Il ne parle pas du sommeil."
t = demande("Que dit le cours sur la mémoire et le sommeil ?")
verifie("marqueur au milieu : retiré", "HORS_SOURCES" not in t and "[1]" in t and "sommeil" in t, t)

# 7f. Sans citation : avertissement
demande.reponse = "La mémoire de travail est limitée, comme le savent tous les psychologues."
t = demande("Que dit le cours sur la mémoire ?")
verifie("sans citation : avertissement", t.endswith(S.SANS_CITATION), t)

# 7g. Non diffusé (API) : texte complet
demande.reponse = "Réponse [1]."
t = demande("Que dit le cours sur la mémoire ?", stream=False)
verifie("non diffusé : chaîne", t == "Réponse [1].", t)

# 7h. Droits : base interdite laissée de côté
INTERDITES.add("kb2"); APPELS.clear()
t = demande("Que dit le cours ?", files=[{"type": "collection", "id": "kb1", "name": "Cours 101"},
                                         {"type": "collection", "id": "kb2", "name": "Privé"}])
verifie("droits : avertit", t.startswith("Tu n'as pas accès à 1"), t)
verifie("droits : cherche seulement le permis", APPELS and APPELS[0][1] == ("kb1",), APPELS)
APPELS.clear()
t = demande("Que dit le cours ?", files=[{"type": "collection", "id": "kb2", "name": "Privé"}])
verifie("droits : tout interdit, rien cherché", not APPELS and "accès" in t, t)
INTERDITES.clear()

# 7i. Garde de vie privée
FauxConfig.valeurs = {"rag.embedding_engine": "openai"}
APPELS.clear()
t = demande("Que dit le cours ?")
verifie("garde : lecture externe refusée", t.startswith("« Mes sources » est en pause") and not APPELS, t)
FauxConfig.valeurs = {"rag.embedding_engine": "ollama", "rag.ollama.base_url": "https://8.8.8.8"}
t = demande("Que dit le cours ?")
verifie("garde : vecteurs hors maison refusés", "8.8.8.8" in t and not APPELS, t)
FauxConfig.valeurs = {"rag.embedding_engine": "ollama", "rag.ollama.base_url": ""}
x = pipe("Réponse [1].")
x.valves.ollama_url = "https://8.8.8.8:11434"
t = run(tout(run(x.pipe({"messages": [{"role": "user", "content": "Que dit le cours ?"}]}, {"id": "u1"}, None,
                        [{"type": "collection", "id": "kb1"}], {}, None, None))))
verifie("garde : modèle hors maison refusé", "le modèle d'IA" in t, t)
FauxConfig.valeurs = {}

# 7j. Tâche de fond (titre) : relais simple, sans recherche
APPELS.clear(); demande.reponse = "Mémoire de travail"
t = demande("Que dit le cours ?", task="title_generation")
verifie("tâche : relais sans recherche", t == "Mémoire de travail" and [a[0] for a in APPELS] == ["modele"], APPELS)

# 8. Aucune adresse Internet dans le module (il ne parle qu'à Open WebUI et à Ollama)
code = SRC.read_text(encoding="utf-8")
urls = [u for u in re.findall(r"https?://[^\s\"')]+", code) if not u.startswith("http://localhost")]
verifie("module : aucune adresse Internet", not urls, urls)
verifie("module : pas de proxy du système", "trust_env=False" in code)

print(f"{ok} réussis, {ko} échecs")
sys.exit(1 if ko else 0)
