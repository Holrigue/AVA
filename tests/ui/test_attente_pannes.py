"""Attente et pannes : message pendant l'attente, erreurs en français, « Réessayer », et préchauffage sans file.

Aucun appel au modèle : les réponses et le préchauffage sont interceptés. Par défaut, la page reçoit les fichiers ui/ du
dépôt (rien à déployer) ; « --en-place » vérifie plutôt ce que le serveur sert vraiment.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_attente_pannes.py [--en-place] [attente|pannes|chauffe ...]
"""
import json
import os
import sys
from pathlib import Path

import harness as h
from playwright.sync_api import sync_playwright

UI = Path(__file__).resolve().parents[2] / "ui"
ARGS = sys.argv[1:]
PLACE = "--en-place" in ARGS
PARTIES = [a for a in ARGS if not a.startswith("--")] or ["attente", "ouverture", "pannes", "chauffe"]
CAPT = Path(os.environ["LOCALAPPDATA"]) / "Ava" / "tests-ui" / "attente-pannes"
CAPT.mkdir(parents=True, exist_ok=True)
ok_n = ko_n = 0


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:300]})" if not cond else ""), flush=True)


def servir(fichier, genre):
    return lambda r: r.fulfill(status=200, content_type=genre, body=(UI / fichier).read_text(encoding="utf-8"))


def page(b, slug="test-adulte", mobile=False, chauffes=None, langue=None):
    pg = h.new_page(b, slug, mobile, {"locale": langue} if langue else None)
    pg.js = []
    pg.on("pageerror", lambda e: pg.js.append(str(e)))
    if not PLACE:
        for f, t in (("ava-ui.js", "text/javascript"), ("ava-ui.css", "text/css"), ("loader.js", "text/javascript"), ("kit/autodefense.json", "application/json")):
            pg.route(f"**/static/{f}*", servir(f, t))
    pg.route("**/ollama/api/generate", chauffes or (lambda r: r.fulfill(status=200, content_type="application/json", body="{}")))
    return pg


def accueil(pg, chemin="/"):
    pg.goto(h.BASE + chemin)
    pg.wait_for_selector("#chat-input")
    pg.wait_for_selector("#ava-hello .ava-modes, #ava-search", timeout=20000)


def envoyer(pg, texte):
    """Écrit et envoie, une fois le modèle choisi et le bouton prêts (un script est plus vite qu'une personne)."""
    pg.wait_for_function("(document.getElementById('model-selector-model-button')?.innerText || '').trim().length > 1", timeout=20000)
    pg.locator("#chat-input").click()
    pg.locator("#chat-input").fill(texte)
    for _ in range(5):
        pg.locator("#send-message-button").click(timeout=10000)
        pg.wait_for_timeout(700)
        if pg.locator("#messages-container [id^='message-']").count():
            return
    raise AssertionError("le message n'est jamais parti")


def coupe(corps=None, code=500):
    return (lambda r: r.abort()) if corps is None else (lambda r: r.fulfill(status=code, content_type="application/json", body=json.dumps({"detail": corps})))


BOITE = "#messages-container [data-ava-panne]"
LARGE = "document.documentElement.scrollWidth <= innerWidth + 1"


