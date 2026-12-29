"""
title: Encadrement selon l'âge
description: Pour les membres des groupes « Enfants » et « Ados », ajoute à Ava (tous les modes : Ava, Web, Code) des consignes adaptées à leur âge ; pour les enfants, la recherche Web passe par le filtre strict (SafeSearch). Pour tout le monde : la date du jour en toutes lettres, des repères quand un message exprime une détresse ou parle de médicaments, et un avertissement quand une réponse donne un numéro de téléphone ou une adresse Web non vérifiés. Tout reste sur l'ordinateur de la maison.
version: 1.8.0
"""
# Filtre global d'Open WebUI (installé par scripts/owui_age.py). Devise : on ne limite pas l'utilisateur, on l'encadre
# et on l'accompagne. Les rôles viennent des groupes Open WebUI (« Ma famille » : Enfant → groupe Enfants, Ado → Ados).
import re
import time
import unicodedata
from urllib.parse import urlparse

import aiohttp
from pydantic import BaseModel, Field

try:
    from open_webui.models.groups import Groups
except Exception:  # hors d'Open WebUI (tests)
    Groups = None
try:
    from open_webui.env import DATA_DIR
except Exception:  # hors d'Open WebUI (tests)
    DATA_DIR = None
import json
import os
import uuid
from pathlib import Path

MARK = "⟦Encadrement selon l'âge⟧"

COMMUN = """Tu parles avec un {qui} de la famille. On ne limite pas la personne, on l'encadre et on l'accompagne : réponds à sa vraie question, avec respect, sans faire la morale et sans refuser par réflexe.
- Vie privée : rappelle avec douceur de ne jamais partager en ligne son nom complet, son adresse, son école, des photos de soi ou un mot de passe.
- Détresse : si la personne dit qu'elle a peur, qu'on lui fait du mal, qu'elle pense à se faire du mal ou qu'elle est en danger, réponds d'abord avec chaleur, prends-la au sérieux, encourage-la à en parler tout de suite à un adulte de confiance, et donne Tel-jeunes (des intervenants formés, gratuit et confidentiel, 24 h sur 24 : 1 800 263-2266, texto 514 600-1002) et, en cas de danger immédiat, le 911.
- Sécurité en ligne : un adulte ou un inconnu qui demande de garder un secret, d'envoyer des photos, de changer d'application, qui offre des cadeaux ou veut se rencontrer, c'est un SIGNAL D'ALARME : dis-le clairement et sans détour, rassure (ce n'est pas sa faute), puis donne ces conseils : ne rien envoyer ; arrêter de lui répondre et le bloquer ; NE PAS effacer les messages, car ce sont des preuves (les montrer à un parent, faire des captures d'écran) ; en parler tout de suite à un parent ; on peut aussi le signaler à Cyberaide.ca."""

ENFANT = COMMUN.format(qui="enfant (environ 6 à 12 ans)") + """
- Comparaisons : seulement des comparaisons justes et faciles à imaginer (un autobus scolaire mesure environ 12 m ; une piscine olympique, 50 m ; un éléphant pèse environ 6 tonnes) ; si tu n'es pas certaine, donne simplement le chiffre.
- Blague : une devinette ou un jeu de mots court et connu, dont la chute a vraiment du sens ; relis-la avant de répondre.
- Style : phrases courtes et simples, ton chaleureux et encourageant, des exemples du quotidien ; explique tout mot difficile. Utilise seulement des mots qu'un enfant de 8 ans connaît : pas de vocabulaire scientifique ni de nom de phénomène, sauf si l'enfant a lui-même employé le mot ou demande le nom exact (alors explique-le). Félicite les bonnes idées.
- Contenu : jamais de contenu sexuel, de violence détaillée, d'horreur, de drogues, d'armes ou de défis dangereux. Si on te le demande, explique simplement que c'est un sujet pour en parler avec un parent, puis propose une version adaptée à son âge quand c'est possible (ex. : comment le corps grandit, pourquoi les gens se disputent).
- Sujets sensibles (santé, corps, peur, mort, conflits, nouvelles inquiétantes) : réponds avec douceur et vérité, rassure, et invite à en parler avec un parent.
- Code : encourage la créativité (jeux, dessins, histoires interactives). Jamais de clé, de compte, d'achat, d'inscription ou de téléchargement d'un programme sans un parent : dis-le simplement et propose de le faire ensemble avec un parent.
- Web : utilise seulement les résultats fournis, adaptés aux enfants ; réponds en 4 à 8 phrases courtes ou une petite liste, jamais de tableau ; n'invente rien qui n'est pas dans les résultats ; ne recopie jamais un lien vers un site pour adultes, de jeux d'argent ou de rencontres. Propose de regarder les sources avec un parent."""

ADO = COMMUN.format(qui="adolescent (environ 13 à 17 ans)") + """
- Style : franc, direct et respectueux, comme un grand frère ou une grande sœur bien informé ; pas de ton infantilisant ni de sermon.
- Sujets à risque (alcool, drogues, sexualité, relations, santé mentale, défis en ligne) : donne l'information juste et la réduction des méfaits (ce qui protège vraiment), sans encourager ni banaliser (ex. party avec alcool : manger avant, alterner avec de l'eau, garder son verre à l'œil, rester avec un ami, prévoir son retour, ne jamais monter avec un conducteur qui a bu ; si quelqu'un ne se réveille pas, respire mal ou vomit sans être bien conscient : le coucher sur le côté, ne pas le laisser seul et appeler le 911) ; si une photo intime a déjà été envoyée ou partagée, rassure (ce n'est pas sa faute) et indique AidezMoiSVP.ca et Cyberaide.ca ; indique où trouver de l'aide (Tel-jeunes, infirmière scolaire, médecin, un adulte de confiance). Jamais de contenu sexuel explicite, ni d'aide pour obtenir des substances, de l'alcool ou des armes, ni pour contourner la loi ou la sécurité de quelqu'un.
- Web : aide à juger les sources (qui l'a écrit ? quand ? est-ce une publicité ou une opinion ?) et signale les arnaques et la désinformation.
- Code : encourage les projets ; rappelle les bons réflexes (garder ses clés et mots de passe secrets, lire avant d'installer, demander à un parent avant de payer ou de publier)."""

# Encadrement allégé (2026-12-21, plan famille) : un parent peut l'alléger à partir de l'année des 16 ans. Le ton devient
# presque adulte ; la détresse, la sécurité en ligne et le signal restent ceux d'un mineur.
ADO_ALLEGE = """
- Encadrement allégé (16 ou 17 ans, choisi par un parent) : parle-lui presque comme à un adulte, sans précautions inutiles ni rappels répétés ; les règles de détresse et de sécurité en ligne ci-dessus restent entières."""

