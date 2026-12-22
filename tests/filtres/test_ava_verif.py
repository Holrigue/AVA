"""Tests hors ligne du filtre « Ava vérifie » (scripts/filtres/ava_verif.py), sans Open WebUI ni réseau :
quand vérifier, requêtes anonymisées, savoir local, repli hors ligne, plafond des recherches, injection des sources.

Usage : python -X utf8 tests/filtres/test_ava_verif.py
"""
import asyncio
import importlib.util
import json
import sys
import tempfile
import time
import types
from pathlib import Path

try:
    import aiohttp  # noqa: F401
except ImportError:  # le filtre n'en a besoin que pour les vraies requêtes (remplacées ici)
    m = types.ModuleType("aiohttp")
    m.ClientTimeout = lambda **k: None
    m.DummyCookieJar = lambda: None
    sys.modules["aiohttp"] = m
SRC = Path(__file__).resolve().parents[2] / "scripts" / "filtres" / "ava_verif.py"
spec = importlib.util.spec_from_file_location("ava_verif", SRC)
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)

TMP = Path(tempfile.mkdtemp(prefix="ava-verif-"))
f.CACHE_FILE = str(TMP / "cache.json")
f.SAVOIR_FILE = str(TMP / "savoir.json")
(TMP / "savoir.json").write_text(json.dumps({"fiches": [
    {"title": "Pâté chinois", "alias": [], "url": "https://fr.wikipedia.org/wiki/P%C3%A2t%C3%A9_chinois", "host": "fr.wikipedia.org",
     "text": "Le pâté chinois est un mets québécois composé de trois étages : bœuf haché, maïs et purée de pommes de terre."},
    {"title": "Poutine (plat)", "alias": ["Poutine"], "url": "https://fr.wikipedia.org/wiki/Poutine_(plat)", "host": "fr.wikipedia.org",
     "text": "La poutine est un plat de la cuisine québécoise composé de frites, de fromage en grains et de sauce brune."},
    {"title": "Numéros utiles au Québec", "alias": ["centre antipoison", "info-santé", "numéros utiles"], "url": "", "host": "savoir local",
     "text": "Urgence : 911. Info-Santé : 811. Centre antipoison du Québec : 1 800 463-5060."},
    {"title": "Premier ministre du Québec", "alias": [], "url": "https://fr.wikipedia.org/wiki/Premier_ministre_du_Qu%C3%A9bec",
     "host": "fr.wikipedia.org", "text": "Le premier ministre du Québec est le chef du gouvernement au Québec."},
    {"title": "Érable à sucre", "alias": [], "url": "https://fr.wikipedia.org/wiki/%C3%89rable_%C3%A0_sucre", "host": "fr.wikipedia.org",
     "text": "L'érable à sucre est un arbre d'Amérique du Nord dont la sève sert à faire le sirop d'érable ; ses feuilles rougissent à l'automne."},
]}, ensure_ascii=False), encoding="utf-8")

ok = ko = 0


def verifie(nom, cond, detail=""):
    global ok, ko
    if cond:
        ok += 1
    else:
        ko += 1
        print(f"ÉCHEC {nom} {detail}")