def attente(b):
    print("== attente")
    for slug, mob, langue, mots in (("test-adulte", True, None, "Ava se prépare"), ("test-enfant", False, "en-US", "Ava is getting ready")):
        pg = page(b, slug, mob, langue=langue)
        accueil(pg)
        pg.route("**/api/chat/completions", lambda r: r.fulfill(status=200, content_type="application/json", body='{"status": true, "task_ids": ["essai-attente"]}'))  # acceptée, jamais de réponse
        envoyer(pg, "Essai d'attente")
        pg.wait_for_selector("#messages-container .animate-cursor-pulse", timeout=10000)
        pg.wait_for_timeout(1500)
        ok(f"{slug} : rien d'affiché dans les premières secondes", not pg.locator("[data-ava-attente]").count())
        pg.wait_for_timeout(4500)
        t = pg.evaluate("document.querySelector('[data-ava-attente]')?.dataset.avaAttente")
        ok(f"{slug} : message après 4 s", (t or "").startswith(mots), t)
        ok(f"{slug} : message réellement affiché", mots in pg.evaluate("getComputedStyle(document.querySelector('[data-ava-attente]'),'::after').content"))
        ok(f"{slug} : lu par les lecteurs d'écran", pg.locator("#ava-attente[role=status]").inner_text() == t)
        pg.wait_for_timeout(7500)
        t = pg.evaluate("document.querySelector('[data-ava-attente]')?.dataset.avaAttente") or ""
        ok(f"{slug} : message plus précis après 12 s", "trentaine" in t or "thirty" in t, t)
        ok(f"{slug} : rien ne dépasse", pg.evaluate(LARGE))
        pg.screenshot(path=str(CAPT / f"attente-{slug}.png"))
        # « Pourquoi ? » : ouvre la fiche, pour l'enfant aussi, sans quitter la conversation ni passer pour une réponse
        pq = pg.locator(".ava-pourquoi")
        ok(f"{slug} : un seul bouton Pourquoi, assez grand", pq.count() == 1 and pq.bounding_box()["height"] >= 44 and pq.is_visible(), pq.count())
        ok(f"{slug} : bouton nommé et lisible", bool(pq.get_attribute("aria-label")) and ("Why" if langue else "Pourquoi") in pg.evaluate("getComputedStyle(document.querySelector('.ava-pourquoi'),'::before').content"))
        avant = pg.evaluate("location.pathname + location.search")
        pq.click()
        pg.wait_for_selector("#ava-tools.show .tb-fiche", timeout=10000)
        ok(f"{slug} : la fiche explique la première réponse", "Pourquoi la première réponse est plus longue" in pg.locator("#ava-tools .tb-fiche").inner_text())
        ok(f"{slug} : la fiche ne dépasse pas", pg.evaluate(LARGE))
        pg.wait_for_timeout(600)
        pg.screenshot(path=str(CAPT / f"fiche-{slug}.png"))
        pg.locator("#ava-tools .x").click()
        pg.wait_for_timeout(1500)
        ok(f"{slug} : retour à la même conversation, qui attend toujours", pg.evaluate("location.pathname + location.search") == avant and pg.locator("[data-ava-attente]").count() == 1 and pq.count() == 1)
        # Mode Web : une étape en cours parle d'elle-même ; terminée, le message revient (page modifiée comme le fait Open WebUI)
        pg.evaluate("""() => { const c = [...document.querySelectorAll('#messages-container #response-content-container')].pop();
            c.querySelector('.animate-cursor-pulse').parentElement.remove();
            c.insertAdjacentHTML('beforebegin', '<div class="status-description"><div class="shimmer">Recherche…</div></div>'); }""")
        pg.wait_for_timeout(1500)
        ok(f"{slug} : étape en cours, pas de message en double", not pg.locator("[data-ava-attente], .ava-pourquoi").count() and not pg.locator("#ava-attente").inner_text())
        pg.evaluate("document.querySelector('.status-description .shimmer').className = ''")
        pg.wait_for_timeout(6000)
        ok(f"{slug} : étape terminée et toujours rien, le message revient", mots in (pg.evaluate("document.querySelector('[data-ava-attente]')?.dataset.avaAttente") or ""))
        pg.evaluate("[...document.querySelectorAll('#messages-container #response-content-container .markdown-prose')].pop().textContent = 'Bonjour'")
        pg.wait_for_timeout(1500)
        ok(f"{slug} : le message disparaît au premier mot", not pg.locator("[data-ava-attente], .ava-pourquoi").count() and not pg.locator("#ava-attente").inner_text())
        ok(f"{slug} : aucune erreur JavaScript", not pg.js, pg.js)
        pg.context.close()