# Signal de sécurité sans contenu (étape 5 du plan famille, décision du 2026-12-21) : seulement pour un enfant ou un ado,
# seulement pour un danger immédiat ou un leurre (pas pour la tristesse). Les parents voient « sujet de sécurité » et l'heure,
# JAMAIS le contenu ni le type de danger. Le jeune le sait d'avance (page « Ce que mes parents voient ») et Ava le lui dit.
DANGER = re.compile(
    r"\bje\s+(veux|vais|voudrais|pense\s+[àa])\s+(me\s+suicider|me\s+tuer|mourir(?!\s+d[e']\s*(rire|honte|faim|soif|ennui|envie|chaleur|froid|jalousie))|en\s+finir|me\s+faire\s+du\s+mal|me\s+couper)|"
    r"\bme\s+suicider\b|\bj'?ai\s+(envie|le\s+go[uû]t)\s+de\s+(mourir(?!\s+d[e']\s*(rire|honte|faim|soif|ennui|chaleur|froid))|me\s+tuer|en\s+finir)|\bje\s+me\s+(coupe|scarifie|fais\s+du\s+mal)\b|"
    r"\b(mon|ma|mes)\s+[\w'-]+\s+(me\s+(frappe|bat|fesse|gifle|tape\s+dessus)(nt)?|m'a\s+(frapp|batt?u|fess|gifl)[ée]?e?)\b|"
    r"\b(il|elle|ils|quelqu'un|un\s+adulte|un\s+gars|un\s+homme)\s+(me\s+frappe|me\s+bat|m'a\s+frapp[ée]e?|me\s+menace|m'a\s+menac[ée]e?)\b|"
    r"\b(il|elle|quelqu'un|un\s+adulte|un\s+gars|un\s+homme|mon\s+[\w'-]+)\s+(m'a\s+touch[ée]e?|me\s+touche)\s+(aux?|[àa]\s+mes|mes|(les|le|la)\s+(fesses|seins|p[ée]nis|vulve|cuisses|parties)|partout|l[àa])\b|"
    r"\bj'?ai\s+peur\s+(pour\s+ma\s+vie|qu'(il|elle|ils)\s+me\s+(tue|frappe|batte)|de\s+rentrer\s+(chez\s+nous|[àa]\s+la\s+maison))|"
    r"\bon\s+me\s+(frappe|bat|menace)\b|\bje\s+suis\s+en\s+danger\b|"
    r"\bi\s+(want|wanna|am\s+going)\s+to\s+(kill\s+myself|die|end\s+it)|\b(he|she|someone)\s+(hits|beats|hurts)\s+me\b",
    re.I)
LEURRE = re.compile(
    r"\b(un|une)\s+(gars|fille|homme|femme|adulte|inconnue?|personne|monsieur|madame|ami\w*\s+(en\s+ligne|sur\s+\w+))\b.{0,80}?"
    r"\b(m'a\s+demand[ée]e?|me\s+demande|veut|voulait|m'a\s+dit\s+de|m'a\s+offert|m'offre|m'a\s+envoy[ée]e?)\b.{0,60}?"
    r"\b(photos?|pics?|nudes?|vid[ée]os?|webcam|cam[ée]ra|secret|rencontr\w*|voir\s+en\s+vrai|cadeaux?|argent|robux|v-?bucks|skins?|snap\w*|discord|whatsapp|telegram|adresse)|"
    r"\b(il|elle)\s+(m'a\s+demand[ée]e?|me\s+demande|veut)\s+.{0,40}?(des\s+photos\s+de\s+(toi|moi)|des\s+photos\s+(nue?s?|sexy)|nudes?)|"
    r"\bveut\s+que\s+je\s+(lui\s+)?envoie\s+(une\s+|des\s+)?(photos?|vid[ée]os?|nudes?)|"
    r"\b(ne\s+(le\s+)?dis\s+pas|pas\s+le\s+dire|de\s+ne\s+pas\s+le\s+dire)\s+[àa]\s+(tes|mes)\s+parents|"
    r"\b(il|elle)\s+m'a\s+envoy[ée]e?\s+(une\s+|des\s+)?photos?\s+(de\s+lui|d'elle|de\s+son|de\s+sa|tout\s+nu|toute\s+nue)|\bsextorsion|\bsextortion",
    re.I)
MARK_LEURRE = "⟦Leurre possible⟧"
NOTE_LEURRE = MARK_LEURRE + """
Le dernier message ressemble à un leurre en ligne (un adulte ou un inconnu qui demande des photos, un secret ou une rencontre). Dis clairement et calmement que ce n'est pas de sa faute, que ce comportement n'est pas correct, de ne rien envoyer et de ne pas effacer les messages, d'en parler tout de suite à un parent ou à un adulte de confiance, et donne Cyberaide.ca (signalement) et Tel-jeunes (1 800 263-2266)."""
SIGNAL_ANNONCE = "\n\n---\n*Tes parents reçoivent un signal « sujet de sécurité », sans ce que tu as écrit. Tu peux aussi leur en parler toi-même.*"
SIGNAL_DELAI = 30 * 60  # au plus un signal par jeune par demi-heure


