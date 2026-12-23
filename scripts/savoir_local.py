#!/usr/bin/env python3
"""Savoir local d'Ava : fiches de faits stables d'ici (plats, fêtes, histoire, lieux, symboles, culture, services,
numéros utiles), gardées sur l'ordinateur pour que le filtre « Ava vérifie » réponde sans réseau.

- Les fiches viennent de l'introduction des articles de Wikipédia en français (licence CC BY-SA 4.0, lien gardé dans
  chaque fiche), récupérées une seule fois, par lots de 20 titres (une dizaine de requêtes, une par seconde).
  Seuls des titres d'articles généraux sortent de la maison : rien sur la famille.
- Quelques fiches écrites à la main (numéros utiles) complètent. « Titre|autre nom » ajoute des noms courants
  (« Delphinapterus leucas|béluga »).
- Le fichier est copié dans Open WebUI : /app/backend/data/cache/ava-savoir-local.json (lu par le filtre).

Usage : python scripts/savoir_local.py [--sans-copie]
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

UA = "AvaVerif/1.0 (https://github.com/Holrigue/AVA)"
API = "https://fr.wikipedia.org/w/api.php"
SORTIE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Ava" / "savoir-local" / "ava-savoir-local.json"
CONTENEUR = "open-webui:/app/backend/data/cache/ava-savoir-local.json"

SUJETS = {
    "plats": ["Pâté chinois", "Tourtière du Lac-Saint-Jean", "Poutine (plat)", "Pouding chômeur (dessert)|pudding chômeur", "Cretons", "Fèves au lard|bines", "Soupe aux pois",
              "Ragoût de boulettes", "Pâté au saumon", "Tarte au sucre", "Grands-pères au sirop d'érable|grands-pères dans le sirop|grands-pères", "Tire d'érable|tire sur la neige",
              "Sirop d'érable", "Sucre à la crème", "Pet de sœur", "Guédille", "Cipaille", "Bagel de Montréal",
              "Smoked meat", "Queues de Castor|queue de castor", "Galette de sarrasin", "Cabane à sucre",
              "Oreilles de crisse", "Gibelotte", "Pain de viande", "Beurre d'érable", "Sucre d'érable", "Temps des sucres",
              "Soupe aux gourganes", "Pain doré", "Fondue chinoise", "Club sandwich", "Tarte aux bleuets", "Pouding au pain",
              "Steamé", "Pizza-ghetti", "Fudge (confiserie)", "Carré aux dattes"],
    "fêtes": ["Fête nationale du Québec", "Fête du Canada", "Action de grâce (Canada)", "Jour du Souvenir",
              "Carnaval de Québec", "Bonhomme Carnaval", "Journée nationale des patriotes", "Fête du Travail",
              "Temps des Fêtes", "Réveillon de Noël|réveillon", "Halloween", "Jour de l'An"],
    "histoire": ["Samuel de Champlain", "Jacques Cartier", "Nouvelle-France", "Bataille des plaines d'Abraham",
                 "Rébellion des Patriotes", "Révolution tranquille", "Crise d'Octobre", "Référendum de 1980 au Québec",
                 "Référendum de 1995 au Québec", "Charte de la langue française", "Confédération canadienne",
                 "Filles du roi", "Coureur des bois", "René Lévesque", "Maurice Duplessis", "Jean Lesage", "Expo 67",
                 "Jeux olympiques d'été de 1976", "Crise du verglas de 1998", "Déluge du Saguenay", "Premières Nations",
                 "Inuit", "Hurons-Wendat", "Acte de Québec", "Grande Paix de Montréal"],
    "lieux": ["Québec (ville)", "Montréal", "Fleuve Saint-Laurent", "Gaspésie", "Charlevoix", "Saguenay–Lac-Saint-Jean",
              "Îles de la Madeleine", "Tadoussac", "Rocher Percé", "Chute Montmorency", "Mont Tremblant",
              "Cantons-de-l'Est (Québec)", "Abitibi-Témiscamingue", "Côte-Nord", "Mauricie", "Outaouais (Québec)", "Château Frontenac",
              "Vieux-Québec", "Oratoire Saint-Joseph du Mont-Royal", "Mont Royal", "Stade olympique de Montréal",
              "Fjord du Saguenay", "Île d'Orléans", "Lac Saint-Jean", "Parc national de la Jacques-Cartier", "Bas-Saint-Laurent"],
    "nature": ["Harfang des neiges", "Iris versicolore", "Bouleau jaune", "Fleurdelisé", "Érable à sucre", "Orignal",
               "Castor du Canada", "Caribou", "Ours noir d'Amérique|ours noir", "Raton laveur", "Mouffette rayée|mouffette", "Marmotte commune|siffleux|marmotte",
               "Tamia rayé|tamia", "Grand Héron", "Bernache du Canada", "Plongeon huard|huard", "Delphinapterus leucas|béluga|bélouga", "Lynx du Canada",
               "Herbe à puce|sumac vénéneux", "Mouche noire", "Bleuet (fruit)", "Pékan", "Cerf de Virginie", "Couleuvre rayée", "Moustique|maringouin"],
    "culture": ["Félix Leclerc", "Gilles Vigneault", "Céline Dion", "La Bolduc", "Michel Tremblay", "Fred Pellerin",
                "Les Cowboys Fringants", "Ginette Reno", "Robert Charlebois", "Les Belles-Sœurs", "Gens du pays",
                "Cirque du Soleil", "Bye Bye (émission de télévision)", "La Guerre des tuques", "Les Boys",
                "Joual", "Français québécois", "Sacre québécois", "Québécisme", "Passe-Partout (émission de télévision)",
                "Bonhomme Sept Heures", "Chasse-galerie", "Rose Latulipe", "Ti-Jean", "Le Survenant (roman)"],
    "sports": ["Canadiens de Montréal", "Maurice Richard", "Guy Lafleur", "Coupe Stanley", "Alouettes de Montréal",
               "CF Montréal", "Grand Prix du Canada", "Gilles Villeneuve", "Ballon sur glace", "Ringuette",
               "Raquette à neige", "Motoneige|skidoo|ski-doo", "Pêche blanche", "Hockey sur glace", "Hockey cosom", "Tournoi international de hockey pee-wee de Québec"],
    "services": ["Régie de l'assurance maladie du Québec", "Société de l'assurance automobile du Québec", "Hydro-Québec",
                 "Revenu Québec", "Centre local de services communautaires", "Centre de la petite enfance",
                 "Régime québécois d'assurance parentale", "Société des alcools du Québec", "Loto-Québec",
                 "Société des établissements de plein air du Québec", "Bibliothèque et Archives nationales du Québec",
                 "Commission des normes, de l'équité, de la santé et de la sécurité du travail",
                 "Jeunesse, J'écoute", "Office de la protection du consommateur", "Tribunal administratif du logement",
                 "Direction de la protection de la jeunesse|DPJ", "Sûreté du Québec", "Assemblée nationale du Québec",
                 "Premier ministre du Québec", "Gouvernement du Québec", "Code de la sécurité routière",
                 "Info-Santé", "Cégep", "Ministère de l'Éducation (Québec)"],
    "hiver": ["Tuque", "Poudrerie (météorologie)", "Verglas", "Pneu d'hiver", "Déneigement",
              "Tempête de neige", "Facteur vent", "Engelure"],
}

# Fiches écrites à la main (vérifiées le 2026-12-21) : ce que Wikipédia ne donne pas en une introduction.
MAIN = [
    # Thème « recettes » : donné seulement à qui demande comment faire. Le modèle improvisait les quantités (pâte sans sucre ou sans
    # poudre à pâte, banc du 2026-12-22). Quantités relevées sur la page officielle ; étapes résumées.
    {"title": "Recette de pouding chômeur (Rideau Hall)", "url": "https://gg.ca/fr/recette-de-pouding-chomeur", "host": "gg.ca",
     "theme": "recettes", "alias": ["pouding chômeur", "pudding chômeur"],
     "text": "Pour un plat de 9 x 13 po (3 pintes), côtés de 3 po. Pâte : 3/4 tasse de beurre mou ; 1 1/3 tasse de sucre ; 1 œuf + 2 jaunes ; "
             "1 tasse de lait tiède ; 2 c. à thé de vanille ou d'extrait d'érable ; 2 1/4 tasses de farine ; 4 1/2 c. à thé de poudre à "
             "pâte ; 1 pincée de sel. Sirop : 1 tasse de sirop d'érable ; 1 1/2 tasse de cassonade ; 3 tasses d'eau ; 1 c. à thé de sel. "
             "Étapes : 1) Four à 350 °F (175 °C). 2) Battre le beurre et le sucre, puis les œufs. 3) Ajouter la farine mélangée à la poudre "
             "à pâte et au sel, en alternant avec le lait et la vanille. 4) Étendre dans le plat non graissé. 5) Porter le sirop à "
             "ébullition et le verser doucement, chaud, sur la pâte (attention aux brûlures ; une plaque sous le plat). 6) Cuire de 40 "
             "minutes à 1 heure : un cure-dent doit ressortir propre. Le sirop descend et devient la sauce."},
    # « Tourtière » mène à une page d'homonymie qui commence par le moule ; texte adapté de cette page (CC BY-SA 4.0).
    {"title": "Tourtière", "url": "https://fr.wikipedia.org/wiki/Tourti%C3%A8re", "host": "fr.wikipedia.org", "theme": "plats",
     "alias": ["tourtière québécoise", "pâté à la viande"],
     "text": "La tourtière est un plat traditionnel québécois de Noël et du jour de l'An, à base de viande recouverte de pâte. "
             "Selon la région, le mot désigne une tarte de viande hachée (parfois avec des pommes de terre), la tourtière du "
             "Lac-Saint-Jean (viandes et pommes de terre en cubes) ou le cipaille de la Gaspésie."},
    {"title": "Numéros utiles au Québec", "url": "https://www.quebec.ca/sante/trouver-une-ressource/info-sante-811",
     "host": "savoir local",
     "alias": ["numéros utiles", "numéro d'urgence", "numéro urgence", "centre antipoison", "antipoison", "info-santé",
               "info-social", "811", "ligne parents", "numéro tel-jeunes", "jeunesse j'écoute", "sos violence conjugale",
               "prévention suicide", "988", "1 866 appelle"],
     "text": "Urgence (police, pompiers, ambulance) : 911. Info-Santé (infirmière, 24 h sur 24) : 811. Info-Social "
             "(intervenant psychosocial, 24 h sur 24) : 811, option 2. Centre antipoison du Québec : 1 800 463-5060. "
             "Prévention du suicide : 1 866 APPELLE (1 866 277-3553) ou le 9-8-8 (appel ou texto). Tel-jeunes : "
             "1 800 263-2266, texto 514 600-1002. Jeunesse, J'écoute : 1 800 668-6868, texto 686868. Ligne Parents : "
             "1 800 361-5085. SOS violence conjugale : 1 800 363-9010. Tous gratuits et confidentiels."},
]


def lot(titres):
    params = {"action": "query", "format": "json", "formatversion": "2", "titles": "|".join(titres), "prop": "extracts|info|pageprops", "ppprop": "disambiguation",
              "exintro": "1", "explaintext": "1", "exlimit": "20", "inprop": "url", "redirects": "1"}
    r = requests.get(API, params=params, headers={"User-Agent": UA, "Accept-Language": "fr"}, timeout=30)
    r.raise_for_status()
    return r.json()["query"]


# Une introduction d'une ligne (« La tire d'érable est une préparation culinaire de l'Est du Canada ») ne dit pas ce que c'est :
# Ava complétait en inventant (« un gâteau », 3 fois sur 3, banc du 2026-12-22). On ajoute alors les sections qui décrivent.
COURT, VISE = 420, 1090  # 1100 caractères au plus sont donnés à Ava par le filtre
DECRIT = re.compile(r"description|composition|recette|résumé|synopsis|légende|préparation|ingrédients|production|savoir-faire|confection|caractéristiques|présentation|création", re.I)
DEFAUT = re.compile(r"histo|biograph|géograph|activités|mission|mandat|rôle|carrière", re.I)
# Mentions douteuses relevées à la relecture (2026-12-22)
CORRIGE = {"Guédille": ("(switché dans la Beauce, lobster roll en anglais)", "(lobster roll en anglais)")}
SECTIONS = {"Galette de sarrasin": ["Au Canada"]}  # la section d'ici, plutôt que la première


def completer(titre, intro):
    """L'introduction, suivie des sections qui décrivent le sujet (sans histoire, notes ni liens)."""
    r = requests.get(API, params={"action": "query", "format": "json", "formatversion": "2", "titles": titre, "prop": "extracts", "explaintext": "1",
                                  "exsectionformat": "wiki", "redirects": "1"}, headers={"User-Agent": UA, "Accept-Language": "fr"}, timeout=30)
    r.raise_for_status()
    time.sleep(1)
    return assembler(titre, intro, r.json()["query"]["pages"][0].get("extract", ""))


