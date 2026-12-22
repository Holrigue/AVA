"""Plan famille, étape 1 (avant la migration) : aperçu du plan pour l'administrateur, page « Ce que mes parents voient ».

Depuis les étapes 2 à 5, la famille de l'installation est déjà migrée : ce test SIMULE l'état d'avant en réécrivant la
réponse « etat » du gardien (migre: false) ; le gardien n'est jamais appelé pour autre chose que lire, et le bouton
« Appliquer le plan » n'est pas touché. Les étapes 2 à 5 : tests/ui/test_famille_gardien.py.

- Administrateur : ouvre « Ma famille » avec la clé d'API de l'administrateur (~/.ava/owui-api-key), en LECTURE SEULE :
  le test échoue si une seule requête autre que GET part vers /api/v1/groups ou /api/v1/users pendant la visite.
- Enfant et ado (comptes de test) : la page « Ce que mes parents voient » s'ouvre par /?ava=parents et par le menu,
  dit la vérité d'aujourd'hui (pas d'appareils, pas de notes promises, pas de signal tant que l'étape 5 n'est pas faite).
- Adulte : pas d'entrée « Ce que mes parents voient ».
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_famille_plan.py
"""
import json
import sys

import requests
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ok_n = ko_n = 0


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + ("" if cond or not detail else f" ({detail})"), flush=True)


def avant_migration(pg):
    """Le gardien répond « pas encore migré » (lecture seule : toute autre action vers le gardien est bloquée)."""
    def route(r):
        corps = r.request.post_data or ""
        if '"ava_famille"' not in corps:
            return r.continue_()
        if '\\"action\\": \\"etat\\"' not in corps and '\\"action\\":\\"etat\\"' not in corps:
            pg.ecritures.append("gardien : " + corps[:120])
            return r.abort()
        x = requests.post(r.request.url, headers={"Authorization": r.request.headers.get("authorization", ""), "Content-Type": "application/json"}, data=corps.encode(), timeout=60).json()
        e = json.loads(x["choices"][0]["message"]["content"])
        e["migre"] = False
        x["choices"][0]["message"]["content"] = json.dumps(e)
        return r.fulfill(status=200, content_type="application/json", body=json.dumps(x))
    pg.route("**/api/chat/completions", route)


def page_admin(b, mobile=False):
    """Open WebUI exige une vraie session pour l'interface : on ouvre celle du compte test-adulte, présenté comme
    administrateur à l'interface. Les données de la famille (comptes, groupes, permissions par défaut) viennent du
    serveur, lues avec la clé d'API de l'administrateur, en GET seulement. Toute autre requête vers les comptes ou les
    groupes est BLOQUÉE et comptée comme un échec : le test ne peut rien changer."""
    cle = (Path.home() / ".ava" / "owui-api-key").read_text().strip()
    adm = {"Authorization": "Bearer " + cle}
    jeton = h.token("test-adulte")
    ctx = b.new_context(**(h.MOBILE if mobile else h.DESKTOP), locale="fr-CA", color_scheme="dark")
    uid = requests.get(h.BASE + "/api/v1/auths/", headers={"Authorization": "Bearer " + jeton}, timeout=30).json()["id"]
    # ava-guide-vu : l'accueil « Bienvenue dans Ava » de l'administrateur ne couvre pas la page
    store = {"token": jeton, "theme": "dark", "locale": "fr-CA", "ava-visite-off": "1", "ava-guide-vu:" + uid: "1"}
    ctx.add_init_script("(() => { const s = %s; for (const k in s) localStorage.setItem(k, s[k]); })()" % json.dumps(store))
    pg = ctx.new_page()
    pg.erreurs, pg.ecritures = [], []
    pg.on("pageerror", lambda e: pg.erreurs.append(str(e)[:200]))

    def route(r):
        req, url = r.request, r.request.url
        if req.method != "GET":  # bloqué ; le fuseau horaire qu'Open WebUI envoie à chaque connexion n'est pas une écriture de la famille
            if "/auths/update/timezone" not in url:
                pg.ecritures.append(f"{req.method} {url}")
            return r.abort()
        if url.rstrip("/").endswith("/api/v1/auths"):
            u = requests.get(url, headers={"Authorization": "Bearer " + jeton}, timeout=30).json()
            u["role"] = "admin"
            return r.fulfill(status=200, content_type="application/json", body=json.dumps(u))
        if "/api/v1/users/?page=" in url or url.rstrip("/").endswith("/api/v1/groups") or url.endswith("/api/v1/users/default/permissions"):
            x = requests.get(url, headers=adm, timeout=30)
            return r.fulfill(status=x.status_code, content_type="application/json", body=x.text)
        return r.continue_()
    pg.route(lambda u: "/api/v1/auths" in u or "/api/v1/users" in u or "/api/v1/groups" in u, route)
    avant_migration(pg)
    return pg


def toucher(pg, sel):
    """Touche un élément ; une deuxième tentative si l'interface d'Open WebUI bouge encore (1 délai dépassé sur 4 passages)."""
    for essai in (1, 2):
        try:
            pg.locator(sel).first.tap(timeout=15000)
            return
        except Exception:
            if essai == 2:
                raise
            pg.wait_for_timeout(1500)


