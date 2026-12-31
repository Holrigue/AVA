"""Clarté (lot D de l'audit) : contrastes, mots du rail, idées de départ, fiches selon l'âge, tutoiement, Mes documents, À propos.

Sans modèle : les demandes de réponse sont bloquées, aucune conversation n'est créée. Sert les fichiers ui/ du dépôt, sauf avec --en-place.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_clarte.py [--en-place] [contraste|rail|idees|fiches|textes|documents ...]
"""
import base64
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
UI = Path(__file__).resolve().parents[2] / "ui"
PLACE = "--en-place" in sys.argv
PARTIES = [a for a in sys.argv[1:] if not a.startswith("--")] or ["contraste", "rail", "idees", "fiches", "textes", "documents"]
CAPT = Path(os.environ["LOCALAPPDATA"]) / "Ava" / "tests-ui" / "clarte"
CAPT.mkdir(parents=True, exist_ok=True)
ok_n = ko_n = 0


def ok(nom, cond, detail=""):
    global ok_n, ko_n
    ok_n += bool(cond)
    ko_n += not cond
    print(("  OK   " if cond else "  ÉCHEC ") + nom + (f" ({str(detail)[:400]})" if not cond else ""), flush=True)


def servir(fichier, genre):
    return lambda r: r.fulfill(status=200, content_type=genre, body=(UI / fichier).read_text(encoding="utf-8"))


def page(b, slug="test-adulte", l=1440, ht=900, theme="dark", tactile=False, **stock):
    ctx = b.new_context(viewport={"width": l, "height": ht}, is_mobile=tactile, has_touch=tactile, locale="fr-CA", color_scheme=theme)
    store = {"token": h.token(slug), "theme": theme, "locale": "fr-CA", "ava-visite-off": "1", **stock}
    ctx.add_init_script("(() => { const s = %s; for (const k in s) localStorage.setItem(k, s[k]); })()" % json.dumps(store))
    pg = ctx.new_page()
    pg.js, pg.envois = [], []
    pg.on("pageerror", lambda e: pg.js.append(str(e)))
    if not PLACE:
        for f, t in (("ava-ui.js", "text/javascript"), ("ava-ui.css", "text/css")):
            pg.route(f"**/static/{f}*", servir(f, t))
    pg.route("**/ollama/api/generate", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))

    def bloque(r):
        pg.envois.append(r.request.post_data or "")
        r.abort()
    pg.route("**/api/chat/completions", bloque)
    pg.route("**/api/v1/chats/new", bloque)
    return pg


def ouvrir(pg, chemin="/", attendre="#chat-input", ms=3000):
    pg.goto(h.BASE + chemin, wait_until="domcontentloaded")
    pg.wait_for_selector(attendre, timeout=30000)
    pg.wait_for_timeout(ms)


def lum(c):
    v = [x / 255 for x in c[:3]]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def contraste(pg, sel, pseudo=None):
    """Couleur calculée du texte contre la couleur la plus fréquente derrière lui (capture)."""
    e = pg.locator(sel).first
    st = e.evaluate("""(e, p) => { const s = getComputedStyle(e, p); let o = +s.opacity; for (let x = p ? e : e.parentElement; x; x = x.parentElement) o *= +getComputedStyle(x).opacity;
      const c = document.createElement('canvas').getContext('2d'); c.fillStyle = s.color; c.fillRect(0, 0, 1, 1); return [[...c.getImageData(0, 0, 1, 1).data], o]; }""", pseudo)
    fond = pg.evaluate("""async (b) => { const i = new Image(); i.src = 'data:image/png;base64,' + b; await i.decode(); const k = document.createElement('canvas'); k.width = i.width; k.height = i.height;
      const c = k.getContext('2d'); c.drawImage(i, 0, 0); const d = c.getImageData(0, 0, k.width, k.height).data, n = {}; for (let j = 0; j < d.length; j += 4) { const q = d[j] + ',' + d[j + 1] + ',' + d[j + 2]; n[q] = (n[q] || 0) + 1; }
      return Object.entries(n).sort((x, y) => y[1] - x[1])[0][0].split(',').map(Number); }""", base64.b64encode(e.screenshot()).decode())
    a = st[0][3] / 255 * st[1]
    t = [st[0][i] * a + fond[i] * (1 - a) for i in range(3)]
    x, y = sorted((lum(t), lum(fond)))
    return round((y + .05) / (x + .05), 2)