def assembler(titre, intro, entier):
    morceaux = re.split(r"\n(=+) *([^=\n]+?) *=+ *\n", "\n" + entier)
    sections = [(morceaux[i + 1], morceaux[i + 2].strip()) for i in range(1, len(morceaux) - 2, 3)]
    voulues = SECTIONS.get(titre)
    texte = intro
    choix = [x for x in sections if (x[0] in voulues if voulues else DECRIT.search(x[0]))]
    if len(choix) == 0:  # personnes, lieux, organismes : pas de description, mais une histoire ou une biographie
        choix = [x for x in sections if DEFAUT.search(x[0])]
    for nom, corps in choix:
        if len(corps) < 40:
            continue
        reste = VISE - len(texte) - 1
        if reste < 80:
            break
        if len(corps) > reste:  # finir sur une phrase
            corps = corps[:reste]
            fins = [m.end(1) for m in re.finditer(r"(?<!\bex)(?<!\b[A-ZÉ])([.!?])\s", corps)]
            corps = corps[:fins[-1]] if fins else ""
        if corps:
            texte += "\n" + re.sub(r"\s+", " ", corps)
    return texte


def construire(avant=None):
    """avant : fiches précédentes {titre: texte}. Un article soudain bien plus court (modification en cours, vandalisme) ne
    remplace pas la fiche relue ; la liste des fiches ainsi gardées est affichée."""
    fiches, manquants, avant, gardees = [], [], avant or {}, []
    for theme, titres in SUJETS.items():
        manuels = {t.split("|")[0]: t.split("|")[1:] for t in titres}
        titres = list(manuels)
        for i in range(0, len(titres), 20):
            demandes = titres[i:i + 20]
            q = lot(demandes)
            vers = {x["from"]: x["to"] for x in (q.get("normalized") or []) + (q.get("redirects") or [])}
            pages = {p["title"]: p for p in q.get("pages") or []}
            for t in demandes:
                cible = vers.get(vers.get(t, t), vers.get(t, t))
                p = pages.get(cible)
                ext = (p or {}).get("extract", "").strip()
                if not p or p.get("missing") or "pageprops" in p or len(ext) < 80 or "peut désigner" in ext[:300] or "peut faire référence" in ext[:300]:
                    manquants.append(t)
                    continue
                if len(ext) < COURT:
                    ext = completer(p["title"], ext)
                if p["title"] in CORRIGE:
                    ext = ext.replace(*CORRIGE[p["title"]])
                if len(avant.get(p["title"], "")) > 1.5 * len(ext):
                    gardees.append(p["title"])
                    ext = avant[p["title"]]
                alias = sorted(({t, t.split(" (")[0], p["title"].split(" (")[0]} | set(manuels[t])) - {p["title"]})
                fiches.append({"title": p["title"], "alias": alias, "theme": theme, "url": p.get("fullurl", ""),
                               "host": "fr.wikipedia.org", "text": ext[:2500]})
            time.sleep(1)
    vus, uniques = set(), []
    for f in fiches + MAIN:
        if f["title"] not in vus:
            vus.add(f["title"])
            uniques.append(f)
    if gardees:
        print("article raccourci, fiche précédente gardée :", ", ".join(gardees))
    return uniques, manquants


def main():
    try:
        avant = {f["title"]: f["text"] for f in json.loads(SORTIE.read_text(encoding="utf-8"))["fiches"]}
    except (OSError, ValueError, KeyError):
        avant = {}
    fiches, manquants = construire(avant)
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    doc = {"version": time.strftime("%Y-%m-%d"), "licence": "Textes de Wikipédia : CC BY-SA 4.0 (lien dans chaque fiche)",
           "fiches": fiches}
    SORTIE.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(fiches)} fiches → {SORTIE}")
    if manquants:
        print(f"{len(manquants)} titres sans article utilisable : {', '.join(manquants)}")
    if "--sans-copie" not in sys.argv:
        r = subprocess.run(["docker", "cp", str(SORTIE), CONTENEUR], capture_output=True, text=True)
        print("copié dans Open WebUI" if r.returncode == 0 else f"copie en échec : {r.stderr.strip()[:200]}")


if __name__ == "__main__":
    main()
