"""Gardien de la famille (scripts/fonctions/ava_famille.py), côté serveur, contre un faux Open WebUI en mémoire.

Vérifie le stockage et les actions de bout en bout : état avant la migration, migration (sauvegarde puis plan appliqué,
plan vide ensuite), retour en arrière à l'identique, droits de chacun (co-parent limité aux jeunes, un jeune ne change
rien), bornes de l'âge, demandes et signaux, appareils (partagé, NIP, révocation), comptes créés, rien n'est perdu
après un retour (années de naissance, appareils). Aucun réseau, aucun Open WebUI réel.
Usage : python tests/famille/test_gardien.py
"""
import asyncio
import copy
import importlib.util
import json
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ava_famille", ROOT / "scripts" / "fonctions" / "ava_famille.py")
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)

ok_n = ko_n = 0


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + ("" if cond or not detail else f" ({detail})"))


# ------------------------------------------------------------------ faux Open WebUI
PERMS = {"workspace": {"knowledge": False, "models": False}, "chat": {"file_upload": False, "controls": False},
         "features": {"web_search": False, "memories": False, "notes": True}, "sharing": {"public_models": False}}


class Obj(types.SimpleNamespace):
    pass


class Monde:
    def __init__(self):
        self.config = {"user.permissions": copy.deepcopy(PERMS)}
        self.groupes = {}  # id -> Obj(id, name, description, permissions, data, membres)
        self.users = {}
        self.n = 0

    def groupe(self, nom, perms, membres):
        self.n += 1
        gid = f"g{self.n}"
        self.groupes[gid] = Obj(id=gid, name=nom, description="", permissions=copy.deepcopy(perms), data={}, membres=list(membres))
        return gid

    def instantane(self):
        return json.dumps({"c": self.config, "g": sorted((g.name, json.dumps(g.permissions, sort_keys=True), sorted(g.membres)) for g in self.groupes.values()),
                           "u": {i: u.role for i, u in self.users.items()}}, sort_keys=True)

    def perm(self, uid, sec, p):
        if (self.config["user.permissions"].get(sec) or {}).get(p):
            return True
        return any(uid in g.membres and ((g.permissions or {}).get(sec) or {}).get(p) for g in self.groupes.values())


M = None


class FConfig:
    @staticmethod
    async def get(k):
        return copy.deepcopy(M.config.get(k))

    @staticmethod
    async def upsert(d):
        M.config.update(copy.deepcopy(d))


class FGroups:
    @staticmethod
    async def get_all_groups():
        return list(M.groupes.values())

    @staticmethod
    async def get_group_user_ids_by_id(gid):
        return list(M.groupes[gid].membres)

    @staticmethod
    async def get_group_by_name(n):
        return next((g for g in M.groupes.values() if g.name == n), None)

    @staticmethod
    async def get_group_by_id(gid):
        return M.groupes.get(gid)

    @staticmethod
    async def insert_new_group(uid, form):
        M.groupe(form.name, form.permissions or {}, [])

    @staticmethod
    async def update_group_by_id(gid, form):
        g = M.groupes[gid]
        g.name, g.description, g.permissions = form.name, form.description, copy.deepcopy(form.permissions)

    @staticmethod
    async def add_users_to_group(gid, ids):
        M.groupes[gid].membres += [i for i in ids if i not in M.groupes[gid].membres]

    @staticmethod
    async def remove_users_from_group(gid, ids):
        M.groupes[gid].membres = [i for i in M.groupes[gid].membres if i not in ids]

    @staticmethod
    async def set_group_user_ids_by_id(gid, ids):
        M.groupes[gid].membres = list(ids)

    @staticmethod
    async def delete_group_by_id(gid):
        M.groupes.pop(gid, None)


class FUsers:
    @staticmethod
    async def get_users():
        return {"users": [{"id": u.id, "name": u.name, "role": u.role, "email": u.email, "last_active_at": 0} for u in M.users.values()]}

    @staticmethod
    async def get_user_by_id(uid):
        return M.users.get(uid)

    @staticmethod
    async def get_user_by_email(e):
        return next((u for u in M.users.values() if u.email == e), None)

    @staticmethod
    async def update_user_role_by_id(uid, role):
        M.users[uid].role = role


class FAuths:
    @staticmethod
    async def insert_new_auth(email, h, name, img, role):
        uid = "u" + str(len(M.users) + 1)
        M.users[uid] = Obj(id=uid, name=name, role=role, email=email)
        return M.users[uid]


class Form:
    def __init__(self, **kw):
        self.__dict__.update(kw)


async def _hash(p):
    return "h:" + p