def t_contraste(b):
    print("== contraste (4,5 au moins)")
    for theme in ("dark", "light"):
        pg = page(b, theme=theme)
        ouvrir(pg)
        cibles = [("exemple de la zone de texte", "#chat-input p", "::before"), ("date d'une conversation", "#ava-home .hrow .d", None),
                  ("version", "#ava-version", None), ("mot du rail", "#ava-search-btn .rmot", None), ("idée de départ", "#ava-idees button", None),
                  ("onglet éteint", "#ava-home .tabs button:not(.on)", None)]
        for nom, sel, ps in cibles:
            if not pg.locator(sel).count():
                ok(f"{theme} : {nom}", False, "absent")
                continue
            c = contraste(pg, sel, ps)
            ok(f"{theme} : {nom} ({c})", c >= 4.5, c)
        pg.screenshot(path=str(CAPT / f"accueil-{theme}.png"))
        if not pg.locator("#sidebar").is_visible() or pg.locator("#sidebar").bounding_box()["width"] < 150:
            pg.locator("#ava-recent-btn").click()
            pg.wait_for_timeout(1500)
        for t in ("Dossiers", "Conversations"):
            e = f"#sidebar span:text-is('{t}')"
            if pg.locator(e).count():
                c = contraste(pg, e)
                ok(f"{theme} : titre « {t} » de la barre latérale ({c})", c >= 4.5, c)
        pg.screenshot(path=str(CAPT / f"barre-{theme}.png"))
        pg.context.close()


RAIL = """() => { const n = document.getElementById('ava-rail'), R = n.getBoundingClientRect();
  const it = [...n.querySelectorAll('.item')].filter((e) => e.getClientRects().length).map((e) => { const r = e.getBoundingClientRect(), m = e.querySelector('.rmot'), q = m && m.getBoundingClientRect();
    return { mot: m && q.width ? m.textContent : '', nom: e.getAttribute('aria-label'), h: r.height, y: r.y, bas: r.bottom, dedans: r.y >= R.y && r.bottom <= R.bottom && (!q || !q.width || (q.left >= R.left && q.right <= R.right)) }; });
  it.sort((a, b) => a.y - b.y); return { mots: document.documentElement.classList.contains('ava-rail-mots'), it, chevauche: it.some((x, i) => i && x.y < it[i - 1].bas - .5) }; }"""


def t_rail(b):
    print("== rail d'ordinateur")
    for nom, l, ht, mots in (("1440 x 900", 1440, 900, True), ("portable 1366 x 660", 1366, 660, True), ("très bas 1280 x 520", 1280, 520, False), ("tablette 820 x 1180", 820, 1180, True)):
        pg = page(b, l=l, ht=ht)
        ouvrir(pg, ms=2500)
        r = pg.evaluate(RAIL)
        ok(f"{nom} : mots {'affichés' if mots else 'cachés'}", r["mots"] == mots and all(bool(x["mot"]) == mots for x in r["it"]), r)
        ok(f"{nom} : rien ne dépasse ni ne se chevauche", not r["chevauche"] and (not mots or all(x["dedans"] for x in r["it"])), r)
        if mots:
            ok(f"{nom} : boutons de 44 px", all(x["h"] >= 43.9 for x in r["it"]), r["it"])
            m = [x["mot"] for x in r["it"]]
            ok(f"{nom} : Web et Retrouver se distinguent, aucun mot en double", "Web" in m and "Retrouver" in m and len(set(m)) == len(m), m)
        pg.locator("#ava-search-btn").hover()
        pg.wait_for_timeout(300)
        ok(f"{nom} : infobulle seulement sans les mots", pg.locator("#ava-search-btn .tip").is_visible() != mots)
        pg.screenshot(path=str(CAPT / f"rail-{l}x{ht}.png"))
        if ht == 900:
            pg.locator("#ava-search-btn").click()
            pg.wait_for_timeout(900)
            ok("la loupe ouvre toujours la recherche de conversations", pg.locator("[role=dialog] input:visible, input[placeholder*='herch']:visible").count() > 0)
            ph = pg.locator("[role=dialog] input:visible, input[placeholder*='herch']:visible").first.get_attribute("placeholder")
            ok("fenêtre de recherche : pas d'« espace de travail »", "espace de travail" not in ph, ph)
            pg.screenshot(path=str(CAPT / "retrouver.png"))
        ok(f"{nom} : aucune erreur JavaScript", not pg.js, pg.js)
        pg.context.close()
    pg = page(b, l=390, ht=844, tactile=True)
    ouvrir(pg, ms=2000)
    ok("cellulaire : pas de rail ni de mots", not pg.evaluate("document.documentElement.classList.contains('ava-rail-mots')") and not pg.locator("#ava-rail .rmot:visible").count())
    pg.context.close()


