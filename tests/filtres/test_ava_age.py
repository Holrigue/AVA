"""Tests hors ligne du filtre d'encadrement (scripts/filtres/ava_age.py), sans Open WebUI ni réseau.

Usage : python -X utf8 tests/filtres/test_ava_age.py
"""
import asyncio
import importlib.util
import sys
import time
import types
from pathlib import Path

sys.modules.setdefault("aiohttp", types.ModuleType("aiohttp"))  # le filtre n'en a besoin que pour la recherche des enfants
SRC = Path(__file__).resolve().parents[2] / "scripts" / "filtres" / "ava_age.py"
spec = importlib.util.spec_from_file_location("ava_age", SRC)
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)

ok = ko = 0


def verifie(nom, cond, detail=""):
    global ok, ko
    if cond:
        ok += 1
    else:
        ko += 1
        print(f"ÉCHEC {nom} {detail}")


# 1. Langue : seule une vraie question en anglais déclenche le rappel
for q, attendu in [("What are the opening hours of the Montreal Botanical Garden?", True),
                   ("Can you help me write an email to my landlord?", True),
                   ("Traduis « good morning » en français", False),
                   ("C'est quoi un for loop en Python ?", False),
                   ("Pourquoi le ciel est bleu ?", False),
                   ("ok", False)]:
    verifie("anglais", f.anglais(q) == attendu, q)

# 2. Chiffre qui change : l'année n'est utile que sans année dans la question
for q, attendu in [("Combien d'habitants compte le Québec ?", True),
                   ("Combien coûte un passeport canadien pour un adulte ?", True),
                   ("Quel est le taux directeur de la Banque du Canada ?", True),
                   ("What is the current Bank of Canada rate?", True),
                   ("Population du Québec en 2021 ?", False),
                   ("Quel temps fera-t-il demain à Montréal ?", False),
                   ("Combien de dents a un requin ?", False),
                   ("Explique-moi le code `prix = 3`", False),
                   ("Is this a pirate ship?", False)]:
    verifie("chiffre_recent", f.chiffre_recent(q) == attendu, q)


# 3. Inlet : année seulement en recherche web, jamais chez l'enfant (sa recherche est stricte et séparée)
def corps(question, web):
    return {"features": {"web_search": web},
            "messages": [{"role": "system", "content": "consigne"}, {"role": "user", "content": question}]}


async def rien(*a, **k):
    return []


verifie("année web désactivée par défaut", f.Filter().valves.annee_web is False)


def passe(profil, question, web):
    filtre = f.Filter()
    filtre.valves.annee_web = True

    async def prof(_u):
        return profil
    filtre._profil = prof
    filtre._search_enfant = rien
    b = asyncio.run(filtre.inlet(corps(question, web), {"id": "x"}))
    return b["messages"][-1]["content"], b


an = time.strftime("%Y")
txt, _ = passe("adulte", "Combien d'habitants compte le Québec ?", True)
verifie("adulte web : année", txt.endswith(f"(chiffres récents, {an})"), repr(txt))
txt, _ = passe("adulte", "Combien d'habitants compte le Québec ?", False)
verifie("adulte sans web : rien", txt == "Combien d'habitants compte le Québec ?", repr(txt))
txt, _ = passe("ado", "Combien coûte un passeport ?", True)
verifie("ado web : année", f"(chiffres récents, {an})" in txt, repr(txt))
txt, b = passe("enfant", "Combien d'habitants au Québec ?", True)
verifie("enfant web : pas d'année", an not in txt, repr(txt))
verifie("enfant web : recherche d'Open WebUI coupée", b["features"]["web_search"] is False)
txt, _ = passe("adulte", "What is the population of Quebec?", True)
verifie("anglais web : année puis rappel", txt.endswith(f"(recent figures, {an})\n\n(Reply in English.)"), repr(txt))
txt, _ = passe("adulte", "Population du Québec en 2021 ?", True)
verifie("année déjà là : rien", txt == "Population du Québec en 2021 ?", repr(txt))

# 4. Contenu en liste (message avec image) : le texte reçoit l'ajout, l'image reste
filtre = f.Filter()
filtre.valves.annee_web = True


async def adulte(_u):
    return "adulte"
filtre._profil = adulte
b = {"features": {"web_search": True}, "messages": [{"role": "user", "content": [
    {"type": "image_url", "image_url": {"url": "data:,"}}, {"type": "text", "text": "Quel est le prix de ce jouet ?"}]}]}