def ouverture(b):
    print("== ouverture")
    for nom, deja, mots in (("premier", False, "Première ouverture"), ("retour", True, "connexion semble")):
        pg = page(b, mobile=True)
        if not deja:
            pg.add_init_script("if (!sessionStorage.vu) { sessionStorage.vu = 1; localStorage.removeItem('token'); localStorage.removeItem('ava-ouverte'); }")
        tenir = {"oui": True}
        retenues = []
        pg.route("**/api/config", lambda r: retenues.append(r) if tenir["oui"] else r.continue_())  # l'application attend cette réponse
        pg.goto(h.BASE + "/", wait_until="commit")
        pg.wait_for_selector("#splash-screen", state="attached")
        pg.wait_for_timeout(1500)
        ok(f"{nom} : rien dans les premières secondes", not pg.locator("#ava-ouverture").count())
        pg.wait_for_timeout(3000)
        t = pg.locator("#ava-ouverture").inner_text() if pg.locator("#ava-ouverture").count() else ""
        ok(f"{nom} : l'écran de démarrage explique", mots in t, t)
        ok(f"{nom} : visible et rien ne dépasse", bool(t) and pg.locator("#ava-ouverture").is_visible() and pg.evaluate(LARGE))
        pg.screenshot(path=str(CAPT / f"ouverture-{nom}.png"))
        tenir["oui"] = False
        for r in retenues:
            r.continue_()
        pg.wait_for_selector("#splash-screen", state="detached", timeout=20000)
        pg.wait_for_timeout(700)
        ok(f"{nom} : disparaît avec l'écran, et l'appareil s'en souvient", not pg.locator("#ava-ouverture").count() and pg.evaluate("localStorage.getItem('ava-ouverte')") == "1")
        ok(f"{nom} : aucune erreur JavaScript", not pg.js, pg.js)
        pg.context.close()


def pannes(b):
    print("== pannes")
    pg = page(b, mobile=True)
    accueil(pg)
    envois = []
    pg.route("**/api/chat/completions", lambda r: (envois.append(1), r.abort()))
    envoyer(pg, "Essai de panne")
    pg.wait_for_selector(BOITE, timeout=10000)
    pg.wait_for_timeout(400)
    t = pg.locator(BOITE).inner_text()
    ok("connexion coupée : dit en français", "La connexion avec Ava est coupée" in t and "Failed" not in t, t)
    ok("connexion coupée : texte d'origine gardé en infobulle", pg.locator(BOITE).get_attribute("title") == "Failed to fetch")
    ok("avis passager : en français", "Failed" not in " ".join(pg.locator("[data-sonner-toast]").all_inner_texts()))
    r = pg.locator(BOITE + " .ava-relance")
    ok("un seul bouton Réessayer, assez grand", r.count() == 1 and r.bounding_box()["height"] >= 44, r.count())
    ok("rien ne dépasse", pg.evaluate(LARGE))
    pg.screenshot(path=str(CAPT / "panne-cellulaire.png"))
    n = len(envois)
    r.click()
    pg.wait_for_timeout(3000)
    ok("Réessayer renvoie la question une fois", len(envois) == n + 1, envois)
    ok("après un 2e échec : encore un seul bouton", pg.locator(".ava-relance").count() == 1)
    ok("aucune erreur JavaScript", not pg.js, pg.js)
    pg.context.close()

    pg = page(b)
    accueil(pg)
    pause = "Ava fait une petite pause, elle revient bientôt. Ta question est gardée ici : renvoie-la un peu plus tard."
    regle = "Ce compte est en pause : parles-en à ton parent."
    for nom, corps, attendu, bouton in (
            ("moteur en panne", "Ollama: 500, message=Internal Server Error", "Ava a eu un pépin", "Réessayer"),
            ("serveur injoignable", "Open WebUI: Server Connection Error", "Ava a eu un pépin", "Réessayer"),
            ("modèle absent", "Model not found", "pas disponible pour l'instant", "Retour à l'accueil"),
            ("pause pendant un jeu", pause, pause, "Réessayer"),
            ("règle de la famille", regle, regle, None)):
        accueil(pg)
        pg.unroute("**/api/chat/completions")
        pg.route("**/api/chat/completions", coupe(corps))
        envoyer(pg, "Essai " + nom)
        pg.wait_for_selector("#messages-container .chat-assistant div.rounded-2xl > .markdown-prose", timeout=10000)
        pg.wait_for_timeout(1200)
        t = pg.locator("#messages-container .chat-assistant").last.inner_text()
        ok(f"{nom} : bon message", attendu in t, t)
        b2 = pg.locator("#messages-container .ava-relance").all_inner_texts()
        ok(f"{nom} : bouton {bouton}", b2 == ([bouton] if bouton else []), b2)
    pg.goto(h.BASE + "/page-qui-n-existe-pas")
    pg.wait_for_selector(".ava-panne", timeout=10000)
    t = pg.locator("#main-content").inner_text()
    ok("page introuvable : en français", "Cette page n'existe pas" in t and "Not Found" not in t, t)
    pg.screenshot(path=str(CAPT / "404.png"))
    pg.locator(".ava-panne a").click()
    pg.wait_for_selector("#chat-input", timeout=15000)
    ok("page introuvable : retour à l'accueil", pg.url.rstrip("/") == h.BASE, pg.url)
    ok("aucune erreur JavaScript", not pg.js, pg.js)
    pg.context.close()

    pg = page(b, mobile=True)
    pg.route("**/api/config", lambda r: r.abort())
    pg.goto(h.BASE + "/")
    pg.wait_for_selector(".ava-panne", timeout=20000)
    t = pg.locator("#main-content").inner_text()
    ok("serveur éteint à l'ouverture : message d'Ava, sans jargon", "Ava ne répond pas" in t and "Backend" not in t and "Discord" not in t, t)
    pg.screenshot(path=str(CAPT / "serveur-eteint.png"))
    pg.unroute("**/api/config")
    pg.wait_for_selector("#ava-hello .ava-modes", timeout=20000)
    ok("serveur de retour : l'accueil revient tout seul", pg.url.rstrip("/") == h.BASE, pg.url)
    pg.context.close()