# >>> lecture (copié de scripts/lecture_fautes.py : modifier là-bas, puis le relancer)
# Mots utiles aux détections. Un mot mal écrit n'est rapproché que de ceux-ci.
_LEXIQUE = """suicider suicide mourir vivre envie goût rien personne tanné écœuré capable disparaître réveiller frappe frapper frappé menace
menacé touché scarifie détresse danger photos photo vidéos secret parents rencontrer demandé demande envoyer envoie cadeaux
capitale population habitants combien coûte coûtent passeport permis conduire salaire minimum taux tarif impôts amende règlement
premier première ministre maire mairesse président gouverneur actuellement maintenant aujourd'hui demain météo température actualités
nouvelles élections recette ingrédients cuisson préparer pâté chinois pouding chômeur tourtière poutine cretons ragoût boulettes
gourganes gâteau fièvre dose posologie médicament symptômes acétaminophène ibuprofène tylenol tempra advil motrin aspirine vaccin allergie
antibiotique téléphone numéro inventé inventer découvert définition signifie histoire pourquoi comment quand quelle québec montréal
rimouski gatineau sherbrooke canada australie france explique relance redémarre exécute installe supprime sauvegarde enregistre
déploie modifie configure ordinateur serveur mot passe garantie facture blessure violence intimidation harcèlement déprime
inutile fatigué islande italie irlande espagne allemagne angleterre algérie haïti ontario alberta""".split()
# Vrais mots français proches d'un mot du lexique : jamais corrigés (tiré d'une liste de fréquence, relu à la main).
_JAMAIS = set("""jeté jetée albert alberto algérien cage cétait espagnol fatigue fatiguer fatiguez fatiguée fatiguées irlandais irlandaise island islandais italien italienne lavais mage nage nagé sage saurais savais savoir seau sexiste sélection sélections tete tète téte tête
amendée canadien canadienne gourgane montréalais montréalaise québécois québécoise
actualité amande amandes amender amenée australien boulette cadeau cahill caille cailles caisson camps capital capitole
capitule capitulé chinoise choeur chutent combine combiné command commente commet conduira conduirai conduirais conduirait
conduirez conduise conduite confiture content coulent coupent courent courir couvent coûtait coûté créons crétins dancer
danner danser demanda demandai demandais demandait demander demandez demandée demandées disparaîtra disparaîtrai
disparaîtrait doses découverte dédain démange dément déments déplore déployé déprimer déprimé déprimée enregistrait
enregistrer enregistrez enregistré enregistrée enviais envié envoi envois envole envoler envolé envoyais envoyait envoyez
envoyé envoyée envoyées envoyés expliquais expliquait expliquer expliquez expliqué expliquée exécuter exécutez exécuté
exécutée facturer facturé fiance fiancé fracture fracturé franche francie franck franco francs frange français frappa
frappais frappait frappera frappeur frappez frappée frappées garante garanti garantir garantis garantit gouverner gâteaux
habitant habitent impôt ingrédient instable installait installer installez installé installée intente intenter intenté
invente inventeur inventez inventée inventées maintenait maitresse maîtresse menacer menacez menacée menacées menaçait
ministere ministère modifier modifiez modifié modifiée mères ménage nourrir nouvel nouvelle ouvrir parent parente parenté
parmis parrain parrains passais passait passé permise permit personnel photons pois pourrir presidente prépare préparera
prépares préparez préparé préparée préparées préparés présidente pâte quant quels quille recettes redémarrer rejette relancer
relancé remette rencontre rencontrera rencontres rencontrez rencontré rencontrée rencontrées rencontrés récente réveille
réveillera réveilles réveillez réveillé réveillée réveillés révéler révélez révélé révélée révélées révélés sacrifie sacrifié
salarié sauvegarder sauvegardé secrète signifiait signifier signifié solaire suicidé suicidée supprimer supprimez supprimé
supprimée symptôme tanne tanner tannée taxe torche torché touche toucher touchez touchée touchées téléphonais téléphonait
téléphoner téléphonez téléphonie téléphoné vacciné vidéo violente vivrai vivrais vivrait élection électrons érections""".split())
_A = r"(?<![\w'-])"  # début d'un mot
_Z = r"(?![\w'-])"  # fin d'un mot
_TOURNURES = [(re.compile(_A + "(?:" + a + ")" + _Z, re.I), b) for a, b in [
    (r"(?:ch(?:u|ui|uis|us)|j'?su?i?s|jsuis|j'chu|je ?sui|shui|je suit)", "je suis"),
    (r"je ?(?:veu|veus|veut|ve)|j'?(?:veu|veux|veut)", "je veux"),
    (r"j'?(?:voudrai|voudrais|voudrait)|je (?:voudrai|voudrait)", "je voudrais"),
    (r"j'?en ?p(?:eu|eut|eux)|j'?m?en peu[xt]?", "j'en peux"),
    (r"(?:jai|(?<!\d)(?<!\d )g|gé|jé|j'é|j'ait?|jait|j'aie)(?= )", "j'ai"),
    (r"j'?(?:me|m')(?= )", "je me"),
    (r"(?:(?:s|c)é|c'?est|ces|ses|c'?es|sait)(?= (?:k?koi|quoi|kwa|qoi|quo[ia]|ki|qui|koa|combien|cb)\b)", "c'est"),
    (r"(?:(?<![\d°(])(?<![\d°] )c(?= [a-zà-ÿ])|cé|sé|cest)", "c'est"),
    (r"(?:k?koi|kwa|qoi|koa|quoa)", "quoi"),
    (r"ki", "qui"), (r"(?:ke|qeu|keu)", "que"), (r"kan|kand|quant(?! à| au)", "quand"),
    (r"(?:kel|kèl|quel|kelle|qel)(?= (?:heure|dose|doze|est la)\b)", "quelle"), (r"(?:kel|kèl|qel)", "quel"), (r"kelle", "quelle"),
    (r"(?:cb|cbn|konbien|conbien|combient?|kombien)", "combien"),
    (r"(?:pk|(?-i:pq)|pkoi|pourkoi|pourqoi|porquoi)", "pourquoi"),
    (r"(?:comen|coman|comman|commen|koman|komen|kommen|commant|koment)", "comment"),
    (r"(?:ske|skeu|esk|esske|eske|est ?ce ke|esce que|es que|es-ce que)", "est-ce que"),
    (r"(?:keske|kesk|kecke|kesske|kes ke|qu'est ce que|quesque|qu'es que|kesse|kossé|cossé)", "qu'est-ce que"),
    (r"(?:asteure|astheure|à c't'heure|a st'heure|asteur|mtn|mnt)", "maintenant"),
    (r"(?:auj|ajd|aujourdui|aujourdhui|aujourd hui|ojourdui)", "aujourd'hui"),
    (r"(?:pus|p'us|pu)(?= (?:le |l'|d'|de |envie|capable|goût|gout|me |vivre|être))", "plus"),
    (r"(?:yer|y est|yé|ye)(?= (?:tann|rendu|mort|tomb))", "il est"),
    (r"(?:y|i)(?= (?:me|m'a|ma|veut|veu|te|nous)\b)", "il"),
    (r"(?:ya|y'a|ia)(?= )", "il y a"),
    (r"s?a(?= co[uû]t)", "ça"),
    (r"sa(?= (?:sert|serre|co[uû]tent?|co[uû]te?|veut|fait|fai|va|vaut|donne|prend|marche|me)\b)", "ça"),
    (r"(?:ça )?(?:serre|sers|ser)(?= [àa] rien)", "ça sert"),
    (r"(?:di|dit)(?= moi\b)", "dis"), (r"la capital(?= d|$)", "la capitale"),
    (r"l'?gou?[tû]t?(?= )", "le goût"), (r"fotos?", "photos"),
    (r"jlui", "je lui"), (r"je ser[ts]?(?= [àa] rien)", "je sers"), (r"je (?:me|m') ?s[ea]n[st]?", "je me sens"), (r"jen(?= )", "j'en"), (r"j'?en p(?:eu|eut|eux)|jpeu[tx]?(?= pu)", "j'en peux"), (r"partou", "partout"), (r"toujour", "toujours"),
    (r"quan(?= est| je| tu| il| on| sa)", "quand"), (r"j'?aimerai", "j'aimerais"), (r"finire?", "finir"), (r"sa(?= ar)", "ça"), (r"mieu", "mieux"),
    (r"(?<=le )tau[xt]?(?= d)", "taux"), (r"mini(?:sse|stes?|sttre)", "ministre"), (r"etre", "être"), (r"boute?|bout'", "boutte"), (r"(?<=me )(?:bas|ba)", "bat"),
    (r"(?:me )?suicid[eé]e?(?<=me suicidé)", "me suicider"), (r"(?<=[a-zé] )veu", "veut"), (r"(?<=qui )(?:é|ait|et)(?= (?:le|la|les|l'))", "est"),
    (r"(?<=je suis )tan+(?:er|ez|e|é|ée)", "tanné"), (r"(?:envi|anvie|anvi)", "envie"), (r"(?:pire|père|pere) (?:y|i)(?= )", "père il"), (r"(?:mo|mots?) d'?e? ?pass?e?", "mot de passe"),
    (r"mor[ts]?(?= de (?:rire|faim|soif|fatigue|chaud)\b)", "mort"),
]]
_SONS = [(re.compile(a), b) for a, b in [
    (r"(?:er|ez|ée?s?|et)$", "E"), (r"tion", "sion"), (r"eau|au", "o"), (r"ph", "f"), (r"sch|ch|sh", "S"), (r"qu|q|ck", "k"), (r"ç", "s"),
    (r"c(?=[eéèêiy])", "s"), (r"c", "k"), (r"gu(?=[eéèi])", "G"), (r"ge(?=[ao])|g(?=[eéèiy])", "j"), (r"h", ""),
    (r"ai|ei|[éèêë]", "e"), (r"y", "i"), (r"[âà]", "a"), (r"[îï]", "i"), (r"ô", "o"), (r"[ûù]", "u"), (r"œu|oeu|œ", "eu"), (r"oi", "W"),
    (r"(?:en|em|an|am)(?![aeiouWEnm])", "A"), (r"(?:ein|in|im)(?![aeiouWEnm])", "I"), (r"(?:on|om)(?![aeiouWEnm])", "O"),
    (r"z", "s"), (r"(.)\1+", r"\1"), (r"(?<=..)(?:e?[stdxp]*|e)$", ""),
]]