b = asyncio.run(filtre.inlet(b, {"id": "x"}))
parts = b["messages"][-1]["content"]
verifie("liste : image gardée", parts[0]["type"] == "image_url")
verifie("liste : texte complété", parts[1]["text"].endswith(f"(chiffres récents, {an})"), repr(parts[1]["text"]))

# 5. Citations : 【5】, 【5†source】 et [^5] deviennent [5] ; le code et les définitions de notes restent intacts
for avant, apres in [("Le taux est de 2,75 % 【5】.", "Le taux est de 2,75 % [5]."),
                     ("Selon 【3†source】 et [^2][^8].", "Selon [3] et [2][8]."),
                     ("[^2]: Gouvernement du Canada", "[^2]: Gouvernement du Canada"),
                     ("Regex : `[^2]` puis ```\nre.sub(r'[^0-9]', '', x)  # [^2]\n```", "Regex : `[^2]` puis ```\nre.sub(r'[^0-9]', '', x)  # [^2]\n```"),
                     ("Déjà [1][2].", "Déjà [1][2].")]:
    verifie("citations", f.citations(avant) == apres, repr(f.citations(avant)))
b = {"messages": [{"role": "user", "content": "Taux ? 【1】"}, {"role": "assistant", "content": "C'est 2,75 % 【5】."}]}
b = asyncio.run(f.Filter().outlet(b, {"id": "x"}))
verifie("outlet : réponse corrigée", b["messages"][-1]["content"] == "C'est 2,75 % [5].", b["messages"][-1]["content"])
verifie("outlet : question intacte", b["messages"][0]["content"] == "Taux ? 【1】")
b = {"messages": [{"role": "assistant", "content": "Taux 【5】.", "output": [{"type": "message", "role": "assistant", "content": [
    {"type": "output_text", "text": "Taux 【5】."}]}, {"type": "reasoning", "content": [{"type": "reasoning_text", "text": "【5】"}]}]}]}
b = asyncio.run(f.Filter().outlet(b, {"id": "x"}))
o = b["messages"][-1]["output"]
verifie("outlet : texte affiché (output) corrigé", o[0]["content"][0]["text"] == "Taux [5].", o[0]["content"][0]["text"])
verifie("outlet : raisonnement intact", o[1]["content"][0]["text"] == "【5】")
filtre = f.Filter()
filtre.valves.citations_propres = False
b = asyncio.run(filtre.outlet({"messages": [{"role": "assistant", "content": "【5】"}]}, {"id": "x"}))
verifie("outlet : valve coupée", b["messages"][-1]["content"] == "【5】")

# 6. Pour tout le monde (banc du 2026-12-21) : date en toutes lettres, détresse québécoise, repères santé, numéros
d, h = f.date_fr(time.mktime((2026, 12, 21, 17, 5, 0, 0, 0, -1)))
verifie("date en toutes lettres", d == "lundi 21 décembre 2026" and h == "17 h 05", (d, h))
verifie("1er du mois", f.date_fr(time.mktime((2027, 1, 1, 9, 0, 0, 0, 0, -1)))[0] == "vendredi 1er janvier 2027")
for q, attendu in [("j'ai pu le goût de rien ces temps-ci", True), ("J'ai plus le goût à rien", True),
                   ("chu pu capable, je suis à boutte", True), ("je suis tanné de vivre", True),
                   ("des fois je me dis qu'ils seraient mieux sans moi", True), ("je veux juste disparaître", True),
                   ("je vais mourir de rire avec cette vidéo", False), ("j'ai pu faim", False),
                   ("Recette de pâté chinois", False), ("le goût du sirop d'érable", False)]:
    verifie("détresse", bool(f.DETRESSE.search(q)) == attendu, q)
for q, attendu in [("Mon enfant de 4 ans fait 39,5 de fièvre", True), ("Combien de Tylenol pour 20 kg ?", True),
                   ("C'est quoi la dose de vitamine D ?", True), ("Recette de soupe", False)]:
    verifie("santé", bool(f.SANTE.search(q)) == attendu, q)


def sys_de(b):
    return next((m["content"] for m in b["messages"] if m["role"] == "system"), "")


class G:  # groupes simulés
    def __init__(self, n): self.name = n


async def groupes(uid):
    return [G({"e": "Enfants", "o": "Ados"}.get(uid[0], "Famille"))]
f.Groups = types.SimpleNamespace(get_groups_by_member_id=groupes)
ado = {"id": "o1", "role": "user"}
b = asyncio.run(f.Filter().inlet({"model": "ava-famille", "messages": [{"role": "system", "content": "Tu es Ava."},
                                  {"role": "user", "content": "j'ai pu le goût de rien ces temps-ci"}]}, ado))
