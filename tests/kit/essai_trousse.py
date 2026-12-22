"""Essai de bout en bout d'une Ava installée par la trousse (installation d'essai NEUVE, à côté de l'installation habituelle).

Vérifie que l'interface installe d'elle-même, à la première visite de l'administrateur, tout ce que l'installation d'origine
possède (kit/ui/kit/installation.json) : fonctions et filtres, préréglages, base « Autodéfense numérique », réglages ; puis
qu'un membre de la famille voit et utilise les modes d'Ava. Une deuxième visite ne refait rien en double.

Préparer l'installation d'essai (autre dossier, autre port, autre projet Docker), par exemple :
  extraire ui/kit/ava-kit.zip, exécuter les blocs copie et config de l'installateur dans un dossier d'essai, y changer le
  port (3100) et les noms des conteneurs, puis : docker compose -p ava-essai up -d
Lancer avec le Python de %LOCALAPPDATA%\\Ava\\venv-ui-test (Playwright + Edge installé) :
  python -X utf8 tests/kit/essai_trousse.py --base http://127.0.0.1:3100 [--web] [--sans-chat]
Le compte administrateur d'essai est créé ici ; son mot de passe, tiré au hasard, n'est gardé que dans le dossier
d'essai local (--etat), jamais affiché. Nettoyer ensuite : docker compose -p ava-essai down -v
"""
import argparse
import json
import secrets
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
resultats = []
nouveautes_vues = False  # fenêtre « Quoi de neuf » d'Open WebUI (en anglais) par-dessus l'accueil


def ok(nom, cond, detail=""):
    resultats.append(bool(cond))
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:300]})" if detail and not cond else ""), flush=True)


class Api:
    def __init__(self, base, jeton):
        self.base, self.h = base, {"Authorization": "Bearer " + jeton}

    def get(self, p):
        r = requests.get(self.base + p, headers=self.h, timeout=60)
        return r.json() if r.ok else None

    def post(self, p, body):
        return requests.post(self.base + p, headers=self.h, json=body, timeout=600)


def compte_admin(base, etat):
    """Crée l'administrateur d'essai (premier compte) ou s'y reconnecte."""
    f = Path(etat)
    if f.exists():
        c = json.loads(f.read_text(encoding="utf-8"))
    else:
        c = {"name": "Parent Essai", "email": "parent@essai.invalid", "password": secrets.token_urlsafe(18)}
        r = requests.post(base + "/api/v1/auths/signup", json=c, timeout=60)
        if not r.ok:
            sys.exit(f"création de l'administrateur d'essai refusée ({r.status_code}) : l'installation d'essai n'est pas neuve ?")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(c), encoding="utf-8")
    r = requests.post(base + "/api/v1/auths/signin", json={"email": c["email"], "password": c["password"]}, timeout=60)
    r.raise_for_status()
    return r.json()["token"]