def t_idees(b):
    print("== idées de départ")
    for slug in ("test-adulte", "test-ado", "test-enfant"):
        for nom, l, ht, tac in (("ordinateur", 1440, 900, False), ("cellulaire", 390, 844, True)):
            pg = page(b, slug, l, ht, tactile=tac)
            ouvrir(pg)
            t = [x.strip() for x in pg.locator("#ava-idees button").all_inner_texts()]
            enfant = slug == "test-enfant"
            ok(f"{slug}, {nom} : quatre idées courtes", len(t) == 4 and all(len(x) < 32 for x in t), t)
            ok(f"{slug}, {nom} : idées de l'âge", ("Inventer une histoire" in t and not any("souper" in x for x in t)) if enfant else any("souper" in x for x in t), t)
            p = pg.evaluate("""() => { const r = (s) => { const e = document.querySelector(s); return e && e.getClientRects().length ? e.getBoundingClientRect() : null; }, i = r('#ava-idees'), z = r('#chat-input'), c = r('#ava-home');
              return [i.bottom <= innerHeight, i.y >= z.bottom, !c || c.y >= i.bottom, document.documentElement.scrollWidth <= innerWidth, !!r('#suggestions-heading')]; }""")
            ok(f"{slug}, {nom} : sous la zone de texte, visibles sans défiler, une seule fois", p == [True, True, True, True, False], p)
            pg.screenshot(path=str(CAPT / f"idees-{slug}-{nom}.png"))
            if not tac:
                pg.locator("#ava-idees button").first.click()
                pg.wait_for_timeout(2500)
                corps = " ".join(pg.envois)
                attendu = "courte histoire avec moi" if enfant else "emande-moi" if "famille" not in t[0] else "trois activités"
                ok(f"{slug} : toucher une idée envoie la phrase au complet", attendu in corps, (t[0], corps[:200], pg.locator("#chat-input").inner_text()[:80]))
            ok(f"{slug}, {nom} : aucune erreur JavaScript", not pg.js, pg.js)
            pg.context.close()
    # L'administrateur ouvre le modèle de base, sans suggestions (cas de la personne qui installe Ava) : rôle et modèle simulés
    for nom, l, ht, tac in (("ordinateur", 1440, 900, False), ("cellulaire", 390, 844, True)):
        pg = page(b, l=l, ht=ht, tactile=tac)

        def comme(change):
            def f(r):
                d = r.fetch().json()
                change(d)
                r.fulfill(status=200, content_type="application/json", body=json.dumps(d))
            return f
        pg.route(lambda u: u.rstrip("/").endswith("/api/v1/auths"), comme(lambda d: d.update(role="admin")))
        pg.route("**/api/models*", comme(lambda d: d["data"].append({"id": "ava:latest", "name": "Ava", "object": "model", "owned_by": "ollama", "ollama": {"model": "ava:latest"}})))
        # « Quoi de neuf » d'Open WebUI s'ouvre pour un administrateur, parfois tard
        pg.add_locator_handler(pg.locator("[role=dialog][aria-label*='Quoi de neuf']"), lambda _: pg.evaluate(
            "document.querySelectorAll('[role=dialog][aria-label*=\"Quoi de neuf\"]').forEach((e) => e.remove())"))
        pg.add_locator_handler(pg.locator("#ava-welcome"), lambda _: pg.evaluate("document.querySelector('#ava-welcome')?.remove()"))  # mot d'accueil
        ouvrir(pg, "/?models=ava:latest")
        t = pg.locator("#ava-idees button").all_inner_texts()
        ok(f"administrateur, {nom} : quatre idées, sans suggestions d'Open WebUI", len(t) == 4 and any("souper" in x for x in t) and not pg.locator("#suggestions-heading").count(), t)
        ok(f"administrateur, {nom} : sous la zone de texte", pg.evaluate("document.querySelector('#ava-idees').getBoundingClientRect().y >= document.querySelector('#chat-input').getBoundingClientRect().bottom && document.documentElement.scrollWidth <= innerWidth"))
        pg.screenshot(path=str(CAPT / f"idees-admin-{nom}.png"))
        pg.locator("#chat-input").click()
        pg.keyboard.type("Un brouillon")
        pg.wait_for_timeout(900)
        ok(f"administrateur, {nom} : les idées s'effacent quand on écrit", not pg.locator("#ava-idees").count())
        pg.locator("#chat-input").fill("")
        pg.wait_for_selector("#ava-idees button", timeout=5000)
        pg.locator("#ava-idees button").nth(3).click()
        pg.wait_for_timeout(2500)
        ok(f"administrateur, {nom} : toucher une idée envoie la phrase au complet", "trois activités" in " ".join(pg.envois), pg.envois)
        ok(f"administrateur, {nom} : aucune erreur JavaScript", not pg.js, pg.js)
        pg.context.close()
    pg = page(b)
    ouvrir(pg)
    pg.locator("#chat-input").click()
    pg.keyboard.type("Un brouillon")
    pg.wait_for_timeout(900)
    ok("avec un brouillon : pas de trou ni d'idée figée", pg.locator("#ava-idees").count() == (1 if pg.locator("#suggestions-heading").count() else 0))
    pg.context.close()
    pg = page(b)  # page neuve : le brouillon ci-dessus filtrerait les idées
    ouvrir(pg, "/?model=ava-famille-code")
    t = pg.locator("#ava-idees button").all_inner_texts()
    ok("mode Code : ses propres idées", len(t) == 4 and any("code" in x for x in t), t)
    pg.context.close()