sys.modules.setdefault("open_webui", types.ModuleType("open_webui"))
sys.modules.setdefault("open_webui.utils", types.ModuleType("open_webui.utils"))
_auth = types.ModuleType("open_webui.utils.auth")
_auth.get_password_hash = _hash
sys.modules["open_webui.utils.auth"] = _auth
F.Config, F.Groups, F.Users, F.Auths, F.GroupForm, F.GroupUpdateForm = FConfig, FGroups, FUsers, FAuths, Form, Form
F.fill_missing_permissions = lambda cfg, d: cfg
F.DOSSIER = Path(tempfile.mkdtemp()) / "ava-famille"


def nouveau_monde():
    global M
    M = Monde()
    fam = {"workspace": {"knowledge": True}, "chat": {"file_upload": True}, "features": {"web_search": True, "memories": True}}
    for uid, nom, role in (("adm", "Parent", "admin"), ("co", "Co", "user"), ("adu", "Adulte", "user"), ("ado", "Ado", "user"), ("enf", "Enfant", "user")):
        M.users[uid] = Obj(id=uid, name=nom, role=role, email=uid + "@maison.test")
    M.groupe("Famille", fam, ["co", "adu", "ado", "enf"])
    M.groupe("Co-parents", {}, ["co"])
    M.groupe("Ados", fam, ["ado"])
    M.groupe("Enfants", fam, ["enf"])
    for p in F.DOSSIER.glob("**/*.json") if F.DOSSIER.exists() else []:
        p.unlink()


P = F.Pipe()


def g(uid, action, **kw):
    u = M.users[uid]
    body = {"messages": [{"role": "user", "content": json.dumps({"action": action, **kw})}]}
    return json.loads(asyncio.run(P.pipe(body, {"id": u.id, "name": u.name, "role": u.role})))


# ------------------------------------------------------------------ 1. avant la migration
nouveau_monde()
avant = M.instantane()
e = g("adm", "etat")
ok("état : l'administrateur voit 5 membres et un plan", e["ok"] and len(e["membres"]) == 5 and len(e["plan"]) > 0 and not e["migre"])
ok("état : rôles déduits des groupes", {m["id"]: m["role"] for m in e["membres"]} == {"adm": "parent-admin", "co": "parent", "adu": "adulte", "ado": "ado", "enf": "enfant"})
eo = g("ado", "etat")
ok("état : un ado ne voit que lui-même", [m["id"] for m in eo["membres"]] == ["ado"] and "plan" not in eo)
ok("avant la migration : aucun changement possible", not g("adm", "reglages", membre="enf", changements={"web": False})["ok"])
ok("migration : refusée à un co-parent", not g("co", "migrer")["ok"] and M.instantane() == avant)
ok("migration : refusée à un ado", not g("ado", "migrer")["ok"])

# ------------------------------------------------------------------ 2. migration
r = g("adm", "migrer")
ok("migration : acceptée, plan vide ensuite", r.get("ok") and r.get("reste") == 0, r)
ok("migration : sauvegarde écrite", (F.DOSSIER / "sauvegardes" / f"{r.get('sauvegarde')}.json").exists())
ok("migration : chacun garde ses permissions (sauf la limite de l'âge)",
   all(M.perm(u, "features", "web_search") and M.perm(u, "features", "memories") and M.perm(u, "chat", "file_upload") for u in ("co", "adu", "ado", "enf")))
ok("migration : l'enfant perd « Ses documents » (limite de l'âge)", not M.perm("enf", "workspace", "knowledge") and M.perm("ado", "workspace", "knowledge"))
ok("migration : « Tout le monde » ne donne plus le web d'office", not M.config["user.permissions"]["features"]["web_search"])
ok("migration : une 2e fois est refusée", not g("adm", "migrer")["ok"])
ok("migration : plan stable (état)", g("adm", "etat")["plan"] == [])

