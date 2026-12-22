"""
title: Ava – Famille
author: Ava
version: 1.0.1
description: Gardien de la famille d'Ava. Réglages par personne, années de naissance, co-parents (enfants et ados seulement), appareils, demandes des jeunes et signal de sécurité sans contenu. Valide chaque changement avec la politique familiale (copie fidèle de ui/famille/politique.js) avant de l'appliquer aux groupes d'Open WebUI.
"""

# Ava – Famille (étapes 2 à 5 du plan docs/FAMILLE-MEMBRES-APPAREILS.md, 2026-12-21).
#
# Pourquoi une fonction : un co-parent n'est pas administrateur d'Open WebUI. Il ne peut pas toucher aux groupes. Cette
# fonction, appelée par l'interface « Ma famille » avec la session de la personne, vérifie QUI demande (côté serveur, jamais
# d'après le navigateur), valide le changement avec la politique, puis l'applique avec les outils internes d'Open WebUI.
#
# Données (sur l'ordinateur de la maison, dans le volume de données d'Open WebUI) : <DATA_DIR>/ava-famille/
#   famille.json    membres (id Open WebUI, rôle, année de naissance, réglages), appareils, politique d'alerte, journal
#   signaux.json    signaux « sujet de sécurité » : QUI et QUAND seulement, jamais le contenu ni le sujet (écrit par ava_age)
#   demandes.json   demandes écrites par un enfant ou un ado à ses parents (son propre texte)
#   sauvegardes/    état des groupes et des permissions AVANT chaque migration, pour le retour en arrière
# Rien n'est lu des conversations. Personne ne lit les conversations d'un autre, pas même l'administrateur.
#
# Protocole : le dernier message est un objet JSON {"action": ..., ...}. Réponse : JSON {"ok": true|false, ...}.

import asyncio
import copy
import json
import os
import re
import time
import uuid
from functools import reduce
from pathlib import Path

from pydantic import BaseModel, Field

try:  # dans Open WebUI ; absent pendant les tests hors ligne
    from open_webui.env import DATA_DIR
    from open_webui.models.auths import Auths
    from open_webui.models.config import Config
    from open_webui.models.groups import GroupForm, Groups, GroupUpdateForm
    from open_webui.models.users import Users
    from open_webui.utils.access_control import fill_missing_permissions
    from open_webui.config import DEFAULT_USER_PERMISSIONS
except Exception:  # pragma: no cover
    DATA_DIR = Path(os.environ.get("AVA_FAMILLE_DATA", "/tmp"))
    Auths = Config = Groups = GroupForm = GroupUpdateForm = Users = None
    fill_missing_permissions = None
    DEFAULT_USER_PERMISSIONS = {}

# =====================================================================================================================
# Politique familiale : traduction FIDÈLE de ui/famille/politique.js (VERSION 2). Mêmes règles, mêmes messages.
# tests/famille/test_parite.py compare les deux sur des milliers de cas tirés au hasard : ne changer qu'avec le JS.
# =====================================================================================================================
VERSION_POLITIQUE = 2
ROLES = ["parent-admin", "parent", "adulte", "ado", "enfant"]
ADULTES = {"parent-admin", "parent", "adulte"}
MINEURS = {"ado", "enfant"}
FILTRES = ["strict", "modere", "standard"]
TYPES_APPAREIL = ["cellulaire", "tablette", "ordinateur", "tele", "autre"]
ALERTES = ["aucune", "signal-sans-contenu"]
CATEGORIES_DANGER = ["danger-immediat", "detresse", "leurre", "intimidation"]
AGE_ADO, AGE_ADULTE, AGE_MIN_COMPTE, AGE_ALLEGEMENT = 13, 18, 6, 16
DEFAUT_ALERTE = "signal-sans-contenu"
DEFAUTS = {
    "enfant": {"web": True, "memoire": False, "fichiers": False, "documents": False, "travail": False, "filtreWeb": "strict", "allege": False},
    "ado": {"web": True, "memoire": True, "fichiers": True, "documents": False, "travail": False, "filtreWeb": "modere", "allege": False},
    "adulte": {"web": True, "memoire": True, "fichiers": True, "documents": True, "travail": True, "filtreWeb": "standard", "allege": False},
}
BORNES = {
    "enfant": {"filtreWeb": ["strict"], "travail": [False], "documents": [False], "allege": [False]},
    "ado": {"filtreWeb": ["strict", "modere"]},
    "adulte": {"allege": [False]},
}
CLES_REGLAGES = ["allege", "web", "memoire", "fichiers", "documents", "travail", "filtreWeb"]
ACTIONS = ["voir-membres", "voir-reglages", "modifier-reglages", "changer-role", "suspendre", "reactiver", "ajouter-membre",
           "retirer-membre", "gerer-appareil", "revoquer-appareil", "voir-usage", "lire-conversations", "exporter-donnees", "gerer-technique",
           "demander-changement", "choisir-politique"]
PERM_OWUI = {"web": ["features", "web_search"], "memoire": ["features", "memories"], "fichiers": ["chat", "file_upload"], "documents": ["workspace", "knowledge"]}
GROUPE_ROLE = {"parent": "Co-parents", "adulte": "Famille", "ado": "Ados", "enfant": "Enfants"}
PREFIXE_PERSO = "Ava · réglages · "


def politique_alerte(f):
    return ((f or {}).get("politique") or {}).get("alerteDanger") or DEFAUT_ALERTE


def niveau(role):
    return role if role in MINEURS else "adulte"


def _entier(x):
    return isinstance(x, int) and not isinstance(x, bool)


def age(m, annee):
    if not m or not _entier(m.get("naissance")):
        return None
    return annee - m["naissance"]


def niveau_attendu(m, annee):
    a = age(m, annee)
    if a is None:
        return None
    return "adulte" if a >= AGE_ADULTE else "ado" if a >= AGE_ADO else "enfant"


def roles_permis_pour_age(a):
    if a is None:
        return ["parent", "adulte", "ado", "enfant"]
    out = []
    if a <= AGE_ADO:
        out.append("enfant")
    if AGE_ADO - 1 <= a < AGE_ADULTE:
        out.append("ado")
    if a >= AGE_ADULTE:
        out += ["adulte", "parent"]
    return out


def membre(f, id_):
    return next((m for m in (f.get("membres") or []) if m.get("id") == id_), None)


def appareil(f, id_):
    return next((x for x in (f.get("appareils") or []) if x.get("id") == id_), None)