def t_fiches(b):
    print("== fiches selon l'âge")
    fiches = json.loads((UI / "kit" / "autodefense.json").read_text(encoding="utf-8"))["fiches"]
    nb = Counter(f["public"] for f in fiches)
    att = {"test-adulte": (len(fiches), 4), "test-ado": (nb["tous"] + nb["ados-adultes"], 5), "test-enfant": (nb["tous"], 0)}
    for slug, (n, puces) in att.items():
        pg = page(b, slug)
        ouvrir(pg, "/", "#ava-tools-btn", 2000)
        pg.locator("#ava-tools-btn").click()
        pg.wait_for_selector("#ava-tools .tb-card", timeout=15000)
        ok(f"{slug} : {n} fiches, {puces} filtres", (pg.locator(".tb-card").count(), pg.locator(".tb-chips button").count()) == (n, puces), (pg.locator(".tb-card").count(), pg.locator(".tb-chips button").count()))
        pub = {x.strip() for x in pg.locator(".tb-card small").all_inner_texts()}
        ok(f"{slug} : aucune fiche « Parents » d'office" if slug != "test-adulte" else f"{slug} : toutes les fiches", ("Parents" in pub) == (slug == "test-adulte"), pub)
        pg.screenshot(path=str(CAPT / f"fiches-{slug}.png"))
        if slug == "test-ado":
            pg.locator(".tb-chips [data-f=parents]").click()
            ok("test-ado : les fiches des parents restent à un clic", pg.locator(".tb-card").count() == nb["parents"])
        if slug == "test-enfant":
            pg.locator(".tb-card").first.click()
            ok("test-enfant : une fiche s'ouvre", pg.locator(".tb-fiche h1").count() == 1)
        ok(f"{slug} : aucune erreur JavaScript", not pg.js, pg.js)
        pg.context.close()


