"""Plan famille, étapes 2 à 5 : « Ma famille » branchée sur le gardien (ava_famille), dans le vrai navigateur.

Exige une famille déjà passée aux réglages par personne (action « migrer » du gardien). Chaque changement est remis
comme avant à la fin (réglages, rôle, appareil, signal et demande de test).
- Parent administrateur : la session est celle de test-adulte, présentée comme administrateur à l'interface ; les
  demandes au gardien partent avec la clé de l'administrateur. Les comptes et les groupes ne sont JAMAIS écrits
  directement (toute écriture vers /api/v1/users ou /api/v1/groups est bloquée et comptée comme un échec).
- Ado et enfant : la page « Ce que mes parents voient » s'ouvre d'elle-même une fois, dit les vraies règles, et la
  demande part aux parents.
- Co-parent (test-adulte, le temps du test) : gère seulement les jeunes ; enregistre un appareil partagé ; choix du
  profil avec NIP, mauvais NIP refusé, retour au choix après 10 minutes, appareil révoqué = profils effacés.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_famille_gardien.py
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

CLE = (Path.home() / ".ava" / "owui-api-key").read_text().strip()
ADM = {"Authorization": "Bearer " + CLE}
ok_n = ko_n = 0
ANNEE = time.localtime().tm_year
SORTIE = Path(tempfile.gettempdir()) / "ava-captures-famille"  # hors du dépôt : les captures montrent de vrais noms
SORTIE.mkdir(exist_ok=True)


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + ("" if cond or not detail else f" ({detail})"), flush=True)


def gardien(action, jeton=CLE, **kw):
    r = requests.post(h.BASE + "/api/chat/completions", headers={"Authorization": "Bearer " + jeton}, timeout=120,
                      json={"model": "ava_famille", "stream": False, "messages": [{"role": "user", "content": json.dumps({"action": action, **kw})}]})
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])


def uid(slug):
    return requests.get(h.BASE + "/api/v1/auths/", headers={"Authorization": "Bearer " + h.token(slug)}, timeout=30).json()["id"]


def membre(e, i):
    return next(m for m in e["membres"] if m["id"] == i)


def donnees(code):
    """Petit nettoyage des données de test dans le dossier du gardien (signal et demande marqués « test- »)."""
    subprocess.run(["docker", "exec", "open-webui", "python", "-c", code], check=True, capture_output=True)


def contexte(b, slug, mobile=False, extra=None, admin=False):
    jeton = h.token(slug)
    ctx = b.new_context(**(h.MOBILE if mobile else h.DESKTOP), locale="fr-CA", color_scheme="dark")
    store = {"token": jeton, "theme": "dark", "locale": "fr-CA", **(extra or {})}
    # une seule fois par contexte : l'appareil partagé retire lui-même le jeton, il ne doit pas revenir au rechargement
    ctx.add_init_script("(() => { if (localStorage.getItem('ava-test-init')) return; const s = %s; for (const k in s) localStorage.setItem(k, s[k]); localStorage.setItem('ava-test-init', '1'); })()" % json.dumps(store))
    pg = ctx.new_page()
    pg.erreurs, pg.ecritures = [], []
    pg.on("pageerror", lambda e: pg.erreurs.append(str(e)[:200]))
    if admin:
        def route(r):
            req, url = r.request, r.request.url
            if "/api/chat/completions" in url:
                corps = req.post_data or ""
                if '"ava_famille"' not in corps:
                    return r.continue_()
                x = requests.post(url, headers={**ADM, "Content-Type": "application/json"}, data=corps.encode(), timeout=120)
                return r.fulfill(status=x.status_code, content_type="application/json", body=x.text)
            if req.method != "GET":
                if "/auths/update/timezone" not in url:
                    pg.ecritures.append(f"{req.method} {url}")
                return r.abort()
            if url.rstrip("/").endswith("/api/v1/auths"):
                u = requests.get(url, headers={"Authorization": "Bearer " + jeton}, timeout=30).json()
                u["role"] = "admin"
                return r.fulfill(status=200, content_type="application/json", body=json.dumps(u))
            if "/api/v1/users/?page=" in url or url.rstrip("/").endswith("/api/v1/groups") or url.endswith("/api/v1/users/default/permissions"):
                x = requests.get(url, headers=ADM, timeout=30)
                return r.fulfill(status=x.status_code, content_type="application/json", body=x.text)
            return r.continue_()
        pg.route(lambda u: "/api/v1/auths" in u or "/api/v1/users" in u or "/api/v1/groups" in u or "/api/chat/completions" in u, route)
    return pg


def fermer_nouveautes(pg):
    """L'avis « Quoi de neuf » d'Open WebUI couvre la page : retiré tout de suite, et aussi s'il arrive en retard."""
    pg.add_locator_handler(pg.locator('[role="dialog"][aria-label="Quoi de neuf dans Ava"]').first,
                           lambda d: d.evaluate("(e) => (e.closest('.modal') || e).remove()"))
    pg.wait_for_timeout(2500)
    pg.evaluate("document.querySelectorAll('[role=dialog][aria-label=\"Quoi de neuf dans Ava\"]').forEach((e) => (e.closest('.modal') || e).remove())")