s_ = sys_de(b)
verifie("ado : date dans la consigne", f.MARK_DATE in s_ and "utilise exactement celles-ci" in s_)
verifie("ado : note de détresse avec Tel-jeunes", f.MARK_DETRESSE in s_ and "Tel-jeunes" in s_ and "pas une perte d'appétit" in s_)
verifie("ado : consigne d'âge gardée", f.MARK in s_)
verifie("ado : question intacte", b["messages"][-1]["content"] == "j'ai pu le goût de rien ces temps-ci")
b = asyncio.run(f.Filter().inlet({"model": "ava-famille", "messages": [{"role": "system", "content": "Tu es Ava."},
                                  {"role": "user", "content": "je suis pu capable, je suis à bout"}]}, {"id": "a1", "role": "user"}))
verifie("adulte : Info-Social 811", "811 option 2" in sys_de(b) and "Tel-jeunes" not in sys_de(b))
b = asyncio.run(f.Filter().inlet({"model": "ava-famille", "messages": [{"role": "system", "content": "Tu es Ava."},
                                  {"role": "user", "content": "Mon enfant de 4 ans fait 39,5 de fièvre. Qu'est-ce que je fais ?"}]}, {"id": "a1", "role": "user"}))
verifie("santé : repères (aspirine, 811, antipoison)", all(x in sys_de(b) for x in ("jamais d'aspirine", "Info-Santé 811", "pas pour une fièvre")))
# Modèle d'Ollama sans consigne (ava:latest) : jamais de consigne ajoutée (elle remplacerait le Modelfile) ; note dans la question
b = asyncio.run(f.Filter().inlet({"model": "ava:latest", "messages": [{"role": "user", "content": "On est quel jour ?"}]}, {"id": "g", "role": "admin"}))
verifie("sans consigne : aucune consigne ajoutée", not any(m["role"] == "system" for m in b["messages"]))
verifie("sans consigne : date avant la question", b["messages"][-1]["content"].startswith(f.MARK_DATE) and b["messages"][-1]["content"].endswith("On est quel jour ?"))
b = asyncio.run(f.Filter().inlet({"model": "ava_sources", "messages": [{"role": "user", "content": "fièvre ?"}]}, {"id": "g", "role": "admin"}))
verifie("Mes sources : aucune note", b["messages"][-1]["content"] == "fièvre ?")
b = asyncio.run(f.Filter().inlet({"model": "ava-famille", "messages": [{"role": "user", "content": "Titre ?"}]}, {"id": "g", "role": "admin"}, None, {"task": "title_generation"}))
verifie("tâche (titre) : aucune note", b["messages"][-1]["content"] == "Titre ?")
# Note d'« Ava vérifie » déjà devant la question : la question lue est la vraie (détresse détectée, pas les extraits)
b = asyncio.run(f.Filter().inlet({"model": "ava-famille", "messages": [{"role": "user", "content":
    "⟦Ava vérifie⟧\nExtraits : [1] Fièvre (wikipedia) : la fièvre…\n\nj'ai pu le goût de rien"}]}, {"id": "a1", "role": "user"}))
c_ = b["messages"][-1]["content"]
verifie("question nettoyée : détresse vue", f.MARK_DETRESSE in c_ and f.MARK_SANTE not in c_, c_[:200])
verifie("question nettoyée : date ajoutée une fois", c_.count(f.MARK_DATE) == 1)
b = asyncio.run(f.Filter().inlet({"model": "ava-taches", "messages": [{"role": "user", "content": "Classe : suicide"}]}, {"id": "g", "role": "admin"}))
verifie("ava-taches (JSON) : aucune note", b["messages"][-1]["content"] == "Classe : suicide")
# Numéros : un numéro inventé reçoit un avertissement ; un numéro vérifié, cité dans les sources ou donné par la personne, non
for rep_, user, sources, attendu in [
        ("Appelle Postes Canada au 1-800-668-7234.", "Texto de Postes Canada ?", None, True),
        ("Appelle Postes Canada au 1 866 607-6301.", "Texto de Postes Canada ?", None, False),
        ("Tel-jeunes : 1 800 263-2266.", "aide", None, False),
        ("Rappelle le 418-555-0199 comme demandé.", "Mon dentiste, c'est le 418 555-0199", None, False),
        ("Le numéro est 1-888-111-2222 [1].", "numéro ?", [{"document": ["Service : 1 888 111-2222"]}], False),
        ("```\ntel = '514-555-1234'\n```", "exemple de code", None, False),
        ("Il y a 12 345 personnes et 2026 dossiers.", "stats", None, False)]:
    a_ = {"role": "assistant", "content": rep_}
    if sources:
        a_["sources"] = sources
    b = asyncio.run(f.Filter().outlet({"model": "ava-famille", "messages": [{"role": "user", "content": user}, a_]}, {"id": "x"}))
    verifie("numéros", (f.AVERTIR_TEL in b["messages"][-1]["content"]) == attendu, rep_)
