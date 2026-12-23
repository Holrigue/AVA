"""Menu Ava, Web, Code, Travail : il reste accessible sur la page de recherche web, à l'arrivée comme avec les résultats.

Aucune vraie recherche et aucun modèle : le relais et le moteur d'IA sont simulés dans le navigateur.
Usage : python tests/ui/test_modes_recherche.py [--local] [--captures <dossier>]
  --local : essaie ui/ de ce dépôt sans le déployer (l'interface servie est remplacée dans le navigateur de test)
"""
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

UI = Path(__file__).resolve().parents[2] / "ui"
LOCAL = "--local" in sys.argv
CAPT = Path(sys.argv[sys.argv.index("--captures") + 1]) if "--captures" in sys.argv else None
res = {"ok": 0, "ko": 0}
RESULTATS = [{"title": f"Résultat d'essai {i}", "url": f"https://exemple.ca/{i}", "host": "exemple.ca", "path": f"/{i}", "content": "Texte fictif pour l'essai."} for i in range(1, 13)]


def ok(nom, cond, detail=""):
    res["ok" if cond else "ko"] += 1
    print(("  OK     " if cond else "  ÉCHEC  ") + nom + ("" if cond else f"   → {detail}"))


def servir(fichier, genre):
    return lambda route: route.fulfill(path=str(fichier), content_type=genre)


def simuler(ctx, profil):
    def relais(route):
        d = route.request.post_data_json or {}
        if d.get("model") != "ava_recherche":
            return route.abort()
        corps = {"profil": profil, "filtres": [] if profil == "enfant" else [0, 1, 2], "safe": 1, "ms": 900, "results": RESULTATS}
        route.fulfill(json={"choices": [{"message": {"content": json.dumps(corps)}}]})
    ctx.route("**/api/chat/completions", relais)
    ctx.route("**/ollama/api/**", lambda r: r.abort())
    if LOCAL:
        for f, t in (("js", "text/javascript"), ("css", "text/css")):
            p = next(UI.glob(f"*-ui.{f}"))
            ctx.route(f"**/static/{p.name}*", servir(p, t))


def modes(pg, zone="#ava-search"):
    return pg.evaluate("""(z) => [...document.querySelectorAll(z + ' .ava-modes a')].map((a) => { const r = a.getBoundingClientRect(), v = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
      const t = [...a.querySelectorAll('span')].find((s) => getComputedStyle(s).display !== 'none');
      return { nom: a.getAttribute('aria-label'), on: a.classList.contains('on'), clic: !!v && a.contains(v), coupe: t.scrollWidth > t.clientWidth + 1 && getComputedStyle(t).overflow === 'hidden', h: Math.round(r.height), x: Math.round(r.x), d: Math.round(r.right) }; })""", zone)


def verifier(tag, m, attendus, largeur):
    ok(f"{tag} : {', '.join(attendus)}", [x["nom"] for x in m] == attendus, m)
    ok(f"{tag} : Web allumé, seul", [x["nom"] for x in m if x["on"]] == ["Web"], m)
    ok(f"{tag} : chaque mode se voit et se clique, texte entier", bool(m) and all(x["clic"] and not x["coupe"] and x["h"] >= 40 and x["x"] >= 0 and x["d"] <= largeur for x in m), m)


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    ADULTE, ENFANT = ["Ava", "Web", "Code", "Travail"], ["Ava", "Web", "Code"]
    CAS = [("test-adulte", ADULTE, "adulte", None, "ordinateur"), ("test-adulte", ADULTE, "adulte", (900, 800), "fenêtre étroite"),
           ("test-adulte", ADULTE, "adulte", "mobile", "cellulaire"), ("test-adulte", ADULTE, "adulte", (320, 640), "petit cellulaire"),
           ("test-adulte", ADULTE, "adulte", (844, 390), "cellulaire à l'horizontale"),
           ("test-enfant", ENFANT, "enfant", None, "enfant, ordinateur"), ("test-enfant", ENFANT, "enfant", "mobile", "enfant, cellulaire")]
    for compte, attendus, profil, vue, tag in CAS:
        mobile = vue == "mobile" or (isinstance(vue, tuple) and vue != (900, 800))
        pg = h.new_page(b, compte, mobile=mobile)
        simuler(pg.context, profil)
        if isinstance(vue, tuple):
            pg.set_viewport_size({"width": vue[0], "height": vue[1]})
        larg = pg.viewport_size["width"]
        pg.goto(h.BASE + "/?ava=recherche", wait_until="domcontentloaded")
        pg.wait_for_selector("#ava-search.show .sr-land .ava-modes a", timeout=60000)
        try:
            pg.wait_for_function("(n) => document.querySelectorAll('#ava-search .ava-modes a').length === n", arg=len(attendus), timeout=15000)
        except Exception:
            pass
        pg.wait_for_timeout(500)
        verifier(tag + ", arrivée", modes(pg), attendus, larg)
        if CAPT:
            pg.screenshot(path=str(CAPT / f"modes-{CAS.index((compte, attendus, profil, vue, tag))}-a.png"))
        pg.locator("#ava-search .sr-box input").fill("essai fictif")
        pg.locator("#ava-search .sr-box input").press("Enter")
        pg.wait_for_selector("#ava-search .sr-res", timeout=20000)
        pg.wait_for_timeout(500)
        verifier(tag + ", résultats", modes(pg), attendus, larg)
        ok(f"{tag} : un seul bouton Menu au plus", pg.locator("#ava-mnav:visible, #ava-search .sr-menu:visible").count() <= 1)
        if CAPT:
            pg.screenshot(path=str(CAPT / f"modes-{CAS.index((compte, attendus, profil, vue, tag))}-h.png"))
        pg.evaluate("document.getElementById('ava-search').scrollTop = 600"); pg.wait_for_timeout(300)
        ok(f"{tag} : toujours là en descendant dans les résultats", all(x["clic"] for x in modes(pg)), modes(pg))
        ok(f"{tag} : aucun débordement", pg.evaluate("document.getElementById('ava-search').scrollWidth <= document.getElementById('ava-search').clientWidth + 1"))
        ok(f"{tag} : la barre de recherche garde sa place", pg.locator("#ava-search .sr-box").bounding_box()["width"] >= 220, pg.locator("#ava-search .sr-box").bounding_box())
        if CAPT:
            pg.screenshot(path=str(CAPT / f"modes-{CAS.index((compte, attendus, profil, vue, tag))}-r.png"))
        if vue in (None, "mobile"):
            for nom in [x for x in attendus if x != "Web"]:
                pg.goto(h.BASE + "/?ava=recherche&q=essai", wait_until="domcontentloaded")
                pg.wait_for_selector(f"#ava-search .ava-modes a[aria-label='{nom}']", timeout=60000)
                pg.locator(f"#ava-search .ava-modes a[aria-label='{nom}']").click()
                pg.wait_for_selector("#ava-hello .ava-modes a.on", timeout=60000)
                try:
                    pg.wait_for_function("(n) => { const a = document.querySelector('#ava-hello .ava-modes a.on'); return a && a.getAttribute('aria-label') === n; }", arg=nom, timeout=20000)
                except Exception:
                    pass
                ok(f"{tag} : de la recherche à {nom}", [x["nom"] for x in modes(pg, "#ava-hello") if x["on"]] == [nom] and not pg.locator("#ava-search.show").count(), pg.url)
        pg.context.close()
    b.close()
print(f"\n{res['ok']} vérifications réussies, {res['ko']} échec(s)")
sys.exit(1 if res["ko"] else 0)
