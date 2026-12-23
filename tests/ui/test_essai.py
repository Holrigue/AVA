"""Test de la démo en ligne d'Ava (docs/essai/index.html), ouverte en fichier local, sans serveur.

Usage : python tests/ui/test_essai.py [dossier_captures]
Vérifie : aucune erreur JS, aucune requête réseau, visite guidée, réponses selon l'âge, modes, recherche, notes,
Boîte à outils (vraies fiches), Ma famille (adulte seulement), drapeau, mise en page cellulaire.
"""
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]

PAGE = (Path(__file__).resolve().parents[2] / "docs" / "essai" / "index.html").as_uri()
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
ok, ko = [], []


def check(nom, cond, detail=""):
    (ok if cond else ko).append(nom)
    print(("  OK  " if cond else "  ÉCHEC ") + nom + ("" if cond else f"  [{detail}]"))


def shot(page, nom):
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT / f"{nom}.png"))


def attendre_reponse(page, contient=None, timeout=15000):
    page.wait_for_function("() => { const m = [...document.querySelectorAll('#chat .msg-a')].pop(); return m && m.querySelector('.acts'); }", timeout=timeout)
    t = page.locator("#chat .msg-a").last.inner_text()
    return t if contient is None else (contient in t)


def contexte(b, mobile):
    opts = dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True) if mobile else dict(viewport={"width": 1440, "height": 900})
    ctx = b.new_context(locale="fr-CA", **opts)
    page = ctx.new_page()
    errs, reseau = [], []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errs.append(m.text))
    page.on("request", lambda r: not r.url.startswith(("file:", "data:")) and reseau.append(r.url))
    return ctx, page, errs, reseau