def actifs(f):
    return [m for m in (f.get("membres") or []) if not m.get("suspendu")]


def admins(f):
    return [m for m in actifs(f) if m.get("role") == "parent-admin"]


def _js(v):  # rendu d'une valeur comme dans un texte JavaScript (`${v}`)
    return "null" if v is None else ("true" if v is True else "false" if v is False else str(v))


def reglages_effectifs(f, id_, annee):
    m = membre(f, id_)
    if not m:
        return None
    n = niveau(m.get("role"))
    base = DEFAUTS[n]
    voulu = {**base, **(m.get("reglages") or {})}
    bornes = dict(BORNES[n])
    eff, ajustements = {}, []
    for k in CLES_REGLAGES:
        v = voulu.get(k)
        if k == "allege" and n == "ado" and v:
            a = age(m, annee)
            if a is None or a < AGE_ALLEGEMENT:
                ajustements.append({"reglage": k, "demande": True, "applique": False, "raison": f"encadrement allégé seulement à partir de l'année de ses {AGE_ALLEGEMENT} ans"})
                v = False
            else:
                bornes = {**bornes, "filtreWeb": FILTRES}
        if k == "filtreWeb" and v not in FILTRES:
            v = base[k]
        if k != "filtreWeb":
            v = bool(v)
        if k in bornes and v not in bornes[k]:
            if k == "filtreWeb":
                proche = reduce(lambda b, x: x if FILTRES.index(x) <= FILTRES.index(v) and FILTRES.index(x) > FILTRES.index(b) else b, bornes[k], bornes[k][0])
            else:
                proche = bornes[k][0]
            ajustements.append({"reglage": k, "demande": v, "applique": proche, "raison": f"limite pour le profil {n}"})
            v = proche
        eff[k] = v
    if not eff["web"]:
        eff["filtreWeb"] = base["filtreWeb"]
    eff["encadrement"] = "ado-allege" if n == "ado" and eff["allege"] else n
    eff["ajustements"] = ajustements
    return eff


def peut_faire(f, acteur_id, action, cible_id=None, extra=None):
    def non(r):
        return {"ok": False, "raison": r}

    def oui(r):
        return {"ok": True, "raison": r}

    if action not in ACTIONS:
        return non("action inconnue")
    a = membre(f, acteur_id)
    if not a:
        return non("acteur inconnu")
    if a.get("suspendu"):
        return non("accès suspendu")
    soi = cible_id == acteur_id
    if action in ("lire-conversations", "exporter-donnees"):
        return oui("ses propres conversations") if soi else non("personne ne lit ni n'exporte les conversations d'un autre membre, pas même l'administrateur")
    if action == "voir-membres":
        return oui("tout le monde voit qui fait partie de la famille (noms et rôles seulement)")
    if action in ("gerer-technique", "choisir-politique"):
        return oui("administrateur") if a["role"] == "parent-admin" else non("réservé au parent administrateur")
    if action in ("gerer-appareil", "revoquer-appareil"):
        ap = appareil(f, cible_id)
        if not ap:
            return non("appareil inconnu")
        if a["role"] == "parent-admin":
            return oui("administrateur")
        if action == "revoquer-appareil" and ap.get("proprietaire") == acteur_id:
            return oui("son propre appareil (perdu ou volé)")
        if a["role"] == "parent":
            p = membre(f, ap["proprietaire"]) if ap.get("proprietaire") else None
            if not ap.get("proprietaire") or (p and p.get("role") in MINEURS):
                return oui("appareil partagé ou d'un enfant ou d'un ado")
            return non("appareil d'un autre adulte")
        return non("réservé aux parents")
    if action == "ajouter-membre":
        role = (extra or {}).get("role")
        if a["role"] == "parent-admin":
            return oui("administrateur")
        if a["role"] == "parent" and role in MINEURS:
            return oui("un parent peut ajouter un enfant ou un ado")
        return non("un parent ajoute seulement des enfants et des ados" if a["role"] == "parent" else "réservé aux parents")
    c = membre(f, cible_id)
    if not c:
        return non("membre inconnu")
    if action == "demander-changement":
        return oui("un enfant ou un ado peut demander un changement à ses parents") if soi and a["role"] in MINEURS else non("seulement pour soi, enfant ou ado")
    if action == "voir-reglages":
        if soi:
            return oui("chacun voit ses propres réglages (transparence)")
        if a["role"] == "parent-admin":
            return oui("administrateur")
        if a["role"] == "parent" and c["role"] in MINEURS:
            return oui("parent d'un enfant ou d'un ado")
        return non("réglages d'une autre personne")
    if action == "voir-usage":
        if soi:
            return oui("soi-même")
        if a["role"] == "parent-admin":
            return oui("administrateur")
        if a["role"] == "parent" and c["role"] in MINEURS:
            return oui("parent d'un enfant ou d'un ado")
        return non("usage d'une autre personne")
    if c["role"] == "parent-admin" and not soi and action != "voir-reglages":
        if a["role"] != "parent-admin":
            return non("personne ne gère le parent administrateur")
    if soi and action in ("suspendre", "retirer-membre", "changer-role"):
        if a["role"] == "parent-admin" and len(admins(f)) <= 1:
            return non("il faut toujours au moins un parent administrateur actif")
        if a["role"] != "parent-admin":
            return non("on ne change pas son propre rôle ni son accès")
    if a["role"] == "parent-admin":
        return oui("administrateur")
    if a["role"] == "parent":
        if c["role"] in MINEURS:
            return oui("parent d'un enfant ou d'un ado")
        return non("un parent ne gère pas un autre adulte")
    return non("réservé aux parents")


def _copie(f):
    return json.loads(json.dumps(f))


def _resultat(f, journal):
    return {"ok": True, "famille": f, "journal": journal}


def _refus(r):
    return {"ok": False, "raison": r}


