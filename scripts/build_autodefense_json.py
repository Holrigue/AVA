"""Construit ui/kit/autodefense.json (onglet « Boîte à outils » d'Ava) à partir de autodefense/*.md.

Le dossier ui/kit est monté dans Open WebUI (/static/kit) ; après une modification des fiches :
  python -X utf8 build_autodefense_json.py   puis   python -X utf8 owui_autodefense.py   (base de connaissances)
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "autodefense", ROOT / "ui" / "kit" / "autodefense.json"

# Questions suggérées (ouvrent une conversation avec « Ava – Autodéfense numérique »), et public principal.
EXTRA = {
    "01": ("tous", ["Comment chercher efficacement une information de santé fiable ?", "C'est quoi la lecture latérale ? Montre-moi avec un exemple."]),
    "02": ("ados-adultes", ["Comment savoir si une étude scientifique est sérieuse ?", "Fais-moi un jeu « fait ou opinion ? » pour un enfant de 10 ans."]),
    "03": ("ados-adultes", ["Comment repérer une vidéo truquée par l'IA ?", "On devrait avoir un mot de passe familial contre les fausses voix ?"]),
    "04": ("tous", ["J'ai reçu un texto de colis bloqué avec un lien. C'est une arnaque ?", "Je me suis fait avoir par une arnaque. Je fais quoi, étape par étape ?"]),
    "05": ("tous", ["Aide-moi à créer une bonne phrase de passe.", "C'est quoi la double authentification et comment l'activer ?"]),
    "06": ("parents", ["Quels réglages faire sur mon routeur pour protéger la maison ?", "Comment créer un réseau invité pour les objets connectés ?"]),
    "07": ("parents", ["Comment empêcher ma télé de suivre ce qu'on regarde ?", "Est-ce qu'un haut-parleur intelligent écoute tout ?"]),
    "08": ("ados-adultes", ["Qu'est-ce que mon fournisseur Internet voit de ma navigation ?", "Est-ce que j'ai besoin d'un VPN ?"]),
    "09": ("parents", ["Une entreprise m'a avisé d'une fuite de mes données. Je fais quoi ?", "C'est quoi un gel de sécurité du dossier de crédit ?"]),
    "10": ("ados-adultes", ["Comment publier des photos de mes enfants de façon sécuritaire ?", "Quels paramètres vérifier sur mon compte de réseau social ?"]),
    "11": ("ados-adultes", ["Pourquoi les sites de films piratés sont-ils risqués ?", "C'est quoi le dark web, vraiment ?"]),
    "12": ("parents", ["Comment parler de sextorsion avec mon ado de 14 ans ?", "Quelles règles d'écran pour un enfant de 8 ans ?"]),
    "13": ("parents", ["Comment demander à une entreprise les données qu'elle a sur moi ?", "Qu'est-ce que la Loi 25 change pour moi ?"]),
    "14": ("tous", ["Comment vérifier une réponse d'une IA ?", "Mon ado utilise l'IA pour ses devoirs. Comment l'encadrer ?"]),
    "15": ("ados-adultes", ["C'est quoi Tor et est-ce que c'est légal ?", "Comment utiliser Tor de façon sécuritaire et éthique ?"]),
    "16": ("parents", ["Comment protéger ma voiture contre le vol par relais de la clé ?", "Le Wi-Fi est-il dangereux pour la santé des enfants ?"]),
    "17": ("ados-adultes", ["Est-ce qu'un VPN me rend anonyme ?", "Comment choisir un bon VPN ?"]),
    "18": ("tous", ["Je n'ai rien à cacher : pourquoi protéger mes données ?", "Explique la vie privée à mon enfant de 10 ans."]),
    "19": ("ados-adultes", ["Est-ce que mon téléphone m'écoute pour la publicité ?", "Quelles autorisations retirer à mes applications ?"]),
    "20": ("parents", ["Ce jouet connecté est-il sécuritaire pour mon enfant ?", "Quelles questions poser avant d'acheter un jouet techno ?"]),
    "21": ("parents", ["Comment rendre YouTube plus sécuritaire pour mon enfant de 6 ans ?", "Quels contenus jeunesse de qualité au Québec ?"]),
    "22": ("parents", ["Pourquoi ne pas simplement bloquer Internet à mon enfant ?", "Aide-moi à faire un plan familial pour les écrans."]),
    "23": ("parents", ["Mon enfant de 8 ans veut jouer à Roblox. Qu'est-ce que tu en penses ?", "Comment configurer Fortnite pour mon ado de 13 ans ?"]),
    "24": ("ados-adultes", ["Comment réduire les publicités ciblées sur toute la famille ?", "C'est quoi un témoin tiers ?"]),
    "25": ("ados-adultes", ["Comment reconnaître une fraude sentimentale ?", "Quelles précautions pour un premier rendez-vous d'une application de rencontre ?"]),
    "26": ("parents", ["Les coffres à butin, c'est du jeu d'argent ?", "Comment bloquer les achats dans les jeux de mon enfant ?"]),
    "27": ("tous", ["Quelqu'un m'intimide en ligne. Je fais quoi ?", "Mon enfant se fait intimider sur les réseaux sociaux. Comment l'aider ?"]),
    "28": ("parents", ["Mon enfant est-il prêt pour son premier téléphone ?", "Comment configurer le premier téléphone de mon enfant ?"]),
    "29": ("ados-adultes", ["Mon application de suivi menstruel est-elle sécuritaire ?", "Comment choisir une application de santé respectueuse de ma vie privée ?"]),
    "30": ("ados-adultes", ["Comment préparer mon héritage numérique ?", "Que deviennent mes photos et mes comptes à mon décès ?"]),
    "31": ("ados-adultes", ["Ai-je le droit de filmer la cour de mon voisin avec ma caméra ?", "Puis-je publier la vidéo d'un voleur sur Facebook ?"]),
    "32": ("tous", ["Vers qui me tourner si mon ado passe trop de temps sur les jeux vidéo ?", "Quelles ressources québécoises pour parler d'écrans en famille ?"]),
    "33": ("parents", ["Qu'est-ce que la recherche web d'Ava envoie vraiment sur Internet ?", "RPV ou Tor pour la recherche d'Ava : lequel choisir pour la famille ?"]),
    "34": ("tous", ["Pourquoi ta première réponse est-elle plus longue que les autres ?", "Quelle est la différence entre une IA à la maison et une IA en ligne ?"]),
}


def main():
    fiches = []
    for p in sorted(SRC.glob("[0-9][0-9]-*.md")):
        num = p.name[:2]
        if num == "00":
            continue
        md = p.read_text(encoding="utf-8")
        titre = re.search(r"^# (.+)$", md, re.M).group(1).strip()
        meta = re.search(r"^Pour : (.+)$", md, re.M)
        public, questions = EXTRA.get(num, ("tous", []))
        fiches.append({"id": num, "fichier": p.name, "titre": titre, "pour": meta.group(1).strip() if meta else "",
                       "public": public, "questions": questions, "md": md})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # Version = empreinte du contenu : une fiche modifiée est remplacée chez les familles à la mise à jour, sans date à changer.
    version = hashlib.sha256(json.dumps(fiches, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:8]
    OUT.write_text(json.dumps({"version": version, "fiches": fiches}, ensure_ascii=False), encoding="utf-8")
    print(f"{len(fiches)} fiches → {OUT} ({OUT.stat().st_size // 1024} Ko)")


if __name__ == "__main__":
    main()