def message(pg, attendu, delai=30000):
    pg.wait_for_function("(t) => [...document.querySelectorAll('#ava-family .fm-msg')].some((e) => e.textContent.includes(t))", arg=attendu, timeout=delai)
    return True


E0 = gardien("etat")
assert E0.get("migre"), "la famille doit être passée aux réglages par personne (gardien : migrer)"
I = {s: uid(s) for s in ("test-adulte", "test-ado", "test-enfant")}
REG0 = {s: dict(membre(E0, i)["reglages"]) for s, i in I.items()}
NAISS0 = {s: membre(E0, i).get("naissance") for s, i in I.items()}
ROLE0 = membre(E0, I["test-adulte"])["role"]


def remettre():
    """Tout comme avant le test : rôle, réglages, années, appareils et données de test."""
    if membre(gardien("etat"), I["test-adulte"])["role"] != ROLE0:
        gardien("role", membre=I["test-adulte"], role=ROLE0)
    for s, i in I.items():
        gardien("reglages", membre=i, changements=REG0[s])
        gardien("naissance", membre=i, annee=NAISS0[s])
    for a in gardien("etat")["appareils"]:
        if a["nom"].startswith("Test "):
            if not a.get("revoque"):
                gardien("appareil-revoquer", appareil=a["id"])
            gardien("appareil-oublier", appareil=a["id"])
    donnees("import json,os\nd='/app/backend/data/ava-famille'\nfor n in ('signaux.json','demandes.json'):\n p=os.path.join(d,n)\n if os.path.exists(p):\n  x=[e for e in json.load(open(p)) if not str(e.get('id','')).startswith('test-') and '[test]' not in str(e.get('texte',''))]\n  json.dump(x,open(p+'.t','w'),ensure_ascii=False); os.replace(p+'.t',p)")


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    try:
        # ------------------------------------------------------------ 1. parent administrateur (bureau et cellulaire)
        donnees("import json,os,time\np='/app/backend/data/ava-famille/signaux.json'\nx=json.load(open(p)) if os.path.exists(p) else []\nx.append({'id':'test-sig-1','membre':'%s','date':int(time.time())})\njson.dump(x,open(p+'.t','w')); os.replace(p+'.t',p)" % I["test-ado"])
        for mobile in (True, False):  # cellulaire d'abord : le bureau marque ensuite le signal « vu »
            tag = "cellulaire" if mobile else "bureau"
            pg = contexte(b, "test-adulte", mobile, {"ava-visite-off": "1", f"ava-guide-vu:{I['test-adulte']}": "1"}, admin=True)
            pg.goto(h.BASE + "/#famille", wait_until="domcontentloaded")
            fermer_nouveautes(pg)
            pg.wait_for_selector("#ava-family.show .fm-card[data-g]", timeout=60000)
            ok(f"{tag} : liste du gardien, 5 membres", pg.locator("#ava-family .fm-card[data-g]").count() == 5)
            ok(f"{tag} : « Réglages par personne : en place »", "en place" in pg.locator('#ava-family [data-vue="plan"]').inner_text())
            ok(f"{tag} : signal de sécurité affiché en tête, sans contenu", "Sujet de sécurité : Test Ado" in pg.locator("#ava-family .fm-alerte").inner_text()
               and pg.locator(f'#ava-family .fm-card[data-g="{I["test-ado"]}"] .fm-pastille').count() == 1)
            pg.screenshot(path=str(SORTIE / f"1-liste-{tag}.png"), full_page=False)
            larg = pg.evaluate("(() => { const e = document.getElementById('ava-family'); return e.scrollWidth - e.clientWidth; })()")
            ok(f"{tag} : pas de défilement horizontal", larg <= 1, larg)
            if not mobile:
                pg.locator("#ava-family [data-vu]").first.click()
                ok("bureau : « J'ai vu » retire l'alerte", message(pg, "Noté.") and pg.locator("#ava-family .fm-alerte").count() == 0)
                # fiche de l'enfant : réglage par personne, borne de l'âge, année de naissance
                pg.locator(f'#ava-family .fm-card[data-g="{I["test-enfant"]}"]').click()
                pg.wait_for_selector('#ava-family .fm-sw[data-reg="web"]')
                ok("bureau : fiche enfant, « Ses documents » bloqué par l'âge", pg.locator('#ava-family .fm-sw[data-reg="documents"]').is_disabled())
                ok("bureau : rôles proposés à l'administrateur : 4", pg.locator("#ava-family [data-rg]").count() == 4)
                avant = membre(gardien("etat"), I["test-enfant"])["effectifs"]["web"]
                pg.locator('#ava-family .fm-sw[data-reg="web"]').click()
                message(pg, "Web : " + ("retiré" if avant else "permis"))
                ok("bureau : Web changé pour l'enfant SEULEMENT", membre(gardien("etat"), I["test-enfant"])["effectifs"]["web"] != avant
                   and membre(gardien("etat"), I["test-ado"])["effectifs"]["web"] == REG0["test-ado"].get("web"))
                pg.locator('#ava-family .fm-sw[data-reg="web"]').click()
                message(pg, "Web : " + ("permis" if avant else "retiré"))
                ok("bureau : Web remis", membre(gardien("etat"), I["test-enfant"])["effectifs"]["web"] == avant)
                pg.fill("#ava-family .fm-naiss input[name=annee]", str(ANNEE - 9))
                pg.locator("#ava-family .fm-naiss button").click()
                message(pg, "Année de naissance enregistrée")
                ok("bureau : année de naissance enregistrée (l'année seulement)", membre(gardien("etat"), I["test-enfant"])["naissance"] == ANNEE - 9)
                pg.screenshot(path=str(SORTIE / "2-fiche-enfant.png"), full_page=True)
                pg.locator("#ava-family .fm-back").click()
                # fiche de l'ado : filtre web modéré ou strict seulement
                pg.locator(f'#ava-family .fm-card[data-g="{I["test-ado"]}"]').click()
                pg.wait_for_selector("#ava-family [data-filtre]")
                ok("bureau : ado, filtre web : 2 choix (strict, modéré)", pg.locator("#ava-family [data-filtre]").count() == 2)
                pg.locator('#ava-family [data-filtre="strict"]').click()
                message(pg, "Filtre de la recherche web : strict")
                ok("bureau : filtre strict appliqué à l'ado", membre(gardien("etat"), I["test-ado"])["effectifs"]["filtreWeb"] == "strict")
                pg.locator('#ava-family [data-filtre="modere"]').click()
                message(pg, "modéré")
                ok("bureau : allègement impossible sans année de naissance (16 ans)", "À partir de l'année de ses 16 ans" in pg.locator("#ava-family").inner_text()
                   and pg.locator('#ava-family .fm-sw[data-reg="allege"]').is_disabled())
                pg.locator("#ava-family .fm-back").click()
                pg.locator('#ava-family [data-vue="plan"]').click()
                ok("bureau : réglages par personne, aucun écart, retour en arrière offert",
                   "Aucun" in pg.locator("#ava-family").inner_text() and pg.locator("#ava-family [data-retour]").count() == 1)
                pg.locator("#ava-family .fm-back").click()
                pg.locator('#ava-family [data-vue="appareils"]').click()
                ok("bureau : page des appareils", pg.locator("#ava-family form.fm-ap").count() == 1)
            ok(f"{tag} : aucune écriture directe sur les comptes ou les groupes", not pg.ecritures, pg.ecritures[:3])
            ok(f"{tag} : aucune erreur JavaScript", not pg.erreurs, pg.erreurs[:2])
            pg.context.close()

        # ------------------------------------------------------------ 2. ado et enfant : la page s'ouvre d'elle-même, une fois
        for slug in ("test-ado", "test-enfant"):
            pg = contexte(b, slug, extra={f"ava-visite-vue:{I[slug]}": "1"})
            pg.goto(h.BASE + "/", wait_until="domcontentloaded")
            try:
                pg.wait_for_selector("#ava-parents.show .fm-voit", timeout=60000)
                vu = True
            except Exception:
                vu = False
            ok(f"{slug} : « Ce que mes parents voient » s'ouvre d'elle-même", vu)
            t = pg.locator("#ava-parents").inner_text() if vu else ""
            ok(f"{slug} : le signal sans contenu est annoncé", "sujet de sécurité" in t or "sans voir ce que tu as écrit" in t, t[:200])
            ok(f"{slug} : les appareils sont mentionnés", "appareils" in t)
            ok(f"{slug} : rien n'est promis sur les notes", "notes" not in t)
            if slug == "test-ado":
                ok("test-ado : son filtre est dit (modéré, plus strict possible)", "filtre modéré ; tu peux le rendre plus strict" in t)
                pg.fill("#ava-parents .fm-dem textarea", "[test] Je voudrais le mode Travail pour mon emploi d'été")
                pg.locator("#ava-parents .fm-dem button").click()
                pg.wait_for_function("document.querySelector('#ava-parents .fm-dem [role=status]').textContent.includes('Envoyée')", timeout=30000)
                d = [x for x in gardien("etat")["demandes"] if "[test]" in x["texte"]]
                ok("test-ado : la demande arrive aux parents", len(d) == 1 and d[0]["membre"] == I["test-ado"])
            else:
                ok("test-enfant : web filtré pour les enfants", "filtrée pour les enfants" in t)
            pg.screenshot(path=str(SORTIE / f"3-parents-{slug}.png"), full_page=True)
            pg.reload(wait_until="domcontentloaded")
            pg.wait_for_timeout(9000)
            ok(f"{slug} : ne revient pas au rechargement", pg.locator("#ava-parents.show").count() == 0)
            ok(f"{slug} : aucune erreur JavaScript", not pg.erreurs, pg.erreurs[:2])
            pg.context.close()

        # ------------------------------------------------------------ 3. co-parent + appareil partagé + NIP
        r = gardien("role", membre=I["test-adulte"], role="parent")
        ok("co-parent : test-adulte le devient (le temps du test)", r.get("ok"), r)
        pg = contexte(b, "test-adulte", extra={"ava-visite-off": "1"})
        pg.goto(h.BASE + "/", wait_until="domcontentloaded")
        pg.wait_for_selector("#ava-family-btn.on", timeout=60000)
        pg.locator("#ava-family-btn").click()
        pg.wait_for_selector("#ava-family.show .fm-card", timeout=60000)
        t = pg.locator("#ava-family").inner_text()
        ok("co-parent : « Ma famille » s'ouvre, en co-parent", "CO-PARENT" in t.upper() and "Ajouter un enfant ou un ado" in t)
        ok("co-parent : seuls les jeunes sont modifiables",
           pg.locator(f'#ava-family .fm-card[data-g="{I["test-enfant"]}"]').count() == 1 and pg.locator(f'#ava-family .fm-card[data-g="{I["test-ado"]}"]').count() == 1
           and pg.locator("#ava-family .fm-card.fm-fixe").count() >= 2)
        ok("co-parent : voit la demande de l'ado", "[test] Je voudrais le mode Travail" in t)
        pg.locator(f'#ava-family .fm-card[data-g="{I["test-enfant"]}"]').click()
        pg.wait_for_selector("#ava-family [data-rg]")
        ok("co-parent : rôles proposés : Ado ou Enfant seulement", pg.locator("#ava-family [data-rg]").count() == 2)
        pg.locator("#ava-family .fm-back").click()
        pg.locator('#ava-family [data-vue="appareils"]').click()
        pg.fill("#ava-family .fm-ap input[name=nom]", "Test tablette du salon")
        pg.select_option("#ava-family .fm-ap select[name=type]", "tablette")
        pg.locator('#ava-family .fm-ap input[name=usage][value=partage]').check()
        pg.locator(f'#ava-family .fm-ap input[name=m][value="{I["test-ado"]}"]').check()
        pg.locator(f'#ava-family .fm-ap input[name=m][value="{I["test-enfant"]}"]').check()
        pg.locator("#ava-family .fm-ap button[type=submit]").click()
        message(pg, "est enregistré")
        ap = next((a for a in gardien("etat")["appareils"] if a["nom"] == "Test tablette du salon"), None)
        ok("appareil partagé enregistré (3 profils, NIP)", ap and not ap["proprietaire"] and len(ap["membres"]) == 3 and ap["nip"], ap)
        ok("appareil partagé : mémorisé sur l'appareil", pg.evaluate("!!localStorage.getItem('ava-partage')"))
        # « Changer de profil » : la session quitte l'appareil, le choix des profils s'ouvre
        pg.evaluate("localStorage.removeItem('token')")
        pg.goto(h.BASE + "/auth?ava=profils", wait_until="domcontentloaded")
        pg.wait_for_selector("#ava-profils.show [data-pr-ajout]", timeout=60000)
        pg.wait_for_timeout(800)
        ok("choix du profil : « Qui utilise Ava ? »", "Qui utilise Ava" in pg.locator("#ava-profils").inner_text())
        pg.screenshot(path=str(SORTIE / "4-profils-vide.png"))
        pg.locator("#ava-profils [data-pr-ajout]").click()
        c = h.COMPTES["test-ado"]
        pg.fill("#ava-profils input[name=email]", c["email"])
        pg.fill("#ava-profils input[name=mdp]", c["password"])
        pg.fill("#ava-profils input[name=nip]", "4826")
        pg.fill("#ava-profils input[name=nip2]", "4826")
        pg.locator("#ava-profils .pr-ajout button[type=submit]").click()
        pg.wait_for_url(h.BASE + "/", timeout=60000)
        pg.wait_for_timeout(2500)
        qui = pg.evaluate("fetch('/api/v1/auths/', { headers: { Authorization: 'Bearer ' + localStorage.getItem('token') } }).then((r) => r.json()).then((u) => u.name)")
        ok("profil ajouté avec un NIP : session de l'ado ouverte", qui == "Test Ado", qui)
        ok("le jeton n'est gardé que chiffré", "eyJ" not in pg.evaluate("localStorage.getItem('ava-profils')"))
        pg.evaluate("localStorage.removeItem('token')")
        pg.goto(h.BASE + "/auth?ava=profils", wait_until="domcontentloaded")
        pg.wait_for_selector("#ava-profils.show [data-pr]", timeout=60000)
        pg.locator("#ava-profils [data-pr]").first.click()
        pg.fill("#ava-profils input[name=nip]", "0000")
        pg.locator("#ava-profils .pr-nip button[type=submit]").click()
        pg.wait_for_function("document.querySelector('#ava-profils').textContent.includes('NIP incorrect')", timeout=30000)
        ok("mauvais NIP refusé", True)
        pg.fill("#ava-profils input[name=nip]", "4826")
        pg.locator("#ava-profils .pr-nip button[type=submit]").click()
        pg.wait_for_url(h.BASE + "/", timeout=60000)
        pg.wait_for_timeout(2000)
        ok("bon NIP : session de l'ado", pg.evaluate("fetch('/api/v1/auths/', { headers: { Authorization: 'Bearer ' + localStorage.getItem('token') } }).then((r) => r.json()).then((u) => u.name)") == "Test Ado")
        pg.evaluate("localStorage.setItem('ava-partage-actif', String(Date.now() - 11 * 60000))")
        pg.goto(h.BASE + "/", wait_until="domcontentloaded")
        pg.wait_for_url("**/auth?ava=profils", timeout=60000)
        ok("10 minutes sans activité : retour au choix des profils", pg.evaluate("localStorage.getItem('token')") in (None, ""))
        pg.wait_for_selector("#ava-profils.show [data-pr]", timeout=60000)
        pg.wait_for_timeout(800)
        ok("choix du profil : opaque, au-dessus de la page de connexion",
           pg.evaluate("(() => { const r = document.getElementById('ava-profils').getBoundingClientRect(), e = document.elementFromPoint(innerWidth / 2, innerHeight - 20); return r.width >= innerWidth - 1 && r.height >= innerHeight - 1 && !!e.closest('#ava-profils'); })()"))
        pg.screenshot(path=str(SORTIE / "5-profils.png"))
        r = gardien("appareil-revoquer", appareil=ap["id"])
        ok("révocation par le parent", r.get("ok"), r)
        pg.locator("#ava-profils [data-pr]").first.click()
        pg.fill("#ava-profils input[name=nip]", "4826")
        pg.locator("#ava-profils .pr-nip button[type=submit]").click()
        pg.wait_for_function("document.querySelector('#ava-profils').textContent.includes('révoqué')", timeout=30000)
        ok("appareil révoqué : profils effacés de l'appareil", pg.evaluate("!localStorage.getItem('ava-profils') && !localStorage.getItem('ava-partage')"))
        ok("co-parent et appareil : aucune erreur JavaScript", not pg.erreurs, pg.erreurs[:2])
        pg.context.close()

        # ------------------------------------------------------------ 4. adulte ordinaire : rien de tout ça
        remettre()
        pg = contexte(b, "test-adulte", extra={"ava-visite-off": "1"})
        pg.goto(h.BASE + "/", wait_until="domcontentloaded")
        pg.wait_for_selector("#ava-rail", timeout=60000)
        pg.wait_for_timeout(5000)
        ok("adulte : pas de bouton « Ma famille »", pg.locator("#ava-family-btn.on").count() == 0)
        ok("adulte : pas de page des parents", pg.locator("#ava-parents.show").count() == 0)
        pg.context.close()
    finally:
        try:
            remettre()
            e = gardien("etat")
            ok("remis comme avant : rôle, réglages, années, plan vide",
               membre(e, I["test-adulte"])["role"] == ROLE0 and all(membre(e, i)["reglages"] == REG0[s] and membre(e, i).get("naissance") == NAISS0[s] for s, i in I.items())
               and e["plan"] == [] and not any(a["nom"].startswith("Test ") for a in e["appareils"]))
        except Exception as ex:
            ok("remis comme avant", False, repr(ex)[:200])
        b.close()

print(f"{ok_n} vérifications réussies, {ko_n} échec(s)")
sys.exit(1 if ko_n else 0)