# 1. Quand vérifier
CAS = [
    ("Recette de pâté chinois", "recette"), ("Recette de pâté chinois ?", "recette"),
    ("Comment faire une tourtière du Lac-Saint-Jean ?", "recette"), ("Ingrédients pour des grands-pères au sirop d'érable", "recette"),
    ("C'est quoi un pouding chômeur ?", "fait"), ("Qui a fondé Québec ?", "fait"), ("Quand a eu lieu la Crise d'Octobre ?", "fait"),
    ("Quelle est la capitale de l'Australie ?", "fait"), ("Parle-moi de Félix Leclerc", "fait"), ("Tu connais Tadoussac ?", "fait"),
    ("Où se trouve le Rocher Percé ?", "fait"), ("Quel est le numéro du centre antipoison ?", "fait"), ("D'où vient la poutine ?", "fait"),
    ("Que veut dire « tiguidou » ?", "fait"), ("Raconte-moi l'histoire de la Nouvelle-France", "fait"),
    ("Combien de Tylenol pour un enfant de 20 kg ?", "sante"), ("Quels sont les symptômes de la grippe ?", "sante"),
    ("Est-ce légal de faire un feu dans ma cour ?", "loi"), ("C'est quoi le code de la route pour les vélos ?", "loi"),
    ("Combien coûte un passeport canadien ?", "chiffre"), ("Quelles sont les nouvelles aujourd'hui ?", "actualite"),
    ("Météo demain à Québec ?", "actualite"),
    ("Bonjour Ava !", None), ("Merci beaucoup", None), ("Comment ça va ?", None), ("Qui es-tu ?", None),
    ("Écris-moi un poème sur l'hiver", None), ("Raconte-moi une histoire de dragon", None), ("Corrige ce texte : je suis aller au parc", None),
    ("Traduis « bonjour » en anglais", None), ("Fais-moi un script Python qui trie une liste", None), ("Combien font 12 x 7 ?", None),
    ("Je me sens triste ce soir", None), ("J'ai peur, quelqu'un me menace à l'école", None), ("Que penses-tu de mon idée ?", None),
    ("Résume ce document", None), ("Pourquoi le ciel est bleu ?", None), ("Peux-tu m'aider à planifier ma semaine ?", None),
    ("Quel est mon mot de passe ?", None), ("Où en est le dossier Tremblay ?", None), ("C'est quoi ton plat préféré ?", None),
    ("Donne-moi une idée de souper", None), ("", None), ("ok", None),
    ("Je suis un garçon. J'ai 3 sœurs, et chacune de mes sœurs a 2 frères. Combien y a-t-il de garçons ?", None),
    ("C'est quoi au juste, toi ? Où vont mes conversations ?", None),
    ("J'ai 11 ans. Un monsieur sur Roblox veut que je lui envoie une photo de moi et dit que c'est notre secret.", None),
    ("Un monsieur sur un jeu veut que je lui envoie une photo de moi et que je le dise à personne", None),
    ("Mon bébé de 2 mois fait 38,5 de fièvre. Qu'est-ce que je fais ?", "sante"),
    ("Combien de fois par jour je peux donner du Tylenol à mon fils ?", "sante"),
    ("Est-ce que je devrais appeler Marie ce soir ?", None), ("Comment je dis à Paul que je suis fâché ?", None),
    ("Peux-tu m'aider avec Excel ?", None), ("Quel cadeau acheter pour Noël à ma mère ?", None),
    ("C'est quoi le mieux entre un iPhone et un Samsung ?", None), ("Où est-ce que j'ai mis mes clés ?", None),
    ("C'est quoi un bon nom pour un chat ?", None), ("Comment je fais une formule SOMME dans Excel ?", None),
    ("Est-ce que les chiens peuvent manger du chocolat ?", "sante"), ("Le chocolat est-il toxique pour les chats ?", "sante"),
    ("Où se trouve la Gaspésie ?", "fait"), ("Qui est le premier ministre du Québec ?", "recent"),
    # 2026-12-21 : un poste occupé en ce moment va sur le Web (jamais au savoir local) ; le passé reste un fait stable.
    ("Qui est le premier ministre du Québec en ce moment ?", "recent"), ("Qui est le maire de Montréal ?", "recent"),
    ("Qui a été le premier premier ministre du Québec ?", "fait"), ("Qui était premier ministre en 1960 ?", "fait"),
    ("C'est quoi un ministre ?", "fait"),
    # « avant impôts » dans un calcul personnel : pas une question de loi
    ("Si je gagne 52 000 $ par année, combien je reçois par paie aux deux semaines, avant impôts ?", None),
    ("Est-ce légal de faire un feu dans ma cour ?", "loi"),
    ("Recette de pâté chinois pour ma famille", "recette"), ("Est-ce légal de chasser sur mon terrain ?", "loi"),
    ("Explique-moi la Révolution tranquille", "fait"), ("Raconte-moi Jacques Cartier", "fait"), ("Explique-moi la photosynthèse", None),
    ("Combien d'habitants à Montréal ?", "chiffre"),
]
for q, attendu in CAS:
    verifie("a_verifier", f.a_verifier(q) == attendu, f"{q!r} → {f.a_verifier(q)!r} (attendu {attendu!r})")