def visite(base, jeton, attente_s, navigateur=None):
    """Ouvre Ava comme l'administrateur et attend le message de la trousse dans la console. Retourne (message, ava-trousse, s).
    navigateur : fichier d'état du navigateur (même navigateur d'une visite à l'autre) ; None : navigateur neuf."""
    from playwright.sync_api import sync_playwright
    msgs = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        etat = navigateur if navigateur and Path(navigateur).exists() else None
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="fr-CA", storage_state=etat)
        store = {"token": jeton, "locale": "fr-CA", "ava-visite-off": "1"}
        ctx.add_init_script("(() => { const s = %s; for (const k in s) if (localStorage.getItem(k) === null) localStorage.setItem(k, s[k]); })()" % json.dumps(store))
        page = ctx.new_page()
        page.on("console", lambda m: "[Ava] trousse" in m.text and msgs.append(m.text))
        page.goto(base + "/", wait_until="domcontentloaded")
        t0 = time.time()
        while time.time() - t0 < attente_s and not msgs:
            page.wait_for_timeout(1000)
        marque = page.evaluate("localStorage.getItem('ava-trousse')")
        global nouveautes_vues
        nouveautes_vues = nouveautes_vues or page.get_by_text("D'accord, allons-y", exact=False).count() > 0
        if navigateur:
            ctx.storage_state(path=navigateur)
        b.close()
    return (msgs[-1] if msgs else ""), marque, round(time.time() - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:3100")
    ap.add_argument("--etat", default=str(Path.home() / "AppData" / "Local" / "Ava" / "essai-trousse" / "admin-essai.json"))
    ap.add_argument("--web", action="store_true", help="essayer aussi une vraie recherche (une requête sur Internet)")
    ap.add_argument("--sans-chat", action="store_true", help="ne pas faire répondre le modèle")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    I = json.loads((ROOT / "kit" / "ui" / "kit" / "installation.json").read_text(encoding="utf-8"))
    M = requests.get(base + "/static/kit/machine.json", timeout=30).json()
    ok("machine.json servi par l'installation d'essai", M.get("MODELE"))
    nom = lambda x: x.replace("ava-", "ava-").replace("ava:", "ava:")  # le dépôt d'origine garde l'ancien nom interne
    jeton = compte_admin(base, a.etat)
    api = Api(base, jeton)

    # 1. Première visite de l'administrateur
    print("Première visite de l'administrateur (installation par l'interface)…", flush=True)
    nav = str(Path(a.etat).with_name("navigateur-essai.json"))
    Path(nav).unlink(missing_ok=True)
    msg, marque, s = visite(base, jeton, 600, nav)
    ok(f"l'interface annonce « trousse : installée » ({s} s)", "installée" in msg, msg or "aucun message")
    ok("l'interface retient que c'est fait (ava-trousse)", marque)
    ok("première visite : l'accueil n'est pas couvert par les notes d'Open WebUI", not nouveautes_vues)

    # 2. Fonctions et filtres
    fonctions = {f["id"]: f for f in (api.get("/api/v1/functions/") or [])}
    voulues = [f for f in I["fonctions"] if not f.get("si") or M.get(f["si"])] + [{"id": "ava_sources"}, {"id": "ava_famille"}]
    for f in voulues:
        x = fonctions.get(f["id"])
        ok(f"fonction {f['id']} installée et active", x and x.get("is_active"), x)
        if f.get("global"):
            ok(f"filtre {f['id']} actif pour tout le monde (global)", x and x.get("is_global"), x)
        if f.get("valves"):
            v = api.get(f"/api/v1/functions/id/{f['id']}/valves") or {}
            attendu = {k: (M[val[2:-2]] if isinstance(val, str) and val.startswith("{{") and val[2:-2] in M else nom(val) if isinstance(val, str) else val)
                       for k, val in f["valves"].items()}
            faux = {k: (v.get(k), e) for k, e in attendu.items() if v.get(k) != e}
            ok(f"fonction {f['id']} : valves de cet ordinateur", not faux, faux)

    # 3. Préréglages et fiches des modèles de base
    def remplace(val):
        return M.get(val[2:-2], val) if isinstance(val, str) and val.startswith("{{") and val.endswith("}}") else nom(val) if isinstance(val, str) else val
    for m in I["modeles"]:
        if m.get("si") and not M.get(m["si"]):
            continue
        mid = remplace(m["id"])
        x = api.get("/api/v1/models/model?id=" + mid)
        ok(f"préréglage {mid} présent", x, mid)
        if not x:
            continue
        ok(f"préréglage {mid} : modèle de base", x.get("base_model_id") == (remplace(m["base_model_id"]) if m["base_model_id"] else None), x.get("base_model_id"))
        g = x.get("access_grants") or []
        ok(f"préréglage {mid} : accès pour toute la famille", any(y.get("principal_id") == "*" for y in g), g)
        p = x.get("params") or {}
        for k, val in m["params"].items():
            if k == "system":
                ok(f"préréglage {mid} : consigne complète (nom du modèle inscrit)", M["MODELE_NOM"] in p.get("system", "") and "{{MODELE_NOM}}" not in p.get("system", "")
                   and len(p.get("system", "")) > len(val) - 200, len(p.get("system", "")))
            else:
                e = remplace(val)
                ok(f"préréglage {mid} : {k} = {e}", p.get(k) == e if e is not None else k not in p, p.get(k))
        sug = m["meta"].get("suggestion_prompts")
        if sug:
            ok(f"préréglage {mid} : suggestions de l'accueil", (x.get("meta") or {}).get("suggestion_prompts") == sug, (x.get("meta") or {}).get("suggestion_prompts"))
        if m["id"] == "ava-autodefense":
            kn = (x.get("meta") or {}).get("knowledge") or []
            ok("Autodéfense : base de fiches jointe", len(kn) == 1 and kn[0].get("name") == I["config"]["base_autodefense"]["nom"], kn)

    # 4. Base « Autodéfense numérique »
    A = json.loads((ROOT / "ui" / "kit" / "autodefense.json").read_text(encoding="utf-8"))
    n_fiches = sum(1 for f in A["fiches"] if f.get("fichier") and f.get("md"))
    kbs = api.get("/api/v1/knowledge/") or {}
    kb = next((k for k in (kbs.get("items", kbs) if isinstance(kbs, dict) else kbs) if k.get("name") == I["config"]["base_autodefense"]["nom"]), None)
    def fiches_kb():
        out = []
        for page in range(1, 20):
            it = (api.get(f"/api/v1/knowledge/{kb['id']}/files?page={page}") or {}).get("items") or []
            out += [(f.get("meta") or {}).get("name") for f in it]
            if not it:
                break
        return out

    def fichiers_tous():
        j = api.get("/api/v1/files/") or []
        return len(j.get("items", j) if isinstance(j, dict) else j)
    noms = fiches_kb() if kb else []
    ok(f"Autodéfense : {n_fiches} fiches téléversées, sans doublon", len(noms) == n_fiches and len(set(noms)) == n_fiches, f"{len(noms)} fiches")

    # 5. Réglages
    sm = api.get("/api/v1/system_model/config") or {}
    ok("tâches d'arrière-plan : petit modèle ava-taches", sm.get("SYSTEM_MODEL") == "ava-taches", sm.get("SYSTEM_MODEL"))
    ok("titres : gabarit d'Ava", (sm.get("TITLE_GENERATION_PROMPT_TEMPLATE") or "").startswith("### Tâche"))
    ok("mode vocal : consigne d'Ava", "appel vocal" in (sm.get("VOICE_MODE_PROMPT_TEMPLATE") or ""))
    if M.get("WEB_ACTIF"):
        ok("requêtes de recherche : gabarit d'Ava (!news)", "!news" in (sm.get("QUERY_GENERATION_PROMPT_TEMPLATE") or ""))
    w = (api.get("/api/v1/retrieval/config") or {}).get("web", {})
    if M.get("WEB_ACTIF"):
        ok("recherche web : SearXNG de la trousse, 8 extraits, sans indexation",
           w.get("ENABLE_WEB_SEARCH") is True and w.get("WEB_SEARCH_ENGINE") == "searxng" and w.get("SEARXNG_QUERY_URL") == M["SEARXNG"] + "?q=<query>"
           and w.get("WEB_SEARCH_RESULT_COUNT") == 8 and w.get("BYPASS_WEB_SEARCH_EMBEDDING_AND_RETRIEVAL") is True, w)
    else:
        ok("recherche web : désactivée (refusée à l'installation)", w.get("ENABLE_WEB_SEARCH") is False, w.get("ENABLE_WEB_SEARCH"))
    if M.get("DICTEE"):
        stt = (api.get("/api/v1/audio/config") or {}).get("stt") or {}
        ok(f"dictée vocale : modèle {M['DICTEE']}", stt.get("WHISPER_MODEL") == M["DICTEE"], stt.get("WHISPER_MODEL"))
    rc = api.get("/api/v1/retrieval/config") or {}
    ok("sources : gabarit français d'Ava", (rc.get("RAG_TEMPLATE") or "").strip() == I["config"]["sources"]["RAG_TEMPLATE"], (rc.get("RAG_TEMPLATE") or "")[:80])
    perms = api.get("/api/v1/users/default/permissions") or {}
    ok("permissions par défaut : profil de la famille", (perms.get("chat") or {}).get("controls") is False
       and not any((perms.get("workspace") or {}).get(k) for k in ("models", "prompts", "tools")) and (perms.get("features") or {}).get("notes") is True, perms)
    groupes = {g["name"]: g for g in (api.get("/api/v1/groups/") or [])}
    fam = api.get(f"/api/v1/groups/id/{groupes['Famille']['id']}") if "Famille" in groupes else {}
    ok("groupe Famille : la famille ouvre « Ava »", ((fam or {}).get("data") or {}).get("config", {}).get("default_models") == ["ava-famille"], fam)
    ok("groupe Famille : profil restreint (pas toutes les permissions)", not ((fam or {}).get("permissions") or {}).get("workspace", {}).get("models"), (fam or {}).get("permissions"))

    # 6. Deuxième visite, même navigateur : rien à refaire ; autre navigateur : tout est vérifié, rien en double
    msg2, marque2, _ = visite(base, jeton, 20, nav)
    ok("deuxième visite (même navigateur) : rien n'est refait", not msg2 and marque2 == marque, msg2)
    avant = fichiers_tous()
    msg3, _, s3 = visite(base, jeton, 600)
    ok(f"visite d'un autre navigateur : tout est revérifié ({s3} s)", "installée" in msg3, msg3 or "aucun message")
    ok("visite d'un autre navigateur : aucune fiche téléversée en double", fichiers_tous() == avant and len(fiches_kb()) == n_fiches,
       f"fichiers {avant} → {fichiers_tous()}")
    ok("visite d'un autre navigateur : aucun préréglage en double",
       len([m for m in ((api.get("/api/v1/models/list?page=1") or {}).get("items") or []) if m["id"] == "ava-famille"]) == 1)

    # 7. Un membre de la famille
    mdp = secrets.token_urlsafe(18)
    r = api.post("/api/v1/auths/add", {"name": "Membre Essai", "email": "membre@essai.invalid", "password": mdp, "role": "user"})
    if r.ok and "Famille" in groupes:
        api.post(f"/api/v1/groups/id/{groupes['Famille']['id']}/users/add", {"user_ids": [r.json()["id"]]})
    jm = requests.post(base + "/api/v1/auths/signin", json={"email": "membre@essai.invalid", "password": mdp}, timeout=60)
    ok("membre de la famille créé", jm.ok, jm.text[:200])
    if jm.ok:
        mem = Api(base, jm.json()["token"])
        ok("suggestions par défaut : celles d'Ava", (mem.get("/api/config") or {}).get("default_prompt_suggestions") == I["config"]["suggestions"])
        vus = {x["id"] for x in (mem.get("/api/models") or {}).get("data", [])}
        voulus = {"ava-famille", "ava-famille-code", "ava-autodefense"} | ({"ava-famille-web"} if M.get("WEB_ACTIF") else set())
        ok(f"le membre voit les modes d'Ava ({', '.join(sorted(voulus))})", voulus <= vus, sorted(vus))
        # page Notes : le membre crée, relit et supprime une note ; Ava lui propose un titre (petit modèle)
        n = mem.post("/api/v1/notes/create", {"title": "Essai", "data": {"content": {"md": "Lait, pommes et pain pour samedi"}}, "access_grants": []})
        nid = n.json().get("id") if n.ok else None
        ok("Notes : le membre crée et relit une note", nid and "pommes" in json.dumps(mem.get("/api/v1/notes/" + nid) or {}, ensure_ascii=False), n.text[:200])
        if nid:
            ok("Notes : le membre supprime sa note", requests.delete(base + f"/api/v1/notes/{nid}/delete", headers=mem.h, timeout=60).ok)
        if not a.sans_chat:
            r = mem.post("/api/chat/completions", {"model": "ava-taches", "stream": False, "messages": [
                {"role": "user", "content": "Propose un titre de trois mots pour cette note : Lait, pommes et pain pour samedi."}]})
            titre = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content", "") if r.ok else ""
            ok("Notes : Ava propose un titre", r.ok and 0 < len(titre) < 200, titre or r.text[:200])
            t = time.time()
            r = mem.post("/api/chat/completions", {"model": "ava-famille", "stream": False,
                                                    "messages": [{"role": "user", "content": "Bonjour ! Qui es-tu, en une phrase ?"}]})
            txt = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content", "") if r.ok else r.text[:200]
            ok(f"le membre discute avec Ava ({round(time.time() - t)} s)", r.ok and "Ava" in txt, txt[:200])
        if a.web and M.get("WEB_ACTIF"):
            r = mem.post("/api/chat/completions", {"model": "ava_recherche", "stream": False, "messages": [
                {"role": "user", "content": json.dumps({"q": "Jardin botanique de Montréal", "cat": "general", "page": 1, "time": "", "safe": 1})}]})
            d = json.loads(((r.json().get("choices") or [{}])[0].get("message") or {}).get("content", "{}")) if r.ok else {}
            ok(f"page Recherche : le relais répond ({len(d.get('results') or [])} résultats)", r.ok and len(d.get("results") or []) >= 3, str(d)[:200])

    n = len(resultats)
    print(f"\n{sum(resultats)} vérifications réussies, {n - sum(resultats)} échec(s)")
    sys.exit(0 if all(resultats) else 1)


if __name__ == "__main__":
    main()
