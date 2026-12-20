"""Mode Travail + import de souvenirs : essais de bout en bout avec les comptes de test (aucun compte réel touché).

Usage : python test_travail_import.py   (venv %LOCALAPPDATA%\\Ava\\venv-ui-test)
Nettoyage à la fin : souvenirs importés et dossier « Travail » de test-adulte effacés.
"""
import json, sys, time
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from harness import BASE, DESKTOP, MOBILE, new_page, token, send  # noqa: E402

OUT = Path.home() / "AppData/Local/Ava/tests-ui" / time.strftime("%Y-%m-%d_%H%M-travail")
OUT.mkdir(parents=True, exist_ok=True)
ok = []

def check(name, cond, detail=""):
    ok.append(bool(cond)); print(f"  {'OK  ' if cond else 'ÉCHEC'} {name}{' — ' + str(detail) if detail else ''}", flush=True)

SAMPLE = """Voici ce que je sais de toi :

SOUVENIRS
- [Perso] Tu as un chien qui s'appelle Biscuit.
- [Perso] Ton mot de passe Wi-Fi est soleil123.
- [Travail] Tu travailles sur le projet Hirondelle, une refonte du site de ton employeur, livraison en mars.
- [Travail] Ta gestionnaire s'appelle Martine.

PRÉFÉRENCES
- Réponses courtes, en français, avec des listes à puces.
"""

def api(slug):
    return {"Authorization": "Bearer " + token(slug)}