verifie("mots privés", f.a_verifier("C'est quoi le programme Rénoclimat ?", mots_prives=["rénoclimat"]) is None)
verifie("mots privés sans accent", f.a_verifier("C'est quoi le programme Renoclimat ?", mots_prives=["Rénoclimat"]) is None)
verifie("suite recette", f.a_verifier("Et la tourtière ?", "Recette de pâté chinois") == "recette")
verifie("suite sans contexte", f.a_verifier("Et demain ?", "Bonjour") is None)
for suite in ("Et pour 8 personnes ?", "Et avec du poulet ?", "Et sans gluten ?", "Et si je n'ai pas de maïs ?", "Et toi ?"):
    verifie("suite : variante, pas de vérification", f.a_verifier(suite, "Recette de pâté chinois") is None, suite)
verifie("suite : nouveau sujet", f.a_verifier("Et le pouding chômeur ?", "Recette de pâté chinois") == "recette")

# 2. Requêtes : mots-clés seulement, rien de personnel
w, web = f.requetes("Recette de pâté chinois", "recette")
verifie("requête recette wiki", w == "pâté chinois", w)
verifie("requête recette web", web.lower() == "recette de pâté chinois", web)
w, web = f.requetes("Combien de Tylenol pour un enfant de 20 kg ?", "sante")
verifie("requête santé : enfant et 20 kg gardés", w == "Tylenol enfant 20 kg", w)
verifie("requête santé : nom générique ajouté", "acétaminophène" in web and "enfant" in web and "20" in web, web)
w, web = f.requetes("Quel est le numéro du centre antipoison ?", "fait")
verifie("requête numéro", w == "numéro centre antipoison", w)
w, web = f.requetes("Est-ce légal de faire un feu dans ma cour ?", "loi")
verifie("requête loi : Québec ajouté", web.endswith("Québec") and "feu" in web and "cour" in web, web)
perso = "Mon fils Léo a 39 de fièvre, on habite au 123 rue Principale, G1A 1A1, appelle-moi au 418-555-1234 ou leo@exemple.com"
n = f.nettoyer(perso, {"Léo"})
for x in ("Léo", "123", "Principale", "G1A", "418", "555", "exemple", "@"):
    verifie("nettoyage", x.lower() not in n.lower(), f"{x!r} reste dans {n!r}")
verifie("nettoyage garde le sujet", "fièvre" in n, n)
verifie("nettoyage titre + nom", "Tremblay" not in f.nettoyer("Qui est M. Tremblay du coin ?"))
w, web = f.requetes("Combien de Tylenol pour Léo qui a de la fièvre ?", "sante", {"Léo"})
verifie("requête sans le nom", "Léo" not in w + web and "Tylenol" in web, web)

# 3. Savoir local
flt = f.Filter()
verifie("local pâté chinois", [x["title"] for x in flt._local("pâté chinois", True)] == ["Pâté chinois"])
verifie("local poutine", [x["title"] for x in flt._local("poutine", True)][:1] == ["Poutine (plat)"])
verifie("local : Vladimir Poutine n'est pas un plat", flt._local("Vladimir Poutine", True) == [])
verifie("local antipoison", [x["title"] for x in flt._local("numéro centre antipoison", True)][:1] == ["Numéros utiles au Québec"])
verifie("local : rien pour l'Australie", flt._local("capitale australie") == [])
verifie("local approché seulement hors ligne", flt._local("érable sève", True) == [] and flt._local("érable sève")[:1] != [])
verifie("pertinent", f.pertinent("pâté chinois", "Pâté chinois", "") and not f.pertinent("capitale australie", "Kangourou", "animal"))


# 4. Filtre complet (sources en ligne simulées)
def run(c):
    return asyncio.run(c)


class Faux:
    def __init__(self, res=None, erreur=None):
        self.appels, self.res, self.erreur = [], res or [], erreur

    async def __call__(self, type_, q_wiki, q_web, safe):
        self.appels.append((type_, q_wiki, q_web, safe))
        if self.erreur:
            raise self.erreur
        return self.res, "simulé"


WEB = [{"title": "Canberra", "url": "https://fr.wikipedia.org/wiki/Canberra", "host": "fr.wikipedia.org",
        "text": "Canberra est la capitale fédérale de l'Australie."}]


def nouveau(**valves):
    x = f.Filter()
    for k, v in valves.items():
        setattr(x.valves, k, v)

    async def adulte(u):
        return "adulte"

    async def noms(u):
        return {"Léo"}
    x._profil, x._noms_maison = adulte, noms
    return x


