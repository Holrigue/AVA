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

print(f"{ok} vérifications réussies, {ko} échec(s)")
sys.exit(1 if ko else 0)