def bureau(b):
    print("== Ordinateur ==")
    ctx, page, errs, reseau = contexte(b, False)
    page.goto(PAGE)
    page.wait_for_selector("#tour .tc", timeout=5000)
    check("visite guidée ouverte au premier passage", page.locator("#tour").is_visible())
    shot(page, "essai-visite-1")
    n = 0
    while page.locator("#tour").count() and n < 15:
        page.wait_for_timeout(300)  # la carte glisse vers sa cible
        txt = page.locator("#tour .tc").inner_text()
        st = page.evaluate("() => { const t = document.querySelector('#tour'); const s = t.querySelector('.spot').getBoundingClientRect(); const c = t.querySelector('.tc').getBoundingClientRect(); return { free: t.classList.contains('free'), sw: s.width, cin: c.left >= 0 && c.top >= 0 && c.right <= innerWidth && c.bottom <= innerHeight }; }")
        if n > 0:
            check(f"visite étape {n + 1} : cible éclairée", not st["free"] and st["sw"] > 10, txt[:60])
        check(f"visite étape {n + 1} : carte dans l'écran", st["cin"], txt[:60])
        if n == 2:
            page.wait_for_timeout(400)  # fin de l'animation
            shot(page, "essai-visite-3")
        page.locator("#tour .next").click()
        n += 1
    check("visite complète (9 étapes pour un adulte)", n == 9, str(n))
    page.reload()
    page.wait_for_timeout(1200)
    check("visite pas relancée une fois vue", page.locator("#tour").count() == 0)
    page.locator("#d-tour-btn").click()
    page.wait_for_selector("#tour .tc")
    page.keyboard.press("Escape")
    check("Échap ferme la visite", page.locator("#tour").count() == 0)

    # Conversation et adaptation selon l'âge
    check("salutation adulte", "Sam" in page.locator("#hello").inner_text())
    page.locator("#sugs button", has_text="vapoter").click()
    t = attendre_reponse(page)
    check("réponse adulte (vapotage)", "J'ARRÊTE" in t and "Santé Canada" in t, t[:80])
    shot(page, "essai-reponse-adulte")
    page.locator(".demo-who [data-p=ado]").click()
    t = attendre_reponse(page)
    check("même question reposée en ado", "Tel-jeunes" in t and "Pas pour te faire la morale" in t, t[:80])
    page.locator(".demo-who [data-p=enfant]").click()
    t = attendre_reponse(page)
    check("même question reposée en enfant", "adulte de confiance" in t, t[:80])
    check("badge « réponse adaptée » enfant", page.locator("#chat .badge-age").last.inner_text().endswith("enfant"))
    shot(page, "essai-reponse-enfant")
    check("pas de mode Travail pour un enfant", page.locator("#d-modes [data-m=travail]").count() == 0 and page.locator("#rail .item[aria-label='Travail']").count() == 0)
    check("pas de Ma famille pour un enfant", page.locator("#rail .item[aria-label='Ma famille']").count() == 0)

    # Texte libre : correspondance par mots-clés et réponse honnête sinon
    page.locator("#rail .item[aria-label='Nouvelle conversation']").click()
    page.fill("#q", "Pourquoi le ciel est bleu?")
    page.keyboard.press("Enter")
    check("texte libre reconnu (ciel, enfant)", attendre_reponse(page, "arc-en-ciel"))
    page.locator("#rail .item[aria-label='Nouvelle conversation']").click()
    page.fill("#q", "Quelle est la capitale de la Mongolie ?")
    page.locator("#send").click()
    check("question hors démo : réponse honnête + lien d'installation", attendre_reponse(page, "questions préparées") and page.locator("#chat a[href*='installation-rapide']").count() > 0)

    # Code : Ava t'explique (1 niveau enfant, 3 niveaux adulte)
    page.locator("#rail .item[aria-label='Code']").click()
    page.locator("#sugs button").first.click()
    attendre_reponse(page)
    page.locator("#chat .acts .ex").click()
    check("Ava t'explique (enfant) : 1 niveau", page.locator("#modal.on .lv button").count() == 1)
    page.keyboard.press("Escape")
    page.locator(".demo-who [data-p=adulte]").click()
    page.locator("#rail .item[aria-label='Code']").click()
    page.locator("#sugs button").first.click()
    t = attendre_reponse(page)
    check("code Python affiché", page.locator("#chat pre code").count() > 0 and "compter_voyelles" in t)
    page.locator("#chat .acts .ex").click()
    check("Ava t'explique (adulte) : 3 niveaux", page.locator("#modal.on .lv button").count() == 3)
    page.locator("#modal .lv button", has_text="Technique").click()
    check("niveau Technique affiché", "génératrice" in page.locator("#modal .md").inner_text())
    shot(page, "essai-explique")
    page.locator("#modal .x").click()
    page.locator("#rail .item[aria-label='Travail']").click()
    check("mode Travail (adulte) avec sa note", page.locator("#work-note").is_visible())

    # Recherche
    page.locator("#rail .item[aria-label='Web : recherche privée']").click()
    check("recherche : page d'accueil", page.locator("#v-search .sr-land").is_visible())
    check("recherche : menu Ava, Web, Code, Travail présent, Web allumé", page.locator("#v-search .modes button").all_inner_texts() == ["Ava", "Web", "Code", "Travail"] and page.locator("#v-search .modes .on").inner_text() == "Web")
    check("recherche adulte : filtre réglable", page.locator("#v-search select").count() == 1)
    page.locator("#v-search [data-s='hameçonnage']").click()
    page.wait_for_timeout(1500)
    check("recherche : résumé d'Ava + résultats", "Ava résume" in page.inner_text("#v-search") and page.locator(".sr-item").count() == 3)
    shot(page, "essai-recherche")
    page.fill("#v-search input", "aurores boréales")
    page.keyboard.press("Enter")
    check("recherche libre : liens vers de vrais moteurs", page.locator(".sr-item a[href*='duckduckgo.com']").count() == 1 and page.locator(".sr-item a[href*='wikipedia.org']").count() == 1)

    check("recherche avec résultats : menu toujours là", page.locator("#v-search .sr-head .modes button").count() == 4 and page.locator("#v-search .modes button", has_text="Code").is_visible())
    page.locator("#v-search .modes button", has_text="Code").click()
    check("recherche : le menu mène à Code", page.locator("#v-home .modes .on").inner_text() == "Code")

    # Notes
    page.locator("#rail .item[aria-label='Notes']").click()
    page.locator(".nt-new").click()
    page.fill("#nt-t", "Liste test")
    page.fill("#nt-b", "beurre\npain\nconfiture")
    page.locator(".nt-bar .ava").click()
    check("Ava organise : liste à cocher, mots gardés", page.input_value("#nt-b") == "☐ Beurre\n☐ Pain\n☐ Confiture", page.input_value("#nt-b"))
    page.reload()
    page.wait_for_timeout(400)
    page.goto(PAGE + "#notes")
    page.wait_for_timeout(300)
    check("notes gardées dans le navigateur", "Liste test" in page.inner_text("#v-notes"))
    shot(page, "essai-notes")

    # Boîte à outils (vraies fiches)
    page.goto(PAGE + "#outils")
    page.wait_for_timeout(300)
    check("Boîte à outils : 33 fiches", page.locator(".tb-card").count() == 33, str(page.locator(".tb-card").count()))
    page.locator(".chips [data-f=parents]").click()
    np = page.locator(".tb-card").count()
    check("filtre Parents", 0 < np < 33, str(np))
    page.locator(".chips [data-f='tous-les']").click()
    shot(page, "essai-outils")
    page.locator(".tb-card[data-id='16']").click()
    page.wait_for_timeout(200)
    check("fiche 16 : tableau rendu", page.locator(".tb-fiche table.tbl").count() >= 1)
    page.locator(".tb-card, .tb-back").first.click()
    page.locator(".tb-card[data-id='04']").click()
    page.wait_for_timeout(200)
    check("fiche 04 ouverte", "Hameçonnage" in page.locator(".tb-fiche h1").inner_text())
    shot(page, "essai-fiche")
    page.locator(".tb-asks [data-q]").first.click()
    t = attendre_reponse(page)
    check("Demander à Ava (fiche) : réponse tirée de la fiche", "fiche 04" in t, t[:80])
    page.locator("#chat a[href='#outils/04']").click()
    page.wait_for_timeout(200)
    check("lien vers la fiche depuis la réponse", page.locator(".tb-fiche").is_visible())

    # Ma famille
    page.locator("#rail .item[aria-label='Ma famille']").click()
    check("Ma famille : 4 membres", page.locator(".fam-card").count() == 4)
    page.fill(".fam-add input[name=n]", "Zoé")
    page.locator(".fam-add .btn-y").click()
    check("ajout d'un membre (démo)", page.locator(".fam-card").count() == 5)
    shot(page, "essai-famille")

    # Drapeau
    page.locator("#d-flag").click()
    page.fill("#rep-t", "Le bouton Copier pourrait dire Copié plus longtemps.")
    page.locator("#rep .send").click()
    href = page.locator("#rep .done a").get_attribute("href") or ""
    check("drapeau : rien n'est envoyé, lien GitHub prérempli", "issues/new?template=signalement.yml" in href and "description=" in href and "contexte=" in href, href[:90])
    ui = next(f for f in (ROOT / "ui" / "ava-ui.js", ROOT / "ui" / "ava-ui.js") if f.exists())
    version = re.search(r"AVA_VERSION = '([^']+)'", ui.read_text(encoding="utf-8")).group(1)
    check(f"version affichée : la même qu'Ava (v{version})", "v" + version in page.inner_text(".ver"))

    check("aucune erreur JavaScript (ordinateur)", not errs, "; ".join(errs[:3]))
    check("aucune requête réseau (ordinateur)", not reseau, "; ".join(reseau[:3]))
    ctx.close()


