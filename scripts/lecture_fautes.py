"""« Lecture » : redresse un message écrit au son, en abrégé ou avec des fautes, pour les détections d'Ava seulement.

Pourquoi (2026-12-28) : les filtres reconnaissent des mots exacts. « je veux mourir » était repéré, « je veu mourrir » non ;
« combien coûte un passeport » était vérifié, « combien sa coute un paseport » non. Le message lui-même n'est JAMAIS modifié :
le modèle et la personne voient toujours le texte d'origine. Aucun modèle, aucun réseau, rien de journalisé.

Un filtre d'Open WebUI tient dans un seul fichier : le bloc entre les deux repères est donc copié dans chacun.
Usage :
  python scripts/lecture_fautes.py              copie le bloc dans les filtres
  python scripts/lecture_fautes.py --verifier   vérifie que les copies sont identiques (tests)
"""
import re
import sys
import unicodedata
from pathlib import Path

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

FILTRES = [Path(__file__).resolve().parent / "filtres" / n for n in ("ava_age.py", "ava_verif.py")]
BLOC = re.compile(r"^# >>> lecture .*?^# <<< lecture$", re.S | re.M)


def main(verifier=False):
    bloc = BLOC.search(Path(__file__).read_text(encoding="utf-8")).group(0)
    differents = 0
    for f in FILTRES:
        avant = f.read_text(encoding="utf-8")
        if not BLOC.search(avant):
            sys.exit(f"repères « lecture » absents de {f}")
        apres = BLOC.sub(lambda _: bloc, avant, count=1)
        if apres != avant:
            differents += 1
            if not verifier:
                f.write_text(apres, encoding="utf-8", newline="\n")
        print(f"{f.name} : {'identique' if apres == avant else 'DIFFÉRENT' if verifier else 'mis à jour'}")
    return 1 if verifier and differents else 0


if __name__ == "__main__":
    sys.exit(main("--verifier" in sys.argv))