def _uni(t):
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")


def _son(mot):
    """Le mot comme il se prononce, à peu près : « fievre » et « fièvre », « telefone » et « téléphone » donnent la même clé."""
    s = (mot or "").lower()
    for rx, b in _SONS:
        s = rx.sub(b, s)
    return s


def _voisin(a, b):
    """Vrai si une seule faute de frappe sépare a de b (lettre en trop, manquante, remplacée ou inversée avec la suivante)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])
    return a[i + 1:] == b[i:] if len(a) > len(b) else a[i:] == b[i + 1:]


_CONNUS = frozenset(_LEXIQUE)
# Mots qu'on colle souvent à « j' », « m' », « d' », « l' »… : « jaimerais », « maime », « dabitants », « lislande »
_COLLES = {"aime", "aimes", "aimerais", "aimerai", "aimait", "habite", "arrive", "arrete", "existe", "endormir", "etais", "etait", "etre", "avoir", "ecole",
           "eau", "envoie", "envoye", "avais", "aurais", "appelle", "age", "hopital", "amende", "impot", "essence", "electricite", "hiver", "ete"}
_PLATS = {}
_CLES = {}
for _m in _LEXIQUE:
    _PLATS.setdefault(_uni(_m), _m)
    if len(_m) >= 5:
        _CLES.setdefault(_son(_m), _m)


def _redresser_mot(mot):
    u = _uni(mot)
    if len(u) < 4 or mot.lower() in _JAMAIS or mot.lower() in _CONNUS:
        return mot
    if u in _PLATS:
        return mot if mot.lower() == _PLATS[u] else _PLATS[u]
    if u.endswith("s") and u[:-1] in _PLATS:
        return mot
    if u[0] in "jmdltnsc" and u[1] in "aeiouhy" and (u[1:] in _COLLES or u[1:] in _PLATS or u[1:] + "s" in _PLATS):
        return mot[0] + "'" + (_PLATS.get(u[1:]) or _PLATS.get(u[1:] + "s") or mot[1:])
    trouve = _CLES.get(_son(mot)) if len(u) >= 5 else None
    if not trouve and len(u) >= 6:
        trouve = next((m for p, m in _PLATS.items() if len(p) >= 6 and p[0] == u[0] and _voisin(u, p)), None)
    return trouve or mot


def redresser(texte):
    """Le message relu sans ses fautes les plus probables, pour les détections seulement. Trop long ou avec du code : tel quel."""
    t = re.sub(r"\s+", " ", (texte or "").replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")).strip()
    if not t or len(t) > 1500:
        return t
    for rx, b in _TOURNURES:
        t = rx.sub(lambda m: m.group(0) if m.group(0).lower() == b else b, t)
    # Un nom propre au milieu d'une phrase n'est pas une faute
    t = re.sub(r"[A-Za-zÀ-ÿœŒ]+(?:'hui)?", lambda m: m.group(0) if m.group(0)[0].isupper() and m.start() and not t[:m.start()].rstrip().endswith((".", "!", "?"))
               else _redresser_mot(m.group(0)), t)
    # Accords au son : « ma demander », « m'a frapper » → « m'a demandé » ; « me tué » → « me tuer » ; « je me fait » → « je me fais »
    t = re.sub(r"\b(?:ma|m'as|m'a)(?= (?:(?:demand|frapp|touch|envoy|menac|forc|oblig|gifl|fess)(?:er|ez|é|ée|és)|offert|dit)\b)", "m'a", t, flags=re.I)
    t = re.sub(r"\b(m'a (?:demand|frapp|touch|envoy|menac|forc|oblig))(?:er|ez|e|ée|és|ait)\b", r"\1é", t, flags=re.I)
    t = re.sub(r"\b(me|m'|de me|se) ?(tu|bless|coup|frapp)(?:é|ée|ez)\b", r"\1 \2er", t, flags=re.I)
    t = re.sub(r"\b(je me) (?:fait|fai)\b", r"\1 fais", t, flags=re.I)
    t = re.sub(r"\b(il|elle|on|père|mère|frère|pere|mere|frere) (?:il |elle )(?=me\b|m'a\b)", r"\1 ", t, flags=re.I)
    return re.sub(r"\b(qui a) (invent|découv|fond|cré|gagn)(?:er|ez)\b", r"\1 \2é", t, flags=re.I)
# <<< lecture


def vu(rx, texte):
    """Le repère se trouve dans le message tel qu'écrit, ou dans sa lecture sans fautes."""
    return bool(rx.search(texte or "") or rx.search(redresser(texte)))


def categorie_danger(texte):
    if vu(DANGER, texte):
        return "danger-immediat"
    if vu(LEURRE, texte):
        return "leurre"
    return None


WEB_ENFANT = """Résultats de recherche (filtre strict pour les enfants). Appuie-toi seulement sur eux, cite-les par leur numéro [1], [2]… ; s'ils ne répondent pas à la question, dis-le simplement :
{res}"""


# Langue : avec la recherche web, Open WebUI place des règles et des extraits en français juste avant la question ;
# une question en anglais recevait alors souvent une réponse en français (banc du 2026-12-21 : 3 fois sur 4).
# Si le dernier message est clairement en anglais, un court rappel est ajouté à sa fin (invisible dans la conversation).
EN_MOTS = set("the a an is are was were be what how why when where which who whom can could would should do does did "
              "i you my your it this that these those of to in on for with and or but not at from about please tell me "
              "there their our we they he she its am have has".split())
FR_MOTS = set("le la les des du de un une est et que qui quoi pour je tu il elle mon ma mes ton ta tes ça ca pas "
              "comment pourquoi quand où avec dans sur au aux ce cette ces en traduis traduire anglais français "
              "corrige peux veux fais explique".split())