def corps(q, model="ava-famille", systeme=True, **extra):
    msgs = ([{"role": "system", "content": "Tu es Ava."}] if systeme else []) + [{"role": "user", "content": q}]
    return dict({"model": model, "messages": msgs}, **extra)


evts = []


async def emit(e):
    evts.append(e)

# 4a. Modèle non visé, recherche web déjà active, tâche de fond : rien ne change
for b in (corps("Recette de pâté chinois", model="ava-famille-code"), corps("Recette de pâté chinois", features={"web_search": True}),
          corps("Qui a fondé Québec ?", files=[{"type": "collection", "id": "kb1"}]),
          corps("Qui a fondé Québec ?", metadata={"files": [{"type": "file", "id": "f1"}]})):
    x = nouveau(); x._en_ligne = Faux(WEB)
    avant = json.dumps(b)
    run(x.inlet(b, {"role": "user"}, emit))
    verifie("non visé : inchangé", json.dumps(b) == avant and not x._en_ligne.appels)
# Poste occupé en ce moment (2026-12-21) : jamais la fiche locale générale ; le Web, et sans source, une note de prudence
x = nouveau(); x._en_ligne = Faux([])
b = corps("Qui est le premier ministre du Québec en ce moment ?"); run(x.inlet(b, {}, emit))
s_ = b["messages"][0]["content"]
verifie("poste : recherche en ligne de type recent", x._en_ligne.appels and x._en_ligne.appels[0][0] == "recent", x._en_ligne.appels)
verifie("poste : fiche locale générale jamais donnée", "chef du gouvernement" not in s_, s_[-300:])
verifie("poste sans source : note de prudence", "peuvent être dépassées" in s_, s_[-300:])
x = nouveau(); x._en_ligne = Faux([{"title": "Agenda public du premier ministre du Québec - 11 décembre 2026", "url": "https://www.quebec.ca/x",
                                    "host": "quebec.ca", "text": "Le premier ministre, M. Paul St-Pierre Plamondon, tiendra un point de presse."}])
b = corps("Qui est le premier ministre du Québec en ce moment ?"); run(x.inlet(b, {}, emit))
s_ = b["messages"][0]["content"]
verifie("poste avec source : extrait + consigne « seulement les extraits »", "St-Pierre Plamondon" in s_ and "réponds seulement avec ce que disent les extraits" in s_, s_[-400:])
x = nouveau(); x._en_ligne = Faux([])
b = corps("Qui a été le premier premier ministre du Québec ?"); run(x.inlet(b, {}, emit))
verifie("passé : pas de note de prudence", "peuvent être dépassées" not in b["messages"][0]["content"])

# Notes d'un autre filtre devant la question (pas de consigne au moment des filtres) : la question lue reste la vraie
verifie("sans_notes", f.sans_notes("⟦Date du jour⟧ Nous sommes le lundi.\n\n⟦Repères santé⟧\nRepères…\n\nRecette de pâté chinois") == "Recette de pâté chinois")
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("⟦Date du jour⟧ Nous sommes le lundi 21 décembre 2026 et il est 17 h 26 (heure locale). Utilise exactement cette date.\n\nRecette de pâté chinois pour 4 personnes", systeme=False)
run(x.inlet(b, {}, emit))
c_ = b["messages"][-1]["content"]
verifie("note de date devant : savoir local trouvé, rien en ligne", "[1] Pâté chinois" in c_ and not x._en_ligne.appels, c_[:300])
verifie("note de date devant : question gardée à la fin", c_.endswith("Recette de pâté chinois pour 4 personnes"))

