"""Page « À propos » : la version d'Ava d'abord, puis celle d'Open WebUI sous son vrai nom (2026-12-22).

Open WebUI affichait « Ava Version: v0.14.0 » : son propre numéro, derrière le nom de l'appli. La licence et le droit d'auteur
d'Open WebUI doivent rester affichés. Rien n'est créé sur le serveur. Usage :
  %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_apropos.py [dossier des captures]
"""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

VERSION = re.search(r"const AVA_VERSION = '([^']+)'", next((Path(__file__).resolve().parents[2] / "ui").glob("*-ui.js")).read_text(encoding="utf-8")).group(1)
RES = []


def ok(nom, cond, detail=""):
    RES.append(bool(cond))
    print(("OK   " if cond else "ÉCHEC") + f" {nom}" + (f" ({str(detail)[:300]})" if detail and not cond else ""))


def texte(pg):
    pg.wait_for_selector("#tab-about", timeout=60000)
    time.sleep(3)
    return re.sub(r"\s+", " ", pg.locator("#tab-about").inner_text())


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for nom, compte, taille in (("ordinateur", "test-adulte", (1440, 900)), ("cellulaire", "test-adulte", (390, 844)), ("enfant", "test-enfant", (390, 844))):
        pg = h.new_page(b, compte)
        pg.set_viewport_size({"width": taille[0], "height": taille[1]})
        erreurs = []
        pg.on("pageerror", lambda e: erreurs.append(str(e)))
        pg.goto(h.BASE + "/settings/about")
        t = texte(pg)
        ok(f"{nom} : version d'Ava affichée une fois", t.count(f"v{VERSION}") == 1 and re.search(rf"Ava : v{re.escape(VERSION)}", t), t)
        ok(f"{nom} : le numéro d'Open WebUI porte son nom", re.search(r"Open WebUI \(logiciel de base\) : v\d+\.\d+\.\d+", t), t)
        ok(f"{nom} : plus de « Ava Version »", "Ava Version" not in t, t)
        ok(f"{nom} : licence et droit d'auteur gardés", "Open WebUI License" in t and re.search(r"Copyright \(c\) \d{4} Open WebUI", t), t)
        ok(f"{nom} : aucune erreur dans la page", not erreurs, erreurs)
        if len(sys.argv) > 1:
            pg.screenshot(path=str(Path(sys.argv[1]) / f"apropos-{nom}.png"))
        if nom == "ordinateur":  # changer d'onglet et revenir : ni doublon ni étiquette perdue
            pg.locator('[role="tab"]', has_text="Audio").first.click()
            time.sleep(2)
            pg.locator('[role="tab"]', has_text="À propos").first.click()
            t = texte(pg)
            ok("retour sur l'onglet : toujours une seule fois", t.count(f"v{VERSION}") == 1 and "Ava Version" not in t, t)
            pg.locator("#tab-about button", has_text="Nouveautés").first.click()
            time.sleep(3)
            titres = [re.sub(r"\s+", " ", x).strip() for x in pg.locator("h2").all_inner_texts()]
            ok("fenêtre des nouveautés : annoncée comme celle d'Open WebUI", "Quoi de neuf dans Open WebUI" in titres and "Quoi de neuf dans Ava" not in titres, titres)
        pg.close()
    b.close()
print(f"\n{sum(RES)} réussis, {len(RES) - sum(RES)} échecs")
sys.exit(0 if all(RES) else 1)