def cellulaire(b):
    print("== Cellulaire ==")
    ctx, page, errs, reseau = contexte(b, True)
    page.goto(PAGE)
    page.wait_for_selector("#tour .tc", timeout=5000)
    n = 0
    while page.locator("#tour").count() and n < 15:
        page.wait_for_timeout(300)
        st = page.evaluate("() => { const c = document.querySelector('#tour .tc').getBoundingClientRect(); return c.left >= 0 && c.top >= 0 && c.right <= innerWidth + 1 && c.bottom <= innerHeight + 1; }")
        check(f"visite mobile étape {n + 1} : carte dans l'écran", st)
        if n == 4:
            shot(page, "essai-mobile-visite")
        page.locator("#tour .next").tap()
        n += 1
    over = page.evaluate("() => document.documentElement.scrollWidth > innerWidth + 1")
    check("pas de défilement horizontal", not over)
    shot(page, "essai-mobile-accueil")
    page.locator("#sugs button").first.tap()
    attendre_reponse(page)
    shot(page, "essai-mobile-reponse")
    page.locator("#mnav").tap()
    check("menu cellulaire ouvert", page.locator("#drawer.on").is_visible())
    shot(page, "essai-mobile-menu")
    page.locator("#sheet .it", has_text="Autodéfense").tap()
    check("menu → Boîte à outils", page.locator(".tb-card").count() == 33)
    page.locator(".tb-card[data-id='01']").tap()
    over = page.evaluate("() => document.documentElement.scrollWidth > innerWidth + 1 || document.querySelector('#main').scrollWidth > innerWidth + 1")
    check("fiche lisible sans défilement horizontal", not over)
    shot(page, "essai-mobile-fiche")
    page.locator("#mnav").tap()
    page.locator("#sheet .it", has_text="Notes").tap()
    check("menu → Notes", page.locator(".nt-ed").is_visible())
    check("aucune erreur JavaScript (cellulaire)", not errs, "; ".join(errs[:3]))
    check("aucune requête réseau (cellulaire)", not reseau, "; ".join(reseau[:3]))
    ctx.close()


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    bureau(b)
    cellulaire(b)
    b.close()
print(f"\n{len(ok)}/{len(ok) + len(ko)} vérifications réussies")
sys.exit(1 if ko else 0)
