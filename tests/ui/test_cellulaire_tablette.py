"""Cellulaire et tablette : « Mon compte » dans le menu d'Ava, téléphone à l'horizontale, coin du drapeau, version d'Open WebUI cachée.

Aucun appel au modèle. Comptes de test seulement ; les conversations créées sont supprimées. Par défaut, la page reçoit les
fichiers ui/ du dépôt ; « --en-place » vérifie ce que le serveur sert vraiment. Le clavier du téléphone est simulé (écran
raccourci, comme sur Android) : un vrai appareil reste à essayer.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_cellulaire_tablette.py [--en-place] [compte|paysage|coin|version ...]
"""
import json
import os
import sys
import time
import uuid
from pathlib import Path

import harness as h
import requests
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
UI = Path(__file__).resolve().parents[2] / "ui"
PLACE = "--en-place" in sys.argv
PARTIES = [a for a in sys.argv[1:] if not a.startswith("--")] or ["compte", "paysage", "coin", "version"]
CAPT = Path(os.environ["LOCALAPPDATA"]) / "Ava" / "tests-ui" / "cellulaire-tablette"
CAPT.mkdir(parents=True, exist_ok=True)
ok_n = ko_n = 0


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:400]})" if not cond else ""), flush=True)


def servir(fichier, genre):
    return lambda r: r.fulfill(status=200, content_type=genre, body=(UI / fichier).read_text(encoding="utf-8"))


