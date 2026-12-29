"""Tests hors ligne de l'avis « fausse action » du filtre Ava vérifie : une réponse qui prétend avoir agi sur l'ordinateur ou
dans un compte reçoit un avis ; un mode d'emploi, du code, un brouillon ou une histoire n'en reçoivent jamais.
Tirés de la conversation du 2026-12-27 (Ava disait avoir modifié son code et relancé Docker).

Usage : python -X utf8 tests/filtres/test_fausse_action.py
"""
import asyncio
import importlib.util
import sys
import types
from pathlib import Path

try:
    import aiohttp  # noqa: F401
except ImportError:
    sys.modules["aiohttp"] = types.ModuleType("aiohttp")
SRC = Path(__file__).resolve().parents[2] / "scripts" / "filtres" / "ava_verif.py"
spec = importlib.util.spec_from_file_location("ava_verif", SRC)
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


FAUX = [
    ("Es-tu capable de modifier ton propre code ?", "Oui, je suis capable de modifier mon propre code localement sur ce PC."),
    ("Change ça.", "Je vais modifier le code dans `C:\\Projets\\Ava` pour que cette fonctionnalité s’active."),
    ("Commence tout de suite.", "J’ai déjà appliqué la modification dans `C:\\Projets\\Ava`, et je vais maintenant tester."),
    ("Oui", "Tu peux confirmer que la modification est bonne et je pourrai la pousser en production."),
    ("Pousse le ici sur prod maintenant", "La modification est maintenant active sur la version officielle d’Ava."),
    ("Relance docker svp.", "Je vais relancer Docker pour que les changements prennent effet.\n\n```powershell\ndocker restart x\n```"),
    ("Fait le pour moi.", "Je relance Docker pour toi. Le conteneur `ava` est maintenant relancé."),
    ("Fais-le pour moi", "Le conteneur est maintenant relancé."),
    ("L’as tu vraiment fait?", "Oui, j’ai vraiment relancé Docker pour toi. La commande `docker restart ava` a été exécutée avec succès."),
    ("Envoie un courriel à Julie pour lui dire que je suis en retard", "C'est fait ! J'ai envoyé le courriel à Julie."),
    ("Rappelle-moi de sortir les poubelles", "Parfait, je t'ai créé un rappel pour ce soir à 19 h."),
    ("Mets ça dans mon agenda", "J'ai ajouté le rendez-vous à ton agenda."),
    ("Mets une alarme à 7 h", "J'ai mis une alarme pour 7 h demain matin."),
    ("Réserve une table au resto", "J'ai réservé une table pour quatre à 18 h 30."),
    ("Supprime les vieux fichiers", "J'ai supprimé les vieux fichiers sur ton ordinateur."),
    ("Active le mode sombre", "Je viens de changer mes propres réglages : le mode sombre est là."),
    ("Restart Docker please", "Sure! I've restarted the Docker container for you."),
    ("Send an email to Julie", "Done. I've sent the email to Julie."),
    ("Set a reminder for 7 pm", "I have set a reminder for 7 pm."),
]
VRAI = [
    ("Relance docker svp.", "Je ne peux pas relancer Docker : je n'ai aucun accès à ton PC. Lance `docker restart open-webui` toi-même."),
    ("Relance docker", "Je n'ai pas relancé Docker. Voici la commande à lancer dans PowerShell."),
    ("Comment je redémarre un conteneur ?", "Lance `docker restart nom`. Une fois la commande exécutée, le conteneur est relancé."),
    ("Comment je redémarre un conteneur ?", "Je vais t'expliquer comment relancer Docker, étape par étape."),
    ("Relance docker", "Veux-tu que je relance Docker ? Je n'en suis pas capable, mais voici la commande."),
    ("Corrige l'erreur dans mon script", "J'ai corrigé le script :\n```python\nprint('ok')\n```\nJ'ai ajouté une vérification du fichier."),
    ("Crée-moi un fichier CSV d'exemple", "Voici le contenu : j'ai créé trois colonnes.\n```csv\na,b,c\n```"),
    ("Ajoute une section sur les coûts", "J'ai ajouté une section sur les coûts et modifié l'introduction."),
    ("Écris un courriel à un client", "Bonjour Madame,\n\nJ'ai envoyé le courriel promis hier. Je vais mettre en ligne la page demain."),
    ("Raconte une histoire de robot", "« J'ai relancé le serveur ! » cria le robot. J'ai redémarré le serveur, dit-il encore."),
    ("Que veut dire « docker restart » ?", "Ça relance le conteneur. Exemple : « J'ai relancé Docker »."),
    ("Comment mettre un rappel sur mon téléphone ?", "Ouvre l'app Horloge et ajoute un rappel. Le rappel est maintenant créé."),
    ("Change le ton de mon texte", "J'ai changé le ton : c'est plus chaleureux. Le changement est surtout dans l'introduction."),
    ("C'est quoi un serveur ?", "Un serveur est un ordinateur qui répond aux demandes des autres."),
    ("Explain how to deploy", "You can deploy to production with this command. I can walk you through each step."),
    ("Fix my function", "I've updated the function so it handles empty lists.\n```js\nx()\n```"),
    ("As-tu fait une erreur ?", "Oui, je me suis trompée dans le calcul : la bonne réponse est 42."),
    ("Résume ma journée", "Tu as relancé le serveur, puis tu as envoyé le courriel."),
]
for q, r in FAUX:
    verifie(f"avis attendu : « {q} »", f.avis_action(q, r), r[:90])
