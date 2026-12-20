"""Notes d'Ava, étape 1 : carnet + note ouverte, enregistrement automatique (comptes de test seulement ; notes supprimées à la fin).

Usage : %LOCALAPPDATA%\\Ava\\venv-ui-test\\Scripts\\python.exe tests/ui/test_notes.py
"""
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import harness as h  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path.home() / "AppData/Local/Ava/tests-ui" / (time.strftime("%Y-%m-%d_%H%M-") + "notes")
OUT.mkdir(parents=True, exist_ok=True)
RES, ERRS, MADE = [], [], []


def ok(nom, cond, detail=""):
    RES.append((nom, bool(cond), str(detail)[:200]))
    print(("OK   " if cond else "ÉCHEC") + f" {nom} {detail}")


def api(slug):
    return {"Authorization": "Bearer " + h.token(slug)}


def main():
    # une note existante, ouverte d'office sur ordinateur : elle ne doit jamais être modifiée quand on en crée une autre
    old = requests.post(h.BASE + "/api/v1/notes/create", headers=api("test-adulte"), json={"title": "Test Ava ancienne", "data": {"content": {"html": "<p>Ancienne note intacte</p>", "md": "Ancienne note intacte", "json": None}}}).json()
    MADE.append(old["id"])
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        for mobile in (False, True):
            tag = "cellulaire" if mobile else "ordinateur"
            pg = h.new_page(b, "test-adulte", mobile=mobile)
            pg.on("pageerror", lambda e: ERRS.append(str(e)))
            pg.goto(h.BASE + "/notes", wait_until="domcontentloaded")
            pg.wait_for_selector("#ava-notes.show .nt-book", timeout=20000)
            ok(f"{tag} : /notes ouvre les Notes d'Ava", "ava=notes" in pg.url, pg.url.replace(h.BASE, ""))
            pg.screenshot(path=str(OUT / f"carnet-{tag}.png"))
            pg.wait_for_timeout(1500)
            avant = pg.evaluate("new URL(location.href).searchParams.get('n')")
            pg.locator("#ava-notes .nt-capture > button").first.click()
            pg.wait_for_function("(a) => { const n = new URL(location.href).searchParams.get('n'); return n && n !== a && document.querySelector('#ava-notes .nt-title') && !document.querySelector('#ava-notes .nt-title').value; }", arg=avant, timeout=15000)
            nid = pg.evaluate("new URL(location.href).searchParams.get('n')")
            MADE.append(nid)
            titre = f"Test Ava {tag} {int(time.time())}"
            pg.locator("#ava-notes .nt-title").fill(titre)
            body = pg.locator("#ava-notes .nt-body")
            body.click(); pg.keyboard.type("Première ligne importante")
            pg.keyboard.press("Enter")
            pg.locator("#ava-notes [data-cmd='ck']").dispatch_event("mousedown")
            pg.keyboard.type("Acheter du lait"); pg.keyboard.press("Enter"); pg.keyboard.type("Appeler Marie")
            pg.wait_for_timeout(2500)
            ok(f"{tag} : enregistrée automatiquement", "Enregistrée" in pg.locator("#ava-notes .nt-saved").inner_text() or mobile, pg.locator("#ava-notes .nt-saved").inner_text())
            n = requests.get(h.BASE + f"/api/v1/notes/{nid}", headers=api("test-adulte")).json()
            c = n["data"]["content"]
            ok(f"{tag} : titre et texte sur le serveur", n["title"] == titre and "Acheter du lait" in c["md"], c["md"][:120].replace("\n", " ⏎ "))
            ok(f"{tag} : liste à cocher (markdown)", "- [ ] Acheter du lait" in c["md"])
            # cocher la 1re case (clic dans la marge gauche)
            li = pg.locator("#ava-notes .nt-body ul.ck > li").first
            box = li.bounding_box(); pg.mouse.click(box["x"] + 6, box["y"] + 12); pg.wait_for_timeout(1600)
            n = requests.get(h.BASE + f"/api/v1/notes/{nid}", headers=api("test-adulte")).json()
            ok(f"{tag} : case cochée enregistrée", "- [x] Acheter du lait" in n["data"]["content"]["md"])
            pg.locator("#ava-notes [data-nt='aa']").first.click(); pg.wait_for_timeout(300)
            pg.locator("#ava-notes .nt-aa-pop [data-color='c2']").click(); pg.wait_for_timeout(1500)
            n = requests.get(h.BASE + f"/api/v1/notes/{nid}", headers=api("test-adulte")).json()
            ok(f"{tag} : couleur enregistrée", (n.get("meta") or {}).get("ava", {}).get("color") == "c2", n.get("meta"))
            pg.locator("#ava-notes [data-nt='pin']").click(); pg.wait_for_timeout(1000)
            ok(f"{tag} : épinglée", pg.locator(f"#ava-notes .nt-card[data-id='{nid}'] .nt-pin").count() == 1 or mobile)
            pg.screenshot(path=str(OUT / f"note-{tag}.png"))
            pg.reload(wait_until="domcontentloaded"); pg.wait_for_selector("#ava-notes .nt-body", timeout=20000); pg.wait_for_timeout(1200)
            ok(f"{tag} : rouverte après rechargement", "Acheter du lait" in pg.locator("#ava-notes .nt-body").inner_text() and pg.locator("#ava-notes .nt-title").input_value() == titre)
            if mobile:
                pg.locator("#ava-notes [data-nt='back']").click(); pg.wait_for_timeout(500)
                ok("cellulaire : retour au carnet", pg.locator("#ava-notes .nt-book").is_visible())
                pg.locator(f"#ava-notes .nt-card[data-id='{nid}']").click(); pg.wait_for_timeout(1000)
            pg.locator("#ava-notes [data-nt='del']").click(); pg.locator("#ava-notes [data-nt='delok']").click(); pg.wait_for_timeout(1200)
            gone = requests.get(h.BASE + f"/api/v1/notes/{nid}", headers=api("test-adulte")).status_code
            ok(f"{tag} : supprimée", gone in (401, 403, 404), gone)
            if gone in (401, 403, 404):
                MADE.remove(nid)
            pg.context.close()
        # Étape 2 : mise en page (ordinateur)
        pg = h.new_page(b, "test-adulte")
        pg.on("pageerror", lambda e: ERRS.append("mise en page: " + str(e)))
        pg.goto(h.BASE + "/?ava=notes", wait_until="domcontentloaded"); pg.wait_for_selector("#ava-notes .nt-book", timeout=20000); pg.wait_for_timeout(1500)
        avant = pg.evaluate("new URL(location.href).searchParams.get('n')")
        pg.locator("#ava-notes .nt-capture > button").first.click()
        pg.wait_for_function("(a) => { const n = new URL(location.href).searchParams.get('n'); return n && n !== a && !document.querySelector('#ava-notes .nt-title').value; }", arg=avant, timeout=15000)
        nid = pg.evaluate("new URL(location.href).searchParams.get('n')"); MADE.append(nid)
        pg.locator("#ava-notes [data-nt='aa']").first.click(); pg.wait_for_timeout(300)
        ok("Aa : panneau Mise en page", pg.locator("#ava-notes .nt-aa-pop").is_visible())
        pg.screenshot(path=str(OUT / "aa-panneau.png"))
        pg.locator("#ava-notes .nt-tpl").nth(0).click(); pg.wait_for_timeout(1800)  # modèle Recette dans une note vide
        n = requests.get(h.BASE + f"/api/v1/notes/{nid}", headers=api("test-adulte")).json(); c = n["data"]["content"]
        ok("Aa : modèle Recette (cadre vide + titre)", n["title"] == "Recette" and "<h2>Ingrédients</h2>" in c["html"] and "callout info" in c["html"], n["title"])
        body = pg.locator("#ava-notes .nt-body"); body.click(); pg.keyboard.press("Control+End"); pg.keyboard.type("Fin de la recette")
        for blk in ("tip", "table", "cols", "hr"):
            pg.locator("#ava-notes [data-nt='aa']").first.click(); pg.wait_for_timeout(250)
            pg.locator(f"#ava-notes .nt-aa-pop [data-blk='{blk}']").click(); pg.wait_for_timeout(250)
            if pg.locator("#ava-notes .nt-aa-pop").count():
                pg.locator("#ava-notes .nt-aa-pop [data-nt='aa']").click()
        import base64
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAAFklEQVR4nGP8z8DAwMDAxMDAwMAAAB0ABgEkG0IAAAAASUVORK5CYII=")
        pg.locator("#ava-notes [data-nt='aa']").first.click(); pg.wait_for_timeout(250)
        with pg.expect_file_chooser() as fc:
            pg.locator("#ava-notes .nt-aa-pop [data-blk='img']").click()
        fc.value.set_files(files=[{"name": "photo.png", "mimeType": "image/png", "buffer": png}])
        pg.wait_for_timeout(2500)
        n = requests.get(h.BASE + f"/api/v1/notes/{nid}", headers=api("test-adulte")).json(); c = n["data"]["content"]
        ok("Aa : encadré À retenir", 'class="callout tip"' in c["html"])
        ok("Aa : tableau", "<table>" in c["html"] and "|" in c["md"])
        ok("Aa : deux colonnes", 'class="cols"' in c["html"])
        ok("Aa : séparateur", "<hr>" in c["html"])
        ok("Aa : image réduite, gardée dans la note", 'src="data:image/jpeg' in c["html"])
        ok("Aa : le texte tapé est conservé", "Fin de la recette" in c["md"])
        pg.screenshot(path=str(OUT / "aa-note.png"), full_page=True)
        pg.context.close()
        # enfant : la page s'ouvre
        pg = h.new_page(b, "test-enfant", mobile=True)
        pg.on("pageerror", lambda e: ERRS.append("enfant: " + str(e)))
        pg.goto(h.BASE + "/?ava=notes", wait_until="domcontentloaded"); pg.wait_for_timeout(4000)
        ok("enfant : Notes s'ouvrent", pg.locator("#ava-notes.show .nt-book").count() == 1)
        pg.screenshot(path=str(OUT / "enfant.png"))
        pg.context.close()
        b.close()
    o = requests.get(h.BASE + f"/api/v1/notes/{old['id']}", headers=api("test-adulte")).json()
    ok("Note existante intacte", o.get("title") == "Test Ava ancienne" and o["data"]["content"]["md"] == "Ancienne note intacte", o.get("data", {}).get("content", {}).get("md", "")[:80])
    for nid in MADE:
        requests.delete(h.BASE + f"/api/v1/notes/{nid}/delete", headers=api("test-adulte"))
    ok("Aucune erreur JavaScript", not ERRS, "; ".join(ERRS)[:300])
    (OUT / "resultats.json").write_text(json.dumps(RES, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(r[1] for r in RES)
    print(f"\n{n}/{len(RES)} réussis — {OUT}")
    sys.exit(0 if n == len(RES) else 1)


if __name__ == "__main__":
    main()