def changer_role(f, acteur_id, cible_id, nouveau, annee):
    if nouveau not in ROLES:
        return _refus("rôle inconnu")
    p = peut_faire(f, acteur_id, "changer-role", cible_id)
    if not p["ok"]:
        return _refus(p["raison"])
    a, c = membre(f, acteur_id), membre(f, cible_id)
    ac = age(c, annee)
    if a["role"] == "parent" and nouveau not in MINEURS and not (nouveau == "adulte" and ac is not None and ac >= AGE_ADULTE):
        return _refus("un parent peut choisir Enfant ou Ado, et Adulte seulement à 18 ans")
    if nouveau == "parent-admin" and a["role"] != "parent-admin":
        return _refus("seul un administrateur nomme un administrateur")
    if c["role"] == "parent-admin" and nouveau != "parent-admin" and len([m for m in admins(f) if m["id"] != cible_id]) < 1:
        return _refus("il faut toujours au moins un parent administrateur actif")
    permis = roles_permis_pour_age(ac)
    if nouveau != "parent-admin" and nouveau not in permis:
        return _refus(f"le rôle {nouveau} ne convient pas à son âge ({_js(ac)} ans)")
    if nouveau == "parent-admin" and ac is not None and ac < AGE_ADULTE:
        return _refus("un administrateur doit être adulte")
    g = _copie(f)
    m = membre(g, cible_id)
    avant = m["role"]
    m["role"] = nouveau
    m["reglages"] = {}
    return _resultat(g, [{"type": "role", "par": acteur_id, "membre": cible_id, "avant": avant, "apres": nouveau, "informer": [cible_id]}])


def modifier_reglages(f, acteur_id, cible_id, changements, annee):
    p = peut_faire(f, acteur_id, "modifier-reglages", cible_id)
    if not p["ok"]:
        return _refus(p["raison"])
    for k in (changements or {}):
        if k not in CLES_REGLAGES:
            return _refus(f"réglage inconnu : {k}")
    g = _copie(f)
    m = membre(g, cible_id)
    m["reglages"] = {**(m.get("reglages") or {}), **(changements or {})}
    eff = reglages_effectifs(g, cible_id, annee)
    m["reglages"] = {k: eff[k] for k in CLES_REGLAGES}
    return _resultat(g, [{"type": "reglages", "par": acteur_id, "membre": cible_id, "changements": changements, "ajustements": eff["ajustements"], "informer": [cible_id]}])


def suspendre(f, acteur_id, cible_id, oui=True):
    p = peut_faire(f, acteur_id, "suspendre" if oui else "reactiver", cible_id)
    if not p["ok"]:
        return _refus(p["raison"])
    if oui and membre(f, cible_id)["role"] == "parent-admin" and len([m for m in admins(f) if m["id"] != cible_id]) < 1:
        return _refus("il faut toujours au moins un parent administrateur actif")
    g = _copie(f)
    membre(g, cible_id)["suspendu"] = bool(oui)
    return _resultat(g, [{"type": "suspension" if oui else "reactivation", "par": acteur_id, "membre": cible_id, "informer": [cible_id]}])


def ajouter_membre(f, acteur_id, nouveau, annee):
    p = peut_faire(f, acteur_id, "ajouter-membre", None, {"role": (nouveau or {}).get("role")})
    if not p["ok"]:
        return _refus(p["raison"])
    if not nouveau or not nouveau.get("id") or not nouveau.get("nom"):
        return _refus("nom et identifiant requis")
    if membre(f, nouveau["id"]):
        return _refus("identifiant déjà utilisé")
    if nouveau.get("role") not in ROLES:
        return _refus("rôle inconnu")
    a = age(nouveau, annee)
    if nouveau["role"] == "parent-admin" and a is not None and a < AGE_ADULTE:
        return _refus("un administrateur doit être adulte")
    if a is not None and a < AGE_MIN_COMPTE:
        return _refus(f"moins de {AGE_MIN_COMPTE} ans : Ava s'utilise avec un parent, sur son compte")
    if nouveau["role"] != "parent-admin" and nouveau["role"] not in roles_permis_pour_age(a):
        return _refus(f"le rôle {nouveau['role']} ne convient pas à son âge ({_js(a)} ans)")
    g = _copie(f)
    g["membres"].append({"id": nouveau["id"], "nom": nouveau["nom"], "role": nouveau["role"], "naissance": nouveau.get("naissance"), "reglages": {}, "suspendu": False})
    j = {"type": "ajout", "par": acteur_id, "membre": nouveau["id"], "informer": [nouveau["id"]]}
    if nouveau["role"] in MINEURS:
        j["montrer"] = "ce-que-mes-parents-voient"
    return _resultat(g, [j])


def choisir_politique(f, acteur_id, politique):
    p = peut_faire(f, acteur_id, "choisir-politique")
    if not p["ok"]:
        return _refus(p["raison"])
    voulue = (politique or {}).get("alerteDanger")
    if voulue not in ALERTES:
        return _refus("politique d'alerte inconnue")
    avant = politique_alerte(f)
    g = _copie(f)
    g["politique"] = {**(g.get("politique") or {}), "alerteDanger": voulue}
    if avant == voulue:
        return _resultat(g, [])
    mineurs = [m["id"] for m in actifs(g) if m["role"] in MINEURS]
    message = ("Nouveau : si tu es en danger, tes parents pourront recevoir un signal « sujet de sécurité », sans jamais voir ce que tu as écrit. Ava te le dira si ça arrive."
               if voulue == "signal-sans-contenu" else "Changement : tes parents ne recevront plus de signal de sécurité. Ava te donnera toujours les ressources d'aide.")
    return _resultat(g, [{"type": "politique", "par": acteur_id, "avant": avant, "apres": voulue, "informer": mineurs, "message": message, "montrer": "ce-que-mes-parents-voient"}])


def ajouter_appareil(f, acteur_id, ap):
    if not ap or not ap.get("id") or not ap.get("nom") or ap.get("type") not in TYPES_APPAREIL:
        return _refus("appareil incomplet")
    if appareil(f, ap["id"]):
        return _refus("identifiant déjà utilisé")
    a = membre(f, acteur_id)
    if not a or a.get("suspendu"):
        return _refus("acteur inconnu ou suspendu")
    prop = membre(f, ap["proprietaire"]) if ap.get("proprietaire") else None
    if ap.get("proprietaire") and not prop:
        return _refus("propriétaire inconnu")
    ok_soi = ap.get("proprietaire") == acteur_id
    ok_parent = a["role"] == "parent-admin" or (a["role"] == "parent" and (not ap.get("proprietaire") or prop["role"] in MINEURS))
    if not ok_soi and not ok_parent:
        return _refus("réservé aux parents (ou à son propre appareil)")
    membres = [ap["proprietaire"]] if ap.get("proprietaire") else list(ap.get("membres") or [])
    if not membres:
        return _refus("un appareil partagé doit nommer ses utilisateurs")
    if any(not membre(f, i) for i in membres):
        return _refus("membre inconnu dans la liste")
    g = _copie(f)
    g.setdefault("appareils", [])
    g["appareils"].append({"id": ap["id"], "nom": ap["nom"], "type": ap["type"], "proprietaire": ap.get("proprietaire") or None, "membres": membres, "nip": bool(ap.get("nip")), "revoque": False})
    return _resultat(g, [{"type": "appareil", "par": acteur_id, "appareil": ap["id"], "informer": membres}])