def cleanup(slug):
    H = api(slug)
    for m in requests.get(BASE + "/api/v1/memories/", headers=H).json():
        if (m.get("path") or "").endswith("import") or m.get("folder_id"):  # souvenirs, travail et préférences importés
            requests.delete(BASE + f"/api/v1/memories/{m['id']}", headers=H)
    for f in requests.get(BASE + "/api/v1/folders/", headers=H).json() or []:
        if f["name"] == "Travail":
            requests.delete(BASE + f"/api/v1/folders/{f['id']}", headers=H)
    s = requests.get(BASE + "/api/v1/users/user/settings", headers=H).json() or {}
    ui = s.get("ui") or {}
    if "Mes préférences (importées)" in str(ui.get("system", "")):
        ui["system"] = str(ui["system"]).split("Mes préférences (importées)")[0].strip()
        requests.post(BASE + "/api/v1/users/user/settings/update", headers=H, json={**s, "ui": ui})

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    cleanup("test-adulte")

    print("\n== adulte · ordinateur ==")
    pg = new_page(b, "test-adulte", False); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "/"); pg.wait_for_timeout(5000)
    tabs = pg.locator("#ava-hello .ava-modes a").all_inner_texts()
    check("onglet Travail à l'accueil", any("Travail" in t for t in tabs), [t.split("\n")[0] for t in tabs])
    check("Travail dans le rail", pg.locator("#ava-rail .item.ava-work-only").is_visible())
    pg.locator("#ava-rail .item.ava-work-only").click(); pg.wait_for_timeout(4000)
    check("Travail ouvre l'accueil en mode Travail (audit 2026-12-16 : R5, M1)", pg.url.endswith("/?ava=travail") and pg.locator("#ava-hello .ava-modes a.on[href='/?ava=travail']").count() == 1, pg.url)
    H = api("test-adulte")
    fs = [f for f in requests.get(BASE + "/api/v1/folders/", headers=H).json() if f["name"] == "Travail"]
    fd = requests.get(BASE + f"/api/v1/folders/{fs[0]['id']}", headers=H).json() if fs else {}
    check("dossier Travail créé avec sa consigne", fd.get("data", {}).get("ava") == "travail" and "Mode Travail" in fd.get("data", {}).get("system_prompt", ""))
    pg.screenshot(path=str(OUT / "travail-dossier.png"))
    # 2e clic : même dossier, pas de doublon
    pg.goto(BASE + "/?ava=travail"); pg.wait_for_timeout(4000)
    n = len([f for f in requests.get(BASE + "/api/v1/folders/", headers=H).json() if f["name"] == "Travail"])
    check("2e ouverture : même dossier, aucun doublon", n == 1 and bool(fs), n)

    # Import
    pg.goto(BASE + "/?ava=importer"); pg.wait_for_timeout(4000)
    check("import : fenêtre ouverte", pg.locator("#ava-import.show").is_visible())
    pg.locator("#ava-import .imp-in").fill(SAMPLE); pg.locator('#ava-import [data-do="parse"]').click(); pg.wait_for_timeout(500)
    rows = pg.locator("#ava-import .imp-row")
    check("import : 4 souvenirs + 1 préférence lus", rows.count() == 5, rows.count())
    wifi = pg.locator("#ava-import .imp-row", has_text="").nth(1)
    check("import : le mot de passe Wi-Fi est décoché", not pg.locator("#ava-import .imp-row input[type=checkbox]").nth(1).is_checked())
    check("import : destination Travail préremplie", pg.locator("#ava-import .imp-row select").nth(2).input_value() == "travail")
    pg.screenshot(path=str(OUT / "import-verif.png"), full_page=True)
    pg.locator('#ava-import [data-do="save"]').click(); pg.wait_for_timeout(5000)
    check("import : confirmation", "enregistré" in pg.locator("#ava-import").inner_text(), pg.locator("#ava-import .fm-help").first.inner_text()[:120])
    mems = requests.get(BASE + "/api/v1/memories/", headers=H).json()
    imp = [m for m in mems if m.get("path") in ("import", "travail/import")]
    check("import : 3 souvenirs enregistrés (secret exclu)", len(imp) == 3 and not any("soleil123" in m["content"] for m in mems), len(imp))
    check("import : 2 souvenirs de travail rattachés au dossier Travail", len([m for m in imp if m.get("folder_id") == (fs[0]["id"] if fs else None)]) == 2)
    s = requests.get(BASE + "/api/v1/users/user/settings", headers=H).json()
    pref = [m for m in requests.get(BASE + "/api/v1/memories/", headers=H).json() if m.get("path") == "preferences/import"]
    check("import : préférence retenue (souvenir de base) + mémoire activée", len(pref) == 1 and pref[0]["type"] == "user" and "Réponses courtes" in pref[0]["content"] and s["ui"].get("memory") is True)
    check("aucune erreur JavaScript (adulte)", not errs, errs[:2])

    # Mémoire séparée : Ava (hors dossier) ne connaît pas le projet ; Travail oui
    pg.goto(BASE + "/"); pg.wait_for_timeout(4000)
    send(pg, "Sur quel projet est-ce que je travaille à mon emploi ? Réponds en une phrase.")
    pg.wait_for_timeout(1000); pg.wait_for_selector("#stop-response-button, button[aria-label='Stop']", state="detached", timeout=180000); pg.wait_for_timeout(3000)
    rep_ava = pg.locator("#response-content-container").last.inner_text()
    check("mode Ava : ne voit PAS les souvenirs de travail", "Hirondelle" not in rep_ava, rep_ava[:140])
    pg.goto(BASE + "/?ava=travail"); pg.wait_for_timeout(5000)
    send(pg, "Sur quel projet est-ce que je travaille à mon emploi ? Réponds en une phrase.")
    pg.wait_for_timeout(1000); pg.wait_for_selector("#stop-response-button, button[aria-label='Stop']", state="detached", timeout=180000); pg.wait_for_timeout(3000)
    rep_w = pg.locator("#response-content-container").last.inner_text()
    check("mode Travail : se souvient du projet", "Hirondelle" in rep_w, rep_w[:140])
    pg.screenshot(path=str(OUT / "travail-reponse.png"))
    pg.close()

    print("\n== adulte · cellulaire (tiroir) ==")
    pg = new_page(b, "test-adulte", True); pg.goto(BASE + "/"); pg.wait_for_timeout(5000)
    pg.evaluate("document.getElementById('ava-mnav').click()"); pg.wait_for_timeout(1000)
    txt = pg.locator("#ava-drawer").inner_text()
    # 2026-12-19 : « Importer mes souvenirs » est passé dans les Paramètres (section Ava) ; le tiroir garde Travail
    check("tiroir : Travail, sans « Importer mes souvenirs »", "Travail" in txt and "Importer mes souvenirs" not in txt)
    pg.screenshot(path=str(OUT / "tiroir-adulte.png")); pg.close()

    for slug in ("test-ado", "test-enfant"):
        print(f"\n== {slug} ==")
        pg = new_page(b, slug, False); pg.goto(BASE + "/"); pg.wait_for_timeout(5000)
        tabs = pg.locator("#ava-hello .ava-modes a").all_inner_texts()
        check(f"{slug} : pas d'onglet Travail", not any("Travail" in t for t in tabs))
        pg.goto(BASE + "/?ava=travail"); pg.wait_for_timeout(4000)
        check(f"{slug} : /?ava=travail ne crée rien", "/folders/" not in pg.url and not [f for f in requests.get(BASE + "/api/v1/folders/", headers=api(slug)).json() or [] if f["name"] == "Travail"])
        pg.goto(BASE + "/?ava=importer"); pg.wait_for_timeout(3000)
        check(f"{slug} : pas d'import (le parent décide)", not pg.locator("#ava-import.show").count())
        pg.close()
    cleanup("test-adulte")
    b.close()

print(f"\n{sum(ok)}/{len(ok)} vérifications réussies · captures : {OUT}")