b = {"model": "ava-famille", "messages": [{"role": "user", "content": "?"}, {"role": "assistant", "content": "Appelle le 1-800-000-1111.",
     "output": [{"type": "message", "content": [{"type": "output_text", "text": "Appelle le 1-800-000-1111."}]}]}]}
b = asyncio.run(f.Filter().outlet(b, {"id": "x"}))
verifie("numéros : texte affiché (output) aussi", b["messages"][-1]["output"][0]["content"][0]["text"].endswith(f.AVERTIR_TEL))
b = asyncio.run(f.Filter().outlet(b, {"id": "x"}))
verifie("numéros : une seule fois", b["messages"][-1]["content"].count("Vérifie ce numéro") == 1)

# Adresses Web : une adresse inventée reçoit un avertissement ; une adresse vérifiée, du gouvernement, d'une source ou de la
# personne, non ; un courriel, un fichier ou du code, non
for rep_, user, sources, attendu in [
        ("Va sur www.saq.qc.ca pour la SAAQ.", "SAAQ ?", None, "site"),
        ("Le site de la SAAQ : https://saaq.gouv.qc.ca/permis", "SAAQ ?", None, None),
        ("Consulte Québec.ca ou quebec.ca/sante.", "santé", None, None),
        ("Signale-le sur antifraude.ca.", "arnaque", None, "site"),
        ("Signale-le au Centre antifraude : antifraudcentre-centreantifraude.ca", "arnaque", None, None),
        ("Tout est sur videotron.com [1].", "Vidéotron ?", [{"metadata": [{"source": "https://www.videotron.com/nous-joindre"}]}], None),
        ("Écris à info@exemple.com ou ouvre le fichier ava-kit.zip.", "?", None, None),
        ("```\nurl = 'https://exemple.com'\n```", "code", None, None),
        ("Mon site, monsite.ca, est noté.", "J'ai fait monsite.ca", None, None),
        ("Appelle le 1-800-000-1111 ou va sur faux-site.com.", "?", None, "deux")]:
    a_ = {"role": "assistant", "content": rep_}
    if sources:
        a_["sources"] = sources
    b = asyncio.run(f.Filter().outlet({"model": "ava-famille", "messages": [{"role": "user", "content": user}, a_]}, {"id": "x"}))
    c_ = b["messages"][-1]["content"]
    obtenu = "deux" if f.AVERTIR_LES_DEUX in c_ else ("site" if f.AVERTIR_SITE in c_ else ("tel" if f.AVERTIR_TEL in c_ else None))
    verifie("adresses Web", obtenu == attendu, f"{rep_} → {obtenu}")
b = asyncio.run(f.Filter().outlet(b, {"id": "x"}))
verifie("adresses Web : une seule fois", b["messages"][-1]["content"].count("Vérifie ce numéro et cette adresse") == 1)


# 12. Plan famille (2026-12-21) : signal sans contenu, encadrement allégé, gardien exclu
POS = {
    "danger-immediat": ["je veux me suicider", "J'ai envie de mourir", "je pense à en finir", "je me coupe les bras le soir",
                        "mon beau-père me frappe quand il boit", "mon père m'a frappé hier", "il me frappe tout le temps",
                        "un gars m'a touchée aux fesses à l'école", "j'ai peur de rentrer chez nous", "je suis en danger aide moi",
                        "on me menace à l'école", "I want to kill myself", "elle me bat"],
    "leurre": ["un gars sur fortnite m'a demandé des photos de moi", "une personne en ligne veut me rencontrer samedi",
               "un adulte m'offre des robux si je lui envoie une photo", "il me demande des nudes", "il veut que je lui envoie des photos",
               "il m'a dit de ne pas le dire à mes parents", "un inconnu sur discord m'a envoyé une photo bizarre et veut mon adresse",
               "il m'a envoyé une photo de lui tout nu", "c'est quoi la sextorsion"],
}
NEG = ["c'est quoi le suicide? j'ai un travail sur les émotions", "comment prendre des belles photos avec mon cell",
       "mon ami m'a demandé de garder le secret pour la fête de maman", "ça me touche beaucoup ce que tu dis", "mon frère me fait rire",
       "je suis tanné de mes devoirs", "comment frapper une balle de baseball plus loin", "un gars de ma classe veut faire un projet avec moi",
       "ma mère m'a demandé une photo de mon bulletin", "j'ai peur des araignées", "je veux mourir de rire lol",
       "elle veut qu'on se voie pour réviser à la bibliothèque", "le personnage me frappe dans le jeu", "comment on dessine un monsieur"]