# ------------------------------------------------------------------ 3. réglages par personne et droits
r = g("adm", "reglages", membre="enf", changements={"web": False})
ok("réglage : web retiré à l'enfant seulement", r["ok"] and not M.perm("enf", "features", "web_search") and M.perm("ado", "features", "web_search"))
r = g("adm", "reglages", membre="enf", changements={"documents": True})
ok("réglage : documents refusés à un enfant (borne de l'âge, ramené)", not M.perm("enf", "workspace", "knowledge"))
r = g("co", "reglages", membre="ado", changements={"memoire": False})
ok("co-parent : règle un ado", r["ok"] and not M.perm("ado", "features", "memories"))
ok("co-parent : ne règle pas un adulte", not g("co", "reglages", membre="adu", changements={"web": False})["ok"] and M.perm("adu", "features", "web_search"))
ok("co-parent : ne se donne rien de plus", not g("co", "role", membre="co", role="adulte")["ok"])
ok("ado : ne change pas ses propres réglages", not g("ado", "reglages", membre="ado", changements={"memoire": True})["ok"])
ok("ado : ne change pas ceux de l'enfant", not g("ado", "reglages", membre="enf", changements={"web": True})["ok"])
r = g("adm", "reglages", membre="ado", changements={"filtreWeb": "standard"})
ok("filtre : « au choix » refusé à un ado sans allègement (ramené)", r["ok"] and json.loads((F.DOSSIER / "famille.json").read_text())["membres"][3]["effectifs"]["filtreWeb"] in ("modere", "strict"))
ok("naissance : année invalide refusée", not g("adm", "naissance", membre="ado", annee=1700)["ok"])
ok("naissance : 16 ans enregistrés", g("adm", "naissance", membre="ado", annee=F._annee() - 16)["ok"])
r = g("adm", "reglages", membre="ado", changements={"allege": True, "filtreWeb": "standard"})
fam = json.loads((F.DOSSIER / "famille.json").read_text())
ea = next(m for m in fam["membres"] if m["id"] == "ado")["effectifs"]
ok("allègement : permis à 16 ans, filtre au choix", r["ok"] and ea["allege"] and ea["filtreWeb"] == "standard", ea)
ok("allègement : groupe « Ados (allégé) » appliqué", any(g_.name == "Ados (allégé)" and "ado" in g_.membres for g_ in M.groupes.values()))
ok("effectifs gardés pour les filtres (ava_age, ava_recherche)", all("effectifs" in m for m in fam["membres"]))

# ------------------------------------------------------------------ 4. demandes et signaux
ok("demande : un enfant écrit à ses parents", g("enf", "demande", texte="Je voudrais le web pour mes devoirs")["ok"])
ok("demande : vide refusée", not g("enf", "demande", texte="   ")["ok"])
d = g("co", "etat")["demandes"]
ok("demande : le co-parent la voit", len(d) == 1 and d[0]["membre"] == "enf")
ok("demande : l'adulte ne la voit pas", g("adu", "etat")["demandes"] == [])
ok("demande : l'enfant ne la marque pas réglée lui-même", not g("enf", "demande-faite", id=d[0]["id"])["ok"])
ok("demande : le co-parent la marque réglée", g("co", "demande-faite", id=d[0]["id"])["ok"] and g("adm", "etat")["demandes"][0]["fait"])
F._ecrire("signaux.json", [{"id": "s1", "membre": "ado", "date": int(__import__("time").time())}])
s = g("adm", "etat")["signaux"]
ok("signal : visible par les parents, sans contenu", len(s) == 1 and set(s[0]) == {"id", "membre", "date"})
ok("signal : marqué vu", g("adm", "signal-vu", id="s1")["ok"] and g("adm", "etat")["signaux"][0]["vuPar"] == ["adm"])
ok("politique : seul l'administrateur la change", not g("co", "politique", alerteDanger="aucune")["ok"] and g("adm", "politique", alerteDanger="aucune")["ok"])

# ------------------------------------------------------------------ 5. appareils
ap = {"id": "ap-1", "nom": "Tablette du salon", "type": "tablette", "membres": ["ado", "enf"], "nip": True}
ok("appareil : un ado n'enregistre pas un appareil partagé", not g("ado", "appareil-ajouter", appareil=ap)["ok"])
ok("appareil : le co-parent enregistre la tablette partagée", g("co", "appareil-ajouter", appareil=ap)["ok"])
v = g("enf", "appareil-verifier", appareil="ap-1")
ok("appareil : l'enfant y a accès, NIP requis", v["ok"] and v["nip"] and v["retourProfilsMinutes"] == 10, v)
ok("appareil : l'adulte n'est pas sur la liste", not g("adu", "appareil-verifier", appareil="ap-1")["ok"])
ok("appareil : son propre cellulaire", g("ado", "appareil-ajouter", appareil={"id": "ap-2", "nom": "Cell", "type": "cellulaire", "proprietaire": "ado"})["ok"])
ok("appareil : l'enfant ne révoque pas la tablette", not g("enf", "appareil-revoquer", appareil="ap-1")["ok"])
ok("appareil : le co-parent révoque la tablette", g("co", "appareil-revoquer", appareil="ap-1")["ok"])
ok("appareil : révoqué, l'accès est refusé", g("enf", "appareil-verifier", appareil="ap-1")["raison"] == "appareil révoqué")
ok("appareil : l'état dit « révoqué » à quiconque y est connecté", g("adu", "appareil-etat", appareil="ap-1")["revoque"])
ok("appareil : un appareil actif ne se retire pas de la liste", not g("adm", "appareil-oublier", appareil="ap-2")["ok"])
ok("appareil : l'enfant ne retire pas la tablette", not g("enf", "appareil-oublier", appareil="ap-1")["ok"])
ok("appareil : révoqué, retiré de la liste", g("co", "appareil-oublier", appareil="ap-1")["ok"] and [a["id"] for a in g("adm", "etat")["appareils"]] == ["ap-2"])