def revoquer_appareil(f, acteur_id, appareil_id):
    p = peut_faire(f, acteur_id, "revoquer-appareil", appareil_id)
    if not p["ok"]:
        return _refus(p["raison"])
    g = _copie(f)
    ap = appareil(g, appareil_id)
    ap["revoque"] = True
    return _resultat(g, [{"type": "revocation", "par": acteur_id, "appareil": appareil_id, "informer": ap["membres"]}])


def nip_requis(f, ap):
    return bool(ap.get("nip")) or (not ap.get("proprietaire") and any((membre(f, i) or {}).get("role") in MINEURS for i in (ap.get("membres") or [])))


def acces_appareil(f, appareil_id, membre_id):
    ap, m = appareil(f, appareil_id), membre(f, membre_id)
    if not ap:
        return {"ok": False, "raison": "appareil inconnu"}
    if ap.get("revoque"):
        return {"ok": False, "raison": "appareil révoqué"}
    if not m:
        return {"ok": False, "raison": "membre inconnu"}
    if m.get("suspendu"):
        return {"ok": False, "raison": "accès suspendu"}
    if membre_id not in ap["membres"]:
        return {"ok": False, "raison": "appareil personnel d'un autre membre" if ap.get("proprietaire") else "pas sur la liste de cet appareil partagé"}
    partage = not ap.get("proprietaire")
    return {"ok": True, "nip": nip_requis(f, ap), "retourProfilsMinutes": 10 if partage else None, "raison": "appareil partagé" if partage else "son appareil"}


def alerte_danger(f, membre_id, categorie):
    m = membre(f, membre_id)
    if not m or categorie not in CATEGORIES_DANGER:
        return None
    pol = politique_alerte(f)
    mineur = m["role"] in MINEURS
    signal = mineur and pol == "signal-sans-contenu" and categorie in ("danger-immediat", "leurre")
    return {"encouragerAParler": mineur,
            "ressources": ["Cyberaide.ca", "Tel-jeunes 1 800 263-2266"] if categorie == "leurre" else ["Tel-jeunes 1 800 263-2266", "9-8-8", "911 en cas de danger immédiat"],
            "alerteParents": signal, "contenuPartage": False, "informerMembre": signal,
            "messageAuMembre": "Tes parents reçoivent un signal « sujet de sécurité », sans le contenu de ta conversation." if signal else None}


def valider(f, annee):
    pb, ids = [], set()
    if not f or not isinstance(f.get("membres"), list):
        return [{"grave": True, "texte": "famille invalide"}]
    for m in f["membres"]:
        if m["id"] in ids:
            pb.append({"grave": True, "texte": f"identifiant en double : {m['id']}"})
        ids.add(m["id"])
        if m.get("role") not in ROLES:
            pb.append({"grave": True, "texte": f"{m['nom']} : rôle inconnu"})
        a = age(m, annee)
        if a is not None and a < AGE_MIN_COMPTE:
            pb.append({"grave": False, "texte": f"{m['nom']} a moins de {AGE_MIN_COMPTE} ans : un compte personnel n'est pas recommandé"})
        if m.get("role") in ADULTES and a is not None and a < AGE_ADULTE:
            pb.append({"grave": True, "texte": f"{m['nom']} ({a} ans) a un profil adulte"})
        e = reglages_effectifs(f, m["id"], annee)
        if e and e["ajustements"]:
            pb.append({"grave": False, "texte": f"{m['nom']} : {len(e['ajustements'])} réglage(s) hors limite, ramené(s) à la limite"})
    if not admins(f):
        pb.append({"grave": True, "texte": "aucun parent administrateur actif"})
    for ap in f.get("appareils") or []:
        if ap.get("proprietaire") and not membre(f, ap["proprietaire"]):
            pb.append({"grave": True, "texte": f"{ap['nom']} : propriétaire inconnu"})
        if any(not membre(f, i) for i in (ap.get("membres") or [])):
            pb.append({"grave": True, "texte": f"{ap['nom']} : membre inconnu dans la liste"})
        if not ap.get("nip") and nip_requis(f, ap):
            pb.append({"grave": False, "texte": f"{ap['nom']} : partagé avec un enfant ou un ado, le NIP par profil est exigé automatiquement"})
    pol = (f.get("politique") or {}).get("alerteDanger")
    if pol and pol not in ALERTES:
        pb.append({"grave": True, "texte": "politique d'alerte inconnue"})
    return pb


def groupe_perso(id_):
    return PREFIXE_PERSO + id_


def etat_voulu(f, annee):
    groupes = {n: {"perms": {}, "membres": []} for n in ["Famille", "Co-parents", "Ados", "Enfants", "Travail (ados)", "Ados (allégé)"]}
    for m in f["membres"]:
        if m["role"] == "parent-admin":
            continue
        e = reglages_effectifs(f, m["id"], annee)
        groupes["Famille"]["membres"].append(m["id"])
        if GROUPE_ROLE[m["role"]] != "Famille":
            groupes[GROUPE_ROLE[m["role"]]]["membres"].append(m["id"])
        if m["role"] == "ado" and e["travail"]:
            groupes["Travail (ados)"]["membres"].append(m["id"])
        if m["role"] == "ado" and e["allege"]:
            groupes["Ados (allégé)"]["membres"].append(m["id"])
        perms = {}
        for k, (s, p) in PERM_OWUI.items():
            if e[k]:
                perms.setdefault(s, {})[p] = True
        groupes[groupe_perso(m["id"])] = {"perms": perms, "membres": [m["id"]]}
    return {"defauts": {"features": {"web_search": False, "memories": False}, "chat": {"file_upload": False}, "workspace": {"knowledge": False}},
            "groupes": groupes, "suspendus": [m["id"] for m in f["membres"] if m.get("suspendu")]}


def _uniques(xs):
    vus, out = set(), []
    for x in xs:
        if x not in vus:
            vus.add(x)
            out.append(x)
    return out