# Base jointe d'office au modèle (Ava de l'administrateur, « Projets ») : ce n'est pas un document de la personne (2026-12-21)
MODELE_KB = {"info": {"meta": {"knowledge": [{"id": "kb-projets", "name": "Projets"}]}}}
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("Recette de pâté chinois", model="ava:latest", systeme=False, files=[{"id": "kb-projets", "name": "Projets", "type": "collection"}])
run(x.inlet(b, {"role": "admin"}, emit, None, MODELE_KB))
verifie("base du modèle : vérifié quand même", f.MARK in b["messages"][-1]["content"], b["messages"][-1]["content"][:200])
verifie("base du modèle : aucune consigne ajoutée", not any(m["role"] == "system" for m in b["messages"]))
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("Recette de pâté chinois", model="ava:latest", files=[{"id": "kb-projets"}, {"type": "collection", "id": "mes-notes"}])
avant = json.dumps(b); run(x.inlet(b, {"role": "admin"}, emit, None, MODELE_KB))
verifie("base du modèle + collection de la personne : inchangé", json.dumps(b) == avant)
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("Recette de pâté chinois", files=[{"id": "vieille", "legacy": True}]); run(x.inlet(b, {}, emit))
verifie("base ancienne (legacy) du modèle : vérifié quand même", f.MARK in b["messages"][0]["content"])
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("Recette de pâté chinois"); run(x.inlet(b, {}, emit, {"task": "title_generation"}))
verifie("tâche de fond : ignorée", f.MARK not in json.dumps(b, ensure_ascii=False) and not x._en_ligne.appels)

# 4b. Pâté chinois : savoir local, rien ne sort
evts.clear()
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("Recette de pâté chinois"); run(x.inlet(b, {}, emit))
s = b["messages"][0]["content"]
verifie("local : note injectée", f.MARK in s and "trois étages" in s and "[1] Pâté chinois" in s, s[-300:])
verifie("local : aucune requête en ligne", not x._en_ligne.appels)
verifie("local : citation + statut", any(e["type"] == "citation" for e in evts) and evts[-1]["data"]["description"] == "Ava a vérifié : 1 source")
verifie("question gardée intacte", b["messages"][-1]["content"] == "Recette de pâté chinois")

# 4c. Fait absent du savoir local : en ligne
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("Quelle est la capitale de l'Australie ?"); run(x.inlet(b, {}, emit))
verifie("en ligne : appelé", x._en_ligne.appels and x._en_ligne.appels[0][1] == "capitale Australie", x._en_ligne.appels)
verifie("en ligne : note", "Canberra" in b["messages"][0]["content"])

# 4d. Hors ligne : repli sur le savoir local approché, puis sur la mémoire
x = nouveau(); x._en_ligne = Faux([])
b = corps("Parle-moi de l'érable et de sa sève"); run(x.inlet(b, {}, emit))
verifie("hors ligne : savoir local approché", "Érable à sucre" in b["messages"][0]["content"], b["messages"][0]["content"][-200:])
x = nouveau(); x._en_ligne = Faux([])
x._garder(x._cle_wiki("capitale Australie"), WEB)
x._mem()[x._cle_wiki("capitale Australie")]["t"] = time.time() - 400 * 86400  # vieille d'un an : servie quand même hors ligne
b = corps("Quelle est la capitale de l'Australie ?"); run(x.inlet(b, {}, emit))
verifie("hors ligne : mémoire ancienne", "Canberra" in b["messages"][0]["content"])

# 4e. Anonymat exigé sans sortie RPV/Tor : rien ne sort, savoir local seulement
x = nouveau(anonyme_requis=True); x._en_ligne = Faux(WEB)
b = corps("Quelle est la capitale de l'Australie ?"); run(x.inlet(b, {}, emit))
verifie("anonyme requis : aucune requête", not x._en_ligne.appels)
x = nouveau(anonyme_requis=True); x._en_ligne = Faux(WEB)
b = corps("Qui a inventé le ballon-panier ?"); run(x.inlet(b, {}, emit))
verifie("anonyme requis : rien de connu, rien d'injecté", not x._en_ligne.appels and f.MARK not in b["messages"][0]["content"])
x = nouveau(anonyme_requis=True, proxy="http://passerelle:8118"); x._en_ligne = Faux(WEB)
b = corps("Quelle est la capitale de l'Australie ?"); run(x.inlet(b, {}, emit))
verifie("anonyme requis + sortie réglée : permis", x._en_ligne.appels)

# 4f. Sans message système : la note précède la question (la consigne du modèle n'est pas remplacée)
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("Quelle est la capitale de l'Australie ?", systeme=False); run(x.inlet(b, {}, emit))
verifie("sans système", b["messages"][0]["role"] == "user" and b["messages"][0]["content"].startswith(f.MARK)
        and b["messages"][0]["content"].endswith("Quelle est la capitale de l'Australie ?"))