# ------------------------------------------------------------------ 6. comptes et rôles
r = g("co", "ajouter", nom="Bébé", email="bebe@maison.test", motDePasse="motdepasse1", role="enfant", naissance=F._annee() - 7)
ok("ajout : le co-parent crée un compte enfant", r["ok"] and M.perm(r["id"], "features", "web_search") is not None and any(m["id"] == r["id"] for m in g("adm", "etat")["membres"]))
ok("ajout : le co-parent ne crée pas un adulte", not g("co", "ajouter", nom="X", email="x@maison.test", motDePasse="motdepasse1", role="adulte")["ok"])
ok("ajout : courriel déjà pris refusé", not g("adm", "ajouter", nom="Y", email="ado@maison.test", motDePasse="motdepasse1", role="adulte")["ok"])
ok("ajout : mot de passe trop court refusé", not g("adm", "ajouter", nom="Z", email="z@maison.test", motDePasse="court", role="adulte")["ok"])
ok("rôle : administrateur jamais donné ici", not g("adm", "role", membre="adu", role="parent-admin")["ok"])
r = g("adm", "role", membre="adu", role="parent")
ok("rôle : l'adulte devient co-parent", r["ok"] and "adu" in next(x for x in M.groupes.values() if x.name == "Co-parents").membres)
r = g("co", "suspendre", membre="enf", oui=True)
ok("suspension : par le co-parent, réversible", r["ok"] and M.users["enf"].role == "pending")
ok("suspension : levée", g("co", "suspendre", membre="enf", oui=False)["ok"] and M.users["enf"].role == "user")

# ------------------------------------------------------------------ 7. retour en arrière, puis nouvelle migration
M2 = None
nouveau_monde()
avant = M.instantane()
r1 = g("adm", "migrer")
g("adm", "naissance", membre="enf", annee=F._annee() - 9)
g("adm", "reglages", membre="enf", changements={"web": False})
g("adm", "appareil-ajouter", appareil={"id": "ap-9", "nom": "Portable", "type": "ordinateur", "proprietaire": "adm"})
g("adm", "role", membre="ado", role="enfant")  # change les membres des groupes de rôle : le retour doit les remettre
g("adm", "suspendre", membre="adu", oui=True)  # et le rôle du compte
r = g("adm", "retour")
ok("retour : accepté", r.get("ok"), r)
ok("retour : Open WebUI identique à avant la migration", M.instantane() == avant)
e = g("adm", "etat")
ok("retour : plus migré ; année de naissance et appareil gardés",
   not e["migre"] and next(m for m in e["membres"] if m["id"] == "enf")["naissance"] == F._annee() - 9 and [a["id"] for a in e["appareils"]] == ["ap-9"])
r2 = g("adm", "migrer")
ok("nouvelle migration : acceptée, plan vide, année gardée", r2.get("ok") and r2.get("reste") == 0
   and next(m for m in g("adm", "etat")["membres"] if m["id"] == "enf")["naissance"] == F._annee() - 9)

# ------------------------------------------------------------------ 8. robustesse
body = {"messages": [{"role": "user", "content": "pas du json"}]}
ok("demande illisible : refus propre", json.loads(asyncio.run(P.pipe(body, {"id": "adm", "role": "admin"})))["raison"] == "demande illisible")
ok("sans session : refus", json.loads(asyncio.run(P.pipe({"messages": [{"role": "user", "content": '{"action":"etat"}'}]}, None)))["raison"] == "session requise")
ok("action inconnue : refus", not g("adm", "n-importe-quoi")["ok"])
body = {"messages": [{"role": "user", "content": json.dumps({"action": "etat"}) + "\n\n(Reply in English.)"}]}
ok("texte ajouté après la demande (filtre) : ignoré", json.loads(asyncio.run(P.pipe(body, {"id": "adm", "name": "Parent", "role": "admin"})))["ok"])
ok("fichiers temporaires nettoyés", not list(F.DOSSIER.glob("**/.*.tmp")))

print(f"{ok_n} vérifications réussies, {ko_n} échec(s)")
sys.exit(1 if ko_n else 0)