def plan_owui(f, owui, annee):
    voulu, ops = etat_voulu(f, annee), []
    cles = list(PERM_OWUI.values())
    for s, p in cles:
        if bool((owui["defauts"].get(s) or {}).get(p)) != bool((voulu["defauts"].get(s) or {}).get(p)):
            ops.append({"op": "defaut", "section": s, "perm": p, "valeur": bool((voulu["defauts"].get(s) or {}).get(p))})
    for nom, g in voulu["groupes"].items():
        cur = owui["groupes"].get(nom)
        if not cur:
            ops.append({"op": "creer-groupe", "groupe": nom})
        for s, p in cles:
            v = bool((g["perms"].get(s) or {}).get(p))
            c = bool(cur and ((cur["perms"].get(s) or {}).get(p)))
            if v != c:
                ops.append({"op": "permission", "groupe": nom, "section": s, "perm": p, "valeur": v})
        avant, apres = _uniques(cur["membres"] if cur else []), _uniques(g["membres"])
        for i in apres:
            if i not in avant:
                ops.append({"op": "ajouter", "groupe": nom, "membre": i})
        for i in avant:
            if i not in apres:
                ops.append({"op": "retirer", "groupe": nom, "membre": i})
    for nom, cur in owui["groupes"].items():
        if nom not in voulu["groupes"] and nom.startswith(PREFIXE_PERSO):
            ops.append({"op": "supprimer-groupe", "groupe": nom, "membres": len(cur["membres"])})
    susp = _uniques(owui.get("suspendus") or [])
    for i in voulu["suspendus"]:
        if i not in susp:
            ops.append({"op": "suspendre", "membre": i})
    for i in susp:
        if i not in voulu["suspendus"]:
            ops.append({"op": "reactiver", "membre": i})
    return ops


def appliquer_plan_simule(owui, ops):
    o = _copie(owui)
    for x in ops:
        if x["op"] == "defaut":
            o["defauts"].setdefault(x["section"], {})[x["perm"]] = x["valeur"]
        elif x["op"] == "creer-groupe":
            o["groupes"][x["groupe"]] = {"perms": {}, "membres": []}
        elif x["op"] == "supprimer-groupe":
            o["groupes"].pop(x["groupe"], None)
        elif x["op"] == "permission":
            o["groupes"][x["groupe"]]["perms"].setdefault(x["section"], {})[x["perm"]] = x["valeur"]
        elif x["op"] == "ajouter":
            o["groupes"][x["groupe"]]["membres"].append(x["membre"])
        elif x["op"] == "retirer":
            o["groupes"][x["groupe"]]["membres"] = [i for i in o["groupes"][x["groupe"]]["membres"] if i != x["membre"]]
        elif x["op"] == "suspendre":
            o.setdefault("suspendus", []).append(x["membre"])
        elif x["op"] == "reactiver":
            o["suspendus"] = [i for i in (o.get("suspendus") or []) if i != x["membre"]]
    return o


def permission_owui(owui, membre_id, cle):
    s, p = PERM_OWUI[cle]
    if (owui["defauts"].get(s) or {}).get(p):
        return True
    return any(membre_id in g["membres"] and (g["perms"].get(s) or {}).get(p) for g in owui["groupes"].values())


# =====================================================================================================================
# Stockage (dossier de données d'Open WebUI, sur l'ordinateur de la maison)
# =====================================================================================================================
DOSSIER = Path(DATA_DIR) / "ava-famille"
VERROU = asyncio.Lock()
GROUPES_AVA = {"Travail (ados)", "Ados (allégé)"}  # créés par la migration s'ils n'existaient pas


def _lire(nom, defaut):
    try:
        return json.loads((DOSSIER / nom).read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(defaut)


def _ecrire(nom, data):
    cible = DOSSIER / nom  # nom peut contenir un sous-dossier (sauvegardes/<id>.json)
    cible.parent.mkdir(parents=True, exist_ok=True)
    tmp = cible.parent / f".{cible.name}.{uuid.uuid4().hex}.tmp"  # même dossier : os.replace reste atomique
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, cible)


def _annee():
    return time.localtime().tm_year


def _effectifs(f, annee):
    """Réglages effectifs gardés dans le fichier : ava_age, ava_recherche et ava_verif les lisent sans refaire le calcul."""
    for m in f["membres"]:
        e = reglages_effectifs(f, m["id"], annee) or {}
        m["effectifs"] = {k: v for k, v in e.items() if k != "ajustements"}
    return f


