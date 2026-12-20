"""Souvenirs : « Importer » et « Mes souvenirs » dans les Paramètres ; onglet « Souvenirs de travail » sur l'accueil Travail (2026-12-19).

Vérifie (compte test-adulte, cellulaire et ordinateur) : plus de boutons de souvenirs sur l'accueil Travail ; Paramètres > section Ava
offre « Mes souvenirs » et « Importer mes souvenirs » ; l'onglet Souvenirs de travail montre SEULEMENT les souvenirs du dossier Travail,
permet d'en oublier un (avec confirmation) et ouvre l'import « de travail ». Ado et enfant : pas d'onglet. Le souvenir créé est supprimé.
Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_souvenirs_travail.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path.home() / "AppData/Local/Ava/tests-ui" / (time.strftime("%Y-%m-%d_%H%M-") + "souvenirs-travail")
OUT.mkdir(parents=True, exist_ok=True)
RES, ERRS = [], []
MARQUE = "Test Ava : souvenir de travail temporaire " + time.strftime("%H%M%S")
PERSO = "Test Ava : souvenir perso temporaire " + time.strftime("%H%M%S")


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond)))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def fetch(pg, path, method="GET", body=None):
    return pg.evaluate("""async ([p, m, b]) => { const r = await fetch('/api/v1' + p, { method: m, headers: { Authorization: 'Bearer ' + localStorage.token, 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined });
      return r.ok ? r.json() : { erreur: r.status }; }""", [path, method, body])


def tab(pg, nom):
    pg.locator("#ava-home .tabs button", has_text=nom).first.click()
    pg.wait_for_timeout(1500)


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    for mobile in (True, False):
        tag = "cellulaire" if mobile else "ordinateur"
        pg = h.new_page(b, "test-adulte", mobile=mobile)
        pg.on("pageerror", lambda e: ERRS.append(str(e)))
        pg.goto(h.BASE + "/?ava=travail", wait_until="domcontentloaded")
        pg.wait_for_selector("#ava-hello .ava-modes a.on[href='/?ava=travail']", timeout=15000)
        pg.wait_for_timeout(2500)
        ok(f"{tag} : accueil Travail sans boutons de souvenirs", pg.locator("#ava-hello .ava-work-links").count() == 0
           and "Importer mes souvenirs" not in pg.locator("#ava-hello").inner_text())
        wid = pg.evaluate("async () => { const l = await (await fetch('/api/v1/folders/', { headers: { Authorization: 'Bearer ' + localStorage.token } })).json(); return (l.find(f => f.name === 'Travail') || {}).id; }")
        m = fetch(pg, "/memories/add", "POST", {"content": MARQUE, "type": "context", "path": "travail/test", "folder_id": wid})
        mp = fetch(pg, "/memories/add", "POST", {"content": PERSO, "type": "context", "path": "test", "folder_id": None})
        ok(f"{tag} : souvenirs de test créés", m and m.get("id") and mp and mp.get("id"), str(m)[:80])
        tab(pg, "Souvenirs")
        txt = pg.locator("#ava-home").inner_text()
        ok(f"{tag} : onglet montre le souvenir de travail", MARQUE in txt)
        ok(f"{tag} : onglet ne montre pas le souvenir perso", PERSO not in txt)
        pg.screenshot(path=str(OUT / f"souvenirs-travail-{tag}.png"), full_page=True)
        row = pg.locator("#ava-home .wmrow", has_text=MARQUE)
        row.locator("[data-wm=del]").click(); pg.wait_for_timeout(400)
        ok(f"{tag} : confirmation avant d'oublier", row.locator("text=Oublier ce souvenir ?").count() == 1)
        row.locator("[data-wm=del-ok]").click(); pg.wait_for_timeout(1500)
        ok(f"{tag} : souvenir oublié (écran)", MARQUE not in pg.locator("#ava-home").inner_text())
        restants = [x for x in (fetch(pg, "/memories/") or []) if x.get("content") == MARQUE]
        ok(f"{tag} : souvenir oublié (serveur)", not restants)
        pg.locator("#ava-home [data-wm=import]").click(); pg.wait_for_timeout(800)
        ok(f"{tag} : import de travail", "Importer des souvenirs de travail" in pg.locator("#ava-import").inner_text())
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        fetch(pg, "/memories/update", "POST", {"operations": [{"action": "remove", "id": mp["id"]}]})
        pg.evaluate("localStorage.removeItem('ava-home-tab')")
        pg.goto(h.BASE + "/settings/preferences", wait_until="domcontentloaded"); pg.wait_for_timeout(4500)
        s = pg.locator("#ava-set-sec").inner_text() if pg.locator("#ava-set-sec").count() else ""
        ok(f"{tag} : Paramètres > Ava : Mes souvenirs et Importer", "Mes souvenirs" in s and "Importer mes souvenirs" in s, s.replace("\n", " · ")[:120])
        pg.screenshot(path=str(OUT / f"parametres-{tag}.png"))
        pg.context.close()
    for slug in ("test-ado", "test-enfant"):
        pg = h.new_page(b, slug, mobile=True)
        pg.goto(h.BASE + "/?ava=travail", wait_until="domcontentloaded"); pg.wait_for_timeout(5000)
        ok(f"{slug} : pas d'onglet Souvenirs de travail", pg.locator("#ava-home .tabs button", has_text="Souvenirs").count() == 0)
        pg.context.close()
    b.close()
ok("Aucune erreur JavaScript", not ERRS, "; ".join(ERRS)[:300])
print(f"\n{sum(1 for r in RES if r[1])}/{len(RES)} réussis — {OUT}")