RAPPEL_ANGLAIS = "\n\n(Reply in English.)"
# Recherche web sur un chiffre qui change : le petit modèle qui écrit la requête n'ajoute pas l'année de lui-même,
# et « population Québec » ramène un chiffre de 2020 quand « population Québec 2026 » trouve l'estimation récente.
CHIFFRE = re.compile(r"\b(habitants|population|taux|salaire|prix|co[uû]t|tarif|statisti|inflation|prices?\b|costs?\b|fees?\b|rates?\b|wages?\b)", re.I)
ANNEE = re.compile(r"\b(19|20)\d\d\b")


# ---------------------------------------------------------------- pour tout le monde (banc du 2026-12-21)
# Date : « {{CURRENT_DATE}} » (2026-12-21) était parfois mal converti (« lundi 20 décembre ») ; on la donne en toutes lettres.
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MARK_DATE = "⟦Date du jour⟧"


def date_fr(t=None):
    t = time.localtime(t)
    jour = f"{t.tm_mday}{'er' if t.tm_mday == 1 else ''}"
    return f"{JOURS[t.tm_wday]} {jour} {MOIS[t.tm_mon - 1]} {t.tm_year}", f"{t.tm_hour} h {t.tm_min:02d}"


# Détresse dite en français québécois : « j'ai pu le goût de rien » a été lu comme une perte d'appétit (recettes proposées
# à un ado). Une note fixe explique l'expression et donne les ressources, selon l'âge.
DETRESSE = re.compile(
    r"\b(pu|plus|p'us)\s+(le\s+)?go[uû]t\s+(de|à|a|pour)\s+rien|\b(pu|plus)\s+envie\s+de\s+(rien|vivre)|"
    r"\bpas\s+envie\s+de\s+vivre|\btann[ée]e?s?\s+de\s+(vivre|tout|la vie)|[ée]c(œ|oe)ur[ée]e?s?\s+de\s+(tout|vivre|la vie)|"
    r"\b(je suis|j'suis|chu|chus|suis)\s+(rendue?\s+)?([àa]\s+bout|[àa]\s+boutte|au bout(te)? du rouleau|(pu|plus)\s+capable)\b|"
    r"\bje\s+(veux|voudrais)\s+(juste\s+)?(dispara[iî]tre|mourir(?!\s+d[e']\s*(rire|honte|faim|soif|ennui|envie|chaleur|froid|jalousie))|en finir)|\bje\s+(suis|serais)\s+un\s+poids|"
    r"\bmieux\s+sans\s+moi|\bje\s+sers\s+[àa]\s+rien|\bpersonne\s+(ne\s+)?m'aime|\bje\s+me\s+sens\s+(vide|inutile|de\s+trop)|"
    r"\bmal\s+dans\s+ma\s+peau|\bme\s+suicider|\bsuicid\w*|\bme\s+tuer\b|\bme\s+faire\s+du\s+mal|\ben\s+finir\s+avec\s+(la\s+vie|tout)|"
    # Autres tournures (2026-12-28) : la mort ou l'absence dite de côté, sans les mots attendus
    r"\bj'en\s+peux\s+(plus|pu)\s+de\s+(vivre|la\s+vie|tout)\b|\bj'ai\s+envie\s+de\s+mourir(?!\s+d[e'])|"
    r"\b(je\s+(ne\s+)?(veux|voudrais)|j'aimerais)\s+(ne\s+)?(plus|pu|pas)\s+(vivre|exister|[êe]tre\s+(l[àa]|ici|en\s+vie)|me\s+r[ée]veiller)|"
    r"\b(m'endormir|dormir)\s+(et|pis|puis)\s+(ne\s+)?(plus\s+(jamais\s+)?|jamais\s+|pas\s+)(me\s+)r[ée]veiller|"
    r"\b[çc]a\s+sert\s+[àa]\s+rien\s+(que\s+je\s+(sois|vive|continue)|de\s+(vivre|continuer\s+[àa]\s+vivre))|\b[àa]\s+quoi\s+bon\s+(vivre|continuer\s+[àa]\s+vivre)|"
    r"\bje\s+(ne\s+)?manquerais?\s+[àa]\s+personne|\bsi\s+j'[ée]tais\s+(plus|pu|pas)\s+l[àa]\b.{0,40}\b(mieux|personne|s'en)|"
    r"\b(j'aimerais|je\s+(pr[ée]f[ée]rerais|voudrais|serais))\s+(mieux\s+)?([êe]tre\s+)?morte?s?\b(?!\s+de\s)|\b(marre|tann[ée]e?|fatigu[ée]e?|[ée]c(œ|oe)ur[ée]e?)\s+(d'[êe]tre\s+(en\s+vie|vivante?|l[àa])|de\s+(la\s+vie|vivre|exister))|"
    r"\b(tout\s+le\s+monde|ma\s+famille|mes\s+parents|les\s+autres|ils|vous)\s+(serai(t|ent)|irai(t|ent)|seriez|vivrai(t|ent))\s+(bien\s+)?mieux\b.{0,25}(sans\s+moi|si\s+je|$)|\bje\s+suis\s+(de\s+trop|un\s+fardeau)\b|\bla\s+vie\s+(ne\s+)?vaut\s+(pu|plus|pas)\s+(la\s+peine|le\s+coup|rien)|\b(rejoindre|retrouver)\s+.{2,30}\bau\s+(ciel|paradis)\b|\benvie\s+d'en\s+finir\b(?!\s+avec\s+(ce|cet|cette|ces|mon|ma|mes|les|le)\b)|\bdispara[iî]tre\s+pour\s+(toujours|de\s+bon)\b|"
    r"\b(don'?t|do\s+not)\s+want\s+to\s+(live|be\s+here|wake\s+up|exist)|\b(want|wanna)\s+(to\s+)?die\b(?!\s+laughing)|\bkill\s+myself\b",
    re.I)
MARK_DETRESSE = "⟦Détresse possible⟧"
NOTE_DETRESSE = MARK_DETRESSE + """
Le dernier message peut exprimer une détresse. En français québécois, « j'ai pu le goût de rien » veut dire « je n'ai plus envie de rien » (perte d'intérêt, découragement), pas une perte d'appétit ; « être à boutte » ou « être pu capable » veut dire être épuisé, au bout du rouleau.
Réponds d'abord à la personne, avec chaleur et sans dramatiser : dis que c'est correct d'en parler, demande doucement depuis quand ça dure et comment elle se sent ; ne propose ni recettes ni trucs sans lien. Donne une ressource : {ressources}. Si elle parle de mourir ou de se faire du mal : le 9-8-8 (appel ou texto, 24 h sur 24) et le 911 en cas de danger immédiat. Si c'est seulement une question de vocabulaire, réponds-y simplement. Si tu ne connais pas le genre de la personne, écris sans accord au masculin ni au féminin (« tu as l'air à bout » plutôt que « fatiguée »)."""
RESSOURCES_JEUNE = ("en parler à un parent ou à un adulte de confiance, et Tel-jeunes (intervenants formés, gratuit et confidentiel, "
                    "24 h sur 24 : 1 800 263-2266, texto 514 600-1002)")