def chauffe(b):
    print("== préchauffage")
    recu, tenus = [], []

    def lent(r):  # la première demande reste en cours, comme un vrai chargement
        recu.append(json.loads(r.request.post_data)["model"])
        tenus.append(r)
    fin = lambda r: r.fulfill(status=200, content_type="application/json", body="{}")  # noqa: E731
    pg = page(b, chauffes=lent)
    accueil(pg)
    pg.goto(h.BASE + "/?ava=notes")
    pg.wait_for_timeout(2500)
    ok("page quittée tout de suite : rien n'est demandé", recu == [], recu)
    accueil(pg)
    pg.wait_for_timeout(3000)
    ok("arrêt sur l'accueil : une seule demande", len(recu) == 1, recu)
    accueil(pg, "/?model=ava-famille-code")
    pg.wait_for_timeout(3000)
    ok("autre mode, même modèle : pas de nouvelle demande", len(recu) == 1, recu)
    accueil(pg, "/?model=ava-famille-web")
    pg.wait_for_timeout(3000)
    ok("autre modèle pendant un chargement : on attend", len(recu) == 1, recu)
    accueil(pg)
    pg.wait_for_timeout(5000)
    ok("revenu à Ava : le mode Web n'est jamais demandé", len(recu) == 1, recu)
    pg.context.close()

    recu.clear()

    def attendre(n):  # jusqu'à 12 s : sur un PC occupé, la page met plus de temps à s'installer
        for _ in range(48):
            if len(recu) >= n:
                break
            pg.wait_for_timeout(250)
        pg.wait_for_timeout(300)
    pg = page(b, chauffes=lambda r: (recu.append(json.loads(r.request.post_data)["model"]), fin(r)))
    accueil(pg)
    attendre(1)
    accueil(pg, "/?model=ava-famille-web")
    attendre(2)
    ok("chargement fini, on reste sur Web : son modèle est demandé", len(recu) == 2 and recu[0] != recu[1], recu)
    pg.goto(h.BASE + "/?ava=recherche")
    pg.wait_for_selector(".sr-box input")
    pg.wait_for_timeout(1500)
    ok("page de recherche : le modèle du résumé est demandé", len(recu) == 3 and recu[2] == recu[0], recu)
    pg.reload()
    pg.wait_for_selector(".sr-box input")
    pg.wait_for_timeout(1500)
    ok("rechargée : pas de nouvelle demande", len(recu) == 3, recu)
    ok("aucune erreur JavaScript", not pg.js, pg.js)
    pg.context.close()


with sync_playwright() as p:
    nav = p.chromium.launch(channel="msedge")
    for nom in PARTIES:
        {"attente": attente, "ouverture": ouverture, "pannes": pannes, "chauffe": chauffe}[nom](nav)
    nav.close()
print(f"\n{ok_n} réussis, {ko_n} échecs")
sys.exit(bool(ko_n))
