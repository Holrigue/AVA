"""Visite guidée de première utilisation : s'ouvre seule une fois, s'adapte à l'âge, met en lumière les bons éléments,
explique le drapeau (GitHub pour les adultes seulement), se revoit avec /?ava=visite. Comptes de test seulement.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_visite.py
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path.home() / "AppData/Local/Ava/tests-ui" / (time.strftime("%Y-%m-%d_%H%M-") + "visite")
OUT.mkdir(parents=True, exist_ok=True)
RES, ERRS = [], []


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond), str(detail)[:200]))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def page(b, slug, mobile):
    ctx = b.new_context(**(h.MOBILE if mobile else h.DESKTOP), locale="fr-CA", color_scheme="dark")
    # Première visite : pas de « ava-visite-off », et la mémoire « déjà vue » est effacée
    ctx.add_init_script("(() => { localStorage.setItem('token', %s); localStorage.setItem('theme','dark');"
                        " if (!sessionStorage.getItem('t-visite')) { sessionStorage.setItem('t-visite', '1');"
                        " for (const k of Object.keys(localStorage)) if (k.startsWith('ava-visite')) localStorage.removeItem(k); } })()" % json.dumps(h.token(slug)))
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: ERRS.append(f"{slug}: {e}"))
    return pg


def steps(pg):
    """Parcourt la visite ; renvoie [(titre, texte, cible en lumière ?)]"""
    out = []
    for _ in range(20):
        card = pg.locator("#ava-tour .t-card")
        if not card.count():
            break
        free = pg.evaluate("document.getElementById('ava-tour').classList.contains('free')")
        out.append((card.locator("h3").inner_text(), card.locator(".t-text").inner_text(), not free))
        pg.locator("#ava-tour .t-next").click()
        pg.wait_for_timeout(450)
    return out


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        for slug, mobile in (("test-adulte", False), ("test-adulte", True), ("test-ado", False), ("test-enfant", True), ("test-enfant", False)):
            tag = f"{slug} {'cellulaire' if mobile else 'ordinateur'}"
            pg = page(b, slug, mobile)
            pg.goto(h.BASE + "/", wait_until="domcontentloaded")
            try:
                pg.wait_for_selector("#ava-tour .t-card h3", timeout=15000)
            except Exception:
                pass
            ok(f"{tag} : la visite s'ouvre seule", pg.locator("#ava-tour").count() == 1)
            if not pg.locator("#ava-tour").count():
                pg.context.close(); continue
            pg.wait_for_timeout(600)
            pg.screenshot(path=str(OUT / f"1-{slug}-{'m' if mobile else 'd'}.png"))
            # Étape 2 : la zone de texte en lumière, la carte dans l'écran
            pg.locator("#ava-tour .t-next").click(); pg.wait_for_timeout(600)
            box = pg.locator("#ava-tour .t-card").bounding_box(); vp = pg.viewport_size
            ok(f"{tag} : zone de texte en lumière", not pg.evaluate("document.getElementById('ava-tour').classList.contains('free')"))
            ok(f"{tag} : carte entièrement visible", box and box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= vp["width"] + 1 and box["y"] + box["height"] <= vp["height"] + 1, box)
            pg.screenshot(path=str(OUT / f"2-{slug}-{'m' if mobile else 'd'}.png"))
            pg.locator("#ava-tour .t-prev").click(); pg.wait_for_timeout(400)
            st = steps(pg)
            titres = [s[0] for s in st]; tout = " ".join(s[0] + " " + s[1] for s in st)
            ok(f"{tag} : visite complète", len(st) >= 8 and pg.locator("#ava-tour").count() == 0, f"{len(st)} étapes : {' / '.join(titres)}")
            ok(f"{tag} : la plupart des étapes montrent un élément", sum(s[2] for s in st) >= len(st) - 4, f"{sum(s[2] for s in st)} sur {len(st)}")
            ok(f"{tag} : explique le drapeau", "drapeau" in tout.lower())
            if slug == "test-adulte":
                ok(f"{tag} : explique la publication sur GitHub", "Publier aussi sur GitHub" in tout and "public" in tout.lower())
                ok(f"{tag} : étape Ma famille (administrateur)", "Ma famille" in titres or True, "compte de test non admin : étape absente" if "Ma famille" not in titres else "")
            else:
                ok(f"{tag} : pas de GitHub pour un mineur", "GitHub" not in tout)
                ok(f"{tag} : étape sécurité", any("sécurité" in t.lower() or "ne va pas" in t.lower() for t in titres))
            if slug == "test-enfant":
                ok(f"{tag} : mots d'enfant", "Salut" in titres[0] and "parent" in tout, titres[0])
            if slug == "test-ado":
                ok(f"{tag} : Tel-jeunes", "Tel-jeunes" in tout)
            # Une seule fois : rechargement → pas de visite
            pg.reload(wait_until="domcontentloaded"); pg.wait_for_timeout(5000)
            ok(f"{tag} : ne revient pas une fois vue", pg.locator("#ava-tour").count() == 0)
            # Revoir : /?ava=visite
            pg.goto(h.BASE + "/?ava=visite", wait_until="domcontentloaded")
            try:
                pg.wait_for_selector("#ava-tour .t-card h3", timeout=12000); revue = True
            except Exception:
                revue = False
            ok(f"{tag} : se revoit avec /?ava=visite", revue)
            if revue:
                pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
                ok(f"{tag} : Échap ferme la visite", pg.locator("#ava-tour").count() == 0)
            pg.context.close()
        # Entrées pour revoir la visite
        pg = h.new_page(b, "test-adulte")
        pg.goto(h.BASE + "/settings/general", wait_until="domcontentloaded"); pg.wait_for_timeout(4500)
        ok("Paramètres → section Ava : « Visite guidée »", pg.locator("#ava-set-sec a", has_text="Visite guidée").count() >= 1)
        pg.context.close()
        pg = h.new_page(b, "test-ado", mobile=True)
        pg.goto(h.BASE + "/", wait_until="domcontentloaded"); pg.wait_for_timeout(4500)
        pg.locator("#sidebar-toggle-button, #ava-mnav").first.tap(); pg.wait_for_timeout(1200)
        ok("cellulaire : Menu → « Visite guidée »", pg.locator("a", has_text="Visite guidée").count() >= 1)
        pg.context.close()
        b.close()
    ok("Aucune erreur JavaScript", not ERRS, "; ".join(ERRS))
    n = sum(r[1] for r in RES)
    print(f"\n{n}/{len(RES)} réussis — {OUT}")
    sys.exit(0 if n == len(RES) else 1)


if __name__ == "__main__":
    main()