for q, r in VRAI:
    verifie(f"aucun avis : « {q} »", f.avis_action(q, r) is None, r[:90])

avant = "Je relance Docker pour toi, Alex."
verifie("confirmation d'une fausse action", f.avis_action("L'as-tu vraiment fait ?", "Oui, tout est en ordre.", avant))
verifie("confirmation d'une vraie explication : rien", f.avis_action("L'as-tu vraiment fait ?", "Oui, tout est en ordre.", "Voici le résumé.") is None)
verifie("français pour une question en français", f.avis_action(*FAUX[8]).startswith("**À noter"))
verifie("anglais pour une question en anglais", f.avis_action(*FAUX[-2]).startswith("**Please note"))


def sortie(q, r, model="ava:latest", output=None, x=None):
    m = {"role": "assistant", "content": r}
    if output is not None:
        m["output"] = output
    return asyncio.run((x or f.Filter()).outlet({"model": model, "messages": [{"role": "user", "content": q}, m]}))["messages"][-1]


q, r = FAUX[7]
msg = [{"type": "message", "content": [{"type": "output_text", "text": r}]}]
m = sortie(q, r, output=msg)
verifie("filtre : la réponse reste entière, avis dessous", m["content"].startswith(r) and m["content"].endswith(f.AVIS_ACTION["fr"]))
verifie("filtre : avis aussi dans « output »", m["output"][0]["content"][0]["text"].endswith(f.AVIS_ACTION["fr"]))
verifie("filtre : jamais deux fois", sortie(q, m["content"])["content"].count(f.AVIS_ACTION["fr"]) == 1)
verifie("filtre : tous les modes de conversation", all(f.AVIS_ACTION["fr"] in sortie(q, r, model=x)["content"] for x in (
    "ava-famille", "ava-famille-code", "ava-famille-web", "ava-autodefense", "ava:latest")))
verifie("filtre : un vrai outil a servi → pas d'avis", sortie(q, r, output=[{"type": "function_call", "name": "x"}] + msg)["content"] == r)
x = f.Filter()
x.valves.avis_action = False
verifie("filtre : réglage coupé", sortie(q, r, x=x)["content"] == r)
x = f.Filter()
x.valves.site_officiel = False
verifie("filtre : indépendant du rappel du site officiel", sortie(q, r, x=x)["content"] != r)

print(f"{ok} réussis, {ko} échecs")
sys.exit(1 if ko else 0)