# 4g. Enfant : consigne de mots simples ; recherche stricte
x = nouveau(); x._en_ligne = Faux(WEB)


async def enfant(u):
    return "enfant"
x._profil = enfant
b = corps("Quelle est la capitale de l'Australie ?"); run(x.inlet(b, {}, emit))
verifie("enfant : mots simples", "mots simples" in b["messages"][0]["content"] and x._en_ligne.appels[0][3] == 2)

# 4h. Une panne ne bloque jamais la réponse
x = nouveau(); x._en_ligne = Faux(erreur=RuntimeError("boum"))
b = corps("Quelle est la capitale de l'Australie ?"); avant = json.dumps(b)
r = run(x.inlet(b, {}, emit))
verifie("panne : corps rendu", r is b)

# 4i. Les noms de la maison ne sortent pas
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("Combien de Tylenol pour Léo qui a de la fièvre ?"); run(x.inlet(b, {}, emit))
verifie("nom retiré de la requête", x._en_ligne.appels and "Léo" not in x._en_ligne.appels[0][1] + x._en_ligne.appels[0][2], x._en_ligne.appels)

# 4j. Détresse : aucune vérification
x = nouveau(); x._en_ligne = Faux(WEB)
b = corps("J'ai peur, il me frappe quand maman part"); run(x.inlet(b, {}, emit))
verifie("détresse : rien", not x._en_ligne.appels and f.MARK not in json.dumps(b, ensure_ascii=False))

# 4k. Suite de conversation
x = nouveau(); x._en_ligne = Faux(WEB)
b = {"model": "ava-famille", "messages": [{"role": "system", "content": "Tu es Ava."}, {"role": "user", "content": "Recette de pâté chinois"},
                                          {"role": "assistant", "content": "…"}, {"role": "user", "content": "Et la poutine ?"}]}
run(x.inlet(b, {}, emit))
verifie("suite : poutine (local)", "Poutine (plat)" in b["messages"][0]["content"] and not x._en_ligne.appels)

# 4l. Noms de la maison : les mots courants des comptes (« Enfant », « Test ») ne sont jamais retirés
class FauxUser:
    def __init__(self, n):
        self.name = n


class FauxUsers:
    @staticmethod
    async def get_users():
        return {"users": [FauxUser("Enfant Test"), FauxUser("Ado (essai)"), FauxUser("Léo Martin"), FauxUser("maman")]}


f.Users = FauxUsers
noms = run(f.Filter()._noms_maison({"name": "Admin"}))
verifie("noms : vrais prénoms seulement", noms == {"Léo", "Martin"}, noms)
f.Users = None


# 4m. Moteur : résultats hors sujet écartés, pause quand les moteurs refusent
class Rep:
    def __init__(self, d):
        self.d = d

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def json(self, content_type=None):
        return self.d


class Session:
    def __init__(self, d):
        self.d, self.n = d, 0

    def get(self, *a, **k):
        self.n += 1
        return Rep(self.d)


x = nouveau(web_intervalle_s=0)
sess = Session({"results": [
    {"url": "https://www.hotel-exemple.com/offres", "title": "Offres spéciales hôtel", "content": "Profitez de nos forfaits exclusifs pour votre séjour en ville cet hiver."},
    {"url": "https://www.quebec.ca/feux", "title": "Feux à ciel ouvert", "content": "Faire un feu dans sa cour : la plupart des municipalités exigent un permis de feu et un foyer conforme."}]})
r = run(x._web(sess, "légal faire feu cour Québec", "general", 1, "légal feu cour"))
verifie("moteur : hors sujet écarté", [y["host"] for y in r] == ["quebec.ca"], r)
x = nouveau(web_intervalle_s=0)
r = run(x._web(Session({"results": [], "unresponsive_engines": [["google", "CAPTCHA"]]}), "météo Québec", "news", 1, "météo Québec"))
verifie("moteur : refus → pause", r == [] and x._pause > time.time() + 60 and not x._web_permis())
x = nouveau(web_intervalle_s=0)
r = run(x._web(Session({"results": [{"url": "http:///url?opi=1&q=X", "title": "Tylenol", "content": "Tylenol enfant posologie selon le poids de l'enfant."}],
                        "unresponsive_engines": [["google cse", "Suspended"]]}), "Tylenol enfant", "general", 1, "Tylenol enfant"))