VOUS = re.compile(r"\b(vous|votre|vos)\b|\b(Choisissez|Entrez|Tapez|Sélectionnez|Définissez|Parlez|Home)\b", re.I)
TEXTES = """() => { const o = new Set(), w = document.createTreeWalker(document.body, 4); let n; while ((n = w.nextNode())) { const p = n.parentElement; if (!p || /SCRIPT|STYLE/.test(p.tagName) || !p.getClientRects().length || p.closest('details, #sidebar')) continue; const t = n.nodeValue.replace(/\\s+/g, ' ').trim(); if (t) o.add(t); }
  document.querySelectorAll('[placeholder],[title]').forEach((e) => { if (e.getClientRects().length && !e.closest('#sidebar')) ['placeholder', 'title'].forEach((a) => e.getAttribute(a) && o.add(e.getAttribute(a))); }); return [...o]; }"""


def t_textes(b):
    print("== tutoiement et À propos")
    pg = page(b)
    for o in ("preferences", "keyboard", "audio", "account", "personalization", "notifications", "data_controls", "about"):
        ouvrir(pg, "/settings/" + o, "#ava-rail", 2600)
        t = pg.evaluate(TEXTES)
        r = [x for x in t if VOUS.search(x)]
        ok(f"Réglages, {o} : aucun vouvoiement", len(t) > 10 and not r, r or len(t))
    pts = pg.evaluate("[...document.querySelectorAll('#tab-about span[aria-hidden=true]')].filter((x) => x.getClientRects().length && x.textContent.trim() === '·').length")
    ok("À propos : aucun point orphelin", pts == 0, pts)
    lic = pg.locator("#tab-about").inner_text()
    ok("À propos : licence et droit d'auteur d'Open WebUI toujours là", "Open WebUI License" in lic and "Open WebUI Inc." in lic, lic[:300])
    pg.screenshot(path=str(CAPT / "a-propos.png"))
    ouvrir(pg, "/")
    ok("aucune erreur JavaScript", not pg.js, pg.js)
    pg.context.close()


def t_documents(b):
    print("== Mes documents")
    pg = page(b)
    ouvrir(pg, "/workspace/knowledge", "#ava-ws-hint .kb-part button", 1500)
    vis = lambda: pg.evaluate("[...document.querySelectorAll('#workspace-layout a[href^=\"/workspace/knowledge/\"]')].filter((a) => a.getClientRects().length).length")
    b1 = pg.locator("#ava-ws-hint .kb-part button")
    n = int(re.search(r"\d+", b1.inner_text())[0])
    ok("bases partagées repliées", n > 0 and vis() == 0, (n, vis()))
    pg.screenshot(path=str(CAPT / "documents-replies.png"))
    b1.click()
    pg.wait_for_timeout(500)
    ok("un clic les montre toutes", vis() == n and "Cacher" in b1.inner_text(), (n, vis()))
    t = pg.evaluate(TEXTES)
    ok("colonne « Nom », pas « Nom d'utilisateur » ; « Accueil », pas « Home »", "Nom d'utilisateur" not in t and "Home" not in t, [x for x in t if len(x) < 24][:30])
    pg.screenshot(path=str(CAPT / "documents-ouverts.png"))
    ok("aucune erreur JavaScript", not pg.js, pg.js)
    pg.context.close()


with sync_playwright() as p:
    nav = p.chromium.launch(channel="msedge")
    for x in PARTIES:
        globals()["t_" + x](nav)
    nav.close()
print(f"\n{ok_n} vérifications réussies, {ko_n} échec(s)")
sys.exit(1 if ko_n else 0)