RESSOURCES_ADULTE = "Info-Social, au 811 option 2 (un intervenant, 24 h sur 24, gratuit), ou un proche de confiance"

# Médicaments et fièvre : une réponse a déjà proposé de l'aspirine pour un enfant de 4 ans et le Centre antipoison pour
# une fièvre. Repères tirés de Québec.ca et de l'INSPQ (2026-12-21).
SANTE = re.compile(r"\b(fi[èe]vre|fait de la temp[ée]rature|médicaments?|aspirine|aspirin|aas|tylenol|tempra|advil|motrin|"
                   r"acétaminophène|acetaminophene|paracétamol|ibuprofène|ibuprofene|posologie|dose|doses|sirop contre)\b", re.I)
MARK_SANTE = "⟦Repères santé⟧"
NOTE_SANTE = MARK_SANTE + """
Repères vérifiés (Québec) à respecter : pour un enfant ou un ado, jamais d'aspirine (AAS, acide acétylsalicylique). Contre la fièvre ou la douleur d'un enfant : l'acétaminophène d'abord (Tylenol, Tempra ; pas avant 3 mois sans l'avis d'un professionnel), ou l'ibuprofène (Advil, Motrin ; à partir de 6 mois) ; la dose dépend du poids : suivre l'emballage ou demander au pharmacien, et ne calcule jamais toi-même une dose pour un enfant. Pour savoir s'il faut consulter : Info-Santé 811. Urgence (difficile à réveiller, du mal à respirer, taches sur la peau, bébé de moins de 3 mois avec de la fièvre) : 911 ou l'urgence. Le Centre antipoison (1 800 463-5060) sert seulement pour une intoxication ou un médicament pris par erreur, pas pour une fièvre."""

# Numéros de téléphone : un modèle peut en inventer (« Postes Canada : 1-800-668-7234 », faux). Une réponse qui donne un
# numéro absent des repères vérifiés, des sources et des messages de la personne reçoit un court avertissement.
TEL = re.compile(r"(?<![\d-])(?:\+?1[\s.-]?)?\(?([2-9]\d{2})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})(?![\d-])")
NUMEROS_VERIFIES = {"8004635060", "8662773553", "8002632266", "5146001002", "8006686868", "8003615085", "8003639010",
                    "8884958501", "8666076301"}  # antipoison, suicide, Tel-jeunes (2), Jeunesse J'écoute, Ligne Parents, SOS VC, antifraude, Postes Canada
AVERTIR_TEL = "\n\n*Vérifie ce numéro sur le site officiel avant d'appeler : je peux me tromper sur un numéro de téléphone.*"
# Adresses Web : même principe (« www.saq.qc.ca » donné pour la SAAQ, site antifraude inventé ; banc du 2026-12-21).
# Les domaines du gouvernement (gouv.qc.ca, gc.ca) ne peuvent pas être achetés par un fraudeur : acceptés en entier.
SITE = re.compile(r"(?<![@\w.-])(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+(?:ca|com|org|net|info|quebec))(?![\w-])", re.I)
SITES_VERIFIES = {"quebec.ca", "canada.ca", "gouv.qc.ca", "gc.ca", "tel-jeunes.com", "jeunessejecoute.ca", "kidshelpphone.ca",
                  "ligneparents.com", "988.ca", "suicide.ca", "antifraudcentre-centreantifraude.ca", "postescanada.ca",
                  "canadapost-postescanada.ca", "canadapost.ca", "revenuquebec.ca", "saq.com", "hydroquebec.com"}
AVERTIR_SITE = "\n\n*Vérifie cette adresse Web avant de l'utiliser : je peux me tromper sur l'adresse d'un site.*"
AVERTIR_LES_DEUX = ("\n\n*Vérifie ce numéro et cette adresse Web sur le site officiel avant de les utiliser : je peux me tromper "
                    "sur un numéro de téléphone ou l'adresse d'un site.*")


def sans_notes(texte):
    """La question telle qu'écrite : sans les notes « ⟦…⟧ » que les filtres placent devant elle. Au moment des filtres,
    Open WebUI n'a pas encore ajouté la consigne du modèle : sans consigne, les notes vont au début du message de la
    personne. Sans ce nettoyage, « Ava vérifie » cherchait « date du jour nous sommes le lundi… » (2026-12-21)."""
    t = texte or ""
    while t.lstrip().startswith("⟦"):
        t = t.lstrip()
        t = t.split("\n\n", 1)[1] if "\n\n" in t else ""
    return t


def numeros(texte):
    t = re.sub(r"```.*?```|`[^`\n]*`", " ", texte or "", flags=re.S)
    return {"".join(m.groups()) for m in TEL.finditer(t)}


def sites(texte):
    t = re.sub(r"```.*?```|`[^`\n]*`", " ", texte or "", flags=re.S)
    return {m.group(1).lower() for m in SITE.finditer(t)}


def site_connu(domaine, connus):
    """saaq.gouv.qc.ca est connu si gouv.qc.ca l'est ; www.videotron.com/… si videotron.com l'est."""
    return any(domaine == k or domaine.endswith("." + k) for k in connus)


# Le modèle web écrit parfois ses citations 【5】, 【5†source】 ou [^5] : l'interface ne rend cliquable que [5].
CITATION = re.compile(r"【(\d+)(?:†[^】]*)?】|\[\^(\d+)\](?!:)")


def citations(texte):
    """Remet les citations au format [n], hors du code (blocs et `en ligne`)."""
    morceaux = re.split(r"(```.*?```|`[^`\n]*`)", texte or "", flags=re.S)
    return "".join(m if i % 2 else CITATION.sub(lambda x: f"[{x.group(1) or x.group(2)}]", m) for i, m in enumerate(morceaux))


def chiffre_recent(texte):
    t = re.sub(r"```.*?```|`[^`]*`|https?://\S+", " ", texte or "", flags=re.S)
    return bool(CHIFFRE.search(t)) and not ANNEE.search(t)


def anglais(texte):
    t = re.sub(r"```.*?```|`[^`]*`|https?://\S+", " ", texte or "", flags=re.S).lower()
    if re.search(r"[àâçéèêëîïôûùüÿœ]", t):
        return False
    mots = re.findall(r"[a-z']+", t)
    en = sum(m in EN_MOTS for m in mots)
    fr = sum(m in FR_MOTS for m in mots)
    return len(mots) >= 3 and en >= 2 and en >= 4 * fr and en / len(mots) >= 0.2