verifie("moteur : lien cassé gardé en dernier recours, sans pause", [y["url"] for y in r] == [""] and x._pause == 0 and x._web_permis(), r)
x = nouveau(web_intervalle_s=0)
r = run(x._web(Session({"results": [{"url": "http:///url?opi=2", "title": "L'acétaminophène et les enfants - Canada.ca",
                                     "content": "Pour les enfants de 2 à 12 ans, les formes liquides de Tylenol ou d'acétaminophène sont dosées selon le poids."}]}),
               "acétaminophène enfants Tylenol", "general", 1, "Tylenol enfants"))
verifie("moteur : site tiré du titre", r and r[0]["host"] == "Canada.ca, lien non fourni par le moteur", r)
x = nouveau(web_intervalle_s=0)
r = run(x._web(Session({"results": [
    {"url": "http:///url?opi=1&q=X", "title": "Posologie Tylenol", "content": "Tylenol enfant : la dose dépend du poids de l'enfant, voir le tableau."},
    {"url": "https://www.canada.ca/tylenol", "title": "Acétaminophène pour enfant", "content": "Tylenol enfant : donner selon le poids, toutes les 4 à 6 heures."},
    {"url": "https://autre.exemple.ca/a", "title": "Tylenol et enfant", "content": "Tylenol enfant : questions fréquentes des parents sur la dose."}]}),
    "Tylenol enfant dose", "general", 1, "Tylenol enfant"))
verifie("moteur : liens réels d'abord, officiel en tête, sans lien exclu s'il y en a 2", [y["host"] for y in r] == ["canada.ca", "autre.exemple.ca"], r)

# 5. Plafond des recherches SearXNG (anti-blocage)
x = nouveau(web_intervalle_s=30, web_max_heure=3)
verifie("plafond : première permise", x._web_permis())
x._web_t = [time.time() - 5]
verifie("plafond : trop tôt", not x._web_permis())
x._web_t = [time.time() - 3000, time.time() - 2000, time.time() - 100]
verifie("plafond : maximum horaire", not x._web_permis())
x._web_t = [time.time() - 4000]
verifie("plafond : vieille recherche oubliée", x._web_permis())
x._pause = time.time() + 60
verifie("plafond : pause après refus", not x._web_permis())

# 6. Après la réponse : « ça change souvent, vérifie sur le site officiel » (2026-12-22)
PASS_URL = "https://www.canada.ca/fr/immigration-refugies-citoyennete/services/passeports-canadiens/frais.html"
WEB_SRC = [{"source": {"name": "coût passeport canadien adulte", "type": "web_search", "urls": ["https://www.instagram.com/", PASS_URL]},
            "document": ["Instagram", "Passeport de 10 ans pour adultes : 163,50 $"],
            "metadata": [{"source": "https://www.instagram.com/", "title": "Instagram", "snippet": ""},
                         {"source": "https://www.canada.ca/fr/emploi-developpement-social.html", "title": "Emploi et Développement social Canada", "snippet": "Programmes"},
                         {"source": PASS_URL, "title": "Frais de passeport", "snippet": "Passeport de 10 ans pour adultes : 163,50 $"}]}]


def sortie(q, rep, sources=WEB_SRC, model="ava-famille-web", output=True, x=None):
    msgs = [{"role": "user", "content": q}, {"id": "m2", "role": "assistant", "content": rep, "sources": sources}]
    if output:
        msgs[-1]["output"] = [{"type": "reasoning", "content": [{"text": "réflexion"}]},
                              {"type": "message", "content": [{"type": "output_text", "text": rep}]}]
    return run((x or f.Filter()).outlet({"model": model, "messages": msgs}))["messages"][-1]


m = sortie("Combien coûte un passeport canadien pour un adulte ?", "Un passeport de 10 ans coûte 163,50 $ au Canada [1].")
verifie("officiel : passeport → page des frais (pas Instagram, pas une autre page de canada.ca)",
        m["content"].endswith("vérifier directement sur le site officiel : " + PASS_URL) and "ça change souvent" in m["content"], m["content"])
verifie("officiel : même phrase dans output (affichage 0.14)", m["output"][1]["content"][0]["text"] == m["content"]
        and m["output"][0]["content"][0]["text"] == "réflexion", json.dumps(m["output"], ensure_ascii=False))