def fermer_nouveautes(pg):
    """L'avis « Quoi de neuf » d'Open WebUI (montré à un administrateur) couvre la page : on le ferme d'abord."""
    pg.wait_for_timeout(3000)
    for _ in range(3):
        d = pg.locator('[role="dialog"][aria-label="Quoi de neuf dans Ava"]')
        if not d.count():
            return
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(600)
    pg.evaluate("document.querySelectorAll('[role=dialog][aria-label=\"Quoi de neuf dans Ava\"]').forEach((e) => e.closest('.modal, [role=dialog]').remove())")


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for mobile in (False, True):
        tag = "cellulaire" if mobile else "bureau"
        print(f"== Administrateur, {tag} ==")
        pg = page_admin(b, mobile)
        pg.goto(h.BASE + "/")
        pg.wait_for_selector("#ava-family-btn", state="attached", timeout=60000)
        fermer_nouveautes(pg)
        pg.evaluate("location.hash = '#famille'")
        pg.wait_for_selector("#ava-family.show .fm-plan", timeout=60000)
        pg.click("#ava-family .fm-plan")
        pg.wait_for_selector("#ava-family .fm-plan-t", timeout=20000)
        t = pg.inner_text("#ava-family")
        ok(f"{tag} : titre du plan", "Le plan de ta famille" in t)
        ok(f"{tag} : aperçu, rien n'est encore appliqué", "rien n'est encore appliqué" in t and "sauvegarde complète" in t)
        lignes = pg.locator("#ava-family .fm-plan-t tbody tr").count()
        ok(f"{tag} : une ligne par membre (≥ 3 comptes de test)", lignes >= 3, str(lignes))
        ok(f"{tag} : vérification exacte sur une copie", "chaque membre aurait exactement les réglages prévus" in t)
        ok(f"{tag} : deuxième passage stable", "deuxième passage ne changerait plus rien" in t)
        ok(f"{tag} : liste des changements", "Ce qu'Ava changerait dans Open WebUI" in t)
        if "Rien : tout est déjà en place" in t:  # Open WebUI porte déjà les réglages par personne (installation migrée)
            ok(f"{tag} : Open WebUI déjà conforme : aucun changement proposé", pg.locator("#ava-family .fm-plan-t").count() == 1)
        else:
            ok(f"{tag} : changements regroupés par personne", "Test Enfant : ses propres réglages" in t and "opération(s) en tout" in t)
        ok(f"{tag} : ce que le plan met en place (4 points)", pg.locator("#ava-family .fm-steps li").count() == 4)
        ok(f"{tag} : bouton « Appliquer le plan » (non touché)", pg.locator("#ava-family [data-migrer]").count() == 1)
        ok(f"{tag} : tableau lisible (pas de débordement de page)", pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        pg.click("#ava-family .fm-back")
        pg.locator("#ava-family .fm-card", has_text="Test Enfant").click()
        pg.wait_for_selector("#ava-family [data-voit]", timeout=20000)
        pg.click("#ava-family [data-voit]")
        pg.wait_for_selector("#ava-family .fm-voit", timeout=20000)
        v = pg.inner_text("#ava-family .fm-voit")
        ok(f"{tag} : aperçu de l'enfant", "Lire tes conversations" in v and "appareil" not in v.lower() and "notes" not in v.lower(), v[:120])
        ok(f"{tag} : aucune écriture vers le serveur", not pg.ecritures, "; ".join(pg.ecritures)[:200])
        ok(f"{tag} : 0 erreur JavaScript", not pg.erreurs, "; ".join(pg.erreurs)[:200])
        pg.context.close()

    for slug, titre in (("test-enfant", "Ce que tes parents peuvent voir"), ("test-ado", "Ce que tes parents voient et règlent")):
        print(f"== {slug} ==")
        pg = h.new_page(b, slug, mobile=True)
        pg.ecritures = []
        avant_migration(pg)
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(h.BASE + "/?ava=parents")
        pg.wait_for_selector("#ava-parents.show", timeout=60000)
        t = pg.inner_text("#ava-parents")
        ok(f"{slug} : page ouverte par /?ava=parents", titre in t, t[:80])
        ok(f"{slug} : conversations jamais lues", "Lire tes conversations" in t)
        ok(f"{slug} : rien de promis qui n'existe pas", all(x not in t.lower() for x in ("appareil", "notes", "signal", "recevront ta demande")), t[:300])
        ok(f"{slug} : réglages réels affichés", "Recherche web : oui" in t, t[-300:])
        ok(f"{slug} : filtre et encadrement tels qu'aujourd'hui", ("que tu peux régler" in t and "profil Ado, choisi par tes parents" in t if slug == "test-ado" else "filtrée pour les enfants" in t) and "18 ans" not in t, t[-300:].replace("\n", " / "))
        pg.click("#ava-parents .x")
        pg.wait_for_timeout(800)
        toucher(pg, "#sidebar-toggle-button:visible, #ava-mnav:visible")
        pg.wait_for_selector("#ava-drawer [data-act='parents']", timeout=20000)
        toucher(pg, "#ava-drawer [data-act='parents']")
        pg.wait_for_selector("#ava-parents.show", timeout=20000)
        ok(f"{slug} : entrée du menu", titre in pg.inner_text("#ava-parents"))
        ok(f"{slug} : 0 erreur JavaScript", not errs, "; ".join(errs)[:200])
        ok(f"{slug} : aucune action vers le gardien", not pg.ecritures, pg.ecritures[:2])
        pg.context.close()

    print("== test-adulte ==")
    pg = h.new_page(b, "test-adulte", mobile=True)
    pg.goto(h.BASE + "/")
    pg.wait_for_selector("#ava-drawer", state="attached", timeout=60000)
    pg.wait_for_timeout(3500)
    toucher(pg, "#sidebar-toggle-button:visible, #ava-mnav:visible")
    pg.wait_for_selector("#ava-drawer .dr-row", timeout=20000)
    ok("adulte : pas d'entrée « Ce que mes parents voient »", pg.locator("#ava-drawer [data-act='parents']").count() == 0)
    pg.context.close()
    b.close()

print(f"\n{ok_n} vérifications réussies, {ko_n} échec(s)")
sys.exit(1 if ko_n else 0)