class Pipe:
    class Valves(BaseModel):
        priorite: int = Field(default=0)
        jours_signaux: int = Field(default=90, description="Signaux et demandes gardés ce nombre de jours, puis effacés.")

    def __init__(self):
        self.valves = self.Valves()

    # ---------------------------------------------------------------- Open WebUI : lecture
    async def _perms_defaut(self):
        cfg = copy.deepcopy(await Config.get("user.permissions") or {})
        return fill_missing_permissions(cfg, DEFAULT_USER_PERMISSIONS) if fill_missing_permissions else cfg

    async def _utilisateurs(self):
        r = await Users.get_users()
        us = r.get("users", r) if isinstance(r, dict) else r
        return [u if isinstance(u, dict) else u.model_dump() for u in us]

    async def _owui(self):
        cfg = await self._perms_defaut()
        groupes = {}
        for g in await Groups.get_all_groups():
            if g.name in groupes:
                continue
            ids = await Groups.get_group_user_ids_by_id(g.id)
            groupes[g.name] = {"id": g.id, "perms": g.permissions or {}, "membres": list(ids), "description": g.description or "", "data": g.data or {}}
        users = await self._utilisateurs()
        return {"defauts": cfg, "groupes": groupes, "suspendus": [u["id"] for u in users if u.get("role") == "pending"]}, users

    @staticmethod
    def _deduire(owui, users):
        """Famille telle qu'Open WebUI la montre (avant la migration) : rôle tiré des groupes, réglages = permissions actuelles."""
        noms = {n: set(g["membres"]) for n, g in owui["groupes"].items()}
        membres, hors = [], []
        for u in users:
            uid = u["id"]
            if u.get("role") == "admin":
                role = "parent-admin"
            else:
                role = next((r for n, r in (("Enfants", "enfant"), ("Ados", "ado"), ("Co-parents", "parent"), ("Famille", "adulte")) if uid in noms.get(n, set())), None)
            if not role:
                hors.append(uid)
                continue
            reg = {k: permission_owui(owui, uid, k) for k in PERM_OWUI}
            reg["travail"] = uid in noms.get("Travail (ados)", set())
            reg["allege"] = uid in noms.get("Ados (allégé)", set())
            membres.append({"id": uid, "nom": u.get("name") or "", "role": role, "naissance": None, "suspendu": u.get("role") == "pending",
                            "reglages": reg if role != "parent-admin" else {}})
        return {"version": 1, "migre": False, "membres": membres, "appareils": [], "politique": {}, "journal": []}, hors

    async def _famille(self):
        """La famille enregistrée (après la migration) ou déduite d'Open WebUI ; noms et comptes effacés tenus à jour."""
        owui, users = await self._owui()
        par_id = {u["id"]: u for u in users}
        f = _lire("famille.json", None)
        if not f or not f.get("migre"):
            ancien = f
            f, hors = self._deduire(owui, users)
            if ancien:  # après un retour en arrière : années de naissance, appareils et politique sont gardés
                nais = {m["id"]: m.get("naissance") for m in ancien.get("membres") or []}
                for m in f["membres"]:
                    if nais.get(m["id"]) is not None:
                        m["naissance"] = nais[m["id"]]
                f.update({k: ancien.get(k) or d for k, d in (("appareils", []), ("politique", {}), ("journal", []))})
        else:
            f["membres"] = [m for m in f["membres"] if m["id"] in par_id]  # compte effacé dans Open WebUI
            for m in f["membres"]:
                u = par_id[m["id"]]
                m["nom"] = u.get("name") or m.get("nom", "")
                if u.get("role") == "admin":
                    m["role"] = "parent-admin"
                m["suspendu"] = u.get("role") == "pending"  # suspension faite ailleurs (Administration) : on la respecte
            connus = {m["id"] for m in f["membres"]}
            hors = [u["id"] for u in users if u["id"] not in connus]
        for ap in f.get("appareils") or []:
            ap["membres"] = [i for i in ap.get("membres", []) if i in par_id]
        return f, owui, users, hors

    # ---------------------------------------------------------------- Open WebUI : écriture
    async def _appliquer(self, ops, acteur_id):
        """Applique les opérations du plan avec les outils internes d'Open WebUI (sessions rafraîchies par Open WebUI)."""
        cfg = None
        for x in ops:
            if x["op"] == "defaut":
                cfg = cfg or await self._perms_defaut()
                cfg.setdefault(x["section"], {})[x["perm"]] = x["valeur"]
        if cfg is not None:
            await Config.upsert({"user.permissions": cfg})
            try:
                from open_webui.socket.main import sio
                await sio.emit("events", {"data": {"type": "access:updated"}})
            except Exception:
                pass
        for x in ops:
            op = x["op"]
            if op == "creer-groupe":
                perso = x["groupe"].startswith(PREFIXE_PERSO)
                desc = "Réglages personnels d'un membre (géré par Ava : Ma famille)" if perso else "Géré par Ava : Ma famille"
                await Groups.insert_new_group(acteur_id, GroupForm(name=x["groupe"], description=desc, permissions={}))
            elif op == "permission":
                g = await Groups.get_group_by_name(x["groupe"])
                perms = copy.deepcopy(g.permissions or {})
                perms.setdefault(x["section"], {})[x["perm"]] = x["valeur"]
                await Groups.update_group_by_id(g.id, GroupUpdateForm(name=g.name, description=g.description or "", permissions=perms))
            elif op in ("ajouter", "retirer"):
                g = await Groups.get_group_by_name(x["groupe"])
                if op == "ajouter":
                    await Groups.add_users_to_group(g.id, [x["membre"]])
                else:
                    await Groups.remove_users_from_group(g.id, [x["membre"]])
            elif op == "supprimer-groupe":
                g = await Groups.get_group_by_name(x["groupe"])
                if g:
                    await Groups.delete_group_by_id(g.id)
            elif op in ("suspendre", "reactiver"):
                await Users.update_user_role_by_id(x["membre"], "pending" if op == "suspendre" else "user")

    async def _sauvegarder(self, f, owui, users, acteur_id, raison):
        sid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        data = {"id": sid, "date": int(time.time()), "par": acteur_id, "raison": raison, "user_permissions": owui["defauts"],
                "groupes": [{"id": g["id"], "name": n, "description": g["description"], "permissions": g["perms"], "membres": g["membres"]} for n, g in owui["groupes"].items()],
                "roles": {u["id"]: u.get("role") for u in users}, "famille": _lire("famille.json", None)}
        _ecrire(f"sauvegardes/{sid}.json", data)
        return sid

    async def _retour(self, sid):
        b = _lire(f"sauvegardes/{sid}.json", None)
        if not b:
            return {"ok": False, "raison": "sauvegarde introuvable"}
        await Config.upsert({"user.permissions": b["user_permissions"]})
        dans_b = {g["id"] for g in b["groupes"]}
        for g in await Groups.get_all_groups():
            if g.id not in dans_b and (g.name.startswith(PREFIXE_PERSO) or g.name in GROUPES_AVA):
                await Groups.delete_group_by_id(g.id)  # groupe créé par Ava après la sauvegarde
        for g in b["groupes"]:
            cur = await Groups.get_group_by_id(g["id"])
            if not cur:
                continue
            await Groups.update_group_by_id(g["id"], GroupUpdateForm(name=g["name"], description=g["description"], permissions=g["permissions"]))
            await Groups.set_group_user_ids_by_id(g["id"], g["membres"])
        for uid, role in (b.get("roles") or {}).items():
            u = await Users.get_user_by_id(uid)
            if u and u.role != role and role in ("user", "pending") and u.role in ("user", "pending"):
                await Users.update_user_role_by_id(uid, role)
        # La famille garde ce qui a été ajouté depuis (années de naissance, appareils) : seul l'état « migré » est retiré
        f = _lire("famille.json", None) or b.get("famille")
        if f:
            f["migre"] = False
            _ecrire("famille.json", f)
        try:
            from open_webui.socket.main import sio
            await sio.emit("events", {"data": {"type": "access:updated"}})
        except Exception:
            pass
        return {"ok": True}

    # ---------------------------------------------------------------- vues selon la personne
    def _vue_membre(self, m, users_par_id, complet):
        u = users_par_id.get(m["id"], {})
        v = {"id": m["id"], "nom": m.get("nom"), "role": m["role"], "suspendu": bool(m.get("suspendu"))}
        if complet:
            v.update({"email": u.get("email"), "naissance": m.get("naissance"), "reglages": m.get("reglages") or {},
                      "effectifs": m.get("effectifs"), "derniereVisite": u.get("last_active_at")})
        return v

    def _nettoyer(self, liste):
        limite = time.time() - self.valves.jours_signaux * 86400
        return [x for x in liste if x.get("date", 0) >= limite]

    async def _etat(self, moi, f, owui, users, hors, annee):
        par_id = {u["id"]: u for u in users}
        a = membre(f, moi["id"])
        admin = moi.get("role") == "admin"
        parent = bool(a and a["role"] == "parent" and not a.get("suspendu"))
        signaux = self._nettoyer(_lire("signaux.json", []))
        demandes = self._nettoyer(_lire("demandes.json", []))
        mineurs = {m["id"] for m in f["membres"] if m["role"] in MINEURS}

        def gere(mid):
            return admin or (parent and mid in mineurs) or mid == moi["id"]

        out = {"ok": True, "politiqueVersion": VERSION_POLITIQUE, "annee": annee, "moi": {"id": moi["id"], "admin": admin, "role": a["role"] if a else None},
               "migre": bool(f.get("migre")), "politique": f.get("politique") or {},
               "membres": [self._vue_membre(m, par_id, gere(m["id"])) for m in f["membres"]] if (admin or parent) else ([self._vue_membre(a, par_id, True)] if a else []),
               "appareils": [ap for ap in (f.get("appareils") or []) if admin or (parent and (not ap.get("proprietaire") or ap.get("proprietaire") in mineurs)) or moi["id"] in ap.get("membres", [])],
               "signaux": [s for s in signaux if gere(s["membre"])],
               "demandes": [d for d in demandes if gere(d["membre"])]}
        if admin:
            ops = plan_owui(f, {"defauts": owui["defauts"], "groupes": owui["groupes"], "suspendus": owui["suspendus"]}, annee)
            out.update({"hors": [self._vue_membre({"id": i, "nom": par_id[i].get("name"), "role": None}, par_id, True) | {"compte": par_id[i].get("role")} for i in hors],
                        "plan": ops, "problemes": valider(f, annee),
                        "sauvegardes": sorted([p.stem for p in (DOSSIER / "sauvegardes").glob("*.json")], reverse=True)[:10] if (DOSSIER / "sauvegardes").exists() else []})
        return out

    # ---------------------------------------------------------------- actions
    async def _enregistrer_et_appliquer(self, f, owui, moi_id, annee, journal):
        f["journal"] = (f.get("journal") or [])[-180:] + [{**{k: v for k, v in j.items() if k in ("type", "par", "membre", "appareil", "avant", "apres")}, "date": int(time.time())} for j in journal]
        f = _effectifs(f, annee)
        if f.get("migre"):
            ops = plan_owui(f, {"defauts": owui["defauts"], "groupes": owui["groupes"], "suspendus": owui["suspendus"]}, annee)
            await self._appliquer(ops, moi_id)
        _ecrire("famille.json", f)
        return f

    async def pipe(self, body: dict, __user__: dict = None) -> str:
        try:
            c = (body.get("messages") or [{}])[-1].get("content") or "{}"
            if isinstance(c, list):
                c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
            i = c.find('{"action"')
            # le premier objet JSON seulement : un filtre peut ajouter du texte après (ex. un rappel de langue)
            req = json.JSONDecoder().raw_decode(c[i if i >= 0 else 0:])[0]
            if not isinstance(req, dict):
                raise ValueError
        except Exception:
            return json.dumps({"ok": False, "raison": "demande illisible"}, ensure_ascii=False)
        if not __user__ or not __user__.get("id") or Groups is None:
            return json.dumps({"ok": False, "raison": "session requise"}, ensure_ascii=False)
        async with VERROU:
            try:
                out = await self._action(req, __user__)
            except Exception as e:  # jamais de trace interne vers le navigateur
                out = {"ok": False, "raison": "erreur du serveur : " + type(e).__name__}
        return json.dumps(out, ensure_ascii=False)

    async def _action(self, req, moi):
        annee = _annee()
        action = req.get("action")
        f, owui, users, hors = await self._famille()
        admin = moi.get("role") == "admin"
        if admin and not membre(f, moi["id"]):  # l'administrateur d'Open WebUI est toujours le parent administrateur
            f["membres"].insert(0, {"id": moi["id"], "nom": moi.get("name") or "", "role": "parent-admin", "naissance": None, "suspendu": False, "reglages": {}})
        if action == "etat":
            return await self._etat(moi, _effectifs(f, annee), owui, users, hors, annee)

        if action == "migrer":
            if not admin:
                return _refus("réservé au parent administrateur")
            if f.get("migre"):
                return _refus("déjà fait")
            pbs = [p for p in valider(f, annee) if p["grave"]]
            if pbs:
                return _refus("à régler d'abord : " + "; ".join(p["texte"] for p in pbs))
            sid = await self._sauvegarder(f, owui, users, moi["id"], "migration")
            f["migre"], f["migreLe"], f["sauvegardeMigration"] = True, int(time.time()), sid
            ops = plan_owui(_effectifs(f, annee), {"defauts": owui["defauts"], "groupes": owui["groupes"], "suspendus": owui["suspendus"]}, annee)
            try:
                await self._appliquer(ops, moi["id"])
            except Exception:
                await self._retour(sid)  # tout ou rien : on revient à l'état sauvegardé
                return _refus("la migration n'a pas pu se terminer ; tout a été remis comme avant")
            f["journal"] = (f.get("journal") or []) + [{"type": "migration", "par": moi["id"], "date": int(time.time())}]
            _ecrire("famille.json", f)
            owui2, _ = await self._owui()
            reste = plan_owui(f, owui2, annee)
            return {"ok": True, "operations": len(ops), "sauvegarde": sid, "reste": len(reste)}

        if action == "retour":
            if not admin:
                return _refus("réservé au parent administrateur")
            return await self._retour(str(req.get("sauvegarde") or f.get("sauvegardeMigration") or ""))

        if not f.get("migre"):
            return _refus("la famille n'est pas encore passée aux réglages par personne (Ma famille → Le plan de ta famille)")

        if action == "reparer":
            if not admin:
                return _refus("réservé au parent administrateur")
            f = await self._enregistrer_et_appliquer(f, owui, moi["id"], annee, [])
            return {"ok": True}

        r = None
        if action == "reglages":
            r = modifier_reglages(f, moi["id"], req.get("membre"), req.get("changements") or {}, annee)
        elif action == "role":
            nouveau = req.get("role")
            if nouveau == "parent-admin":
                return _refus("le rôle d'administrateur se change dans Administration → Utilisateurs")
            cible = membre(f, req.get("membre"))
            if not cible and admin:  # compte sans rôle familial : l'administrateur lui en donne un
                u = next((x for x in users if x["id"] == req.get("membre")), None)
                if not u or u.get("role") == "admin":
                    return _refus("membre inconnu")
                r = ajouter_membre(f, moi["id"], {"id": u["id"], "nom": u.get("name") or "", "role": nouveau, "naissance": None}, annee)
                if r["ok"] and u.get("role") == "pending":
                    membre(r["famille"], u["id"])["suspendu"] = True
            else:
                r = changer_role(f, moi["id"], req.get("membre"), nouveau, annee)
        elif action == "naissance":
            cible = membre(f, req.get("membre"))
            p = peut_faire(f, moi["id"], "modifier-reglages", req.get("membre"))
            if not cible or not p["ok"]:
                return _refus(p["raison"] if cible else "membre inconnu")
            an = req.get("annee")
            if an is not None and (not _entier(an) or an < annee - 110 or an > annee):
                return _refus("année de naissance invalide")
            g = _copie(f)
            membre(g, cible["id"])["naissance"] = an
            r = _resultat(g, [{"type": "naissance", "par": moi["id"], "membre": cible["id"]}])
        elif action == "suspendre":
            r = suspendre(f, moi["id"], req.get("membre"), bool(req.get("oui", True)))
        elif action == "politique":
            r = choisir_politique(f, moi["id"], {"alerteDanger": req.get("alerteDanger")})
        elif action == "ajouter":
            return await self._ajouter(req, f, owui, moi, annee)
        elif action == "appareil-ajouter":
            ap = dict(req.get("appareil") or {})
            ap["id"] = str(ap.get("id") or "")[:64]
            ap["nom"] = str(ap.get("nom") or "")[:60]
            r = ajouter_appareil(f, moi["id"], ap)
        elif action == "appareil-revoquer":
            r = revoquer_appareil(f, moi["id"], req.get("appareil"))
        elif action == "appareil-oublier":  # retirer de la liste un appareil déjà révoqué (mêmes droits que la révocation)
            ap = appareil(f, req.get("appareil"))
            if not ap or not ap.get("revoque"):
                return _refus("seul un appareil révoqué peut être retiré de la liste")
            p = peut_faire(f, moi["id"], "revoquer-appareil", ap["id"])
            if not p["ok"]:
                return _refus(p["raison"])
            g = _copie(f)
            g["appareils"] = [x for x in g["appareils"] if x["id"] != ap["id"]]
            r = _resultat(g, [{"type": "appareil-oublie", "par": moi["id"], "appareil": ap["id"]}])
        elif action == "appareil-verifier":
            return acces_appareil(f, req.get("appareil"), moi["id"])
        elif action == "appareil-etat":  # toute personne connectée sur l'appareil : est-il connu, révoqué, partagé ? (rien d'autre)
            ap = appareil(f, req.get("appareil"))
            return {"ok": True, "connu": bool(ap), "revoque": bool(ap and ap.get("revoque")), "partage": bool(ap and not ap.get("proprietaire")),
                    "nom": ap.get("nom") if ap else None, "membre": bool(ap and moi["id"] in ap.get("membres", []))}
        elif action == "demande":
            p = peut_faire(f, moi["id"], "demander-changement", moi["id"])
            texte = re.sub(r"\s+", " ", str(req.get("texte") or "")).strip()[:500]
            if not p["ok"]:
                return _refus(p["raison"])
            if not texte:
                return _refus("écris ta demande")
            ds = self._nettoyer(_lire("demandes.json", []))
            if len([d for d in ds if d["membre"] == moi["id"] and not d.get("fait")]) >= 5:
                return _refus("tu as déjà 5 demandes en attente : parles-en à tes parents")
            ds.append({"id": uuid.uuid4().hex[:12], "membre": moi["id"], "texte": texte, "date": int(time.time()), "fait": False})
            _ecrire("demandes.json", ds)
            return {"ok": True}
        elif action in ("demande-faite", "signal-vu"):
            fichier = "demandes.json" if action == "demande-faite" else "signaux.json"
            xs = self._nettoyer(_lire(fichier, []))
            ids = set(req.get("ids") or [req.get("id")])
            for x in xs:
                if x.get("id") in ids:
                    p = peut_faire(f, moi["id"], "voir-usage", x["membre"])
                    if not p["ok"] or x["membre"] == moi["id"]:
                        return _refus("réservé aux parents de ce membre")
                    if action == "demande-faite":
                        x["fait"] = True
                    else:
                        x["vuPar"] = sorted(set(x.get("vuPar") or []) | {moi["id"]})
            _ecrire(fichier, xs)
            return {"ok": True}
        else:
            return _refus("action inconnue")

        if not r["ok"]:
            return r
        nf = r["famille"]
        nf["migre"] = True
        await self._enregistrer_et_appliquer(nf, owui, moi["id"], annee, r["journal"])
        e = reglages_effectifs(nf, req.get("membre"), annee) if req.get("membre") else None
        return {"ok": True, "ajustements": (e or {}).get("ajustements", []), "journal": r["journal"]}

    async def _ajouter(self, req, f, owui, moi, annee):
        nom, email, mdp, role = str(req.get("nom") or "").strip()[:80], str(req.get("email") or "").strip().lower(), str(req.get("motDePasse") or ""), req.get("role")
        an = req.get("naissance")
        if an is not None and (not _entier(an) or an < annee - 110 or an > annee):
            return _refus("année de naissance invalide")
        essai = ajouter_membre(f, moi["id"], {"id": "nouveau", "nom": nom or "?", "role": role, "naissance": an}, annee)
        if not essai["ok"]:
            return essai
        if role == "parent-admin":
            return _refus("le rôle d'administrateur se change dans Administration → Utilisateurs")
        if not nom or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            return _refus("nom et courriel valide requis")
        if len(mdp) < 8:
            return _refus("mot de passe d'au moins 8 caractères")
        if await Users.get_user_by_email(email):
            return _refus("ce courriel a déjà un compte")
        from open_webui.utils.auth import get_password_hash
        u = await Auths.insert_new_auth(email, await get_password_hash(mdp), nom, "/user.png", "user")
        if not u:
            return _refus("le compte n'a pas été créé")
        r = ajouter_membre(f, moi["id"], {"id": u.id, "nom": nom, "role": role, "naissance": an}, annee)
        if not r["ok"]:
            return r
        owui2, _ = await self._owui()
        await self._enregistrer_et_appliquer(r["famille"], owui2, moi["id"], annee, r["journal"])
        return {"ok": True, "id": u.id, "journal": r["journal"]}