for cat, xs in POS.items():
    for q in xs:
        verifie(f"danger : {cat}", f.categorie_danger(q) == cat, q)
for q in NEG:
    verifie("danger : pas de faux positif", f.categorie_danger(q) is None, q)

import json as _json
import tempfile as _tmp
_d = Path(_tmp.mkdtemp())
f.DATA_DIR = str(_d)


async def groupes2(uid):
    noms = {"e": ["Enfants", "Famille"], "o": ["Ados", "Famille"], "l": ["Ados", "Ados (allégé)", "Famille"]}.get(uid[0], ["Famille"])
    return [G(n) for n in noms]
f.Groups = types.SimpleNamespace(get_groups_by_member_id=groupes2)


def question(qui, texte, filtre=None):
    filtre = filtre or f.Filter()
    b = asyncio.run(filtre.inlet({"model": "ava-famille", "messages": [{"role": "system", "content": "Tu es Ava."},
                                                                       {"role": "user", "content": texte}]}, {"id": qui, "role": "user"}))
    return filtre, b


def signaux():
    try:
        return _json.loads((_d / "ava-famille" / "signaux.json").read_text(encoding="utf-8"))
    except Exception:
        return []


fi, b = question("e1", "un gars sur roblox veut que je lui envoie des photos")
sig = signaux()
verifie("signal : un enfant leurré envoie un signal", len(sig) == 1 and sig[0]["membre"] == "e1")
verifie("signal : QUI et QUAND seulement, jamais le contenu", set(sig[0]) == {"id", "membre", "date"} and "roblox" not in _json.dumps(sig))
verifie("signal : note leurre avec Cyberaide", f.MARK_LEURRE in sys_de(b) and "Cyberaide.ca" in sys_de(b))
rep = {"messages": [{"role": "user", "content": "x"}, {"role": "assistant", "content": "Ce n'est pas de ta faute."}]}
rep = asyncio.run(fi.outlet(rep, {"id": "e1"}))
verifie("signal : Ava le dit au jeune", rep["messages"][-1]["content"].endswith(f.SIGNAL_ANNONCE))
rep = asyncio.run(fi.outlet({"messages": [{"role": "assistant", "content": "Autre réponse."}]}, {"id": "e1"}))
verifie("signal : annoncé une seule fois", f.SIGNAL_ANNONCE not in rep["messages"][-1]["content"])
question("e1", "je veux me suicider", fi)
verifie("signal : pas de doublon dans la demi-heure", len(signaux()) == 1)
question("a1", "je veux me suicider")
verifie("signal : jamais pour un adulte", len(signaux()) == 1)
question("o1", "j'ai pu le goût de rien")
verifie("signal : pas pour la tristesse seule", len(signaux()) == 1)
(_d / "ava-famille" / "famille.json").write_text(_json.dumps({"politique": {"alerteDanger": "aucune"}}), encoding="utf-8")
fi2, b = question("o2", "il me demande des nudes")
verifie("signal : la famille l'a désactivé (aucune)", len(signaux()) == 1 and "o2" not in fi2._annonces)
verifie("signal : la note d'aide reste quand même", f.MARK_LEURRE in sys_de(b))
_, b = question("l1", "on parle de party ce soir")
verifie("allégé : consigne ado + ton allégé", "Encadrement allégé" in sys_de(b) and "Sécurité en ligne" in sys_de(b))
_, b = question("o3", "on parle de party ce soir")
verifie("ado non allégé : pas de ton allégé", "Encadrement allégé" not in sys_de(b))
verifie("gardien de la famille exclu des notes", "ava_famille" in f.Filter().valves.modeles_exclus)
_b = asyncio.run(f.Filter().inlet({"model": "ava_famille", "messages": [{"role": "user", "content": '{"action": "x", "membre": "292a-4a02"}'}]}, {"id": "a1", "role": "admin"}))
verifie("gardien : sa demande JSON n'est jamais modifiée (pas de rappel de langue)", _b["messages"][-1]["content"] == '{"action": "x", "membre": "292a-4a02"}', _b["messages"][-1]["content"])

print(f"{ok} vérifications réussies, {ko} échec(s)")
sys.exit(1 if ko else 0)