def page(b, l, ht, slug="test-adulte", tactile=True, theme="dark"):
    ctx = b.new_context(viewport={"width": l, "height": ht}, is_mobile=tactile, has_touch=tactile, locale="fr-CA", color_scheme=theme)
    store = {"token": h.token(slug), "theme": theme, "locale": "fr-CA", "ava-visite-off": "1"}
    # une seule fois par onglet : sinon le jeton reviendrait après une déconnexion
    ctx.add_init_script("(() => { if (!location.protocol.startsWith('http') || window.name === 'pret') return; window.name = 'pret'; const s = %s; for (const k in s) localStorage.setItem(k, s[k]); })()" % json.dumps(store))
    pg = ctx.new_page()
    pg.js = []
    pg.on("pageerror", lambda e: pg.js.append(str(e)))
    if not PLACE:
        for f, t in (("ava-ui.js", "text/javascript"), ("ava-ui.css", "text/css")):
            pg.route(f"**/static/{f}*", servir(f, t))
    pg.route("**/ollama/api/generate", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
    pg.route("**/api/chat/completions", lambda r: r.abort())
    return pg


def ouvrir(pg, chemin):
    pg.goto(h.BASE + chemin)
    pg.wait_for_selector("#chat-input", timeout=30000)
    pg.wait_for_selector("#ava-drawer", state="attached")
    pg.wait_for_timeout(1800)


def conversation(slug="test-adulte"):
    ids, t = [str(uuid.uuid4()) for _ in range(2)], int(time.time())
    msgs = [{"id": ids[0], "parentId": None, "childrenIds": [ids[1]], "role": "user", "content": "Essai", "timestamp": t, "models": ["ava-famille"]},
            {"id": ids[1], "parentId": ids[0], "childrenIds": [], "role": "assistant", "content": "Texte fictif. " * 200, "timestamp": t, "model": "ava-famille", "done": True}]
    chat = {"title": "Essai cellulaire", "models": ["ava-famille"], "messages": msgs, "history": {"messages": {m["id"]: m for m in msgs}, "currentId": ids[1]}}
    r = requests.post(h.BASE + "/api/v1/chats/new", headers={"Authorization": "Bearer " + h.token(slug)}, json={"chat": chat}, timeout=30)
    r.raise_for_status()
    return r.json()["id"]


def effacer(cid, slug="test-adulte"):
    requests.delete(h.BASE + f"/api/v1/chats/{cid}", headers={"Authorization": "Bearer " + h.token(slug)}, timeout=30)


MENUS = "() => [...document.querySelectorAll('#ava-mnav, #ava-tabs-menu, #sidebar-toggle-button')].filter((e) => !e.closest('#sidebar') && e.getClientRects().length).map((e) => { const r = e.getBoundingClientRect(); return [e.id, r.x, r.y, r.width, r.height]; })"


def menu(pg):
    pg.locator("#ava-tabs-menu:visible, #sidebar-toggle-button:visible, #ava-mnav:visible").first.tap()
    pg.wait_for_function("() => document.documentElement.classList.contains('ava-drawer-open')")
    pg.wait_for_timeout(500)


def compte(b):
    print("== mon compte")
    for nom, l, ht, slug in (("portrait", 390, 844, "test-adulte"), ("horizontal", 844, 390, "test-adulte"), ("enfant", 390, 844, "test-enfant")):
        pg = page(b, l, ht, slug)
        ouvrir(pg, "/")
        menu(pg)
        pg.locator("#ava-drawer .dr-who").tap()
        pg.wait_for_timeout(500)
        vus = pg.evaluate("""() => [...document.querySelectorAll('#ava-drawer .dr-compte button')].map((x) => { const r = x.getBoundingClientRect(), e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
          return [x.innerText.trim(), !!e && x.contains(e), r.height >= 44]; })""")
        ok(f"{nom} : Réglages et Se déconnecter, dans le menu d'Ava, touchables", vus == [["Réglages", True, True], ["Se déconnecter", True, True]], vus)
        ok(f"{nom} : l'ancien menu ne s'ouvre pas", not pg.locator("[role=menu][data-dropdown]:visible").count() and not pg.evaluate("document.documentElement.classList.contains('ava-sidebar-open')"))
        ok(f"{nom} : état annoncé (aria-expanded)", pg.get_attribute("#ava-drawer .dr-who", "aria-expanded") == "true")
        pg.screenshot(path=str(CAPT / f"compte-{nom}.png"))
        if nom == "portrait":
            pg.locator("#ava-drawer .dr-who").tap()
            ok("un deuxième toucher referme", not pg.locator("#ava-drawer .dr-compte").count())
            pg.locator("#ava-drawer .dr-who").tap()
            pg.locator("#ava-drawer .dr-compte [data-act=settings]").tap()
            pg.wait_for_url("**/settings/**", timeout=15000)
            ok("Réglages s'ouvre et le menu se ferme", not pg.evaluate("document.documentElement.classList.contains('ava-drawer-open')"))
            ouvrir(pg, "/")
            menu(pg)
            ok("rouvert : Mon compte est replié", not pg.locator("#ava-drawer .dr-compte").count())
            pg.locator("#ava-drawer .dr-who").tap()
            pg.route("**/api/v1/auths/signout", lambda r: r.abort())
            pg.locator("#ava-drawer [data-act=sortir]").tap()
            pg.wait_for_timeout(700)
            ok("serveur muet : on le dit et la session reste", "pas marché" in pg.inner_text("#ava-drawer .dr-compte") and pg.evaluate("!!localStorage.token"))
            pg.unroute("**/api/v1/auths/signout")
            with pg.expect_response("**/api/v1/auths/signout") as rep:
                pg.locator("#ava-drawer [data-act=sortir]").tap()
            pg.wait_for_url("**/auth*", timeout=20000)
            pg.wait_for_timeout(1500)
            ok("vraie déconnexion : page de connexion, jeton et témoin effacés", rep.value.status == 200 and "/auth" in pg.url and not pg.evaluate("localStorage.token")
               and not [c for c in pg.context.cookies() if c["name"] == "token" and c["value"]], (rep.value.status, pg.url))
        ok(f"{nom} : aucune erreur JavaScript", not pg.js, pg.js)
        pg.context.close()


def boite(pg, sel):
    return pg.evaluate("(s) => { const e = [...document.querySelectorAll(s)].find((x) => x.getClientRects().length && getComputedStyle(x).visibility !== 'hidden'); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, d: r.right, b: r.bottom }; }", sel)


def paysage(b):
    print("== téléphone à l'horizontale")
    cid = conversation()
    try:
        for l, ht, clavier in ((844, 390, 190), (740, 360, 170), (932, 430, 214)):
            pg = page(b, l, ht)
            for ou, chemin in (("accueil", "/"), ("conversation", "/c/" + cid)):
                nom = f"{l}x{ht} {ou}"
                ouvrir(pg, chemin)
                m = pg.evaluate(MENUS)
                ok(f"{nom} : un seul bouton Menu, entier dans l'écran", len(m) == 1 and m[0][2] >= 0, m)
                if ou == "accueil":
                    ok(f"{nom} : modes visibles sans clavier", pg.locator("#ava-hello .ava-modes").is_visible())
                pg.locator("#chat-input").tap()
                pg.locator("#chat-input").fill("Bonjour Ava")
                pg.set_viewport_size({"width": l, "height": clavier})
                pg.wait_for_timeout(900)
                e, z = boite(pg, "#send-message-button"), boite(pg, "#chat-input")
                ok(f"{nom}, clavier ouvert ({clavier} px) : texte et envoi visibles", e and z and e["b"] <= clavier and z["y"] >= 0 and e["d"] <= l, (e, z))
                ok(f"{nom}, clavier ouvert : toujours un seul Menu", len(pg.evaluate(MENUS)) == 1)
                m = boite(pg, "#ava-tabs-menu, #sidebar-toggle-button, #ava-mnav")
                c = boite(pg, "#message-input-container")
                ok(f"{nom}, clavier ouvert : le Menu ne couvre pas la zone de texte", m and c and (m["b"] <= c["y"] + 1 or m["d"] <= c["x"]), (m, c))
                pg.screenshot(path=str(CAPT / f"paysage-{l}-{ou}-clavier.png"))
                pg.set_viewport_size({"width": l, "height": ht})
                pg.wait_for_timeout(300)
                pg.screenshot(path=str(CAPT / f"paysage-{l}-{ou}.png"))
                menu(pg)
                ok(f"{nom} : le bouton ouvre le menu d'Ava", pg.locator("#ava-drawer .dr-new").is_visible())
            ok(f"{l}x{ht} : aucune erreur JavaScript", not pg.js, pg.js)
            pg.context.close()
    finally:
        effacer(cid)


CROISE = """() => { const v = (s) => [...document.querySelectorAll(s)].filter((x) => x.getClientRects().length && getComputedStyle(x).visibility !== 'hidden').map((x) => x.getBoundingClientRect());
  const c = v('#message-input-container')[0]; const t = (r) => r.x < c.right && r.right > c.x && r.y < c.bottom && r.bottom > c.y;
  const rail = v('#ava-rail')[0], items = v('#ava-rail .item');
  return { drapeau: v('#ava-report-btn').length, rail: v('#ava-report-rail').length, version: v('#ava-version').length, couvre: v('#ava-report-btn, #ava-version').some(t), railEntier: !!rail && rail.bottom <= innerHeight && items.every((r) => r.bottom <= rail.bottom && r.y >= rail.y) }; }"""


def coin(b):
    print("== drapeau et version")
    cid = conversation()
    try:
        for l, ht, tactile, theme in ((820, 1180, True, "dark"), (768, 1024, True, "light"), (1024, 768, True, "dark"), (1180, 820, True, "dark"), (1280, 720, False, "dark"), (1440, 900, False, "light")):
            pg = page(b, l, ht, tactile=tactile, theme=theme)
            for ou, chemin in (("accueil", "/"), ("conversation", "/c/" + cid)):
                ouvrir(pg, chemin)
                r = pg.evaluate(CROISE)
                ok(f"{l}x{ht} {ou} : rien ne couvre la zone de texte, un seul drapeau, rail entier", not r["couvre"] and r["drapeau"] + r["rail"] == 1 and r["railEntier"], r)
                pg.screenshot(path=str(CAPT / f"coin-{l}-{ou}.png"))
                if l == 1440:
                    ok(f"{l} {ou} : à l'ordinateur, drapeau et version gardent leur coin", r["drapeau"] == 1 and r["version"] == 1, r)
                if l == 820 and ou == "conversation":
                    pg.locator("#ava-report-rail").tap()
                    pg.wait_for_timeout(400)
                    ok("tablette : le drapeau du rail ouvre « Une observation ? », entière dans l'écran", pg.locator("#ava-report.show").is_visible() and boite(pg, "#ava-report")["d"] <= l, boite(pg, "#ava-report"))
                    pg.screenshot(path=str(CAPT / "coin-820-signaler.png"))
                    pg.keyboard.press("Escape")
                    pg.wait_for_timeout(300)
                    ok("tablette : Échap referme", not pg.locator("#ava-report.show").count())
            if l == 1280:  # barre latérale ouverte : la zone de texte va plus loin à droite
                pg.locator("#ava-recent-btn").click()
                pg.wait_for_timeout(1800)
                r = pg.evaluate(CROISE)
                ok("1280, conversations ouvertes : rien ne couvre la zone de texte", not r["couvre"] and r["drapeau"] + r["rail"] == 1, r)
            ok(f"{l}x{ht} : aucune erreur JavaScript", not pg.js, pg.js)
            pg.context.close()
    finally:
        effacer(cid)


def version(b):
    print("== version d'Open WebUI à l'accueil")
    vue = "() => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) if (/\\bv\\d+\\.\\d+\\.\\d+/.test(n.nodeValue) && n.parentElement.getClientRects().length && !n.parentElement.closest('#ava-version, #ava-drawer, script, style')) return n.nodeValue; return ''; }"
    for nom, l, ht, t in (("cellulaire", 390, 844, True), ("ordinateur", 1440, 900, False)):
        pg = page(b, l, ht, tactile=t)
        ouvrir(pg, "/")
        pg.locator("#chat-input").fill("Bonjour Ava, voici un brouillon")
        pg.wait_for_timeout(1000)
        ok(f"{nom} : aucun numéro de version avec un brouillon", pg.evaluate(vue) == "", pg.evaluate(vue))
        pg.locator("#chat-input").fill("")
        pg.wait_for_timeout(1000)
        ok(f"{nom} : les suggestions de départ reviennent", pg.locator(".mx-5 button:visible").count() > 0)
        ok(f"{nom} : aucune erreur JavaScript", not pg.js, pg.js)
        pg.context.close()


with sync_playwright() as p:
    nav = p.chromium.launch(channel="msedge")
    for nom in PARTIES:
        {"compte": compte, "paysage": paysage, "coin": coin, "version": version}[nom](nav)
    nav.close()
print(f"{ok_n} réussis, {ko_n} échecs")
sys.exit(1 if ko_n else 0)