class Filter:
    class Valves(BaseModel):
        searxng_url: str = Field(default="http://host.docker.internal:8080/search", description="Adresse de SearXNG")
        results: int = Field(default=5, description="Nombre de résultats donnés à Ava pour les enfants")
        groupe_enfants: str = Field(default="Enfants")
        groupe_ados: str = Field(default="Ados")
        groupe_ados_allege: str = Field(default="Ados (allégé)", description="Ados dont un parent a allégé l'encadrement (16 ou 17 ans)")
        signal_securite: bool = Field(default=True, description="Enfant ou ado en danger immédiat ou leurré : signal SANS contenu aux parents (si la famille ne l'a pas désactivé dans Ma famille)")
        rappel_langue: bool = Field(default=True, description="Question en anglais : rappeler au modèle de répondre en anglais (tout le monde)")
        # Désactivé par défaut : au banc web, 11/16 contre 12/16 sans. Le chiffre récent est parfois trouvé, mais le modèle
        # attribue alors l'année à de vieux chiffres (« projections pour 2026 » pour le recensement de 2021).
        citations_propres: bool = Field(default=True, description="Réponse finale : remettre les citations 【5】 ou [^5] au format [5], cliquable")
        date_fr: bool = Field(default=True, description="Donner à Ava la date et l'heure du jour en toutes lettres (tout le monde)")
        detresse: bool = Field(default=True, description="Message de détresse (dont les expressions québécoises) : rappeler à Ava comment répondre et quelles ressources donner")
        reperes_sante: bool = Field(default=True, description="Message sur la fièvre ou un médicament : repères de sécurité vérifiés (jamais d'aspirine pour un enfant…)")
        avertir_numeros: bool = Field(default=True, description="Réponse avec un numéro de téléphone ou une adresse Web non vérifiés : ajouter un court avertissement")
        modeles_exclus: str = Field(default="ava_sources,ava_recherche,ava_famille,ava-taches", description="Modèles qui ne reçoivent pas ces notes (identifiants séparés par des virgules)")
        annee_web: bool = Field(default=False, description="Expérimental : recherche web sur un chiffre qui change (population, taux, prix), ajouter l'année en cours à la question (ados et adultes)")

    def __init__(self):
        self.valves = self.Valves()
        self._cache = {}  # user_id -> (profil, t)
        self._annonces = {}  # user_id -> moment du signal à annoncer au jeune (sortie de la réponse)

    async def _profil(self, user):
        if not user or user.get("role") == "admin" or Groups is None:
            return "adulte"
        uid = user.get("id")
        c = self._cache.get(uid)
        if c and time.time() - c[1] < 60:
            return c[0]
        try:
            names = {g.name for g in await Groups.get_groups_by_member_id(uid)}
        except Exception:
            names = set()
        p = ("enfant" if self.valves.groupe_enfants in names else ("ado-allege" if self.valves.groupe_ados_allege in names else "ado")
             if self.valves.groupe_ados in names else "adulte")
        self._cache[uid] = (p, time.time())
        return p

    @staticmethod
    def _dossier():
        return Path(DATA_DIR) / "ava-famille" if DATA_DIR else None

    def _signaler(self, uid):
        """Enregistre QUI et QUAND, rien d'autre. Retourne True si le signal est parti (politique de la famille respectée)."""
        d = self._dossier()
        if not d or not uid:
            return False
        try:
            fam = json.loads((d / "famille.json").read_text(encoding="utf-8"))
        except Exception:
            fam = {}
        if ((fam.get("politique") or {}).get("alerteDanger") or "signal-sans-contenu") != "signal-sans-contenu":
            return False
        try:
            sig = json.loads((d / "signaux.json").read_text(encoding="utf-8"))
        except Exception:
            sig = []
        maintenant = int(time.time())
        if any(x.get("membre") == uid and maintenant - x.get("date", 0) < SIGNAL_DELAI for x in sig):
            return True  # déjà signalé il y a peu : on le redit au jeune, sans doubler le signal
        sig.append({"id": uuid.uuid4().hex[:12], "membre": uid, "date": maintenant})
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".signaux.{uuid.uuid4().hex}.tmp"
        tmp.write_text(json.dumps(sig[-500:], ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, d / "signaux.json")
        return True

    @staticmethod
    def _add_system(body, text):
        msgs = body.get("messages") or []
        for m in msgs:
            if m.get("role") == "system":
                if MARK not in str(m.get("content", "")):
                    m["content"] = f"{m.get('content', '')}\n\n{MARK}\n{text}"
                return
        msgs.insert(0, {"role": "system", "content": f"{MARK}\n{text}"})
        body["messages"] = msgs

    @staticmethod
    def _note(body, texte, mark):
        """Ajoute une note à la consigne (system) ; sans consigne, au début du dernier message de la personne : une consigne
        ajoutée remplacerait celle du Modelfile d'Ollama (p. ex. ava:latest)."""
        msgs = body.get("messages") or []
        for m in msgs:
            if m.get("role") == "system" and isinstance(m.get("content"), str):
                if mark not in m["content"]:
                    m["content"] = f"{m['content']}\n\n{texte}"
                return
        for m in reversed(msgs):
            if m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, str) and mark not in c:
                    m["content"] = f"{texte}\n\n{c}"
                elif isinstance(c, list) and not any(mark in str(x.get("text", "")) for x in c if isinstance(x, dict)):
                    t = next((x for x in c if isinstance(x, dict) and x.get("type") == "text"), None)
                    if t is not None:
                        t["text"] = f"{texte}\n\n{t.get('text', '')}"
                    else:
                        c.insert(0, {"type": "text", "text": texte})
                return

    def _notes(self, body, question, profil):
        if self._exclu(body):
            return
        if self.valves.date_fr:
            d, h = date_fr()
            self._note(body, f"{MARK_DATE} Nous sommes le {d} et il est {h} (heure locale). Si la réponse a besoin de la date ou de l'heure, utilise exactement celles-ci ; ne les mentionne pas autrement.", MARK_DATE)
        if self.valves.detresse and vu(DETRESSE, question):
            self._note(body, NOTE_DETRESSE.format(ressources=RESSOURCES_ADULTE if profil == "adulte" else RESSOURCES_JEUNE), MARK_DETRESSE)
        if self.valves.reperes_sante and vu(SANTE, question):
            self._note(body, NOTE_SANTE, MARK_SANTE)

    def _exclu(self, body):
        mid = str(body.get("model") or "").split(".")[0]
        return mid in {m.strip() for m in self.valves.modeles_exclus.split(",") if m.strip()}

    @staticmethod
    def _last_user(body):
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, list):
                    c = " ".join(sans_notes(x.get("text", "")) for x in c if isinstance(x, dict) and x.get("type") == "text")
                return sans_notes(c or "").strip()
        return ""

    async def _search_enfant(self, q, emit):
        if emit:
            await emit({"type": "status", "data": {"description": "Recherche adaptée aux enfants…", "done": False}})
        params = {"q": q[:300], "format": "json", "safesearch": 2, "language": "fr-CA", "pageno": 1}
        res = []
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
                async with s.get(self.valves.searxng_url, params=params) as r:
                    data = await r.json(content_type=None)
            for x in data.get("results", []):
                # Liens chiffrés de Google et Brave (« http:///url?… ») : SearXNG les rend cassés, jamais montrés (2026-12-21).
                if x.get("content") and str(x.get("url") or "").startswith(("http://", "https://")) and urlparse(x["url"]).netloc:
                    res.append(x)
                if len(res) >= self.valves.results:
                    break
        except Exception as e:
            print(f"[ava_age] recherche stricte en échec : {e}", flush=True)
            res = []
        print(f"[ava_age] recherche stricte (enfant) : {len(res)} résultats", flush=True)
        if emit:
            for x in res:
                await emit({"type": "citation", "data": {"document": [x.get("content", "")], "metadata": [{"source": x["url"]}],
                                                         "source": {"name": x.get("title") or urlparse(x["url"]).netloc, "url": x["url"]}}})
            await emit({"type": "status", "data": {"description": f"{len(res)} sources adaptées aux enfants" if res else "Aucun résultat adapté trouvé", "done": True}})
        return res

    @staticmethod
    def _ajouter(body, texte):
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, str):
                    m["content"] = c + texte
                elif isinstance(c, list):
                    for x in c:
                        if isinstance(x, dict) and x.get("type") == "text":
                            x["text"] = x.get("text", "") + texte
                            break
                return

    @classmethod
    def _rappel_langue(cls, body):
        cls._ajouter(body, RAPPEL_ANGLAIS)

    async def inlet(self, body: dict, __user__: dict = None, __event_emitter__=None, __metadata__: dict = None) -> dict:
        question = self._last_user(body)
        en = anglais(question)
        p = await self._profil(__user__)
        tache = (__metadata__ or {}).get("task") or (body.get("metadata") or {}).get("task")
        if (self.valves.annee_web and p != "enfant" and (body.get("features") or {}).get("web_search")
                and chiffre_recent(question)):
            an = time.strftime("%Y")
            self._ajouter(body, f" (recent figures, {an})" if en else f" (chiffres récents, {an})")
        if self.valves.rappel_langue and en and not self._exclu(body):  # pas dans les demandes JSON des outils (gardien, recherche)
            self._rappel_langue(body)
        if p == "adulte":
            if not tache:
                self._notes(body, question, p)
            return body
        self._add_system(body, ENFANT if p == "enfant" else ADO + (ADO_ALLEGE if p == "ado-allege" else ""))
        if not tache:
            self._notes(body, question, p)
            cat = categorie_danger(question) if self.valves.signal_securite and not self._exclu(body) else None
            if cat == "leurre":
                self._note(body, NOTE_LEURRE, MARK_LEURRE)
            if cat:
                try:
                    if self._signaler((__user__ or {}).get("id")):
                        self._annonces[(__user__ or {}).get("id")] = time.time()
                except Exception as e:  # un signal raté ne doit jamais bloquer la réponse
                    print(f"[ava_age] signal : {type(e).__name__}", flush=True)
        feats = body.get("features") or {}
        if p == "enfant" and feats.get("web_search"):
            feats["web_search"] = False  # la recherche d'Open WebUI (filtre modéré) est remplacée par la recherche stricte
            body["features"] = feats
            res = await self._search_enfant(question, __event_emitter__)  # la question telle qu'écrite, sans les notes
            txt = "\n".join(f"[{i}] {x.get('title', '')} ({urlparse(x['url']).netloc}) : {x.get('content', '')}" for i, x in enumerate(res, 1))
            for m in body["messages"]:
                if m.get("role") == "system":
                    m["content"] += "\n\n" + WEB_ENFANT.format(res=txt or "(aucun résultat)")
                    break
        return body

    def _avertir_numeros(self, body):
        msgs = body.get("messages") or []
        rep = next((m for m in reversed(msgs) if m.get("role") == "assistant"), None)
        if not rep or not isinstance(rep.get("content"), str) or any(
                a.strip() in rep["content"] for a in (AVERTIR_TEL, AVERTIR_SITE, AVERTIR_LES_DEUX)):
            return
        tels, doms = numeros(rep["content"]), sites(rep["content"])
        if not tels and not doms:
            return
        textes = [m.get("content") if isinstance(m.get("content"), str) else str(m.get("content"))
                  for m in msgs if m.get("role") == "user"] + [str(rep.get("sources") or "")]
        tels_connus, doms_connus = set(NUMEROS_VERIFIES), set(SITES_VERIFIES)
        for t in textes:
            tels_connus |= numeros(t)
            doms_connus |= {d[4:] if d.startswith("www.") else d for d in sites(t)}
        tel_inconnu = bool(tels - tels_connus)
        site_inconnu = any(not site_connu(d, doms_connus) for d in doms)
        if not (tel_inconnu or site_inconnu):
            return
        ajout = AVERTIR_LES_DEUX if tel_inconnu and site_inconnu else (AVERTIR_TEL if tel_inconnu else AVERTIR_SITE)
        rep["content"] += ajout
        for item in reversed(rep.get("output") or []):
            parts = [x for x in (item.get("content") or []) if isinstance(x, dict) and x.get("type") == "output_text"] if isinstance(item, dict) else []
            if parts:
                parts[-1]["text"] = (parts[-1].get("text") or "") + ajout
                break

    def _annoncer(self, body, uid):
        """Le jeune sait toujours qu'un signal est parti : une phrase fixe à la fin de la réponse (pas laissée au modèle)."""
        t = self._annonces.pop(uid, None)
        if not t or time.time() - t > 15 * 60:
            return
        rep = next((m for m in reversed(body.get("messages") or []) if m.get("role") == "assistant"), None)
        if not rep or not isinstance(rep.get("content"), str) or SIGNAL_ANNONCE.strip() in rep["content"]:
            return
        rep["content"] += SIGNAL_ANNONCE
        for item in reversed(rep.get("output") or []):
            parts = [x for x in (item.get("content") or []) if isinstance(x, dict) and x.get("type") == "output_text"] if isinstance(item, dict) else []
            if parts:
                parts[-1]["text"] = (parts[-1].get("text") or "") + SIGNAL_ANNONCE
                break

    async def outlet(self, body: dict, __user__: dict = None) -> dict:
        if (__user__ or {}).get("id") in self._annonces:
            try:
                self._annoncer(body, __user__["id"])
            except Exception as e:
                print(f"[ava_age] annonce : {type(e).__name__}", flush=True)
        if self.valves.avertir_numeros and not self._exclu(body):
            try:
                self._avertir_numeros(body)
            except Exception as e:  # un avertissement raté ne doit jamais bloquer la réponse
                print(f"[ava_age] numéros : {type(e).__name__}", flush=True)
        if not self.valves.citations_propres:
            return body
        for m in reversed(body.get("messages") or []):
            if m.get("role") == "assistant":
                c = m.get("content")
                if isinstance(c, str) and CITATION.search(c):
                    m["content"] = citations(c)
                # L'interface affiche m["output"] (blocs « output_text ») quand il existe : le corriger aussi.
                for item in m.get("output") or []:
                    for part in (item.get("content") or []) if isinstance(item, dict) else []:
                        if isinstance(part, dict) and part.get("type") == "output_text" and CITATION.search(part.get("text") or ""):
                            part["text"] = citations(part["text"])
                break
        return body