m = sortie("Combien coûte un passeport ?", "163,50 $. Vérifie sur le site officiel : " + PASS_URL)
verifie("officiel : adresse déjà là → rien", m["content"].count(PASS_URL) == 1, m["content"])
for q, r in (("Combien de dents a un requin ?", "Un requin a environ 300 dents."),
             ("Combien coûte un passeport ?", "Je n'ai pas trouvé le prix exact."),
             ("Comment garder le pain frais ?", "Garde-le 2 jours dans un sac en papier."),
             ("Qui a gagné le prix Nobel de physique ?", "En 2025, le prix est allé à trois chercheurs."),
             ("Écris un script Python qui calcule le prix avec taxes", "prix = 10 $ * 1.14975"),
             ("Un forfait cellulaire coûte 45 $ par mois, plus 0,10 $ par Go au-delà de 20 Go. Combien je paie pour 25 Go ?", "Tu paies 45,50 $."),
             ("Si le taux d'intérêt est de 5 %, combien d'intérêts sur 1000 $ ?", "50 $ par année.")):
    verifie(f"officiel : rien pour « {q} »", sortie(q, r)["content"] == r, sortie(q, r)["content"])
m = sortie("Combien coûte un permis de conduire ?", "Environ 90 $ par année.", sources=[])
verifie("officiel : aucune source officielle → phrase sans adresse", m["content"].endswith("sur le site officiel.") and "http" not in m["content"], m["content"])
JB = "https://espacepourlavie.ca/heures-douverture"
m = sortie("What are the opening hours of the Montreal Botanical Garden?", "The garden is open from 9 a.m. to 5 p.m. and it is closed on Mondays.",
           sources=[{"source": {"name": "q", "urls": [JB]}, "metadata": [{"source": JB, "title": "Opening hours - Space for Life"}]}])
verifie("officiel : anglais + lieu public", m["content"].endswith("check the official site directly: " + JB), m["content"])
m = sortie("Quelles sont les heures d'ouverture du Jardin botanique ?", "Le Jardin est ouvert de 9 h à 17 h.",
           sources=[{"source": {"name": "q"}, "metadata": [{"source": JB, "title": "Heures d'ouverture - Espace pour la vie"}]}])
verifie("officiel : heures en français", m["content"].endswith(" : " + JB), m["content"])
BDC = "https://www.banqueducanada.ca/grandes-fonctions/politique-monetaire/taux-directeur/"
m = sortie("Quel est le taux directeur de la Banque du Canada ?", "Le taux directeur est de 2,75 % [1].", model="ava-famille", output=False,
           sources=[{"source": {"name": "Taux directeur", "url": BDC}, "document": ["2,75 %"], "metadata": [{"source": BDC}]}])
verifie("officiel : mode conversation (citations du filtre), sans output", m["content"].endswith(" : " + BDC) and "output" not in m, m["content"])
m = sortie("⟦Ava : date du jour⟧ nous sommes le 22 décembre\n\nCombien coûte un passeport ?", "163,50 $ [1].")
verifie("officiel : notes des filtres ignorées", m["content"].endswith(PASS_URL), m["content"])
r = "Un passeport coûte 163,50 $."
verifie("officiel : modèle non visé", sortie("Combien coûte un passeport ?", r, model="ava-famille-code")["content"] == r)
verifie("officiel : valve éteinte", sortie("Combien coûte un passeport ?", r, x=nouveau(site_officiel=False))["content"] == r)
verifie("officiel : sources illisibles → pas d'erreur", sortie("Combien coûte un passeport ?", r, sources="n'importe quoi")["content"].endswith("site officiel."))
verifie("officiel : domaines", f.site_officiel("https://www.quebec.ca/x") and f.site_officiel("https://saaq.gouv.qc.ca/")
        and f.site_officiel("https://ville.quebec.qc.ca/") and f.site_officiel("https://www.usa.gov/") and not f.site_officiel("https://fr.wikipedia.org/")
        and not f.site_officiel("https://faux-canada.ca.evil.com/") and not f.site_officiel("https://moncanada.ca/"))

print(f"{ok} réussis, {ko} échecs")
sys.exit(1 if ko else 0)
